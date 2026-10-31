"""Testes enxutos do motor de render: um conjunto pequeno e fixo, cada caso rodado uma vez.

Brutos sintéticos de 2 s em 640×360 (ffmpeg testsrc2), feitos na hora em .ferramentas/motor-render/testes/:
  h264_709.mp4       H.264 8 bits 4:2:0 Rec.709 etiquetado (com áudio estéreo)
  hevc_422_10.mov    HEVC 10 bits 4:2:2 Rec.709 etiquetado
  sem_etiquetas.mp4  H.264 8 bits feito com a matriz BT.601 e sem nenhuma etiqueta de cor
  hdr_pq.mov         HEVC 10 bits 4:2:0 Rec.2020 PQ, sem metadados de pico

Casos (tolerâncias fixadas antes de rodar; comparação em R'G'B' de 16 bits, o ffmpeg decodificando os dois lados com a
posição de croma que cada arquivo declara):
  1. sem pedido de cor, os três SDR em sequência numa entrega ProRes 422 HQ 640×360 25 q/s Rec.709: cada trecho
     bate com a fonte (a sem etiquetas interpretada como o motor deduziu): PSNR >= 38 dB em R, G e B e desvio médio
     <= 0,2% da escala (≈ 0,5 código de 8 bits) em cada canal; 150 quadros.
  2. LUT .cube + CDL no H.264: comparado com o ffmpeg aplicando a mesma cadeia (lut3d tetraédrico, lutrgb com a
     fórmula da CDL, colorchannelmixer com a saturação Rec.709): PSNR >= 36 dB e desvio médio <= 0,3% por canal.
  3. HDR PQ -> entrega Rec.709 sem decisão: o motor tem de parar (código 3), pedir decisoes.hdr_para_sdr e não
     gerar arquivo. Fumaça (sem medida): a mesma linha com a decisão renderiza.
Uso: Ferramentas/caixa/py Ferramentas/motor-render/testes/rodar.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
MOTOR = AQUI.parent / "motor"
RAIZ = AQUI.parent.parent.parent
PASTA = RAIZ / ".ferramentas" / "motor-render" / "testes"
W, H, N = 640, 360, 50
ETQ709 = "setparams=colorspace=bt709:range=tv:color_primaries=bt709:color_trc=bt709"


def ff(*a):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", *a], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"ffmpeg falhou: {' '.join(a)}\n{r.stderr}")


def brutos():
    PASTA.mkdir(parents=True, exist_ok=True)
    src = ["-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r=25:d=2"]
    tags709 = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
    ff(*src, "-f", "lavfi", "-i", "sine=f=440:r=48000:d=2", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p," + ETQ709,
       "-c:v", "libx264", "-crf", "12", "-profile:v", "high", *tags709, "-c:a", "aac", "-ac", "2", str(PASTA / "h264_709.mp4"))
    ff(*src, "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le," + ETQ709, "-c:v", "libx265", "-crf", "8",
       "-x265-params", "log-level=error", "-tag:v", "hvc1", *tags709, str(PASTA / "hevc_422_10.mov"))
    ff(*src, "-vf", "scale=out_color_matrix=bt601:out_range=tv,format=yuv420p,"
       "setparams=colorspace=unknown:range=unknown:color_primaries=unknown:color_trc=unknown", "-c:v", "libx264", "-crf", "12",
       str(PASTA / "sem_etiquetas.mp4"))
    ff(*src, "-vf", "scale=out_color_matrix=bt2020nc:out_range=tv,format=yuv420p10le,"
       "setparams=colorspace=bt2020nc:range=tv:color_primaries=bt2020:color_trc=smpte2084", "-c:v", "libx265", "-crf", "8",
       "-x265-params", "log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:range=limited",
       "-tag:v", "hvc1", "-colorspace", "bt2020nc", "-color_primaries", "bt2020", "-color_trc", "smpte2084",
       "-color_range", "tv", str(PASTA / "hdr_pq.mov"))
    # LUT de teste (nada estético: só uma transformação não linear com mistura de canais)
    n = 17
    g = np.linspace(0, 1, n)
    linhas = [f"LUT_3D_SIZE {n}"]
    for b in g:
        for gg in g:
            for r in g:
                linhas.append(f"{r ** 0.8 * 0.95 + 0.03 * gg:.6f} {gg ** 1.1:.6f} {0.9 * b + 0.1 * r * r:.6f}")
    (PASTA / "teste.cube").write_text("\n".join(linhas) + "\n")


# posição da amostra de croma (unidades de 1/256 de pixel de luma, como o swscale) por chroma_location
POS_CROMA = {"left": (0, 128), "center": (128, 128), "topleft": (0, 0), "top": (128, 0), "bottomleft": (0, 256),
             "bottom": (128, 256)}


def pos_croma(arq: Path) -> str:
    """Parâmetros do scale para o ffmpeg usar a posição de croma que o arquivo declara (sem etiqueta: à esquerda,
    a mesma dedução do motor). Sem isso o scale do ffmpeg não usa a etiqueta e reconstrói o croma em outro lugar."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=chroma_location",
                        "-of", "csv=p=0", str(arq)], capture_output=True, text=True)
    h, v = POS_CROMA.get(r.stdout.strip(), POS_CROMA["left"])
    return f"in_h_chr_pos={h}:in_v_chr_pos={v}"


