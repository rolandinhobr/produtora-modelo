"""Cor: o caminho de cada fonte até o espaço de entrega, assado numa LUT 3D (ou numa matriz, quando é só matriz e faixa).

A GPU nunca decide cor: ela só consulta a LUT que sai daqui. A LUT é calculada rodando exatamente a cadeia pedida
sobre uma grade de códigos Y'CbCr da fonte (pontos que caem em códigos inteiros):

  códigos da fonte -> Y'CbCr (faixa e matriz da fonte) -> R'G'B' da fonte
  -> cadeia do item, na ordem (LUT .cube, CDL, filtros pontuais do ffmpeg), cada etapa pode declarar o espaço em que
     o sinal fica depois dela ("resulta")
  -> conversão técnica do espaço em que o sinal ficou para o de entrega (só a necessária; as que mudam a imagem de
     forma visível exigem decisão da linha do tempo)
  -> Y'CbCr de entrega (faixa limitada) em u = código de 16 bits / 65536

Sem cadeia e sem conversão de primárias ou curva, o caminho é afim e vira uma matriz 3×4 exata (sem LUT).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np

from comum import CACHE, VERSAO, MotorErro

# ------------------------------------------------------------------ matrizes, primárias, curvas
KRKB = {"bt709": (0.2126, 0.0722), "smpte170m": (0.299, 0.114), "bt470bg": (0.299, 0.114),
        "bt2020nc": (0.2627, 0.0593), "smpte240m": (0.212, 0.087), "fcc": (0.30, 0.11)}
D65 = (0.3127, 0.3290)
PRIM = {
    "bt709": ((0.64, 0.33), (0.30, 0.60), (0.15, 0.06), D65),
    "smpte170m": ((0.630, 0.340), (0.310, 0.595), (0.155, 0.070), D65),
    "smpte240m": ((0.630, 0.340), (0.310, 0.595), (0.155, 0.070), D65),
    "bt470bg": ((0.64, 0.33), (0.29, 0.60), (0.15, 0.06), D65),
    "bt2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046), D65),
    "smpte432": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060), D65),
    "smpte431": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060), (0.314, 0.351)),
    "film": ((0.681, 0.319), (0.243, 0.692), (0.145, 0.049), (0.310, 0.316)),
    "bt470m": ((0.67, 0.33), (0.21, 0.71), (0.14, 0.08), (0.310, 0.316)),
}
# gamuts mais largos que o Rec.709 (reduzir deles recorta cor: pede decisão)
LARGOS = {"bt2020", "smpte432", "smpte431", "film"}
# curvas que são a mesma função (BT.1886 na tela)
FAMILIA = {"bt709": "bt1886", "smpte170m": "bt1886", "bt2020-10": "bt1886", "bt2020-12": "bt1886",
           "smpte240m": "bt1886", "bt470m": "gamma22", "gamma22": "gamma22", "bt470bg": "gamma28",
           "gamma28": "gamma28", "iec61966-2-1": "srgb", "linear": "linear", "smpte2084": "pq", "arib-std-b67": "hlg"}
SAIDAS = {"rec709": {"primarias": "bt709", "curva": "bt709", "matriz": "bt709"},
          "rec2020-pq": {"primarias": "bt2020", "curva": "smpte2084", "matriz": "bt2020nc"},
          "rec2020-hlg": {"primarias": "bt2020", "curva": "arib-std-b67", "matriz": "bt2020nc"}}


def rgb_xyz(prim: str) -> np.ndarray:
    r, g, b, w = PRIM[prim]
    m = np.array([[x / y, 1.0, (1 - x - y) / y] for x, y in (r, g, b)]).T
    W = np.array([w[0] / w[1], 1.0, (1 - w[0] - w[1]) / w[1]])
    return m * np.linalg.solve(m, W)


def matriz_gamut(de: str, para: str) -> np.ndarray:
    return np.linalg.solve(rgb_xyz(para), rgb_xyz(de))


PQ_M1, PQ_M2, PQ_C1, PQ_C2, PQ_C3 = 2610 / 16384, 2523 / 4096 * 128, 3424 / 4096, 2413 / 4096 * 32, 2392 / 4096 * 32
HLG_A, HLG_B, HLG_C = 0.17883277, 0.28466892, 0.55991073


def pq_eotf(v):          # código PQ (0–1) -> nits
    v = np.clip(v, 0, 1) ** (1 / PQ_M2)
    return 10000 * (np.maximum(v - PQ_C1, 0) / (PQ_C2 - PQ_C3 * v)) ** (1 / PQ_M1)


def pq_inv(nits):        # nits -> código PQ
    y = np.clip(np.asarray(nits, dtype=np.float64) / 10000, 0, 1) ** PQ_M1
    return ((PQ_C1 + PQ_C2 * y) / (1 + PQ_C3 * y)) ** PQ_M2


def hlg_inv_oetf(e):     # sinal HLG -> luz de cena (0–1)
    e = np.clip(e, 0, 1)
    return np.where(e <= 0.5, e * e / 3, (np.exp((e - HLG_C) / HLG_A) + HLG_B) / 12)


def hlg_oetf(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 1 / 12, np.sqrt(3 * x), HLG_A * np.log(np.maximum(12 * x - HLG_B, 1e-12)) + HLG_C)


def hlg_gama(lw: float) -> float:
    return 1.2 + 0.42 * math.log10(lw / 1000)


def eotf_rel(rgb, curva: str):
    """R'G'B' SDR -> luz de tela relativa (1,0 = branco)."""
    f = FAMILIA[curva]
    x = np.clip(rgb, 0, None)
    if f == "bt1886":
        return x ** 2.4
    if f == "gamma22":
        return x ** 2.2
    if f == "gamma28":
        return x ** 2.8
    if f == "srgb":
        return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    if f == "linear":
        return x
    raise MotorErro(f"curva {curva} não é SDR")


