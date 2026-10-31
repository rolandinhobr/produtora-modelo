"""Encoder da entrega pelo veredito do /gpu (Ferramentas/gpu/GPU.md, "Como a Ponte decide"): GPU onde o validador da
máquina mediu que o encoder de hardware não perde qualidade de forma notável, CPU onde mediu perda, e CPU com aviso
enquanto a máquina não tiver veredito para aquele perfil (troca medida). O mesmo formato que o textura_gpu.py lê:
{"codificador": {"previa": "gpu", "master": "gpu", "master-hevc": "cpu", ...}}.

- Mac: GPU = AVAssetWriter (VideoToolbox), dentro do motor; CPU = libx264/libx265/prores_ks num ffmpeg que recebe o
  quadro pronto por um pipe.
- PC: GPU = NVENC (PyNvVideoCodec) dentro do motor, ou prores_ks_vulkan pelo ffmpeg; CPU = o mesmo ffmpeg de software.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from comum import RAIZ

PERFIS_GPU = ("previa", "master", "master-hevc", "prores")
PRORES = {"prores422": "2", "prores422hq": "3", "prores4444": "4"}


def arquivo_veredito(maquina: str) -> Path:
    """Onde o validador do /gpu grava o veredito desta máquina (GPU_FERRAMENTAS sobrepõe)."""
    if os.environ.get("GPU_FERRAMENTAS"):
        return Path(os.environ["GPU_FERRAMENTAS"]) / "veredito.json"
    if maquina == "pc" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "Ponte" / "gpu" / "veredito.json"
    return RAIZ / ".ferramentas" / "gpu" / "veredito.json"


def perfil(codec: str, W: int, H: int) -> str:
    """O perfil do /gpu que corresponde à entrega: H.264 até 1080p é prévia, acima é master; HEVC é master-hevc."""
    if codec in PRORES:
        return "prores"
    if codec.startswith("hevc"):
        return "master-hevc"
    return "previa" if max(W, H) <= 1920 else "master"


def escolher(codec: str, W: int, H: int, fps: list[int], bitrate: int, cor: str, maquina: str,
             pedido: str = "auto") -> tuple[dict, str]:
    """(o que vai no plano, nota para o relatório). No plano: encoder, via ("nativo" ou "ff") e, na via ff, o comando
    do ffmpeg que recebe o quadro cru pela entrada padrão ("{saida}" é trocado pelo arquivo de cada parte)."""
    pf = perfil(codec, W, H)
    arq = arquivo_veredito(maquina)
    try:
        ver = json.loads(arq.read_text(encoding="utf-8")).get("codificador", {})
    except (OSError, ValueError):
        ver = {}
    if pedido in ("gpu", "cpu"):
        quem, motivo = pedido, "pedido no comando (--encoder)"
    elif pf in ver:
        quem, motivo = ver[pf], f"veredito do /gpu para {pf} nesta máquina"
    else:
        quem, motivo = "cpu", (f"sem veredito do /gpu para {pf} nesta máquina ({arq}); CPU até o validador medir "
                               "(Ferramentas/gpu/GPU.md, troca medida)")
    if quem == "gpu" and not (maquina == "pc" and codec == "prores4444"):
        if maquina == "mac":
            nome = {"h264": "h264_videotoolbox", "hevc": "hevc_videotoolbox", "hevc10": "hevc_videotoolbox"}.get(
                codec, "prores_videotoolbox")
            return {"encoder": nome, "via": "nativo"}, f"encode {nome} (GPU): {motivo}"
        if codec in PRORES:
            cmd = _ff(codec, W, H, fps, bitrate, cor, maquina, "prores_ks_vulkan")
            return {"encoder": "prores_ks_vulkan", "via": "ff", "ff": cmd}, f"encode prores_ks_vulkan (GPU): {motivo}"
        nome = "hevc_nvenc" if codec.startswith("hevc") else "h264_nvenc"
        return {"encoder": nome, "via": "nativo"}, f"encode {nome} (GPU): {motivo}"
    if quem == "gpu":
        motivo += "; ProRes 4444 fica no prores_ks (na GPU do PC é mais lento, GPU.md)"
    nome = "prores_ks" if codec in PRORES else ("libx265" if codec.startswith("hevc") else "libx264")
    cmd = _ff(codec, W, H, fps, bitrate, cor, maquina, nome)
    return {"encoder": nome, "via": "ff", "ff": cmd}, f"⚠️ encode {nome} (CPU): {motivo}"


def _ff(codec, W, H, fps, bitrate, cor, maquina, nome) -> list[str]:
    # o quadro cru que o motor entrega: no Mac, o buffer do CoreVideo; no PC, planos separados
    if maquina == "mac":
        pf_in = {"h264": "nv12", "hevc": "nv12", "hevc10": "p010le", "prores4444": "ayuv64le"}.get(codec, "p210le")
    else:
        pf_in = {"h264": "yuv420p", "hevc": "yuv420p", "hevc10": "yuv420p10le", "prores4444": "yuv444p10le"}.get(
            codec, "yuv422p10le")
    prim, trc, mat = {"rec2020-pq": ("bt2020", "smpte2084", "bt2020nc"),
                      "rec2020-hlg": ("bt2020", "arib-std-b67", "bt2020nc")}.get(cor, ("bt709", "bt709", "bt709"))
    cmd = ["ffmpeg", "-v", "error", "-y", "-nostdin"]
    if nome == "prores_ks_vulkan":
        cmd += ["-init_hw_device", "vulkan=vk", "-filter_hw_device", "vk"]
    # a etiqueta de cor vai na ENTRADA: só na saída, o ffmpeg 9 toma a entrada crua por BT.601 e converte a matriz no
    # meio (medido: Y errando 13,7 códigos de 10 bits em média); na entrada, nada é convertido e a saída sai etiquetada
    cmd += ["-f", "rawvideo", "-pix_fmt", pf_in, "-s", f"{W}x{H}", "-framerate", f"{fps[0]}/{fps[1]}",
            "-color_primaries", prim, "-color_trc", trc, "-colorspace", mat, "-color_range", "tv", "-i", "-"]
    b = max(bitrate, 1)
    if nome == "libx264":
        cmd += ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p", "-b:v", str(b),
                "-maxrate", str(int(b * 1.5)), "-bufsize", str(b * 2)]
    elif nome == "libx265":
        dez = codec == "hevc10"
        cmd += ["-c:v", "libx265", "-preset", "medium", "-pix_fmt", "yuv420p10le" if dez else "yuv420p",
                "-b:v", str(b), "-tag:v", "hvc1", "-x265-params",
                f"log-level=error:vbv-maxrate={int(b * 1.5) // 1000}:vbv-bufsize={b * 2 // 1000}"]
        if dez:
            cmd += ["-profile:v", "main10"]
    elif nome == "prores_ks_vulkan":
        cmd += ["-vf", "format=yuv422p10le,hwupload", "-c:v", "prores_ks_vulkan", "-profile:v", PRORES[codec]]
    else:
        cmd += ["-c:v", "prores_ks", "-profile:v", PRORES[codec], "-vendor", "apl0",
                "-pix_fmt", "yuv444p10le" if codec == "prores4444" else "yuv422p10le"]
    cmd += ["-an", "{saida}"]
    if sys.platform == "win32":
        cmd[0] = "ffmpeg.exe"
    return cmd