def rgb16(arq: Path, matriz: str, vf_extra: str = "", trim: tuple[int, int] | None = None) -> np.ndarray:
    """Quadros em gbrp16le (R'G'B' 16 bits), convertidos pelo ffmpeg com a matriz dada (faixa limitada) e a posição
    de croma declarada no arquivo."""
    vf = []
    if trim:
        vf.append(f"trim=start_frame={trim[0]}:end_frame={trim[1]},setpts=PTS-STARTPTS")
    vf.append(f"scale=in_color_matrix={matriz}:in_range=tv:{pos_croma(arq)}:flags=bilinear+accurate_rnd+full_chroma_int,"
              "format=gbrp16le")
    if vf_extra:
        vf.append(vf_extra)
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(arq), "-vf", ",".join(vf), "-frames:v", str(N),
                        "-f", "rawvideo", "-pix_fmt", "gbrp16le", "-"], capture_output=True)
    a = np.frombuffer(r.stdout, "<u2").astype(np.float64) / 65535
    return a.reshape(-1, 3, H, W)[:, [2, 0, 1]]           # g b r -> r g b


def medir(a: np.ndarray, b: np.ndarray) -> dict:
    if a.shape != b.shape:
        return {"erro": f"formas diferentes {a.shape} × {b.shape}"}
    out = {}
    for i, c in enumerate("RGB"):
        mse = float(np.mean((a[:, i] - b[:, i]) ** 2))
        out[c] = {"psnr": round(10 * np.log10(1 / max(mse, 1e-12)), 2), "desvio": round(float(np.mean(a[:, i] - b[:, i])), 5)}
    return out


def ok_medida(m: dict, psnr: float, desvio: float) -> bool:
    return "erro" not in m and all(v["psnr"] >= psnr and abs(v["desvio"]) <= desvio for v in m.values())


def motor(*a) -> subprocess.CompletedProcess:
    return subprocess.run([str(MOTOR), *a], capture_output=True, text=True)


def linha(nome: str, d: dict) -> Path:
    p = PASTA / f"{nome}.json"
    p.write_text(json.dumps(d, indent=1))
    return p


ENTREGA = {"largura": W, "altura": H, "fps": 25, "codec": "prores422hq", "cor": "rec709"}


def caso1() -> dict:
    l = linha("caso1", {"entrega": {**ENTREGA, "arquivo": "caso1.mov"},
                        "video": [[{"fonte": "h264_709.mp4", "em": 0, "entrada": 0, "duracao": 2},
                                   {"fonte": "hevc_422_10.mov", "em": 2, "entrada": 0, "duracao": 2},
                                   {"fonte": "sem_etiquetas.mp4", "em": 4, "entrada": 0, "duracao": 2}]],
                        "audio": [[{"fonte": "h264_709.mp4", "em": 0, "entrada": 0, "duracao": 2}]]})
    r = motor("render", str(l))
    out = PASTA / "caso1.mov"
    res = {"codigo": r.returncode, "saida": r.stdout[-600:] + r.stderr[-1500:]}
    if r.returncode or not out.exists():
        res["ok"] = False
        return res
    nq = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                         "stream=nb_read_frames", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    res["quadros"] = nq
    trechos = [("h264_709.mp4", "bt709", 0), ("hevc_422_10.mov", "bt709", 50), ("sem_etiquetas.mp4", "bt601", 100)]
    res["trechos"] = {}
    for arq, mat, a in trechos:
        m = medir(rgb16(out, "bt709", trim=(a, a + N)), rgb16(PASTA / arq, mat))
        res["trechos"][arq] = m
    res["ok"] = nq == "150" and all(ok_medida(m, 38, 0.002) for m in res["trechos"].values())
    return res