def oetf_rel(lin, curva: str):
    f = FAMILIA[curva]
    x = np.clip(lin, 0, None)
    if f == "bt1886":
        return x ** (1 / 2.4)
    if f == "gamma22":
        return x ** (1 / 2.2)
    if f == "gamma28":
        return x ** (1 / 2.8)
    if f == "srgb":
        return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)
    if f == "linear":
        return x
    raise MotorErro(f"curva {curva} não é SDR")


def hdr_para_nits(rgb, curva: str, lw_hlg: float):
    """R'G'B' HDR -> luz de tela em nits (HLG pela OOTF com pico lw_hlg)."""
    if FAMILIA[curva] == "pq":
        return pq_eotf(rgb)
    e = hlg_inv_oetf(rgb)
    ys = np.maximum(e @ np.array([0.2627, 0.6780, 0.0593]), 1e-12)
    return lw_hlg * e * ys[:, None] ** (hlg_gama(lw_hlg) - 1)


def nits_para_hdr(nits, curva: str, lw_hlg: float):
    if FAMILIA[curva] == "pq":
        return pq_inv(nits)
    fd = np.clip(nits, 0, lw_hlg) / lw_hlg
    yd = np.maximum(fd @ np.array([0.2627, 0.6780, 0.0593]), 1e-12)
    g = hlg_gama(lw_hlg)
    ys = yd ** (1 / g)
    e = fd / ys[:, None] ** (g - 1)
    return hlg_oetf(e)


# ------------------------------------------------------------------ mapeamento de tons (HDR -> SDR), só sob decisão
def _hable(x):
    A, B, C, D, E, F = 0.15, 0.50, 0.10, 0.20, 0.02, 0.30
    return (x * (A * x + C * B) + D * E) / (x * (A * x + B) + D * F) - E / F


