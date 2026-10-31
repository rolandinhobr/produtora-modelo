"""Avaliação de cada bruto: o que o arquivo diz (ffprobe), o que falta e foi deduzido, e o caminho de leitura.

Nada aqui é estético. O bruto é lido como ele é: etiquetas de cor, faixa, profundidade, subamostragem, HDR, log de
câmera, quadro variável, rotação, entrelaçamento, alfa e áudio. Quando falta etiqueta, a dedução segue um critério
fixo (o mesmo do mpv para cor sem etiqueta) e fica registrada no relatório com o motivo.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path

from comum import CACHE, MotorErro

# formatos que o decode por hardware do Mac entrega sem conversão: pix_fmt -> (formato do AVFoundation, bits)
FMT_HW = {
    "yuv420p": ("420v", 8), "yuvj420p": ("420f", 8), "yuv420p10le": ("x420", 10),
    "yuv422p": ("422v", 8), "yuvj422p": ("422f", 8), "yuv422p10le": ("x422", 10),
    "yuv444p10le": ("y416", 10), "yuva444p10le": ("y416", 10), "yuv444p12le": ("y416", 12),
    "yuva444p12le": ("y416", 12), "yuv422p12le": ("y416", 12),
}
CODECS_HW_MAC = {"h264", "hevc", "prores"}
CODECS_HW_PC = {"h264", "hevc"}          # NVDEC pelo PyNvVideoCodec; o resto vai pela reserva (ffmpeg)

TRC_HDR = {"smpte2084": "PQ", "arib-std-b67": "HLG"}
CURVAS_SDR = {"bt709", "smpte170m", "bt470bg", "bt470m", "gamma22", "gamma28", "iec61966-2-1", "bt2020-10",
              "bt2020-12", "smpte240m", "linear"}
MATRIZES = {"bt709", "smpte170m", "bt470bg", "bt2020nc", "smpte240m", "fcc", "rgb", "gbr"}
PRIMARIAS = {"bt709", "smpte170m", "bt470bg", "bt2020", "smpte432", "smpte431", "smpte240m", "film", "bt470m"}
SINONIMOS = {"pq": "smpte2084", "hlg": "arib-std-b67", "srgb": "iec61966-2-1", "bt601": "smpte170m",
             "p3": "smpte432", "display-p3": "smpte432", "dci-p3": "smpte431", "rec709": "bt709", "bt2020": "bt2020"}

# assinaturas de log de câmera nos metadados (etiquetas do contêiner e XML ao lado do arquivo)
LOGS = [(r"s-?log ?3", "S-Log3"), (r"s-?log ?2", "S-Log2"), (r"log-?c ?4", "LogC4"), (r"log-?c", "LogC3"),
        (r"v-?log", "V-Log"), (r"c-?log ?3", "Canon Log 3"), (r"c-?log ?2", "Canon Log 2"), (r"canon ?log", "Canon Log"),
        (r"f-?log ?2", "F-Log2"), (r"f-?log", "F-Log"), (r"n-?log", "N-Log"), (r"apple ?log", "Apple Log"),
        (r"d-?log", "D-Log"), (r"red ?log ?3g10|log3g10", "Log3G10"), (r"bmd ?film|blackmagic ?film", "Blackmagic Film")]


def norm(v: str | None) -> str | None:
    if v is None:
        return None
    v = str(v).strip().lower()
    return SINONIMOS.get(v, v)


def ffprobe(arq: str) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", arq],
                       capture_output=True, text=True)
    if r.returncode:
        raise MotorErro(f"ffprobe não leu {arq}: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout)


def chave_arquivo(arq: str) -> str:
    st = Path(arq).stat()
    return hashlib.sha1(f"{Path(arq).resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:20]


def pts_video(arq: str, indice: int) -> tuple[Fraction, list[int]]:
    """Base de tempo e PTS de todos os quadros do stream de vídeo, em ordem de exibição (em cache por arquivo)."""
    disco = CACHE / "pts" / f"{chave_arquivo(arq)}_{indice}.json"
    if disco.exists():
        d = json.loads(disco.read_text())
        return Fraction(d["tb"]), d["pts"]
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", str(indice), "-show_entries",
                        "stream=time_base:packet=pts", "-of", "json", arq], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    if not d.get("streams"):
        raise MotorErro(f"não deu para ler os quadros de {arq} (ffprobe {r.returncode}): {r.stderr[-600:]}")
    tb = Fraction(d["streams"][0]["time_base"])
    pts = sorted({int(p["pts"]) for p in d.get("packets", []) if p.get("pts") not in (None, "N/A")})
    disco.parent.mkdir(parents=True, exist_ok=True)
    disco.write_text(json.dumps({"tb": str(tb), "pts": pts}))
    return tb, pts


def fracao(txt: str | None) -> Fraction | None:
    if not txt or txt in ("0/0", "N/A"):
        return None
    try:
        f = Fraction(txt)
    except (ValueError, ZeroDivisionError):
        return None
    return f if f > 0 else None


def rotacao(vs: dict) -> int:
    for sd in vs.get("side_data_list", []) or []:
        if "rotation" in sd:
            return int(round(float(sd["rotation"]))) % 360
    t = (vs.get("tags") or {}).get("rotate")
    return int(t) % 360 if t else 0


def procurar_log(arq: str, info: dict) -> tuple[str | None, str | None]:
    """(nome do log, onde foi achado) pelas etiquetas do arquivo e do stream e por um XML da câmera ao lado."""
    textos = [("etiquetas do arquivo", json.dumps(info.get("format", {}).get("tags", {}))),
              ("etiquetas do stream", json.dumps([s.get("tags", {}) for s in info.get("streams", [])]))]
    p = Path(arq)
    for xml in [p.with_suffix(".XML"), p.with_suffix(".xml"), p.with_name(p.stem + "M01.XML")]:
        if xml.exists() and xml.stat().st_size < 2_000_000:
            textos.append((xml.name, xml.read_text(errors="replace")))
    for onde, txt in textos:
        t = txt.lower()
        for padrao, nome in LOGS:
            if re.search(padrao, t):
                return nome, onde
    return None, None


class Bruto:
    """Um arquivo de fonte avaliado. `cor` traz as etiquetas efetivas (lidas, sobrepostas pela linha ou deduzidas)."""

    def __init__(self, arq: str, etiquetas: dict | None = None):
        self.arq = str(Path(arq).expanduser().resolve())
        if not Path(self.arq).exists():
            raise MotorErro(f"fonte não existe: {arq}")
        self.info = ffprobe(self.arq)
        self.leu: list[str] = []
        self.deduziu: list[str] = []
        self.fez: list[str] = []
        self.avisos: list[str] = []
        fmt = self.info.get("format", {})
        self.dur = float(fmt.get("duration") or 0)
        sts = self.info.get("streams", [])
        vids = [s for s in sts if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")]
        self.audios = [s for s in sts if s.get("codec_type") == "audio"]
        self.v = vids[0] if vids else None
        self.imagem = False
        self.cor: dict = {}
        if self.v:
            self._video(etiquetas or {})
        for i, a in enumerate(self.audios):
            lay = a.get("channel_layout") or f"{a.get('channels')} canais (sem layout)"
            self.leu.append(f"áudio {i} (stream {a['index']}): {a.get('codec_name')}, {a.get('sample_rate')} Hz, {lay}"
                            + (f", {a.get('bits_per_raw_sample')} bits" if a.get("bits_per_raw_sample") else ""))
            if not a.get("channel_layout"):
                self.deduziu.append(f"áudio {i}: sem layout de canais; tratado pelo número de canais "
                                    f"({a.get('channels')})")
        if not self.v and not self.audios:
            raise MotorErro(f"{arq}: sem vídeo e sem áudio")

    # ---------------------------------------------------------------- vídeo
    def _video(self, sobre: dict):
        v = self.v
        pf = v.get("pix_fmt") or ""
        codec = v.get("codec_name")
        self.codec = codec
        self.pix_fmt = pf
        self.w, self.h = int(v["width"]), int(v["height"])
        self.imagem = codec in ("png", "mjpeg", "jpeg2000", "tiff", "bmp", "webp", "gif", "dpx", "exr") and (
            int(v.get("nb_frames") or 0) <= 1 or self.dur == 0) and Path(self.arq).suffix.lower() not in (".mov", ".mp4", ".avi")
        self.rgb = pf.startswith(("rgb", "bgr", "gbr", "argb", "abgr", "rgba", "bgra", "pal8", "gray", "ya")) or codec in ("png",)
        self.alfa = ("a" in re.sub(r"(yuv|gbr|rgb|bgr|gray)", "", pf.split("p")[0]) or pf.startswith(("yuva", "gbra", "rgba",
                     "bgra", "argb", "abgr", "ya")) or pf in ("pal8",))
        m = re.search(r"(\d+)(le|be)$", pf)
        self.bits = int(v.get("bits_per_raw_sample") or (m.group(1) if m else 8))
        if self.rgb:
            self.sub = (1, 1)
        elif "420" in pf or "411" in pf:
            self.sub = (2, 2) if "420" in pf else (4, 1)
        elif "422" in pf:
            self.sub = (2, 1)
        else:
            self.sub = (1, 1)
        sar = fracao((v.get("sample_aspect_ratio") or "1:1").replace(":", "/")) or Fraction(1)
        self.sar = sar
        self.rot = rotacao(v)
        fo = v.get("field_order") or "progressive"
        self.entrelacado = fo in ("tt", "bb", "tb", "bt")
        self.ordem_campos = fo
        self.fps_r = fracao(v.get("r_frame_rate"))
        self.fps_avg = fracao(v.get("avg_frame_rate"))
        prof = v.get("profile") or ""
        self.leu.append(f"vídeo: {codec}{' ' + prof if prof else ''}, {self.w}×{self.h}, {pf} ({self.bits} bits, "
                        f"{'RGB' if self.rgb else '4:' + {(1, 1): '4:4', (2, 1): '2:2', (2, 2): '2:0', (4, 1): '1:1'}[self.sub]}"
                        f"{', alfa' if self.alfa else ''})"
                        + (f", pixel não quadrado {sar.numerator}:{sar.denominator}" if sar != 1 else "")
                        + (f", rotação {self.rot}°" if self.rot else "")
                        + (f", entrelaçado ({fo})" if self.entrelacado else ""))
        # ---- cor
        lidos = {"faixa": v.get("color_range"), "matriz": v.get("color_space"), "primarias": v.get("color_primaries"),
                 "curva": v.get("color_transfer")}
        lidos = {k: (None if (x in (None, "unknown", "reserved", "unspecified")) else norm(x)) for k, x in lidos.items()}
        self.leu.append("cor: " + ", ".join(f"{k} {x or '(sem etiqueta)'}" for k, x in lidos.items()))
        cor = dict(lidos)
        for k, x in (sobre or {}).items():
            if k in cor and x:
                cor[k] = norm(x)
                self.deduziu.append(f"{k} = {cor[k]} (definido na linha do tempo, sobre {lidos[k] or 'sem etiqueta'})")
        self.cor = cor
        self._deduzir_cor(lidos)
        if self.sub != (1, 1) and (v.get("chroma_location") in (None, "unspecified")):
            self.deduziu.append("croma co-situado à esquerda: sem etiqueta de posição (padrão do H.264, HEVC e ProRes)")
        # ---- HDR e metadados
        self.hdr = TRC_HDR.get(cor["curva"] or "")
        for sd in v.get("side_data_list", []) or []:
            t = sd.get("side_data_type", "")
            if "Mastering display" in t:
                self.leu.append(f"HDR: metadados de masterização (luminância {sd.get('min_luminance')}–{sd.get('max_luminance')})")
                self.mastering = sd
            elif "Content light" in t:
                self.leu.append(f"HDR: MaxCLL {sd.get('max_content')} nits, MaxFALL {sd.get('max_average')} nits")
                self.maxcll = int(sd.get("max_content") or 0) or None
            elif "DOVI" in t or "Dolby Vision" in t:
                self.leu.append(f"Dolby Vision perfil {sd.get('dv_profile')}, compatibilidade {sd.get('dv_bl_signal_compatibility_id')}")
                self.avisos.append("Dolby Vision: o motor usa só a camada base; os metadados dinâmicos ficam de fora")
        if self.hdr:
            self.leu.append(f"HDR {self.hdr}")
        # ---- log de câmera
        self.log, onde = procurar_log(self.arq, self.info)
        if self.log:
            self.leu.append(f"log de câmera: {self.log} (achado em {onde})")
        # ---- tempo
        self.vfr = False
        if not self.imagem:
            self.tb, self.pts = pts_video(self.arq, v["index"])
            # o zero da linha do tempo para esta fonte: o start_time que o arquivo declara (o mesmo zero do -ss do
            # ffmpeg). Não o primeiro pacote: num corte por cópia, os primeiros são pré-rolo escondido pela lista de
            # edição (PTS negativos), e contar dali adiantava a entrada em 13 quadros (medido em 28/10/2026)
            st = v.get("start_time") or self.info.get("format", {}).get("start_time")
            nn = [x for x in self.pts if x >= 0]
            self.inicio = round(Fraction(st) / self.tb) if st not in (None, "N/A") else (nn[0] if nn else (self.pts or [0])[0])
            if len(self.pts) >= 3:
                d = [b - a for a, b in zip(self.pts, self.pts[1:])]
                dmin, dmax = min(d), max(d)
                self.vfr = dmin > 0 and dmax / dmin > 1.05
                med = sorted(d)[len(d) // 2] * self.tb
                self.fps = (1 / med).limit_denominator(1001) if med else self.fps_avg
                # a taxa declarada vale quando cabe nos intervalos medidos a menos de um tique da base de tempo
                # (MKV tem base de 1 ms: 29,97 q/s vira intervalos de 33 e 34 ms, e a mediana sozinha dá 30,3)
                for decl in (self.fps_r, self.fps_avg):
                    if decl and abs(1 / decl - med) <= self.tb:
                        self.fps = decl
                        break
            else:
                self.fps = self.fps_avg or self.fps_r
            if self.vfr:
                self.leu.append(f"quadro variável: intervalos de {float(dmin * self.tb) * 1000:.1f} a "
                                f"{float(dmax * self.tb) * 1000:.1f} ms (média {float(self.fps_avg or 0):.3f} q/s)")
            else:
                self.leu.append(f"quadro constante: {self.fps} ({float(self.fps):.3f} q/s), {len(self.pts)} quadros")
        else:
            self.fps = None
            self.pts = []
            self.leu.append("imagem parada")

    def _deduzir_cor(self, lidos: dict):
        c = self.cor
        pf, w, h = self.pix_fmt, self.w, self.h
        if self.rgb:
            c["matriz"] = "rgb"
            c["faixa"] = "pc"
            if not c["primarias"]:
                c["primarias"] = "bt709"
                self.deduziu.append("primárias bt709: imagem RGB sem etiqueta (sRGB)")
            if not c["curva"]:
                c["curva"] = "iec61966-2-1"
                self.deduziu.append("curva sRGB: imagem RGB sem etiqueta")
            return
        hd = w >= 1280 or h > 576
        if not c["faixa"]:
            if pf.startswith("yuvj") or self.codec in ("mjpeg", "jpeg2000"):
                c["faixa"] = "pc"
                self.deduziu.append(f"faixa cheia (pc): formato {pf or self.codec} é de faixa cheia")
            else:
                c["faixa"] = "tv"
                self.deduziu.append("faixa limitada (tv): padrão de vídeo YCbCr sem etiqueta")
        hdr = (c["curva"] in TRC_HDR)
        if not c["matriz"]:
            if c["primarias"] == "bt2020" or hdr:
                c["matriz"] = "bt2020nc"
                motivo = "primárias bt2020" if c["primarias"] == "bt2020" else "curva HDR"
            elif c["primarias"] in ("bt709", "smpte170m", "bt470bg"):
                c["matriz"] = c["primarias"]
                motivo = f"primárias {c['primarias']}"
            elif hd:
                c["matriz"] = "bt709"
                motivo = f"{w}×{h} é HD ou maior"
            else:
                c["matriz"] = "bt470bg" if h in (576, 288) else "smpte170m"
                motivo = f"{w}×{h} é SD"
            self.deduziu.append(f"matriz {c['matriz']}: {motivo} (critério do mpv)")
        if not c["primarias"]:
            if c["matriz"] == "bt2020nc" or c["matriz"] == "bt2020c":
                c["primarias"] = "bt2020"
                motivo = "matriz bt2020"
            elif hd or h not in (576, 480, 486):
                c["primarias"] = "bt709"
                motivo = f"{w}×{h} não é SD de transmissão" if not hd else f"{w}×{h} é HD ou maior"
            else:
                c["primarias"] = "bt470bg" if h == 576 else "smpte170m"
                motivo = f"{w}×{h} é SD de transmissão"
            self.deduziu.append(f"primárias {c['primarias']}: {motivo} (critério do mpv)")
        if not c["curva"]:
            c["curva"] = "bt709"
            conf = " — confiança baixa: com primárias bt2020 pode ser HDR (PQ/HLG); confirme em \"etiquetas\"" \
                if c["primarias"] == "bt2020" else ""
            self.deduziu.append(f"curva bt709 (SDR): sem etiqueta de curva{conf}")
            if conf:
                self.avisos.append("curva sem etiqueta com primárias bt2020: tratado como SDR; confirme na linha do tempo")
        for k, conj in (("matriz", MATRIZES), ("primarias", PRIMARIAS)):
            if c[k] not in conj:
                raise MotorErro(f"{Path(self.arq).name}: {k} '{c[k]}' sem suporte; defina em \"etiquetas\" na linha do tempo")
        if c["curva"] not in CURVAS_SDR and c["curva"] not in TRC_HDR:
            raise MotorErro(f"{Path(self.arq).name}: curva '{c['curva']}' sem suporte; defina em \"etiquetas\"")

    # ---------------------------------------------------------------- caminho de leitura
    def caminho(self, maquina: str, motivos_reserva: list[str]) -> tuple[str, str]:
        """('hw', formato) ou ('ff', motivo): decode por hardware quando o formato e o bruto deixam, senão o ffmpeg."""
        motivos = list(motivos_reserva)
        if self.imagem:
            motivos.append("imagem parada")
        cods = CODECS_HW_MAC if maquina == "mac" else CODECS_HW_PC
        if self.codec not in cods:
            motivos.append(f"codec {self.codec} sem decode por hardware {'no Mac' if maquina == 'mac' else 'no PC'}")
        if self.pix_fmt not in FMT_HW:
            motivos.append(f"formato {self.pix_fmt} sem caminho direto")
        elif maquina == "pc" and FMT_HW[self.pix_fmt][0] == "y416":
            motivos.append("4:4:4 fica com o ffmpeg no PC")
        if self.rot:
            motivos.append(f"rotação de {self.rot}° (o ffmpeg gira)")
        if maquina == "mac" and self.pts and self.pts[0] < 0:
            # quadros de pré-rolo escondidos por lista de edição (corte por cópia de stream, alguns exports): o
            # AVFoundation não os esconde do mesmo jeito e a numeração deixa de casar com a do ffprobe (medido em
            # 28/10/2026: até 14 quadros de diferença); o ffmpeg e o NVDEC do PC respeitam a lista
            motivos.append("lista de edição esconde quadros do início (o AVFoundation não casa com o ffprobe)")
        if self.sub == (2, 2) and self.v.get("chroma_location") not in (None, "left", "center", "topleft", "unspecified"):
            motivos.append(f"croma em {self.v.get('chroma_location')}")
        if motivos:
            return "ff", "; ".join(dict.fromkeys(motivos))
        fmt = FMT_HW[self.pix_fmt][0]
        if self.cor.get("faixa") == "pc":
            # faixa cheia pede o formato de faixa cheia: com o de vídeo, o AVFoundation já comprime a faixa ao
            # decodificar, e a conversão do motor dobrava (medido em 28/10/2026: Y 6 códigos acima com A7 IV)
            fmt = {"420v": "420f", "x420": "xf20", "422v": "422f", "x422": "xf22"}.get(fmt, fmt)
        return "hw", fmt

    def siting(self) -> tuple[float, float]:
        """Posição da amostra de croma em relação ao primeiro pixel de luma (0 = co-situado, 0,5 = no meio)."""
        loc = (self.v or {}).get("chroma_location") or ("left" if self.sub == (2, 2) else "left")
        h = 0.0 if loc in ("left", "topleft", "bottomleft") else 0.5
        vv = 0.0 if loc in ("topleft", "top") else 0.5
        if self.sub[1] == 1:
            vv = 0.0
        if self.sub[0] == 1:
            h = 0.0
        return h, vv

    def relatorio(self) -> str:
        nome = Path(self.arq).name
        linhas = [f"### {nome}", "", f"`{self.arq}`", "", "**Leu**"]
        linhas += [f"- {x}" for x in self.leu]
        linhas += ["", "**Deduziu**"] + ([f"- {x}" for x in self.deduziu] or ["- nada: todas as etiquetas estavam no arquivo"])
        linhas += ["", "**Fez**"] + ([f"- {x}" for x in dict.fromkeys(self.fez)] or ["- (só avaliado)"])
        if self.avisos:
            linhas += ["", "**Avisos**"] + [f"- ⚠️ {x}" for x in dict.fromkeys(self.avisos)]
        return "\n".join(linhas) + "\n"