def caso2() -> dict:
    cdl = {"slope": [1.1, 0.95, 0.9], "offset": [0.02, 0.0, -0.01], "power": [0.9, 1.05, 1.1], "sat": 1.2}
    l = linha("caso2", {"entrega": {**ENTREGA, "arquivo": "caso2.mov"},
                        "video": [[{"fonte": "h264_709.mp4", "em": 0, "entrada": 0, "duracao": 2,
                                    "cor": [{"lut": "teste.cube"}, {"cdl": cdl}]}]]})
    r = motor("render", str(l))
    out = PASTA / "caso2.mov"
    res = {"codigo": r.returncode, "saida": r.stdout[-600:] + r.stderr[-1500:]}
    if r.returncode or not out.exists():
        res["ok"] = False
        return res
    s, o, p = cdl["slope"], cdl["offset"], cdl["power"]
    lutrgb = ":".join(f"{c}='pow(clip(val/maxval*{s[i]}+{o[i]},0,1),{p[i]})*maxval'" for i, c in enumerate("rgb"))
    k = (0.2126, 0.7152, 0.0722)
    sat = cdl["sat"]
    mix = []
    for i, c in enumerate("rgb"):
        for j, d in enumerate("rgb"):
            mix.append(f"{c}{d}={(1 - sat) * k[j] + (sat if i == j else 0):.6f}")
    cadeia = (f"lut3d=file='{PASTA / 'teste.cube'}':interp=tetrahedral,lutrgb={lutrgb},colorchannelmixer={':'.join(mix)},"
              "scale=out_color_matrix=bt709:out_range=tv:out_h_chr_pos=0:out_v_chr_pos=128:flags=bilinear+accurate_rnd,"
              "format=yuv422p10le,scale=in_color_matrix=bt709:in_range=tv:in_h_chr_pos=0:in_v_chr_pos=128:"
              "flags=bilinear+accurate_rnd+full_chroma_int,format=gbrp16le")
    ref = rgb16(PASTA / "h264_709.mp4", "bt709", vf_extra=cadeia)
    m = medir(rgb16(out, "bt709"), ref)
    res["medida"] = m
    res["ok"] = ok_medida(m, 36, 0.003)
    return res


def caso3() -> dict:
    base = {"entrega": {"largura": W, "altura": H, "fps": 25, "codec": "h264", "cor": "rec709", "arquivo": "caso3.mp4"},
            "video": [[{"fonte": "hdr_pq.mov", "em": 0, "entrada": 0, "duracao": 2}]]}
    (PASTA / "caso3.mp4").unlink(missing_ok=True)
    r = motor("render", str(linha("caso3", base)))
    res = {"codigo": r.returncode, "saida": r.stdout[-1200:] + r.stderr[-600:],
           "parou_e_pediu": r.returncode == 3 and "decisoes.hdr_para_sdr" in r.stdout,
           "sem_arquivo": not (PASTA / "caso3.mp4").exists()}
    dec = {**base, "entrega": {**base["entrega"], "arquivo": "caso3_decidido.mp4"},
           "decisoes": {"hdr_para_sdr": {"operador": "bt2390", "pico_nits": 1000, "branco_nits": 203}}}
    r2 = motor("render", str(linha("caso3_decidido", dec)))
    res["fumaca_com_decisao"] = {"codigo": r2.returncode, "existe": (PASTA / "caso3_decidido.mp4").exists(),
                                 "saida": (r2.stdout + r2.stderr)[-600:]}
    res["ok"] = res["parou_e_pediu"] and res["sem_arquivo"]
    return res


def main():
    t0 = time.time()
    brutos()
    av = motor("avaliar", *(str(PASTA / x) for x in ("h264_709.mp4", "hevc_422_10.mov", "sem_etiquetas.mp4", "hdr_pq.mov")))
    (PASTA / "avaliacao.md").write_text(av.stdout + av.stderr)
    res = {"avaliar": av.returncode}
    for nome, f in (("caso1", caso1), ("caso2", caso2), ("caso3", caso3)):
        t = time.time()
        res[nome] = f()
        res[nome]["segundos"] = round(time.time() - t, 1)
        print(f"{nome}: {'OK' if res[nome]['ok'] else 'FALHOU'} ({res[nome]['segundos']} s)", flush=True)
    res["total_s"] = round(time.time() - t0, 1)
    (PASTA / "resultado.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items()}, indent=1, ensure_ascii=False)[:6000])
    return 0 if all(res[c]["ok"] for c in ("caso1", "caso2", "caso3")) else 1


if __name__ == "__main__":
    sys.exit(main())