def mapa_tons(sig, pico: float, op: str, branco: float):
    """sig em luz relativa ao branco SDR (1,0 = branco); pico na mesma escala. Devolve o sinal mapeado (≤ 1)."""
    if op == "recortar":
        return np.minimum(sig, 1.0)
    if op == "reinhard":
        return sig * (1 + sig / (pico * pico)) / (1 + sig)
    if op == "hable":
        return _hable(sig) / _hable(pico)
    if op == "mobius":
        j = 0.3
        if pico <= 1:
            return np.minimum(sig, 1.0)
        a = -j * j * (pico - 1) / (j * j - 2 * j + pico)
        b = (j * j - 2 * j * pico + pico) / max(pico - 1, 1e-6)
        return np.where(sig <= j, sig, (b * b + 2 * b * j + j * j) / (b - a) * (sig + a) / (sig + b))
    if op == "bt2390":
        # EETF da BT.2390 no domínio PQ: fonte [0, pico] -> alvo [0, branco]
        ls, lt = float(pq_inv(pico * branco)), float(pq_inv(branco))
        e1 = pq_inv(sig * branco) / ls
        mx = lt / ls
        ks = 1.5 * mx - 0.5
        t = (e1 - ks) / (1 - ks)
        p = (2 * t ** 3 - 3 * t ** 2 + 1) * ks + (t ** 3 - 2 * t ** 2 + t) * (1 - ks) + (-2 * t ** 3 + 3 * t ** 2) * mx
        e2 = np.where(e1 < ks, e1, p)
        return pq_eotf(np.clip(e2, 0, 1) * ls) / branco
    raise MotorErro(f"operador de tons desconhecido: {op} (recortar, reinhard, hable, mobius, bt2390)")


