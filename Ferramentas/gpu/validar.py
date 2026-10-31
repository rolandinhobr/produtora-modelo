#!/usr/bin/env python3
"""Valida a textura na GPU contra a da CPU, nesta máquina: imagem, grão, tempo e encode. Imprime o veredito.

  validar.py [vídeo] [--inicio 60] [--quadros 12] [--alturas 1080,2160] [--nivel media] [--saida PASTA] [--gravar]

Sem vídeo, usa só o quadro sintético (faixas de cinza, altas luzes, cores). Com vídeo (qualquer arquivo; o ideal é
o intermediário limpo do motor), corta um trecho e testa os dois. Cada altura pedida é testada; o que não estiver na
altura do vídeo é escalado (Lanczos) só para o teste.

O que mede e o critério de cada veredito (o porquê em GPU.md, "Como medir qualidade"):
1. Imagem sem grão (halation, mesclas, conversões), CPU × GPU, quadro a quadro: PSNR médio ≥ 50 dB, SSIM ≥ 0,998,
   ΔE2000 p99 ≤ 1,0 (abaixo do limiar de diferença perceptível em 99% dos pixels).
2. Grão (aleatório por desenho: compara estatística, não pixel), nos planos Y, U e V da saída: desvio por plano e
   por faixa de luz dentro de ±6% do da CPU; correlação com o vizinho ±0,04; correlação entre planos ±0,06; média
   ±0,001 (1 código de 10 bits); correlação temporal da GPU < 0,05 (grão que muda a cada quadro). Onde a própria
   CPU, com outra semente, varia mais que isso, o limite passa a 1,5 vez essa variação; e diferença de desvio
   abaixo de 1/4 de código de 10 bits nunca conta (perto do preto e do branco o grão tem 1 ou 2 códigos, e o
   swscale da CPU converte YUV↔RGB com ganho 0,34% fora: lá a GPU, que faz a conta exata, sai até 9% diferente).
3. Duas tiragens: a GPU não pode ficar mais longe da CPU do que a CPU fica dela mesma com outra semente, somada à
   diferença sem grão do item 1 (PSNR Y até 0,5 dB abaixo do esperado).
4. Encode (com --sem-encode pula): NVENC ou VideoToolbox contra o encoder de software da mesma família (libx264,
   libx265) no mesmo bitrate, sobre a mesma fonte já texturizada. Perda notável = VMAF 1 ponto abaixo (sem libvmaf:
   SSIM Y 0,002 ou PSNR Y 0,5 dB abaixo); com perda, o veredito daquele perfil é "cpu".
5. Tempo (com --sem-tempo pula): CPU antiga (filtro + libx264) × GPU (shader + encoder de hardware), em q/s, e a
   projeção para 20:38 de vídeo. No modo cuda, a saída CUDA → NVENC é comparada com a do caminho pela memória e o
   mesmo NVENC (PSNR 50 dB ou mais). Se o Vulkan for de software (llvmpipe), avisa: aí o tempo não vale.
--gravar grava em .ferramentas/gpu/veredito.json a textura (IGUAL ou não, com a versão do ffmpeg) e o encode por
perfil; o textura_gpu.py só usa a GPU no automático com esse registro. Vulkan de software não grava nada.

Precisa de numpy (pip install numpy). Saem relatorio.md e relatorio.json na pasta de saída.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import textura_gpu as T  # noqa: E402

LIMITES = {"psnr": 50.0, "ssim": 0.998, "de_p99": 1.0, "desvio": 0.06, "desvio_abs": 0.25 / 1023, "vizinho": 0.04, "canais": 0.06,
           "media": 0.001, "temporal": 0.05, "tiragens_db": 0.5, "vmaf": 1.0, "ssim_enc": 0.002, "psnr_enc": 0.5}
FPS = "30000/1001"
DURACAO_REFERENCIA = 20 * 60 + 38


def rodar(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, **T.TXT)
    if r.returncode:
        raise RuntimeError(f"falhou: {' '.join(cmd[:8])} ...\n{T._ultima_linha(r.stderr)}")
    return r


# ------------------------------------------------------------------ material de teste
def sintetico(w: int, h: int) -> np.ndarray:
    """Faixas de cinza no meio de cada faixa de luz (5%, 15%... 95%), fundo escuro com disco e pontos brancos
    (halation), barras de cor e pele."""
    img = np.zeros((h, w, 3), np.float32)
    topo = int(h * 0.5)
    for i in range(10):
        img[:topo, i * w // 10:(i + 1) * w // 10] = 0.05 + i / 10
    img[topo:] = 0.08
    yy, xx = np.mgrid[topo:h, 0:w]
    img[topo:][((xx - w * 0.18) ** 2 + (yy - h * 0.75) ** 2) < (h * 0.09) ** 2] = 1.0
    for k in range(12):
        cx, cy = w * (0.34 + 0.025 * k), h * (0.62 + 0.012 * (k % 4))
        img[topo:][((xx - cx) ** 2 + (yy - cy) ** 2) < (h * 0.006) ** 2] = (1.0, 0.96, 0.85)
    img[int(h * 0.88):int(h * 0.885), int(w * 0.33):int(w * 0.66)] = 1.0
    cores = [(0.75, 0.2, 0.2), (0.2, 0.6, 0.25), (0.2, 0.3, 0.75), (0.8, 0.58, 0.46), (0.5, 0.5, 0.5), (0.9, 0.85, 0.2)]
    for i, c in enumerate(cores):
        x0 = int(w * (0.70 + 0.05 * i))
        img[int(h * 0.6):int(h * 0.92), x0:x0 + int(w * 0.045)] = c
    return img


def preparar(fonte: str | None, w: int, h: int, quadros: int, inicio: float, pasta: Path, ff: str) -> Path:
    """Trecho de teste em HEVC 10 bits 4:2:0 de qualidade muito alta (CRF 6), BT.709 limitado, no tamanho pedido:
    o mesmo tipo de arquivo do intermediário do motor, para o decode por hardware valer no teste. Decode de HEVC é
    exato pela norma, então CPU e GPU partem dos mesmos pixels."""
    pasta.mkdir(parents=True, exist_ok=True)
    if fonte is not None:
        st = Path(fonte).resolve().stat()
        marca = hashlib.md5(f"{Path(fonte).resolve()}|{st.st_size}|{st.st_mtime}".encode("utf-8")).hexdigest()[:8]
        dur = float(rodar([T.ffmpeg_exe("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of",
                           "csv=p=0", fonte]).stdout.strip() or 0)
        inicio = max(0.0, min(inicio, dur - quadros / 23.976 - 0.5))   # vídeo curto: o trecho cabe nele
    sai = pasta / (f"sintetico_{h}_{quadros}q.mp4" if fonte is None
                   else f"{Path(fonte).stem}_{marca}_{inicio:g}s_{h}_{quadros}q.mp4")
    if sai.exists():
        return sai
    etq = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
    hevc = ["-c:v", "libx265", "-preset", "fast", "-crf", "6", "-x265-params", "log-level=error", "-tag:v", "hvc1"]
    if fonte is None:
        q = (np.clip(sintetico(w, h), 0, 1) * 65535 + 0.5).astype("<u2")
        bruto = np.ascontiguousarray(q[..., [1, 2, 0]].transpose(2, 0, 1)).tobytes()   # gbrp: G, B, R
        r = subprocess.run([ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gbrp16le", "-s", f"{w}x{h}",
                            "-r", FPS, "-i", "-", "-vf",
                            f"loop={quadros - 1}:1:0,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p10le",
                            "-frames:v", str(quadros), *hevc, *etq, str(sai)],
                           input=bruto, capture_output=True)
        if r.returncode:
            raise RuntimeError(r.stderr.decode()[-500:])
    else:
        rodar([ff, "-v", "error", "-y", "-ss", f"{inicio}", "-i", fonte, "-frames:v", str(quadros), "-an", "-vf",
               f"scale={w}:{h}:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_color_matrix=bt709:out_range=tv,"
               "format=yuv420p10le", *hevc, *etq, str(sai)])
    n = rodar([T.ffmpeg_exe("ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
               "stream=nb_read_frames", "-of", "csv=p=0", str(sai)]).stdout.strip()
    if not n.isdigit() or int(n) < 2:
        sai.unlink(missing_ok=True)
        raise RuntimeError(f"o trecho de teste saiu vazio ({fonte}, a partir de {inicio:g} s)")
    return sai


# ------------------------------------------------------------------ renders sem perda (FFV1) e leitura dos quadros
SEM_PERDA = ("ffv1", ["-c:v", "ffv1", "-level", "3"], "yuv420p10le")


def render(versao: str, clip: Path, pasta: Path, cap: dict, nivel: str, w: int, h: int, modo: str) -> Path:
    """cpu, cpu_b (outra semente), cpu_det (sem grão); gpu, gpu_det no modo pedido. Saída sem perda (FFV1)."""
    sai = pasta / f"{clip.stem}_{versao}{'_' + modo if versao.startswith('gpu') else ''}.mkv"
    if versao.startswith("cpu"):
        f = T.filtro_cpu(nivel, h, semente=777 if versao == "cpu_b" else None, grao=versao != "cpu_det")
        cmd = T.comando("cpu", str(clip), str(sai), cap, SEM_PERDA, filtro=f, audio=False)
    else:
        nome = f"{versao}_{nivel}_{w}x{h}.glsl"
        m, f = T.matriz_grao(str(clip), cap, SEM_PERDA, nivel, h)   # a conversão do grão que a CPU usa nesse clipe
        (pasta / nome).write_text(T.shader(nivel, h, w, grao=versao != "gpu_det", matriz=m, faixa=f), encoding="utf-8")
        cmd = T.comando(modo, str(clip), str(sai), cap, SEM_PERDA, shader_arq=nome, audio=False)
    rodar([x for x in cmd if x != "-stats"], cwd=pasta)
    return sai


class Leitor:
    """Quadros de um arquivo como float32 normalizado: 'rgb' (H, W, 3) pelo swscale BT.709, ou 'yuv' (Y, U, V)."""

    def __init__(self, arq: Path, w: int, h: int, tipo: str, ff: str):
        self.w, self.h, self.tipo = w, h, tipo
        vf = "scale=in_color_matrix=bt709:in_range=tv,format=gbrp16le" if tipo == "rgb" else "format=yuv420p10le"
        self.p = subprocess.Popen([ff, "-v", "error", "-i", str(arq), "-vf", vf, "-f", "rawvideo", "-"],
                                  stdout=subprocess.PIPE)
        self.n = w * h * 3 * 2 if tipo == "rgb" else w * h * 3

    def fechar(self):
        """Fecha o pipe e encerra o ffmpeg (no Windows, um ffmpeg vivo segura o arquivo e o apagar falha)."""
        try:
            self.p.stdout.close()
        except OSError:
            pass
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()

    def __iter__(self):
        while True:
            b = self.p.stdout.read(self.n)
            if len(b) < self.n:
                self.p.wait()
                return
            a = np.frombuffer(b, "<u2")
            if self.tipo == "rgb":
                g, bb, r = a.reshape(3, self.h, self.w).astype(np.float32) / 65535
                yield np.stack([r, g, bb], -1)
            else:
                n = self.w * self.h
                yield (a[:n].reshape(self.h, self.w).astype(np.float32) / 1023,
                       a[n:n + n // 4].reshape(self.h // 2, self.w // 2).astype(np.float32) / 1023,
                       a[n + n // 4:].reshape(self.h // 2, self.w // 2).astype(np.float32) / 1023)


def psnr_ssim(a: Path, b: Path, ff: str) -> dict:
    # pares pelo número do quadro (mkv guarda o tempo em ms e o mp4 não: pelo tempo, o par escorrega um quadro)
    q = "settb=1/30000,setpts=N*1001,split"
    r = subprocess.run([ff, "-hide_banner", "-i", str(a), "-i", str(b), "-lavfi",
                        f"[0]{q}[a1][a2];[1]{q}[b1][b2];[a1][b1]psnr;[a2][b2]ssim", "-f", "null", "-"],
                       capture_output=True, **T.TXT)
    p = re.search(r"PSNR y:([\d.inf]+) u:([\d.inf]+) v:([\d.inf]+) average:([\d.inf]+)", r.stderr)
    s = re.search(r"SSIM Y:([\d.]+) .*All:([\d.]+)", r.stderr)
    if not p or not s:
        raise RuntimeError(f"PSNR/SSIM não saiu ({a.name} × {b.name}): {T._ultima_linha(r.stderr)}")
    num = lambda x: 99.0 if x == "inf" else float(x)
    return {"psnr_y": num(p.group(1)), "psnr_u": num(p.group(2)), "psnr_v": num(p.group(3)),
            "psnr": num(p.group(4)), "ssim_y": float(s.group(1)), "ssim": float(s.group(2))}


# ------------------------------------------------------------------ ΔE2000 (Sharma, Wu e Dalal, 2005)
def _lab(rgb: np.ndarray) -> np.ndarray:
    lin = np.power(np.clip(rgb, 0, 1), 2.4)                       # BT.1886 (preto 0, branco 1)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def delta_e2000(rgb1: np.ndarray, rgb2: np.ndarray) -> np.ndarray:
    L1, a1, b1 = np.moveaxis(_lab(rgb1), -1, 0)
    L2, a2, b2 = np.moveaxis(_lab(rgb2), -1, 0)
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    Cm7 = ((C1 + C2) / 2) ** 7
    G = 0.5 * (1 - np.sqrt(Cm7 / (Cm7 + 25.0 ** 7)))
    a1p, a2p = a1 * (1 + G), a2 * (1 + G)
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p, h2p = np.degrees(np.arctan2(b1, a1p)) % 360, np.degrees(np.arctan2(b2, a2p)) % 360
    dLp, dCp = L2 - L1, C2p - C1p
    dh = h2p - h1p
    dh = np.where(C1p * C2p == 0, 0, np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)))
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2))
    Lm, Cm = (L1 + L2) / 2, (C1p + C2p) / 2
    hs = h1p + h2p
    hm = np.where(C1p * C2p == 0, hs, np.where(np.abs(h1p - h2p) > 180, np.where(hs < 360, hs + 360, hs - 360), hs) / 2)
    Tt = (1 - 0.17 * np.cos(np.radians(hm - 30)) + 0.24 * np.cos(np.radians(2 * hm))
          + 0.32 * np.cos(np.radians(3 * hm + 6)) - 0.20 * np.cos(np.radians(4 * hm - 63)))
    Sl = 1 + 0.015 * (Lm - 50) ** 2 / np.sqrt(20 + (Lm - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cm, 1 + 0.015 * Cm * Tt
    Rt = -2 * np.sqrt(Cm ** 7 / (Cm ** 7 + 25.0 ** 7)) * np.sin(np.radians(60 * np.exp(-((hm - 275) / 25) ** 2)))
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


# ------------------------------------------------------------------ análise
FAIXAS = np.linspace(0, 1, 11)


class Grao:
    """Acumula a estatística do resíduo de grão (saída com grão − saída sem grão) de uma versão, nos planos Y, U e V
    do arquivo de saída (o que vai para o encoder), por faixa de luz da imagem sem grão."""

    def __init__(self):
        self.s = np.zeros((10, 3)); self.q = np.zeros((10, 3)); self.n = np.zeros((10, 3))
        self.viz = np.zeros((2, 3)); self.pl = np.zeros((3, 3)); self.npl = 0; self.tmp = [0.0, 0]; self.ant = None

    def soma(self, res: tuple, det: tuple):
        """`det` é sempre a imagem sem grão da CPU: as duas versões são medidas nos mesmos pixels."""
        luz = np.clip((det[0] * 1023 - 64) / 876, 0, 1)
        luz_c = (luz[0::2, 0::2] + luz[1::2, 0::2] + luz[0::2, 1::2] + luz[1::2, 1::2]) / 4
        for p in range(3):
            fx = np.clip(np.digitize(luz if p == 0 else luz_c, FAIXAS) - 1, 0, 9)
            r = res[p].astype(np.float64)
            self.n[:, p] += np.bincount(fx.ravel(), minlength=10)
            self.s[:, p] += np.bincount(fx.ravel(), r.ravel(), minlength=10)
            self.q[:, p] += np.bincount(fx.ravel(), (r * r).ravel(), minlength=10)
        meio = (luz > 0.3) & (luz < 0.7)
        y = res[0] * meio
        for i, (x, z) in enumerate(((y[:, 1:], y[:, :-1]), (y[1:], y[:-1]))):
            self.viz[i] += ((x * z).sum(), (x * x).sum(), (z * z).sum())
        mc = (luz_c > 0.3) & (luz_c < 0.7)
        if mc.sum() > 100:
            yd = (res[0][0::2, 0::2] + res[0][1::2, 0::2] + res[0][0::2, 1::2] + res[0][1::2, 1::2]) / 4
            v = np.stack([yd[mc], res[1][mc], res[2][mc]]).astype(np.float64)
            self.pl += np.corrcoef(v) * mc.sum(); self.npl += int(mc.sum())
        if self.ant is not None and meio.sum() > 100:
            self.tmp[0] += float(np.corrcoef(self.ant[meio], res[0][meio])[0, 1]); self.tmp[1] += 1
        self.ant = res[0]

    def resumo(self) -> dict:
        n = np.maximum(self.n, 1)
        med = self.s / n
        dev = np.sqrt(np.maximum(self.q / n - med * med, 0))
        viz = [float(v[0] / np.sqrt(v[1] * v[2])) if v[1] * v[2] > 0 else 0.0 for v in self.viz]
        pl = self.pl / max(self.npl, 1)
        return {"pixels": self.n.tolist(), "media": med.tolist(), "desvio": dev.tolist(), "vizinho_h_v": viz,
                "planos_yu_yv_uv": [float(pl[0, 1]), float(pl[0, 2]), float(pl[1, 2])],
                "temporal": self.tmp[0] / max(self.tmp[1], 1)}


def analisar(arqs: dict, w: int, h: int, ff: str) -> dict:
    passo = 2 if w * h > 2_500_000 else 1                         # 4K: ΔE num pixel a cada 2 (memória)
    ly = {k: Leitor(arqs[k], w, h, "yuv", ff) for k in ("cpu", "cpu_b", "cpu_det", "gpu", "gpu_det")}
    lr = {k: Leitor(arqs[k], w, h, "rgb", ff) for k in ("cpu_det", "gpu_det")}
    yuv, rgb = {k: iter(v) for k, v in ly.items()}, {k: iter(v) for k, v in lr.items()}
    de_hist, de_max = np.zeros(1001), 0.0
    gc, gb, gg = Grao(), Grao(), Grao()
    while True:
        try:
            q = {k: next(it) for k, it in yuv.items()}
            c = {k: next(it)[::passo, ::passo] for k, it in rgb.items()}
        except StopIteration:
            break
        de = delta_e2000(c["cpu_det"], c["gpu_det"])
        de_hist += np.histogram(np.clip(de, 0, 10), bins=1001, range=(0, 10.01))[0]
        de_max = max(de_max, float(de.max()))
        gc.soma(tuple(a - b for a, b in zip(q["cpu"], q["cpu_det"])), q["cpu_det"])
        gb.soma(tuple(a - b for a, b in zip(q["cpu_b"], q["cpu_det"])), q["cpu_det"])
        gg.soma(tuple(a - b for a, b in zip(q["gpu"], q["gpu_det"])), q["cpu_det"])
    for v in (*ly.values(), *lr.values()):
        v.fechar()
    acum = np.cumsum(de_hist) / max(de_hist.sum(), 1)
    centros = np.linspace(0, 10.01, 1002)[1:]
    return {"de_media": float((de_hist * (centros - 0.005)).sum() / max(de_hist.sum(), 1)),
            "de_p99": float(centros[np.searchsorted(acum, 0.99)]), "de_max": de_max,
            "grao_cpu": gc.resumo(), "grao_cpu_b": gb.resumo(), "grao_gpu": gg.resumo()}


def julgar_grao(a: dict) -> list[str]:
    """Cada limite vale o maior entre o fixo (LIMITES) e 1,5 vez o quanto a CPU varia dela mesma com outra semente:
    o ruído da CPU sai de uma tabela de 5120 valores e, em faixa pequena ou em 4K (a linha reaproveita a tabela),
    a própria CPU oscila mais que o limite fixo."""
    c, b, g, prob = a["grao_cpu"], a["grao_cpu_b"], a["grao_gpu"], []
    for f in range(10):
        for p in range(3):
            if min(c["pixels"][f][p], g["pixels"][f][p]) < 20000:
                continue
            dc, dg, db = c["desvio"][f][p], g["desvio"][f][p], b["desvio"][f][p]
            lim = max(LIMITES["desvio"], 1.5 * abs(db / dc - 1)) if dc else LIMITES["desvio"]
            if abs(dg - dc) > max(lim * dc, LIMITES["desvio_abs"]):
                prob.append(f"desvio do grão, faixa {f * 10}-{f * 10 + 10}%, plano {'YUV'[p]}: GPU {dg:.4f} × CPU {dc:.4f}")
            if abs(g["media"][f][p] - c["media"][f][p]) > LIMITES["media"]:
                prob.append(f"média do grão, faixa {f * 10}-{f * 10 + 10}%, plano {'YUV'[p]}: "
                            f"{g['media'][f][p]:+.5f} × {c['media'][f][p]:+.5f}")
    for i, nome in enumerate(("horizontal", "vertical")):
        lim = max(LIMITES["vizinho"], 1.5 * abs(b["vizinho_h_v"][i] - c["vizinho_h_v"][i]))
        if abs(g["vizinho_h_v"][i] - c["vizinho_h_v"][i]) > lim:
            prob.append(f"correlação do grão com o vizinho {nome}: {g['vizinho_h_v'][i]:.3f} × {c['vizinho_h_v'][i]:.3f}")
    for i, par in enumerate(("Y-U", "Y-V", "U-V")):
        lim = max(LIMITES["canais"], 1.5 * abs(b["planos_yu_yv_uv"][i] - c["planos_yu_yv_uv"][i]))
        if abs(g["planos_yu_yv_uv"][i] - c["planos_yu_yv_uv"][i]) > lim:
            prob.append(f"correlação entre planos {par}: {g['planos_yu_yv_uv'][i]:.3f} × {c['planos_yu_yv_uv'][i]:.3f}")
    if g["temporal"] > LIMITES["temporal"]:
        prob.append(f"grão parado no tempo: correlação entre quadros {g['temporal']:.3f}")
    return prob


# ------------------------------------------------------------------ tempo e encode
def tempo(clip: Path, pasta: Path, cap: dict, nivel: str, w: int, h: int, modo: str, perfil: str) -> dict:
    n = int(rodar([T.ffmpeg_exe("ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                   "stream=nb_read_frames", "-of", "csv=p=0", str(clip)]).stdout.strip() or 0)
    out = {}
    sh = f"textura_{nivel}_{w}x{h}.glsl"
    gpu = T.codificador(perfil, cap, "gpu")
    m, f = T.matriz_grao(str(clip), cap, T.codificador(perfil, cap, "cpu"), nivel, h)
    (pasta / sh).write_text(T.shader(nivel, h, w, matriz=m, faixa=f), encoding="utf-8")
    casos = [("cpu (filtro + libx264)", "cpu", T.codificador(perfil, cap, "cpu")), (f"gpu ({modo} + {gpu[0]})", modo, gpu)]
    if modo == "cuda" and gpu[0].endswith("_nvenc"):
        # o caminho de produção (CUDA → Vulkan → CUDA → NVENC) contra o simples (memória → Vulkan → memória → NVENC),
        # com o mesmo encoder: o mesmo quadro tem de chegar ao NVENC pelos dois
        casos.append((f"gpu (sw + {gpu[0]}, para conferir o cuda)", "sw", gpu))
    saidas = {}
    for nome, m, cod in casos:
        sai = pasta / f"tempo_{m}_{h}.mp4"
        t0 = time.time()
        rodar([x for x in T.comando(m, str(clip), str(sai), cap, cod, shader_arq=sh,
                                    filtro=T.filtro_cpu(nivel, h), audio=False) if x != "-stats"], cwd=pasta)
        s = time.time() - t0
        out[nome] = {"segundos": round(s, 2), "qps": round(n / s, 1),
                     "20min38_em_min": round(DURACAO_REFERENCIA * 30000 / 1001 / (n / s) / 60, 1)}
        saidas[m] = sai
    if "cuda" in saidas and "sw" in saidas:
        out["cuda_x_sw"] = psnr_ssim(saidas["cuda"], saidas["sw"], cap["ffmpeg"])
    for v in saidas.values():
        v.unlink(missing_ok=True)
    return out


def medir_encode(fonte: Path, pasta: Path, cap: dict, perfil: str, ff: str) -> dict:
    """Encoder de GPU do perfil × o de software da mesma família no mesmo bitrate (libx264 para H.264, libx265 para
    HEVC: o que o veredito "cpu" passa a usar), sobre a mesma fonte sem perda."""
    vmaf = "libvmaf" in T._saida([ff, "-hide_banner", "-filters"])
    res = {}
    for quem in ("cpu", "gpu"):
        nome, args, fmt = T.codificador(perfil, cap, quem)
        if quem == "gpu" and nome.startswith("lib"):
            continue
        sai = pasta / f"enc_{perfil}_{nome}.mp4"
        t0 = time.time()
        rodar([ff, "-v", "error", "-y", "-i", str(fonte), "-pix_fmt", fmt, *args, *T.ETIQUETAS, str(sai)])
        s = time.time() - t0
        m = psnr_ssim(sai, fonte, ff)
        if vmaf:
            q = "settb=1/30000,setpts=N*1001"
            r = subprocess.run([ff, "-hide_banner", "-i", str(sai), "-i", str(fonte), "-lavfi",
                                f"[0]{q}[a];[1]{q}[b];[a][b]libvmaf=n_threads=8", "-f", "null", "-"],
                               capture_output=True, **T.TXT)
            v = re.search(r"VMAF score:\s*([\d.]+)", r.stderr)
            m["vmaf"] = float(v.group(1)) if v else None
        m.update({"codificador": nome, "segundos": round(s, 2), "mb": round(sai.stat().st_size / 1e6, 1)})
        res[quem] = m
        sai.unlink(missing_ok=True)
    if "gpu" in res:
        c, g = res["cpu"], res["gpu"]
        if c.get("vmaf") is not None and g.get("vmaf") is not None:
            notavel = c["vmaf"] - g["vmaf"] > LIMITES["vmaf"]
        else:
            notavel = (c["ssim_y"] - g["ssim_y"] > LIMITES["ssim_enc"]) or (c["psnr_y"] - g["psnr_y"] > LIMITES["psnr_enc"])
        res["veredito"] = "cpu" if notavel else "gpu"
    return res


# ------------------------------------------------------------------ principal
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("video", nargs="?")
    ap.add_argument("--inicio", type=float, default=60.0)
    ap.add_argument("--quadros", type=int, default=12, help="quadros na comparação de imagem e grão")
    ap.add_argument("--quadros-tempo", type=int, default=180, help="quadros na medida de tempo e no teste de encode")
    ap.add_argument("--alturas", default="")
    ap.add_argument("--nivel", default="media", choices=[n for n in T.NIVEIS if T.NIVEIS[n]])
    ap.add_argument("--modos", default="auto", help="auto, ou lista: cuda,hw,sw")
    ap.add_argument("--saida", default="")
    ap.add_argument("--sem-tempo", action="store_true")
    ap.add_argument("--sem-encode", action="store_true")
    ap.add_argument("--sem-sintetico", action="store_true")
    ap.add_argument("--gravar", action="store_true",
                    help="grava o veredito (textura e encode) em .ferramentas/gpu/veredito.json, que o textura_gpu segue")
    a = ap.parse_args()
    T.utf8()
    if a.sem_sintetico and not a.video:
        ap.error("--sem-sintetico precisa de um vídeo")

    cap = T.sondar()
    ff = cap["ffmpeg"]
    cap["vulkan"] = T.vulkan_dispositivo(ff) if cap["libplacebo"] else ""
    software = "software" in cap["vulkan"].lower() or "llvmpipe" in cap["vulkan"].lower()
    pasta = Path(a.saida or (T.FERR / "validacao" / dt.datetime.now().strftime("%Y%m%d-%H%M%S"))).resolve()
    pasta.mkdir(parents=True, exist_ok=True)
    print(f"validar: {platform.node()} · {cap['versao']}\n  Vulkan: {cap['vulkan'] or 'nenhum'}"
          f"{' (software: tempo não vale)' if software else ''}\n  encoders: {', '.join(cap['codificadores'])}"
          f"\n  saída: {pasta}", flush=True)
    if not cap["libplacebo"]:
        print("validar: o ffmpeg desta máquina não tem libplacebo; a textura na GPU não roda aqui.")
        return 2
    h0 = T._altura_largura(a.video)[0] if a.video else 1080
    alturas = [int(x) for x in a.alturas.split(",") if x] or sorted({h0, 1080, 2160} if a.video else {1080, 2160})
    rel = {"maquina": platform.node(), "sistema": platform.platform(), "ffmpeg": cap["versao"], "vulkan": cap["vulkan"],
           "codificadores": cap["codificadores"], "nivel": a.nivel, "limites": LIMITES, "alturas": {}}
    vered_enc, falhou = {}, []
    for h in alturas:
        w = round(h * 16 / 9 / 2) * 2
        R = rel["alturas"][str(h)] = {"material": {}}
        fontes = ([None] if not a.sem_sintetico else []) + ([a.video] if a.video else [])
        sh = f"sonda_{a.nivel}_{w}x{h}.glsl"
        (pasta / sh).write_text(T.shader(a.nivel, h, w), encoding="utf-8")
        clip0 = preparar(fontes[0], w, h, a.quadros, a.inicio, pasta / "material", ff)
        if a.modos == "auto":
            m, motivo = T.escolher_modo(str(clip0), pasta, sh, cap, T.codificador("previa", cap, "gpu"), "auto",
                                        exigir_validacao=False)
            modos = [m] if m != "cpu" else []
            if m != "sw" and m != "cpu":
                modos.append("sw")            # confere que o modo rápido sai igual ao modo simples
            R["modo"], R["nao_deu"] = m, motivo
        else:
            modos = a.modos.split(",")
        if not modos:
            falhou.append(f"{h}p: nenhum modo de GPU funcionou ({R.get('nao_deu')})")
            continue
        print(f"\n== {w}x{h}: modo {modos[0]}" + (f" (e {', '.join(modos[1:])} para conferir)" if modos[1:] else ""),
              flush=True)
        for fonte in fontes:
            nome = "sintético" if fonte is None else Path(fonte).name
            clip = preparar(fonte, w, h, a.quadros, a.inicio, pasta / "material", ff)
            arqs = {v: render(v, clip, pasta, cap, a.nivel, w, h, modos[0]) for v in ("cpu", "cpu_b", "cpu_det")}
            arqs.update({v: render(v, clip, pasta, cap, a.nivel, w, h, modos[0]) for v in ("gpu", "gpu_det")})
            M = R["material"][nome] = {}
            M["sem_grao"] = psnr_ssim(arqs["gpu_det"], arqs["cpu_det"], ff)
            M["tiragens"] = {"gpu_x_cpu": psnr_ssim(arqs["gpu"], arqs["cpu"], ff),
                             "cpu_outra_semente_x_cpu": psnr_ssim(arqs["cpu_b"], arqs["cpu"], ff)}
            M.update(analisar(arqs, w, h, ff))
            for m2 in modos[1:]:
                outro = render("gpu", clip, pasta, cap, a.nivel, w, h, m2)
                M[f"modo_{modos[0]}_x_{m2}"] = psnr_ssim(arqs["gpu"], outro, ff)
            p = []
            sg = M["sem_grao"]
            if sg["psnr"] < LIMITES["psnr"] or sg["ssim"] < LIMITES["ssim"] or M["de_p99"] > LIMITES["de_p99"]:
                p.append(f"imagem sem grão diferente: PSNR {sg['psnr']:.1f} dB, SSIM {sg['ssim']:.5f}, ΔE00 p99 {M['de_p99']:.2f}")
            p += julgar_grao(M)
            t = M["tiragens"]
            # a distância GPU × CPU tem de caber na de duas tiragens da CPU somada à diferença sem grão (que já é
            # julgada acima); sem isso, em cena escura (grão fraco) a mesma diferença de 1 código contaria duas vezes
            erro = lambda db: 10 ** (-db / 10)
            esperado = erro(t["cpu_outra_semente_x_cpu"]["psnr_y"]) + erro(sg["psnr_y"])
            t["esperado_psnr_y"] = round(-10 * np.log10(esperado), 2)
            if t["gpu_x_cpu"]["psnr_y"] < t["esperado_psnr_y"] - LIMITES["tiragens_db"]:
                p.append(f"GPU mais longe da CPU que outra tiragem da CPU: {t['gpu_x_cpu']['psnr_y']:.2f} dB × "
                         f"{t['esperado_psnr_y']:.2f} dB esperados (CPU × CPU {t['cpu_outra_semente_x_cpu']['psnr_y']:.2f}"
                         f" mais a diferença sem grão)")
            for m2 in modos[1:]:
                if M[f"modo_{modos[0]}_x_{m2}"]["psnr"] < 50:
                    p.append(f"modo {modos[0]} e modo {m2} não saem iguais")
            M["problemas"] = p
            falhou += [f"{h}p {nome}: {x}" for x in p]
            print(f"  {nome}: sem grão PSNR {sg['psnr']:.1f} dB · SSIM {sg['ssim']:.5f} · ΔE00 média {M['de_media']:.3f}"
                  f" p99 {M['de_p99']:.2f} máx {M['de_max']:.2f}\n    tiragens: GPU×CPU {t['gpu_x_cpu']['psnr_y']:.2f} dB,"
                  f" CPU×CPU {t['cpu_outra_semente_x_cpu']['psnr_y']:.2f} dB · grão: "
                  + ("igual" if not p else f"{len(p)} diferença(s)"), flush=True)
            for x in p:
                print("    !", x)
            for v in arqs.values():
                Path(v).unlink(missing_ok=True)
        if a.video and not (a.sem_tempo and a.sem_encode):
            longo = preparar(a.video, w, h, a.quadros_tempo, a.inicio, pasta / "material", ff)
            perfis = ["previa"] if h <= 1080 else ["master", "master-hevc"]
            if not a.sem_tempo:
                R["tempo"] = tempo(longo, pasta, cap, a.nivel, w, h, modos[0], perfis[0])
                for k, v in R["tempo"].items():
                    if k == "cuda_x_sw":
                        print(f"  modo cuda × sw, mesmo NVENC: PSNR {v['psnr']:.1f} dB")
                        if v["psnr"] < LIMITES["psnr"]:
                            falhou.append(f"{h}p: o caminho CUDA → NVENC sai diferente do caminho pela memória "
                                          f"(PSNR {v['psnr']:.1f} dB)")
                        continue
                    print(f"  tempo {k}: {v['qps']} q/s · 20:38 em {v['20min38_em_min']} min"
                          + (" (Vulkan por software: não vale)" if software and "gpu" in k else ""))
            if not a.sem_encode:
                fonte = render("gpu", longo, pasta, cap, a.nivel, w, h, modos[0])
                R["encode"] = {}
                for pf in perfis:
                    e = R["encode"][pf] = medir_encode(fonte, pasta, cap, pf, ff)
                    if "veredito" in e:
                        vered_enc[pf] = e["veredito"]
                    ln = " · ".join(f"{q}: {e[q]['codificador']} PSNR Y {e[q]['psnr_y']:.2f} SSIM Y {e[q]['ssim_y']:.4f}"
                                    + (f" VMAF {e[q]['vmaf']:.2f}" if e[q].get("vmaf") else "") + f" ({e[q]['segundos']} s)"
                                    for q in ("cpu", "gpu") if q in e)
                    print(f"  encode {pf}: {ln}" + (f" → {e['veredito']}" if "veredito" in e else " (sem encoder de GPU)"))
                fonte.unlink(missing_ok=True)
    rel["veredito"] = {"textura": "igual" if not falhou else "diferente", "problemas": falhou, "encode": vered_enc}
    (pasta / "relatorio.json").write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    (pasta / "relatorio.md").write_text(relatorio_md(rel), encoding="utf-8")
    if a.gravar and not software:   # Vulkan de software não valida GPU nenhuma
        T.FERR.mkdir(parents=True, exist_ok=True)
        antigo = T._veredito()
        antigo.setdefault("codificador", {}).update(vered_enc)
        antigo["textura"] = {"igual": not falhou, "ffmpeg": cap["versao"], "vulkan": cap["vulkan"],
                             "alturas": alturas, "video": Path(a.video).name if a.video else None}
        antigo.update({"medido_em": dt.date.today().isoformat(), "maquina": platform.node(), "ffmpeg": cap["versao"]})
        (T.FERR / "veredito.json").write_text(json.dumps(antigo, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nVEREDITO: textura na GPU {'IGUAL à da CPU' if not falhou else 'DIFERENTE da CPU'}"
          + (f" · encode: {', '.join(f'{k} → {v}' for k, v in vered_enc.items())}" if vered_enc else "")
          + (" · Vulkan por software: tempos não valem" if software else ""))
    for x in falhou:
        print("  -", x)
    print(f"relatório: {pasta / 'relatorio.md'}")
    return 0 if not falhou else 1


def relatorio_md(rel: dict) -> str:
    L = [f"# Validação da textura na GPU ({rel['maquina']})", "",
         f"- ffmpeg: {rel['ffmpeg']}", f"- Vulkan: {rel['vulkan']}", f"- encoders: {', '.join(rel['codificadores'])}",
         f"- nível: {rel['nivel']}", f"- veredito: textura **{rel['veredito']['textura']}**; encode: "
         + (", ".join(f"{k} → {v}" for k, v in rel["veredito"]["encode"].items()) or "não medido"), ""]
    for h, R in rel["alturas"].items():
        L += [f"## {h}p (modo {R.get('modo', '?')})", ""]
        for nome, M in R.get("material", {}).items():
            sg, t = M["sem_grao"], M["tiragens"]
            gc, gg = M["grao_cpu"], M["grao_gpu"]
            L += [f"### {nome}", "",
                  f"- sem grão: PSNR {sg['psnr']:.2f} dB (Y {sg['psnr_y']:.2f}), SSIM {sg['ssim']:.5f}, "
                  f"ΔE00 média {M['de_media']:.3f}, p99 {M['de_p99']:.2f}, máx {M['de_max']:.2f}",
                  f"- duas tiragens: GPU×CPU PSNR Y {t['gpu_x_cpu']['psnr_y']:.2f} dB; CPU×CPU (outra semente) "
                  f"{t['cpu_outra_semente_x_cpu']['psnr_y']:.2f} dB",
                  f"- grão, vizinho h/v: CPU {gc['vizinho_h_v'][0]:.3f}/{gc['vizinho_h_v'][1]:.3f}, GPU "
                  f"{gg['vizinho_h_v'][0]:.3f}/{gg['vizinho_h_v'][1]:.3f}; planos Y-U/Y-V/U-V: CPU "
                  + "/".join(f"{x:.3f}" for x in gc["planos_yu_yv_uv"]) + ", GPU "
                  + "/".join(f"{x:.3f}" for x in gg["planos_yu_yv_uv"])
                  + f"; temporal: CPU {gc['temporal']:.3f}, GPU {gg['temporal']:.3f}", "",
                  "| faixa de luz | pixels Y | desvio Y (CPU / CPU outra semente / GPU) | desvio U | desvio V |",
                  "|---|---|---|---|---|"]
            gb = M["grao_cpu_b"]
            for f in range(10):
                if min(gc["pixels"][f][0], gg["pixels"][f][0]) < 20000:
                    continue
                L.append(f"| {f * 10}-{f * 10 + 10}% | {int(gc['pixels'][f][0])} | " + " | ".join(
                    f"{gc['desvio'][f][p]:.4f} / {gb['desvio'][f][p]:.4f} / {gg['desvio'][f][p]:.4f}" for p in range(3)) + " |")
            L += [""] + [f"- problema: {x}" for x in M["problemas"]] + [""]
        for k, v in R.get("tempo", {}).items():
            if k == "cuda_x_sw":   # a comparação dos dois caminhos, não um tempo
                L.append(f"- modo cuda × sw, mesmo NVENC: PSNR {v['psnr']:.1f} dB")
                continue
            L.append(f"- tempo {k}: {v['qps']} q/s; 20:38 em {v['20min38_em_min']} min")
        for pf, e in R.get("encode", {}).items():
            for q in ("cpu", "gpu"):
                if q in e:
                    x = e[q]
                    L.append(f"- encode {pf} {q} ({x['codificador']}): PSNR Y {x['psnr_y']:.2f}, SSIM Y {x['ssim_y']:.4f}"
                             + (f", VMAF {x['vmaf']:.2f}" if x.get("vmaf") else "") + f", {x['segundos']} s, {x['mb']} MB")
            if "veredito" in e:
                L.append(f"- veredito do encode {pf}: **{e['veredito']}**")
        L.append("")
    if rel["veredito"]["problemas"]:
        L += ["## Problemas", ""] + [f"- {x}" for x in rel["veredito"]["problemas"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.exit(main())
