#!/usr/bin/env python3
"""Textura de película (grão + halation) na GPU, com o mesmo visual do filtro da CPU (textura.py de um projeto anterior):
um shader do libplacebo (Vulkan) dentro do ffmpeg, com decode e encode por hardware.

  textura_gpu.py <entrada> <saída> [--nivel media] [--perfil previa|master|master-hevc|prores] [--modo auto|...]
  textura_gpu.py shader <nivel> <altura> [--largura L]   imprime o shader (o par do "textura.py <nivel> <altura>")
  textura_gpu.py filtro <nivel> <altura>                 imprime o filtro da CPU (a referência, igual ao textura.py)
  textura_gpu.py sondar                                  o que o ffmpeg desta máquina tem e por onde a textura roda

Modos (--modo auto tenta nesta ordem e usa o primeiro que funciona; se um falha no meio, passa ao seguinte):
  cuda    PC: decode NVDEC, shader em Vulkan e encode NVENC sem o quadro passar pela CPU (interop CUDA↔Vulkan)
  hw      decode por hardware (NVDEC ou VideoToolbox) para a memória; o libplacebo sobe, roda o shader e devolve
  sw      decode em software; shader na GPU
  cpu     o filtro antigo (textura.py) e libx264: GPU ocupada, sem libplacebo, ou textura ainda não validada aqui
No automático, a GPU só entra depois de o validar.py --gravar dizer IGUAL nesta máquina e com este ffmpeg, e o
decode por hardware só quando sai bit a bit igual ao software (decode_confere). O encoder segue o veredito gravado
por perfil; perfil sem medida fica na CPU.

O que o shader reproduz, conferido contra o código do ffmpeg (vf_noise.c, vf_gblur.c, vf_curves.c, blend_modes.c) e
medido contra o ffmpeg 6.1 (detalhes e números em GPU.md):
- Grão: o filtro antigo pede cinza 16 bits, mas o lutyuv converte para yuv444p16le e o noise soma ruído em Y, U e V
  (byte a byte, por isso só o byte alto conta), cada plano com a tabela da sua semente; depois desfoque gblur
  (núcleo exponencial dos dois lados) e conversão para RGB com a matriz que o ffmpeg negociou para o grão (BT.709
  com entrada BT.709 no ffmpeg 7.1 ou mais; BT.601 no 6.1, que não etiqueta o quadro): matriz_grao() lê no log. O ruído RGB (c0s=3...) usa as mesmas sementes e
  sai do mesmo sorteio do primeiro, plano a plano (Y com G, U com B, V com R). O shader sorteia de novo a cada
  quadro (pcg4d + Box-Muller) e calibra força, média e correlação pelas tabelas exatas do ffmpeg.
- Halation: a mesma curva (spline natural do curves), o mesmo desfoque gblur (FIR exponencial com borda repetida),
  o mesmo tingimento (colorchannelmixer).
- Mesclas em ponto flutuante: screen da halation (16%) e luz suave do grão (60%), com as fórmulas do blend.
Só a biblioteca padrão do Python (3.8+): roda igual no Mac e no PC.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TXT = {"encoding": "utf-8", "errors": "replace"}   # saída do ffmpeg como texto (no Windows o padrão é cp1252)
AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
FERR = Path(os.environ.get("GPU_FERRAMENTAS") or RAIZ / ".ferramentas" / "gpu")   # de cada máquina, fora do Git

NIVEIS = {  # força do ruído, opacidade do grão, opacidade da halation (os mesmos do textura.py)
    "limpo": None,
    "sutil": (14, 0.45, 0.10),
    "media": (20, 0.60, 0.16),
    "marcada": (28, 0.75, 0.24),
}
CURVA_HALATION = "0/0 0.72/0 1/1"
TINTA_HALATION = (1.0, 0.38, 0.18)      # colorchannelmixer rr, gg, bb
RUIDO_RGB = 3                           # noise=c0s=3:c1s=3:c2s=3
Y_CINZA = 32150                         # lutyuv=y=32150
SEMENTE = 123457                        # semente padrão do vf_noise (all_seed=-1)


# ------------------------------------------------------------------ a referência da CPU
def filtro_cpu(nivel: str, altura: int, semente: int | None = None, grao: bool = True) -> str:
    """O filtro do textura.py de um projeto anterior, igual caractere a caractere. Só para o validador: `semente`
    sorteia outro grão na CPU (as duas chamadas do noise recebem a mesma, como no padrão) e grao=False zera o ruído
    (fica a parte que não é aleatória: halation, mesclas e conversões)."""
    p = NIVEIS[nivel]
    if p is None:
        return "null"
    ruido, op_grao, op_hal = p
    k = altura / 1080
    s = "" if semente is None else f":all_seed={semente}"
    r1, r2 = (ruido, 3) if grao else (0, 0)
    return (
        "format=gbrp16le,split=3[base][g][h];"
        f"[g]format=gray16le,lutyuv=y=32150,noise=alls={r1}:allf=t{s},gblur=sigma={0.55 * k:.2f},format=gbrp16le,"
        f"noise=c0s={r2}:c1s={r2}:c2s={r2}:allf=t{s}[grao];"
        f"[h]curves=all='0/0 0.72/0 1/1',gblur=sigma={14 * k:.1f},"
        "colorchannelmixer=rr=1:gg=0.38:bb=0.18[hal];"
        "[base]format=gbrpf32le[basef];[hal]format=gbrpf32le[half];[grao]format=gbrpf32le[graof];"
        f"[basef][half]blend=all_mode=screen:all_opacity={op_hal}[b2];"
        f"[b2][graof]blend=all_mode=softlight:all_opacity={op_grao},format=gbrp16le"
    )


# ------------------------------------------------------------------ o ruído do ffmpeg, exato (av_lfg + vf_noise)
class _LFG:
    """libavutil/lfg.c: av_lfg_init (estado pelo MD5 da semente) e av_lfg_get (Fibonacci com atraso 24/55)."""

    def __init__(self, semente: int):
        self.s = [0] * 64
        tmp = bytearray(16)
        for i in range(8, 64, 4):
            struct.pack_into("<I", tmp, 0, semente & 0xFFFFFFFF)
            tmp[4] = i
            tmp = bytearray(hashlib.md5(bytes(tmp)).digest())
            self.s[i:i + 4] = struct.unpack("<4I", bytes(tmp))
        self.i = 0

    def get(self) -> int:
        a = (self.s[(self.i - 24) & 63] + self.s[(self.i - 55) & 63]) & 0xFFFFFFFF
        self.s[self.i & 63] = a
        self.i += 1
        return a


_UINT_MAX_F = struct.unpack("<f", struct.pack("<f", 4294967295.0))[0]   # (float)UINT_MAX do C


def tabela_ruido(forca: int, comp: int, semente: int = SEMENTE) -> list[int]:
    """vf_noise.c init_noise, distribuição gaussiana (sem u/a/p): os 5120 valores int8 do plano `comp`."""
    lfg, out = _LFG(semente + comp * 31415), []
    for _ in range(5120):
        while True:
            x1 = 2.0 * lfg.get() / _UINT_MAX_F - 1.0
            x2 = 2.0 * lfg.get() / _UINT_MAX_F - 1.0
            w = x1 * x1 + x2 * x2
            if w < 1.0:
                break
        w = math.sqrt((-2.0 * math.log(w)) / w)
        y1 = min(max(x1 * w * (forca / math.sqrt(3.0)), -128.0), 127.0)
        out.append(int(y1))
        lfg.get()   # RAND_N(6), só usado pelo padrão 'p'
    return out


def _pesos(largura: int, impar: bool) -> list[float]:
    """Quantas vezes cada posição da tabela cai num byte (alto se impar) de uma linha de 16 bits: deslocamento sorteado
    por linha (0..1023) e linhas mais largas que 4096 bytes reaproveitando a tabela a cada 4096 bytes (MAX_RES)."""
    cnt = [0] * 4096
    for b in range(1 if impar else 0, 2 * largura, 2):
        cnt[b % 4096] += 1
    acum = [0] * 5121
    for j in range(4096):
        acum[j + 1] = acum[j] + cnt[j]
    for j in range(4096, 5120):
        acum[j + 1] = acum[j]
    w = [acum[j + 1] - acum[max(0, j - 1023)] for j in range(5120)]   # soma de cnt[j-1023..j]
    tot = sum(w)
    return [x / tot for x in w]


def _media_desvio(t: list[int], w: list[float], f=lambda v: v) -> tuple[float, float]:
    m = sum(wi * f(v) for v, wi in zip(t, w))
    q = sum(wi * f(v) ** 2 for v, wi in zip(t, w))
    return m, math.sqrt(max(q - m * m, 0.0))


def _desvio_trunc(s: float) -> float:
    """Desvio de trunc(s·z), z normal padrão (o (int)y1 do vf_noise trunca em direção a zero)."""
    fi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    return math.sqrt(sum(k * k * 2 * (fi((k + 1) / s) - fi(k / s)) for k in range(1, int(8 * s) + 8)))


def _escala_para(desvio: float) -> float:
    a, b = max(desvio - 1, 0.05), desvio + 2
    for _ in range(60):
        m = (a + b) / 2
        a, b = (m, b) if _desvio_trunc(m) < desvio else (a, m)
    return (a + b) / 2


def ruido_calibrado(forca: int, largura: int) -> dict:
    """O ruído que o filtro antigo realmente põe em cada plano (Y, U, V) e no RGB (G, B, R), a partir das tabelas
    exatas e do jeito que elas caem nos bytes: média e desvio em códigos de 16 bits, e a escala do sorteio da GPU
    (trunc(escala·z)) que dá o mesmo desvio."""
    hi, lo = _pesos(largura, True), _pesos(largura, False)
    y = {"escala": [], "media": [], "desvio": [], "escala_rgb": [], "media_rgb": [], "desvio_rgb": []}
    for comp in range(3):
        t1, t2 = tabela_ruido(forca, comp), tabela_ruido(RUIDO_RGB, comp)
        m_hi, d_hi = _media_desvio(t1, hi)
        # byte baixo: Y=32150 tem 150 nele (sem corte); U=V=32768 têm 0 (o ruído negativo é cortado em 0)
        m_lo = _media_desvio(t1, lo, (lambda v: v) if comp == 0 else (lambda v: max(v, 0)))[0]
        esc = _escala_para(d_hi)
        y["escala"].append(esc)
        y["media"].append(256 * m_hi + m_lo)
        y["desvio"].append(256 * d_hi)
        m2, d2 = _media_desvio(t2, hi)
        y["escala_rgb"].append(RUIDO_RGB / math.sqrt(3) * esc / (forca / math.sqrt(3)))   # o mesmo z, escalado
        y["media_rgb"].append(256 * m2 + _media_desvio(t2, lo)[0])
        y["desvio_rgb"].append(256 * d2)
    return y


# ------------------------------------------------------------------ halation: curva e desfoque iguais aos do ffmpeg
def _spline_natural(pontos: str) -> list[tuple[int, float, float, float, float]]:
    """vf_curves.c interpolate(): segmentos (código inicial, a, b, c, d) da spline natural, LUT de 16 bits."""
    pts = [tuple(float(v) for v in p.split("/")) for p in pontos.split()]
    n = len(pts)
    h = [pts[i + 1][0] - pts[i][0] for i in range(n - 1)]
    r = [0.0] * n
    for i in range(1, n - 1):
        r[i] = 6 * ((pts[i + 1][1] - pts[i][1]) / h[i] - (pts[i][1] - pts[i - 1][1]) / h[i - 1])
    bd, md, ad = [0.0] * n, [1.0] * n, [0.0] * n
    for i in range(1, n - 1):
        bd[i], md[i], ad[i] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
    for i in range(1, n):
        den = md[i] - bd[i] * ad[i - 1]
        k = 1.0 / den if den else 1.0
        ad[i] *= k
        r[i] = (r[i] - bd[i] * r[i - 1]) * k
    for i in range(n - 2, -1, -1):
        r[i] = r[i] - ad[i] * r[i + 1]
    seg = []
    for i in range(n - 1):
        yc, yn = pts[i][1], pts[i + 1][1]
        b = (yn - yc) / h[i] - h[i] * r[i] / 2 - h[i] * (r[i + 1] - r[i]) / 6
        seg.append((int(pts[i][0] * 65535), yc, b, r[i] / 2, (r[i + 1] - r[i]) / (6 * h[i])))
    seg.append((int(pts[-1][0] * 65535), pts[-1][1], 0.0, 0.0, 0.0))   # preenchimento à direita: constante
    return seg


def _nu(sigma: float) -> float:
    """vf_gblur.c set_params (steps=1): o coeficiente do filtro recursivo, guardado em float pelo ffmpeg."""
    lam = sigma * sigma / 2.0
    dnu = (1.0 + 2.0 * lam - math.sqrt(1.0 + 4.0 * lam)) / (2.0 * lam)
    return struct.unpack("<f", struct.pack("<f", dnu))[0]


def nucleo(sigma: float, resto: float = 1e-5) -> list[float]:
    """Pesos 0..R do núcleo do gblur: o recursivo de ida e volta é exatamente (1-ν)/(1+ν)·ν^|n|. Corta onde a cauda
    somada passa a valer menos que `resto` e renormaliza."""
    nu = _nu(sigma)
    r = 0
    while 2 * nu ** (r + 1) / (1 + nu) > resto:
        r += 1
    w = [(1 - nu) / (1 + nu) * nu ** n for n in range(r + 1)]
    tot = w[0] + 2 * sum(w[1:])
    return [x / tot for x in w]


def _pares(w: list[float]) -> tuple[list[float], list[float]]:
    """Junta os pesos de dois em dois (1+2, 3+4, ...) numa leitura bilinear cada: metade das leituras."""
    off, pes = [], []
    for j in range(1, len(w), 2):
        a, b = w[j], (w[j + 1] if j + 1 < len(w) else 0.0)
        off.append(j + b / (a + b))
        pes.append(a + b)
    return off, pes


def parametros(nivel: str, altura: int, largura: int | None = None) -> dict:
    p = NIVEIS[nivel]
    if p is None:
        raise ValueError("o nível limpo não tem textura")
    ruido, op_grao, op_hal = p
    largura = largura or round(altura * 16 / 9)
    k = altura / 1080
    sig_g, sig_h = float(f"{0.55 * k:.2f}"), float(f"{14 * k:.1f}")   # o mesmo arredondamento do textura.py
    return {"nivel": nivel, "altura": altura, "largura": largura, "ruido": ruido, "op_grao": op_grao,
            "op_hal": op_hal, "sigma_grao": sig_g, "sigma_hal": sig_h, "nucleo_grao": nucleo(sig_g),
            "nucleo_hal": nucleo(sig_h), "curva": _spline_natural(CURVA_HALATION),
            "calib": ruido_calibrado(ruido, largura)}


# ------------------------------------------------------------------ o shader (libplacebo, sintaxe de user shader do mpv)
# YUV → RGB do grão: o swscale converte o yuv444p16le do grão com a matriz e a faixa que o ffmpeg negociou para ele.
# No ffmpeg 6.1 o quadro saía sem etiqueta (BT.601 limitado); do 7.1 em diante a negociação de cor do filtergraph
# herda a etiqueta da entrada (BT.709 limitado no intermediário do motor). matriz_grao() pergunta ao ffmpeg.
_KR_KB = {"bt709": (0.2126, 0.0722), "bt601": (0.299, 0.114), "bt2020": (0.2627, 0.0593)}


def conversao_grao(matriz: str = "bt709", faixa: str = "tv") -> dict:
    """Coeficientes da conversão YUV → RGB do grão (ky, rv, gu, gv, bu) e a base RGB do cinza Y=32150, U=V=32768."""
    kr, kb = _KR_KB[matriz]
    kg = 1 - kr - kb
    ky, kc = (255 / 219, 255 / 224) if faixa == "tv" else (1.0, 1.0)
    base = 32667 if faixa == "tv" else Y_CINZA   # tv: o que o swscale faz com Y=32150 (medido; a conta dá 32665,6)
    return {"ky": ky, "rv": 2 * (1 - kr) * kc, "gu": -2 * kb * (1 - kb) / kg * kc,
            "gv": -2 * kr * (1 - kr) / kg * kc, "bu": 2 * (1 - kb) * kc, "base": base}


_PCG = """
uvec4 pcg4d(uvec4 v) {  // Jarzynski & Olano, "Hash Functions for GPU Rendering", JCGT 2020
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.w; v.y += v.z * v.x; v.z += v.x * v.y; v.w += v.y * v.z;
    v ^= v >> 16u;
    v.x += v.y * v.w; v.y += v.z * v.x; v.z += v.x * v.y; v.w += v.y * v.z;
    return v;
}"""
_SORTEIO = _PCG + """
uvec2 semente() {  // 2 x 22 bits, guardados em pedaços de 11 bits (exatos em textura de 16 bits, float ou unorm)
    uvec4 k = uvec4(round(texelFetch(TXSEM_raw, ivec2(0, 0), 0) * 2048.0));
    return uvec2(k.x | (k.y << 11u), k.z | (k.w << 11u));
}
vec3 gauss3(uvec2 p, uvec2 s) {  // três normais independentes por pixel e por quadro (Box-Muller)
    vec4 u = (vec4(pcg4d(uvec4(p, s)) >> 8u) + 0.5) * (1.0 / 16777216.0);
    float r1 = sqrt(-2.0 * log(u.x)), r2 = sqrt(-2.0 * log(u.z));
    return vec3(r1 * cos(6.28318530718 * u.y), r1 * sin(6.28318530718 * u.y), r2 * cos(6.28318530718 * u.w));
}"""


def _f(x: float) -> str:
    return f"{x:.9g}" if "e" in f"{x:.9g}" or "." in f"{x:.9g}" else f"{x:.9g}.0"


def _v3(xs) -> str:
    return "vec3(" + ", ".join(_f(x) for x in xs) + ")"


def _lista(xs) -> str:
    return "float[](" + ", ".join(_f(x) for x in xs) + ")"


def shader(nivel: str, altura: int, largura: int | None = None, pares: bool = True, grao: bool = True,
           semente: int = 0, matriz: str = "bt709", faixa: str = "tv") -> str:
    """O GLSL do nível para o tamanho do quadro. `semente` muda o sorteio (sem ela, todo vídeo recebe a mesma
    sequência de grão; pedaços de um render emendados precisam de sementes diferentes). grao=False (só para o
    validador) deixa o grão no cinza-base, como o filtro da CPU com o ruído zerado. `matriz` e `faixa` são as da
    conversão do grão na CPU (matriz_grao)."""
    P = parametros(nivel, altura, largura)
    c = P["calib"] if grao else {k: [0.0, 0.0, 0.0] for k in P["calib"]}
    wg, wh = P["nucleo_grao"], P["nucleo_hal"]
    seg = P["curva"]
    k = conversao_grao(matriz, faixa)
    g = []
    g.append(f"// Textura de película na GPU, nível {nivel}, {P['largura']}x{altura} (gerado por textura_gpu.py)")
    g.append(f"// grão: ruído {P['ruido']}, gblur sigma {P['sigma_grao']}, luz suave {P['op_grao']}; "
             f"halation: curva '{CURVA_HALATION}', gblur sigma {P['sigma_hal']}, screen {P['op_hal']}; "
             f"grão YUV → RGB {matriz} {faixa}")
    # 1. semente do quadro (1x1)
    g += ["//!HOOK MAIN", "//!BIND HOOKED", "//!SAVE TXSEM", "//!WIDTH 1", "//!HEIGHT 1", "//!COMPONENTS 4",
          "//!DESC textura: semente do quadro", _PCG,
          "vec4 hook() {",
          f"    uvec4 h = pcg4d(uvec4(uint(frame), floatBitsToUint(random), {semente & 0xFFFFFFFF}u, 0x0BADF00Du));",
          "    return vec4(h & uvec4(2047u)) / 2048.0;", "}", ""]
    # 2. sorteio do grão: trunc(escala·z) por plano (Y, U, V), em unidades do byte alto
    g += ["//!HOOK MAIN", "//!BIND HOOKED", "//!BIND TXSEM", "//!SAVE TXN", "//!COMPONENTS 3",
          "//!DESC textura: grão, sorteio", _SORTEIO,
          "vec4 hook() {",
          "    vec3 z = gauss3(uvec2(HOOKED_pos * HOOKED_size), semente());",
          f"    vec3 n = clamp(trunc(z * {_v3(c['escala'])}), -127.0, 127.0);",
          "    return vec4(n / 256.0 + 0.5, 1.0);", "}", ""]
    # 3-4. desfoque do grão (núcleo exponencial do gblur, borda repetida)
    for eixo, ent, sai, pos in (("horizontal", "TXN", "TXGH", "ivec2(clamp(p.x + i, 0, m.x), p.y)"),
                                ("vertical", "TXGH", "TXGV", "ivec2(p.x, clamp(p.y + i, 0, m.y))")):
        decod = f"round(({ent}v - 0.5) * 256.0)" if ent == "TXN" else f"({ent}v - 0.5) * 256.0"
        g += ["//!HOOK MAIN", "//!BIND HOOKED", f"//!BIND {ent}", f"//!SAVE {sai}", "//!COMPONENTS 3",
              f"//!DESC textura: grão, desfoque {eixo}",
              f"const float WG[{len(wg)}] = {_lista(wg)};",
              "vec4 hook() {",
              f"    ivec2 p = ivec2({ent}_pos * {ent}_size), m = ivec2({ent}_size) - 1;",
              "    vec3 acc = vec3(0.0);",
              f"    for (int i = -{len(wg) - 1}; i <= {len(wg) - 1}; i++) {{",
              f"        vec3 {ent}v = texelFetch({ent}_raw, {pos}, 0).rgb;",
              f"        acc += WG[abs(i)] * {decod};",
              "    }",
              "    return vec4(acc / 256.0 + 0.5, 1.0);", "}", ""]
    # 5. halation: a curva, avaliada no código de 16 bits como a LUT do curves
    linhas = ["vec3 curva(vec3 c) {", "    vec3 y = vec3(0.0), xx;"]
    for i, (x0, a, b, cc, d) in enumerate(seg):
        linhas.append(f"    xx = (c - {_f(x0)}) / 65535.0;")
        linhas.append(f"    y = mix(y, ((({_f(d)} * xx + {_f(cc)}) * xx + {_f(b)}) * xx + {_f(a)}), "
                      f"step({_f(x0)}, c));")
    linhas += ["    return clamp(trunc(y * 65535.0), 0.0, 65535.0) / 65535.0;", "}"]
    g += ["//!HOOK MAIN", "//!BIND HOOKED", "//!SAVE TXHC", "//!COMPONENTS 3", "//!DESC textura: halation, curva",
          *linhas,
          "vec4 hook() {",
          "    return vec4(curva(round(clamp(HOOKED_tex(HOOKED_pos).rgb, 0.0, 1.0) * 65535.0)), 1.0);", "}", ""]
    # 6-7. halation: desfoque largo (leituras bilineares em pares, ou uma a uma com pares=False)
    for eixo, ent, sai, d in (("horizontal", "TXHC", "TXHH", "vec2({o}, 0.0)"),
                              ("vertical", "TXHH", "TXHV", "vec2(0.0, {o})")):
        g += ["//!HOOK MAIN", "//!BIND HOOKED", f"//!BIND {ent}", f"//!SAVE {sai}", "//!COMPONENTS 3",
              f"//!DESC textura: halation, desfoque {eixo}"]
        if pares:
            off, pes = _pares(wh)
            g += [f"const float HO[{len(off)}] = {_lista(off)};", f"const float HW[{len(pes)}] = {_lista(pes)};",
                  "vec4 hook() {",
                  f"    vec3 acc = {_f(wh[0])} * {ent}_tex({ent}_pos).rgb;",
                  f"    for (int j = 0; j < {len(off)}; j++) {{",
                  f"        vec2 o = {d.format(o='HO[j]')} * {ent}_pt;",
                  f"        acc += HW[j] * ({ent}_tex({ent}_pos + o).rgb + {ent}_tex({ent}_pos - o).rgb);",
                  "    }"]
        else:
            g += [f"const float HW[{len(wh)}] = {_lista(wh)};",
                  "vec4 hook() {",
                  f"    vec3 acc = HW[0] * {ent}_tex({ent}_pos).rgb;",
                  f"    for (int j = 1; j < {len(wh)}; j++) {{",
                  f"        vec2 o = {d.format(o='float(j)')} * {ent}_pt;",
                  f"        acc += HW[j] * ({ent}_tex({ent}_pos + o).rgb + {ent}_tex({ent}_pos - o).rgb);",
                  "    }"]
        g += ["    return vec4(acc, 1.0);", "}", ""]
    # 8. mesclas: screen da halation e luz suave do grão (blend_modes.c, ponto flutuante)
    g += ["//!HOOK MAIN", "//!BIND HOOKED", "//!BIND TXSEM", "//!BIND TXHV", "//!BIND TXGV",
          "//!DESC textura: mesclas", _SORTEIO,
          "vec4 hook() {",
          "    vec4 src = HOOKED_tex(HOOKED_pos);",
          "    vec3 a = clamp(src.rgb, 0.0, 1.0);",
          f"    vec3 h = TXHV_tex(TXHV_pos).rgb * {_v3(TINTA_HALATION)};",
          f"    vec3 b2 = a + h * (1.0 - a) * {_f(P['op_hal'])};",
          "    vec3 z = gauss3(uvec2(HOOKED_pos * HOOKED_size), semente());",
          f"    vec3 yuv = (256.0 * (TXGV_tex(TXGV_pos).rgb - 0.5) * 256.0 + {_v3(c['media'])}) / 65535.0;",
          f"    vec3 n = (256.0 * trunc(z * {_v3(c['escala_rgb'])}) + {_v3(c['media_rgb'])}) / 65535.0;",
          f"    float dy = {_f(k['ky'])} * yuv.x;",
          f"    vec3 d = vec3(dy + {_f(k['rv'])} * yuv.z + n.z,",
          f"                  dy + {_f(k['gu'])} * yuv.y + {_f(k['gv'])} * yuv.z + n.x,",
          f"                  dy + {_f(k['bu'])} * yuv.y + n.y);",
          f"    vec3 gr = clamp({_f(k['base'] / 65535)} + d, 0.0, 1.0);",
          f"    return vec4(b2 + {_f(P['op_grao'])} * b2 * (1.0 - b2) * (2.0 * gr - 1.0), src.a);", "}", ""]
    return "\n".join(g)


# ------------------------------------------------------------------ ffmpeg: sondagem, modos e codificadores
def ffmpeg_exe(nome: str = "ffmpeg") -> str:
    return os.environ.get("GPU_" + nome.upper()) or shutil.which(nome) or nome


def _saida(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, **TXT, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _ultima_linha(err: str) -> str:
    linhas = [x for x in err.replace("\r", "\n").splitlines() if x.strip() and not x.lstrip().startswith("frame=")]
    return (linhas or ["?"])[-1].strip()[:200]


def _codifica(ff: str, nome: str) -> bool:
    """O encoder existe no ffmpeg E funciona nesta máquina (um NVENC compilado sem placa NVIDIA falha aqui)."""
    fmt = {"prores_videotoolbox": "p210le", "prores_ks_vulkan": "yuv422p10le"}.get(nome, "yuv420p")
    vk = ["-init_hw_device", "vulkan=vk", "-filter_hw_device", "vk"] if nome.endswith("_vulkan") else []
    vf = f"format={fmt}" + (",hwupload" if vk else "")
    r = subprocess.run([ff, "-hide_banner", "-v", "error", *vk, "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30",
                        "-frames:v", "8", "-vf", vf, "-c:v", nome, "-f", "null", "-"], capture_output=True, **TXT)
    return r.returncode == 0


def sondar(ff: str | None = None) -> dict:
    ff = ff or ffmpeg_exe()
    filtros, cods = _saida([ff, "-hide_banner", "-filters"]), _saida([ff, "-hide_banner", "-encoders"])
    hw = _saida([ff, "-hide_banner", "-hwaccels"])
    versao = (_saida([ff, "-version"]).splitlines() or [""])[0]
    tem = lambda nome, txt: re.search(rf"\s{re.escape(nome)}\s", txt) is not None
    gpu = [c for c in ("h264_nvenc", "hevc_nvenc", "av1_nvenc", "h264_videotoolbox", "hevc_videotoolbox",
                       "prores_videotoolbox", "prores_ks_vulkan") if tem(c, cods)]
    ok = {c: _codifica(ff, c) for c in gpu}
    return {"ffmpeg": ff, "versao": versao, "libplacebo": tem("libplacebo", filtros),
            "hwaccels": [x.strip() for x in hw.splitlines()[1:] if x.strip()],
            "codificadores": [c for c in gpu if ok[c]] + [c for c in ("libx264", "libx265", "prores_ks") if tem(c, cods)],
            "compilados_sem_placa": [c for c in gpu if not ok[c]]}


PERFIS = {  # mesmos bitrates do textura_pc.sh; master-hevc e prores são opções novas
    "previa": {"bits": 8, "taxa": ("12M", "16M", "24M"), "familia": "h264"},
    "master": {"bits": 8, "taxa": ("80M", "100M", "160M"), "familia": "h264"},
    "master-hevc": {"bits": 10, "taxa": ("80M", "100M", "160M"), "familia": "hevc"},
    "prores": {"bits": 10, "taxa": None, "familia": "prores"},
}


def codificador(perfil: str, cap: dict, quer: str = "auto") -> tuple[str, list[str], str]:
    """(nome, argumentos, formato de pixel) do encode. auto segue o veredito do validador para o perfil
    (.ferramentas/gpu/veredito.json): GPU onde ele mediu que não perde, CPU onde mediu perda notável e CPU enquanto
    não houver medida (troca medida, GPU.md). gpu força o encoder de hardware; cpu, o de software."""
    pf = PERFIS[perfil]
    fam, (b, mx, buf) = pf["familia"], pf["taxa"] or (None, None, None)
    if quer == "auto":
        quer = _veredito().get("codificador", {}).get(perfil, "cpu")
    nv, vt = f"{fam}_nvenc", f"{fam}_videotoolbox"
    if fam == "prores":
        if quer != "cpu" and "prores_videotoolbox" in cap["codificadores"]:
            return "prores_videotoolbox", ["-c:v", "prores_videotoolbox", "-profile:v", "hq"], "p210le"
        if quer != "cpu" and "prores_ks_vulkan" in cap["codificadores"]:
            return "prores_ks_vulkan", ["-c:v", "prores_ks_vulkan", "-profile:v", "3"], "yuv422p10le"
        return "prores_ks", ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"], "yuv422p10le"
    if quer != "cpu" and nv in cap["codificadores"]:
        # qualidade alta sem tirar o grão: p7, hq (o uhq liga o filtro temporal, que é um denoise), multipass,
        # lookahead, AQ e B de referência (guia do NVENC 13, cap. 9); filtro temporal e divisão do quadro entre os
        # dois NVENC desligados quando este ffmpeg tem a opção
        a = ["-c:v", nv, "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-multipass", "fullres", "-b:v", b,
             "-maxrate", mx, "-bufsize", buf, "-rc-lookahead", "32", "-spatial-aq", "1", "-temporal-aq", "1",
             "-bf", "3", "-b_ref_mode", "middle"]
        op = _opcoes(cap["ffmpeg"], nv)
        a += [x for o, v in (("tf_level", "0"), ("split_encode_mode", "disabled")) if o in op for x in (f"-{o}", v)]
        a += ["-profile:v", "main10", "-tag:v", "hvc1"] if fam == "hevc" else ["-profile:v", "high"]
        return nv, a, "p010le" if pf["bits"] == 10 else "nv12"
    if quer != "cpu" and vt in cap["codificadores"]:
        a = ["-c:v", vt, "-b:v", b, "-maxrate", mx]
        a += ["-profile:v", "main10", "-tag:v", "hvc1"] if fam == "hevc" else ["-profile:v", "high"]
        return vt, a, "p010le" if pf["bits"] == 10 else "nv12"
    if fam == "hevc":
        return "libx265", ["-c:v", "libx265", "-preset", "medium", "-b:v", b, "-tag:v", "hvc1", "-x265-params",
                           f"log-level=error:vbv-maxrate={int(mx[:-1]) * 1000}:vbv-bufsize={int(buf[:-1]) * 1000}"], "yuv420p10le"
    return "libx264", ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-b:v", b, "-maxrate", mx,
                       "-bufsize", buf], "yuv420p"


_OPCOES: dict = {}


def _opcoes(ff: str, nome: str) -> set:
    """Nomes das opções que o encoder tem neste ffmpeg (opção nova num ffmpeg velho derruba o encode)."""
    if nome not in _OPCOES:
        txt = _saida([ff, "-hide_banner", "-h", f"encoder={nome}"])
        _OPCOES[nome] = set(re.findall(r"^\s+-(\w+)\s", txt, re.M))
    return _OPCOES[nome]


def _veredito() -> dict:
    try:
        return json.loads((FERR / "veredito.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


ETIQUETAS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
_TAG = "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"


# A cor do 4:2:0 entra e sai pelo mesmo filtro do swscale (bicúbico B=0, C=0,6): com o padrão do libplacebo
# (mitchell) o grão de cor saía 17% mais fraco que o da CPU. Sem pontilhado, como o swscale (medido: ΔE00 0,27 → 0,16).
_CROMA = "\\:".join(f"plane_{q}scaler=custom\\:plane_{q}scaler_kernel=bicubic\\:plane_{q}scaler_param1=0\\:"
                    f"plane_{q}scaler_param2=0.6" for q in ("up", "down"))


def _placebo(shader_arq: str, fmt: str) -> str:
    # caminho relativo (o ffmpeg roda na pasta do shader): no Windows o "C:" quebraria a sintaxe do filtro
    return (f"libplacebo=w=iw:h=ih:format={fmt}:colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv:"
            f"apply_filmgrain=0:dithering=none:extra_opts='{_CROMA}':custom_shader_path={shader_arq}")


def comando(modo: str, ent: str, sai: str, cap: dict, cod: tuple[str, list[str], str], *, shader_arq: str = "",
            filtro: str = "", extra_entrada: list[str] | None = None, audio: bool = True) -> list[str]:
    """A linha do ffmpeg para um modo. `cod` = (nome, argumentos, formato) de codificador(); `filtro` é o da CPU
    (modo cpu) e `shader_arq` o shader (os outros modos); `extra_entrada` vai antes do -i (ex.: -ss/-t)."""
    ff, xe = cap["ffmpeg"], extra_entrada or []
    nome, args, fmt = cod
    fim = [*(["-map", "0:a?", "-c:a", "copy"] if audio else ["-an"]), *args, *ETIQUETAS,
           *(["-movflags", "+faststart"] if sai.lower().endswith((".mp4", ".mov", ".m4v")) else []), sai]
    if modo == "cpu":
        vf = (f"[0:v]scale=in_color_matrix=bt709:in_range=tv,{filtro},"
              f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le[v]")
        return [ff, "-hide_banner", "-v", "error", "-stats", "-y", *xe, "-i", ent, "-filter_complex_threads", "16",
                "-filter_complex", vf, "-map", "[v]", "-pix_fmt", fmt, *fim]
    vk_enc = nome.endswith("_vulkan")          # prores_ks_vulkan: recebe o quadro ainda no Vulkan
    if modo == "cuda":
        # NVDEC → CUDA → Vulkan (shader) → CUDA → NVENC, sem passar pela memória do sistema. Um contexto CUDA só
        # (vulkan=vk@cu e -hwaccel_device cu): com dois, a volta para o CUDA falha (FFmpeg PR #25053, GPU.md)
        dev = ["-init_hw_device", "cuda=cu:0", "-init_hw_device", "vulkan=vk@cu", "-filter_hw_device", "vk",
               "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-hwaccel_device", "cu"]
        fmt = {"yuv420p10le": "p010le", "yuv420p": "nv12"}.get(fmt, fmt)   # dois planos: o Vulkan derivado do CUDA
        volta = ("hwupload=derive_device=cuda" if nome.endswith("_nvenc") else "" if vk_enc
                 else f"hwdownload,format={fmt}")
        vf = f"[0:v]{_TAG},hwupload,{_placebo(shader_arq, fmt)}{',' + volta if volta else ''}[v]"
    else:
        dev = ["-init_hw_device", "vulkan=vk", "-filter_hw_device", "vk"]
        if modo == "hw":   # decode por hardware para a memória; o libplacebo sobe o quadro sozinho
            dev += ["-hwaccel", "cuda" if "cuda" in cap["hwaccels"] else "videotoolbox"]
        vf = f"[0:v]{_TAG},{_placebo(shader_arq, fmt)}{',hwupload' if vk_enc else ''}[v]"
    return [ff, "-hide_banner", "-v", "error", "-stats", "-y", *dev, *xe, "-i", ent, "-filter_complex", vf,
            "-map", "[v]", *fim]


def _altura_largura(ent: str) -> tuple[int, int]:
    r = _saida([ffmpeg_exe("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=width,height", "-of", "csv=p=0", ent]).strip().split(",")
    return int(r[1]), int(r[0])


def escrever_shader(pasta: Path, nivel: str, altura: int, largura: int, semente: int = 0,
                    conv: tuple[str, str] = ("bt709", "tv")) -> str:
    nome = f"textura_{nivel}_{largura}x{altura}.glsl"
    (pasta / nome).write_text(shader(nivel, altura, largura, semente=semente, matriz=conv[0], faixa=conv[1]),
                              encoding="utf-8")
    return nome


_CSP = {"bt709": "bt709", "bt2020nc": "bt2020", "bt2020c": "bt2020"}   # o resto (unknown, bt470bg, smpte170m): 601


def matriz_grao(ent: str, cap: dict, cod: tuple, nivel: str, altura: int) -> tuple[str, str]:
    """(matriz, faixa) com que o filtro da CPU converte o grão (yuv444p16le → gbrp16le) para ESTA entrada neste
    ffmpeg: roda 1 quadro do comando da CPU e lê a negociação do filtergraph. Sem a informação no log (ffmpeg antigo,
    que não etiqueta o quadro), o swscale usa BT.601 limitado."""
    cmd = [x for x in comando("cpu", ent, "-", cap, cod, filtro=filtro_cpu(nivel, altura), audio=False)
           if x != "-stats"]
    cmd = [("verbose" if x == "error" and cmd[i - 1] == "-v" else x) for i, x in enumerate(cmd)]
    cmd = cmd[:-1] + ["-frames:v", "1", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, **TXT)
    m = re.search(r"fmt:yuv444p16le csp:(\w+) range:(\w+)\b[^\n]*->[^\n]*fmt:gbrp16le", r.stderr)
    if not m:
        return "bt601", "tv"
    return _CSP.get(m.group(1), "bt601"), "pc" if m.group(2) == "pc" else "tv"


# ------------------------------------------------------------------ decode por hardware conferido
def _md5s(ff: str, arq: str, hw: list[str], fmt: str) -> tuple[list[str], bool]:
    """MD5 de 30 quadros; o bool diz se o decoder de hardware desistiu e voltou para o software sem avisar."""
    r = subprocess.run([ff, "-v", "warning", *hw, "-i", arq, "-map", "0:v:0", "-frames:v", "30", "-pix_fmt", fmt,
                        "-f", "framemd5", "-"], capture_output=True, **TXT)
    if r.returncode:
        return [], False
    caiu = bool(re.search(r"Failed setup for format|hwaccel initiali[sz]ation returned error|doesn't support hardware",
                          r.stderr))
    return [ln.split(",")[-1].strip() for ln in r.stdout.splitlines() if ln and not ln.startswith("#")], caiu


def decode_confere(arq: str, cap: dict | None = None) -> tuple[list[str], str]:
    """(opções, motivo). Tenta CUDA (PC) e VideoToolbox (Mac) e devolve o primeiro que decodifica por hardware de
    verdade e dá o mesmo MD5 do software em 30 quadros; senão, lista vazia (software). Guarda por tipo de arquivo
    (codec, perfil, formato, tamanho, ffmpeg) em .ferramentas/gpu/decode.json."""
    cap = cap or sondar()
    r = subprocess.run([ffmpeg_exe("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,profile,pix_fmt,width,height", "-of", "json", arq], capture_output=True, **TXT)
    try:
        info = json.loads(r.stdout)["streams"][0]
    except (ValueError, KeyError, IndexError):
        return [], "não consegui ler o vídeo"
    chave = "|".join(str(info.get(k, "")) for k in ("codec_name", "profile", "pix_fmt", "width", "height")) + \
        "|" + cap["versao"]
    arq_cache = FERR / "decode.json"
    try:
        cache = json.loads(arq_cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if chave in cache:
        return cache[chave]["opcoes"], cache[chave]["motivo"] + " (medido antes)"
    ff, fmt = cap["ffmpeg"], info.get("pix_fmt") or "yuv420p"
    ref = _md5s(ff, arq, [], fmt)[0]
    opcoes, motivo = [], "nenhum decoder de hardware desta máquina lê esse arquivo"
    for hw in ("cuda", "videotoolbox"):
        if hw not in cap["hwaccels"]:
            continue
        got, caiu = _md5s(ff, arq, ["-hwaccel", hw], fmt)
        if not got or caiu:
            motivo = f"{hw} não decodifica esse formato por hardware"
            continue
        if got == ref:
            opcoes, motivo = ["-hwaccel", hw], f"{hw}: 30 quadros iguais ao software, bit a bit"
            break
        motivo = f"{hw} decodifica, mas difere do software em {sum(x != y for x, y in zip(got, ref))} de 30 quadros"
    if ref:
        cache[chave] = {"opcoes": opcoes, "motivo": motivo}
        FERR.mkdir(parents=True, exist_ok=True)
        arq_cache.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return opcoes, motivo


MODOS = ("cuda", "hw", "sw")


def textura_validada(cap: dict) -> str:
    """'' se o validador já disse IGUAL nesta máquina com este ffmpeg; senão, o motivo."""
    t = _veredito().get("textura") or {}
    if not t:
        return "a textura na GPU ainda não foi validada nesta máquina"
    if not t.get("igual"):
        return "o validador mediu diferença na textura nesta máquina"
    if t.get("ffmpeg") != cap["versao"]:
        return f"validada com outro ffmpeg ({t.get('ffmpeg')})"
    return ""


def escolher_modo(ent: str, pasta: Path, shader_arq: str, cap: dict, cod: tuple, modo: str,
                  pular: tuple = (), exigir_validacao: bool = True) -> tuple[str, str]:
    """Modo pedido, ou (auto) o primeiro que roda 10 quadros: cuda, hw, sw, e cpu se nenhum. No automático a GPU só
    entra com a textura validada nesta máquina, com Vulkan de verdade, e o decode por hardware só com MD5 igual.
    O validador, que é quem valida, passa exigir_validacao=False."""
    if modo != "auto":
        return modo, ""
    if not cap["libplacebo"]:
        return "cpu", "o ffmpeg desta máquina não tem libplacebo"
    if exigir_validacao:
        falta = textura_validada(cap)
        if falta:
            return "cpu", f"{falta}: rode Ferramentas/gpu/validar_pc.sh (ou gpu validar --gravar)"
        disp = vulkan_dispositivo(cap["ffmpeg"])
        if "software" in disp.lower() or "llvmpipe" in disp.lower():
            return "cpu", f"o Vulkan desta máquina é de software ({disp})"
    hw = decode_confere(ent, cap)
    falhas = []
    for m in MODOS:
        if m in pular:
            continue
        if m in ("cuda", "hw") and not hw[0]:
            falhas.append(f"{m}: {hw[1]}")
            continue
        if m == "cuda" and hw[0] != ["-hwaccel", "cuda"]:
            continue
        cmd = [x for x in comando(m, ent, "-", cap, cod, shader_arq=shader_arq, audio=False) if x != "-stats"]
        cmd = cmd[:-1] + ["-frames:v", "10", "-f", "null", "-"]
        r = subprocess.run(cmd, cwd=pasta, capture_output=True, **TXT)
        if r.returncode == 0:
            return m, "; ".join(falhas)
        falhas.append(f"{m}: {_ultima_linha(r.stderr)}")
    return "cpu", "; ".join(falhas)


def vulkan_dispositivo(ff: str) -> str:
    """Nome da placa que o Vulkan do ffmpeg escolhe ("software" no nome = sem GPU, só para conferir a lógica)."""
    r = subprocess.run([ff, "-hide_banner", "-v", "verbose", "-init_hw_device", "vulkan=vk", "-f", "lavfi", "-i",
                        "nullsrc=s=16x16", "-frames:v", "1", "-f", "null", "-"], capture_output=True, **TXT)
    m = re.search(r"Device \d+ selected: (.+)", r.stderr)
    return m.group(1).strip() if m else ""


def aplicar(ent: str, sai: str, nivel: str, perfil: str, modo: str = "auto", quer: str = "auto",
            semente: int | None = None) -> dict:
    ent, sai = str(Path(ent).resolve()), str(Path(sai).resolve())
    cap = sondar()
    altura, largura = _altura_largura(ent)
    if semente is None:   # cada vídeo com o seu grão, sempre o mesmo para o mesmo arquivo
        semente = int(hashlib.md5(Path(ent).name.encode("utf-8")).hexdigest()[:8], 16)
    pasta = Path(tempfile.mkdtemp(prefix="textura_gpu_"))
    try:
        cod = codificador(perfil, cap, quer)
        conv = matriz_grao(ent, cap, codificador(perfil, cap, "cpu"), nivel, altura)
        sh = escrever_shader(pasta, nivel, altura, largura, semente, conv)
        if quer == "auto" and perfil not in _veredito().get("codificador", {}):
            print(f"textura_gpu: o encode de '{perfil}' ainda não foi medido nesta máquina; fica na CPU "
                  f"({cod[0]}) até o validar.py --gravar", file=sys.stderr, flush=True)
        pular: tuple = ()
        while True:
            m, motivo = escolher_modo(ent, pasta, sh, cap, cod, modo, pular)
            c = codificador(perfil, cap, "cpu") if m == "cpu" else cod
            print(f"textura_gpu: {nivel} {largura}x{altura}, modo {m}, encode {c[0]}"
                  + (f" (não deu: {motivo})" if motivo else ""), file=sys.stderr, flush=True)
            t0 = time.time()
            r = subprocess.run(comando(m, ent, sai, cap, c, shader_arq=sh, filtro=filtro_cpu(nivel, altura)), cwd=pasta)
            if r.returncode == 0:
                return {"modo": m, "codificador": c[0], "segundos": round(time.time() - t0, 1), "nao_deu": motivo}
            if modo != "auto" or m == "cpu":
                raise SystemExit(f"textura_gpu: o ffmpeg falhou (modo {m}, código {r.returncode})")
            print(f"textura_gpu: o modo {m} falhou no meio (código {r.returncode}); tento o próximo",
                  file=sys.stderr, flush=True)
            pular += (m,)
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def utf8():
    """No Windows, a saída para um pipe sai em cp1252 e um "Δ" derruba o print: força UTF-8."""
    for f in (sys.stdout, sys.stderr):
        try:
            f.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str]) -> int:
    utf8()
    if argv[:1] == ["shader"]:
        ap = argparse.ArgumentParser(prog="textura_gpu.py shader")
        ap.add_argument("nivel", choices=[n for n in NIVEIS if NIVEIS[n]])
        ap.add_argument("altura", type=int)
        ap.add_argument("--largura", type=int)
        ap.add_argument("--semente", type=int, default=0)
        ap.add_argument("--sem-pares", action="store_true", help="desfoque da halation com uma leitura por peso")
        ap.add_argument("--matriz", default="bt709", choices=list(_KR_KB),
                        help="conversão do grão na CPU (o textura_gpu pergunta ao ffmpeg pela entrada)")
        ap.add_argument("--faixa", default="tv", choices=["tv", "pc"])
        a = ap.parse_args(argv[1:])
        print(shader(a.nivel, a.altura, a.largura, pares=not a.sem_pares, semente=a.semente, matriz=a.matriz,
                     faixa=a.faixa))
        return 0
    if argv[:1] == ["filtro"]:
        print(filtro_cpu(argv[1], int(argv[2])))
        return 0
    if argv[:1] == ["sondar"]:
        cap = sondar()
        cap["vulkan"] = vulkan_dispositivo(cap["ffmpeg"]) if cap["libplacebo"] else ""
        cap["textura_validada"] = textura_validada(cap) or "sim"
        print(json.dumps(cap, ensure_ascii=False, indent=1))
        return 0
    ap = argparse.ArgumentParser(prog="textura_gpu.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("entrada")
    ap.add_argument("saida")
    ap.add_argument("--nivel", default="media", choices=[n for n in NIVEIS if NIVEIS[n]])
    ap.add_argument("--perfil", default="previa", choices=list(PERFIS))
    ap.add_argument("--modo", default="auto", choices=["auto", *MODOS, "cpu"],
                    help="auto: GPU só com a textura validada nesta máquina; um modo explícito roda sem conferir")
    ap.add_argument("--codificador", default="auto", choices=["auto", "gpu", "cpu"],
                    help="auto segue o veredito do validar.py (CPU enquanto não houver)")
    ap.add_argument("--semente", type=int, help="sorteio do grão (padrão: pelo nome da entrada)")
    a = ap.parse_args(argv)
    r = aplicar(a.entrada, a.saida, a.nivel, a.perfil, a.modo, a.codificador, a.semente)
    print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