# ------------------------------------------------------------------ etapas da cadeia de cor
def ler_cube(arq: str) -> dict:
    tam1 = tam3 = None
    dmin, dmax = [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
    dados = []
    for linha in Path(arq).read_text(errors="replace").splitlines():
        t = linha.strip()
        if not t or t.startswith("#"):
            continue
        k = t.split()
        if k[0] == "LUT_3D_SIZE":
            tam3 = int(k[1])
        elif k[0] == "LUT_1D_SIZE":
            tam1 = int(k[1])
        elif k[0] == "DOMAIN_MIN":
            dmin = [float(x) for x in k[1:4]]
        elif k[0] == "DOMAIN_MAX":
            dmax = [float(x) for x in k[1:4]]
        elif k[0] in ("TITLE", "LUT_1D_INPUT_RANGE", "LUT_3D_INPUT_RANGE"):
            if k[0] != "TITLE":
                dmin, dmax = [float(k[1])] * 3, [float(k[2])] * 3
        elif re.match(r"^[-+0-9.eE]", k[0]) and len(k) >= 3:
            dados.append([float(x) for x in k[:3]])
    d = np.array(dados, np.float64)
    if tam3:
        if len(d) != tam3 ** 3:
            raise MotorErro(f"{arq}: LUT_3D_SIZE {tam3} pede {tam3 ** 3} linhas, há {len(d)}")
        return {"tipo": "3d", "n": tam3, "t": d.reshape(tam3, tam3, tam3, 3), "min": np.array(dmin), "max": np.array(dmax)}
    if tam1:
        if len(d) != tam1:
            raise MotorErro(f"{arq}: LUT_1D_SIZE {tam1} pede {tam1} linhas, há {len(d)}")
        return {"tipo": "1d", "n": tam1, "t": d, "min": np.array(dmin), "max": np.array(dmax)}
    raise MotorErro(f"{arq}: .cube sem LUT_3D_SIZE nem LUT_1D_SIZE")


def tetraedrica(t: np.ndarray, x: np.ndarray) -> np.ndarray:
    """LUT 3D t[b][g][r] (r mais rápido, como no .cube), x (M, 3) em 0–1 na ordem r, g, b. Interpolação tetraédrica
    (a mesma do lut3d do ffmpeg e do Resolve)."""
    n = t.shape[0]
    s = np.clip(x, 0, 1) * (n - 1)
    i0 = np.minimum(np.floor(s).astype(np.int64), n - 2)
    f = s - i0
    r, g, b = f[:, 0], f[:, 1], f[:, 2]
    ir, ig, ib = i0[:, 0], i0[:, 1], i0[:, 2]

    def c(dr, dg, db):
        return t[ib + db, ig + dg, ir + dr]
    c000, c111 = c(0, 0, 0), c(1, 1, 1)
    c100, c010, c001 = c(1, 0, 0), c(0, 1, 0), c(0, 0, 1)
    c110, c101, c011 = c(1, 1, 0), c(1, 0, 1), c(0, 1, 1)
    R, G, B = r[:, None], g[:, None], b[:, None]
    casos = [
        ((r > g) & (g > b), (1 - R) * c000 + (R - G) * c100 + (G - B) * c110 + B * c111),
        ((r > b) & (b >= g), (1 - R) * c000 + (R - B) * c100 + (B - G) * c101 + G * c111),
        ((b >= r) & (r > g), (1 - B) * c000 + (B - R) * c001 + (R - G) * c101 + G * c111),
        ((g >= r) & (r > b), (1 - G) * c000 + (G - R) * c010 + (R - B) * c110 + B * c111),
        ((g > b) & (b >= r), (1 - G) * c000 + (G - B) * c010 + (B - R) * c011 + R * c111),
    ]
    out = (1 - B) * c000 + (B - G) * c001 + (G - R) * c011 + R * c111      # b >= g >= r
    for cond, v in reversed(casos):
        out = np.where(cond[:, None], v, out)
    return out


def aplicar_lut(lut: dict, rgb: np.ndarray) -> np.ndarray:
    x = (rgb - lut["min"]) / (lut["max"] - lut["min"])
    if lut["tipo"] == "3d":
        return tetraedrica(lut["t"], x)
    n = lut["n"]
    s = np.clip(x, 0, 1) * (n - 1)
    out = np.empty_like(rgb)
    for k in range(3):
        out[:, k] = np.interp(s[:, k], np.arange(n), lut["t"][:, k])
    return out


def ler_cdl(e) -> dict:
    """CDL como objeto {slope, offset, power, sat} ou arquivo .cc/.cdl/.ccc (o primeiro ColorCorrection)."""
    if isinstance(e, dict):
        d = {k.lower(): v for k, v in e.items()}
        return {"slope": [float(x) for x in d.get("slope", [1, 1, 1])], "offset": [float(x) for x in d.get("offset", [0, 0, 0])],
                "power": [float(x) for x in d.get("power", [1, 1, 1])], "sat": float(d.get("sat", d.get("saturation", 1)))}
    txt = Path(e).read_text(errors="replace")

    def tri(tag, pad):
        m = re.search(rf"<{tag}>\s*([^<]+)</{tag}>", txt, re.I)
        return [float(x) for x in m.group(1).split()] if m else pad
    m = re.search(r"<Saturation>\s*([^<]+)</Saturation>", txt, re.I)
    return {"slope": tri("Slope", [1, 1, 1]), "offset": tri("Offset", [0, 0, 0]), "power": tri("Power", [1, 1, 1]),
            "sat": float(m.group(1)) if m else 1.0}


def aplicar_cdl(c: dict, rgb: np.ndarray) -> np.ndarray:
    """ASC CDL v1.2: out = clamp(in·slope + offset)^power, depois saturação com os pesos do Rec.709, e clamp."""
    x = np.clip(rgb * np.array(c["slope"]) + np.array(c["offset"]), 0, 1) ** np.array(c["power"])
    if c["sat"] != 1:
        luma = x @ np.array([0.2126, 0.7152, 0.0722])
        x = luma[:, None] + c["sat"] * (x - luma[:, None])
    return np.clip(x, 0, 1)


# filtros do ffmpeg que só olham o próprio pixel (cabem numa LUT); o resto é espacial ou temporal e vai em "filtros"
PONTUAIS = {"lut3d", "lut1d", "lutrgb", "lutyuv", "lut", "eq", "curves", "colorchannelmixer", "colorbalance",
            "colorlevels", "colorcontrast", "colorcorrect", "colortemperature", "colorize", "exposure", "hue",
            "huesaturation", "selectivecolor", "vibrance", "monochrome", "negate", "colorspace", "tonemap", "format",
            "setparams", "chromahold", "colorhold", "grayworld_off", "pseudocolor", "maskfun_off"}


def nomes_filtros(cadeia: str) -> list[str]:
    partes, atual, aspas = [], "", False
    for ch in cadeia:
        if ch == "'":
            aspas = not aspas
        if ch == "," and not aspas:
            partes.append(atual)
            atual = ""
        else:
            atual += ch
    partes.append(atual)
    return [p.strip().split("=")[0].strip() for p in partes if p.strip()]


def aplicar_ffmpeg(cadeia: str, rgb: np.ndarray, espaco: dict, pasta: Path) -> np.ndarray:
    """Roda uma cadeia pontual do ffmpeg sobre os pontos (como imagem gbrpf32le) e lê de volta."""
    ruins = [n for n in nomes_filtros(cadeia) if n not in PONTUAIS]
    if ruins:
        raise MotorErro(f"filtro(s) {', '.join(ruins)} não são pontuais e não cabem na cor; ponha em \"filtros\" do item")
    m = len(rgb)
    w = 1024
    h = -(-m // w)
    p = np.zeros((h * w, 3), np.float32)
    p[:m] = rgb
    planos = np.stack([p[:, 1], p[:, 2], p[:, 0]]).reshape(3, h, w)      # gbrp: G, B, R
    pasta.mkdir(parents=True, exist_ok=True)
    ent, sai = pasta / f"ff_{id(rgb)}_e.raw", pasta / f"ff_{id(rgb)}_s.raw"
    ent.write_bytes(planos.astype("<f4").tobytes())
    tags = f"setparams=range=pc:color_primaries={espaco['primarias']}:color_trc={espaco['curva']}"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-s", f"{w}x{h}",
                        "-i", str(ent), "-vf", f"{tags},{cadeia},format=gbrpf32le", "-frames:v", "1", "-f", "rawvideo",
                        str(sai)], capture_output=True, text=True)
    dados = sai.read_bytes() if sai.exists() else b""
    ent.unlink(missing_ok=True)
    sai.unlink(missing_ok=True)
    if r.returncode or len(dados) != h * w * 3 * 4:
        raise MotorErro(f"a cadeia do ffmpeg falhou ({cadeia}): {r.stderr.strip()[-400:]}")
    q = np.frombuffer(dados, "<f4").reshape(3, h * w)
    return np.stack([q[2], q[0], q[1]], 1)[:m].astype(np.float64)


# ------------------------------------------------------------------ decode e encode Y'CbCr
def codigos_para_rgb(cod: np.ndarray, bits: int, faixa: str, matriz: str) -> np.ndarray:
    """cod (M, 3) em código inteiro na profundidade 'bits' -> R'G'B' (sem recorte)."""
    if matriz in ("rgb", "gbr"):
        return cod / (2 ** bits - 1)
    if faixa == "pc":
        mx = 2 ** bits - 1
        y = cod[:, 0] / mx
        cb, cr = (cod[:, 1] - 2 ** (bits - 1)) / mx, (cod[:, 2] - 2 ** (bits - 1)) / mx
    else:
        e = 2 ** (bits - 8)
        y = (cod[:, 0] - 16 * e) / (219 * e)
        cb, cr = (cod[:, 1] - 128 * e) / (224 * e), (cod[:, 2] - 128 * e) / (224 * e)
    kr, kb = KRKB[matriz]
    kg = 1 - kr - kb
    r = y + 2 * (1 - kr) * cr
    b = y + 2 * (1 - kb) * cb
    g = (y - kr * r - kb * b) / kg
    return np.stack([r, g, b], 1)


def rgb_para_u(rgb: np.ndarray, matriz: str, recortar: bool = True) -> np.ndarray:
    """R'G'B' de entrega -> Y'CbCr faixa limitada em u = código de 16 bits / 65536."""
    kr, kb = KRKB[matriz]
    kg = 1 - kr - kb
    y = kr * rgb[:, 0] + kg * rgb[:, 1] + kb * rgb[:, 2]
    cb = (rgb[:, 2] - y) / (2 * (1 - kb))
    cr = (rgb[:, 0] - y) / (2 * (1 - kr))
    u = np.stack([4096 + 56064 * y, 32768 + 57344 * cb, 32768 + 57344 * cr], 1) / 65536
    return np.clip(u, 0, 65535 / 65536) if recortar else u


# ------------------------------------------------------------------ o caminho de uma fonte
class Caminho:
    """O caminho de cor de uma fonte: entrada (bits, faixa, matriz, primárias, curva), etapas, conversão e saída.
    `descricao` diz em palavras o que acontece, para o relatório."""

    def __init__(self, ent: dict, etapas: list[dict], saida: dict, decisoes: dict, onde: str, pendencias: list,
                 base: Path):
        self.ent, self.etapas, self.saida, self.dec = ent, etapas, saida, decisoes
        self.descricao: list[str] = []
        self.avisos: list[str] = []
        self.base = base
        esp = {"primarias": ent["primarias"], "curva": ent["curva"]}
        self.prep = []
        for e in etapas:
            tipo = next((k for k in ("lut", "cdl", "ffmpeg") if k in e), None)
            if tipo is None:
                raise MotorErro(f"{onde}: etapa de cor sem lut, cdl ou ffmpeg: {e}")
            if tipo == "lut":
                arq = self._arq(e["lut"])
                self.prep.append(("lut", ler_cube(arq), arq))
                self.descricao.append(f"LUT {Path(arq).name}")
            elif tipo == "cdl":
                c = ler_cdl(self._arq(e["cdl"]) if isinstance(e["cdl"], str) else e["cdl"])
                self.prep.append(("cdl", c, None))
                self.descricao.append(f"CDL slope {c['slope']} offset {c['offset']} power {c['power']} sat {c['sat']}")
            else:
                self.prep.append(("ffmpeg", e["ffmpeg"], dict(esp)))
                self.descricao.append(f"ffmpeg {e['ffmpeg']}")
            if e.get("resulta"):
                r = e["resulta"]
                novo = dict(SAIDAS[r]) if r in SAIDAS else {"primarias": r.get("primarias"), "curva": r.get("curva")}
                esp = {"primarias": novo["primarias"], "curva": novo["curva"]}
                self.descricao.append(f"(depois dela o sinal está em {esp['primarias']}/{esp['curva']})")
        self.depois = esp
        self.conv = self._conversao(esp, saida, decisoes, onde, pendencias)

    def _arq(self, p: str) -> str:
        q = Path(p).expanduser()
        if not q.is_absolute():
            q = self.base / q
        if not q.exists():
            raise MotorErro(f"arquivo de cor não existe: {q}")
        return str(q.resolve())

    def _conversao(self, de: dict, para: dict, dec: dict, onde: str, pend: list):
        fd, fp = FAMILIA[de["curva"]], FAMILIA[para["curva"]]
        hdr_de, hdr_para = fd in ("pq", "hlg"), fp in ("pq", "hlg")
        nome_de, nome_para = f"{de['primarias']}/{de['curva']}", f"{para['primarias']}/{para['curva']}"
        if de["primarias"] == para["primarias"] and fd == fp:
            return None
        if hdr_de and not hdr_para:
            d = dec.get("hdr_para_sdr")
            if not d:
                pend.append({"o_que": f"HDR ({'PQ' if fd == 'pq' else 'HLG'}) para SDR", "onde": onde,
                             "por_que": "comprimir o HDR para SDR muda brilho, contraste e cor: não existe conversão neutra",
                             "chave": "decisoes.hdr_para_sdr",
                             "opcoes": "operador recortar | reinhard | hable | mobius | bt2390, com pico_nits e branco_nits; "
                                       "ou uma LUT de conversão {\"lut\": \"arquivo.cube\"} que recebe o R'G'B' HDR da fonte",
                             "exemplo": '"hdr_para_sdr": {"operador": "bt2390", "pico_nits": 1000, "branco_nits": 203}'})
                return None
            if not isinstance(d, dict):
                d = {"operador": d}
            if "lut" in d:
                arq = self._arq(d["lut"])
                self.descricao.append(f"HDR→SDR pela LUT {Path(arq).name} (decisão da linha)")
                return ("lut", ler_cube(arq))
            pico = d.get("pico_nits") or self.ent.get("pico_nits")
            if not pico:
                pend.append({"o_que": "pico do HDR para o mapeamento de tons", "onde": onde,
                             "por_que": "o bruto não traz MaxCLL nem masterização; o pico muda a curva",
                             "chave": "decisoes.hdr_para_sdr.pico_nits", "opcoes": "número em nits (ex.: 1000)"})
                return None
            br = float(d.get("branco_nits", 203))
            self.descricao.append(f"HDR→SDR: {d.get('operador', 'bt2390')} com pico {pico} nits e branco {br:g} nits, "
                                  f"primárias {de['primarias']}→{para['primarias']} com recorte (decisão da linha)")
            return ("tons", d.get("operador", "bt2390"), float(pico), br, float(d.get("pico_hlg_nits", 1000)))
        if hdr_para and not hdr_de:
            d = dec.get("sdr_para_hdr")
            if not d:
                pend.append({"o_que": "SDR dentro de entrega HDR", "onde": onde,
                             "por_que": "onde o branco do SDR fica no HDR muda o brilho da fonte",
                             "chave": "decisoes.sdr_para_hdr", "opcoes": "{\"branco_nits\": N} (BT.2408 sugere 203)",
                             "exemplo": '"sdr_para_hdr": {"branco_nits": 203}'})
                return None
            br = float(d.get("branco_nits", 203))
            self.descricao.append(f"SDR→HDR com o branco em {br:g} nits (decisão da linha)")
            return ("sdr_hdr", br, float(d.get("pico_hlg_nits", 1000)))
        if hdr_de and hdr_para:
            if fd != fp:
                d = dec.get("hdr_para_hdr")
                if not d:
                    pend.append({"o_que": f"{'PQ' if fd == 'pq' else 'HLG'} para {'PQ' if fp == 'pq' else 'HLG'}",
                                 "onde": onde, "por_que": "a troca de curva HDR passa por luz de tela com um pico de referência",
                                 "chave": "decisoes.hdr_para_hdr", "opcoes": "{\"pico_hlg_nits\": 1000}"})
                    return None
                self.descricao.append(f"{nome_de}→{nome_para} em luz de tela (pico HLG {d.get('pico_hlg_nits', 1000)} nits)")
                return ("hdr_hdr", float(d.get("pico_hlg_nits", 1000)))
        # SDR -> SDR (ou HDR -> HDR com a mesma curva e outras primárias)
        if de["primarias"] in LARGOS and para["primarias"] not in LARGOS:
            d = dec.get("gamut")
            if d != "recortar":
                pend.append({"o_que": f"gamut {de['primarias']} para {para['primarias']}", "onde": onde,
                             "por_que": "cores fora do gamut de entrega são recortadas, o que pode aparecer em cor saturada",
                             "chave": "decisoes.gamut", "opcoes": "\"recortar\" (conversão colorimétrica com recorte)"})
                return None
        self.descricao.append(f"conversão colorimétrica {nome_de}→{nome_para} em luz de tela")
        self.avisos.append(f"primárias/curva convertidas de {nome_de} para {nome_para} (conversão técnica, padrão mais fiel)")
        return ("sdr", )

    # ---- aplicação sobre R'G'B'
    def aplicar(self, rgb: np.ndarray, pasta: Path) -> np.ndarray:
        for tipo, obj, extra in self.prep:
            if tipo == "lut":
                rgb = aplicar_lut(obj, rgb)
            elif tipo == "cdl":
                rgb = aplicar_cdl(obj, rgb)
            else:
                rgb = aplicar_ffmpeg(obj, rgb, extra, pasta)
        return self.converter(rgb)

    def converter(self, rgb):
        c, de, para = self.conv, self.depois, self.saida
        if c is None:
            return rgb
        if c[0] == "lut":
            return aplicar_lut(c[1], rgb)
        if c[0] == "tons":
            _, op, pico, br, lw = c
            nits = hdr_para_nits(rgb, de["curva"], lw)
            rel = nits / br
            sig = np.maximum(rel.max(1), 1e-12)
            m = mapa_tons(sig, pico / br, op, br)
            lin = rel * (m / sig)[:, None]
            lin = np.clip(lin @ matriz_gamut(de["primarias"], para["primarias"]).T, 0, 1)
            return oetf_rel(lin, para["curva"])
        if c[0] == "sdr_hdr":
            _, br, lw = c
            lin = eotf_rel(np.clip(rgb, 0, 1), de["curva"]) @ matriz_gamut(de["primarias"], para["primarias"]).T
            return nits_para_hdr(np.clip(lin, 0, None) * br, para["curva"], lw)
        if c[0] == "hdr_hdr":
            nits = hdr_para_nits(rgb, de["curva"], c[1]) @ matriz_gamut(de["primarias"], para["primarias"]).T
            return nits_para_hdr(np.clip(nits, 0, None), para["curva"], c[1])
        # sdr: luz de tela, primárias, curva de entrega
        hdr = FAMILIA[de["curva"]] in ("pq", "hlg")
        if hdr:
            nits = hdr_para_nits(rgb, de["curva"], 1000) @ matriz_gamut(de["primarias"], para["primarias"]).T
            return nits_para_hdr(np.clip(nits, 0, None), para["curva"], 1000)
        lin = eotf_rel(rgb, de["curva"]) @ matriz_gamut(de["primarias"], para["primarias"]).T
        if de["primarias"] in LARGOS and para["primarias"] not in LARGOS:
            lin = np.clip(lin, 0, 1)
        return oetf_rel(lin, para["curva"])

    def chave(self) -> str:
        arqs = [x[2] for x in self.prep if x[0] == "lut"]
        est = [[Path(a).stat().st_size, Path(a).stat().st_mtime_ns] for a in arqs]
        return hashlib.sha1(json.dumps([VERSAO, self.ent, self.etapas, self.saida, self.dec, arqs, est],
                                       sort_keys=True, default=str).encode()).hexdigest()[:16]

    @property
    def afim(self) -> bool:
        return not self.prep and self.conv is None


def pontos_grade(bits: int) -> int:
    """Pontos por eixo: grade que cai em códigos inteiros (código_i = i·máx/(n−1) exato)."""
    return {8: 52, 10: 94, 12: 64, 16: 86}[bits]


def matriz_afim(cam: Caminho) -> list[list[float]]:
    """Coordenada (código/máximo) -> u, para caminhos sem cadeia nem conversão: matriz 3×4 exata."""
    bits = cam.ent["bits"]
    mx = 2 ** bits - 1
    base = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], np.float64)
    u = rgb_para_u(codigos_para_rgb(base * mx, bits, cam.ent["faixa"], cam.ent["matriz"]), cam.saida["matriz"], False)
    b = u[0]
    m = (u[1:] - b).T
    return [[float(m[i, 0]), float(m[i, 1]), float(m[i, 2]), float(b[i])] for i in range(3)]


def assar(cam: Caminho) -> tuple[str, int]:
    """LUT 3D do caminho: arquivo float32 [cr][cb][y][3] (y mais rápido) com u de saída; em cache pela chave."""
    bits = cam.ent["bits"]
    n = pontos_grade(bits)
    alvo = CACHE / "luts" / f"lut_{cam.chave()}_{n}.f32"
    if alvo.exists():
        return str(alvo), n
    mx = 2 ** bits - 1
    cod = np.round(np.arange(n) * mx / (n - 1))
    icr, icb, iy = np.meshgrid(np.arange(n), np.arange(n), np.arange(n), indexing="ij")
    pts = np.stack([cod[iy.ravel()], cod[icb.ravel()], cod[icr.ravel()]], 1)
    u = np.empty((len(pts), 3), np.float32)
    for i in range(0, len(pts), 250_000):          # em blocos: a tetraédrica de 830 mil pontos de uma vez passa de 1 GB
        rgb = codigos_para_rgb(pts[i:i + 250_000], bits, cam.ent["faixa"], cam.ent["matriz"])
        u[i:i + 250_000] = rgb_para_u(cam.aplicar(rgb, alvo.parent / "tmp"), cam.saida["matriz"])
    alvo.parent.mkdir(parents=True, exist_ok=True)
    tmp = alvo.with_suffix(".tmp")
    u.tofile(tmp)
    tmp.replace(alvo)
    return str(alvo), n
