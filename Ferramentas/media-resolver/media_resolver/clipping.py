import json
import math
from pathlib import Path
import shutil
import subprocess
from fractions import Fraction
from .util import ResolverError, seconds


def executable(name):
    path = shutil.which(name)
    if not path:
        for base in ("/opt/homebrew/bin", "/usr/local/bin"):
            if (Path(base) / name).exists():
                path = str(Path(base) / name)
                break
    if not path:
        raise ResolverError("Ferramenta de vídeo ausente: " + name)
    return path


def run(args, timeout=7200):
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise ResolverError("Processamento de vídeo indisponível ou excedeu o tempo limite.") from None
    if p.returncode:
        # Never echo ffmpeg stderr: an input may embed metadata containing credentials.
        raise ResolverError("A ferramenta de vídeo rejeitou a mídia/operação; nenhum clipe final foi publicado.")
    return p.stdout


def probe(path):
    with open(path, "rb") as f:
        head = f.read(1024)
    # Reject manifests/concat scripts before invoking a demuxer. Inputs must be
    # self-contained containers and may not direct ffmpeg to other local files.
    container = (head.startswith(b"\x1aE\xdf\xa3") or head[4:8] in
                 (b"ftyp", b"moov", b"mdat", b"wide", b"free") or
                 (head.startswith(b"RIFF") and head[8:12] == b"AVI ") or
                 (len(head) > 376 and head[0] == head[188] == head[376] == 0x47) or
                 (len(head) > 388 and head[4] == head[196] == head[388] == 0x47))
    if not container:
        raise ResolverError("Arquivo não é um contêiner de vídeo independente aceito (MP4/MOV/MKV/AVI/TS).")
    data = json.loads(run([executable("ffprobe"), "-v", "error", "-protocol_whitelist", "file,pipe",
                          "-show_format", "-show_streams", "-of", "json", str(path)], timeout=120))
    videos = [s for s in data.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
    if not videos:
        raise ResolverError("Arquivo adquirido não contém vídeo.")
    v = videos[0]
    duration = float(data.get("format", {}).get("duration", v.get("duration", 0)))
    if not math.isfinite(duration) or duration <= 0:
        raise ResolverError("Duração da mídia inválida.")
    audio = [{k: s.get(k) for k in ("index", "codec_name", "sample_rate", "channels", "channel_layout")}
             | {"language": s.get("tags", {}).get("language")}
             for s in data["streams"] if s.get("codec_type") == "audio"]
    return {"duration": duration, "video": {k: v.get(k) for k in
            ("index", "codec_name", "width", "height", "pix_fmt", "avg_frame_rate", "r_frame_rate", "color_space", "color_transfer", "color_primaries")}, "audio": audio}


def extract(source, target, info, start, end, before=2, after=2, preset="prores", fps=None, audio_track=0):
    start, end, before, after = map(seconds, (start, end, before, after))
    if end <= start or end > info["duration"] + 0.05 or start >= info["duration"]:
        raise ResolverError("Intervalo solicitado excede a mídia ou termina antes do início.")
    if preset not in ("prores", "dnxhr", "h264"):
        raise ResolverError("Preset deve ser prores, dnxhr ou h264.")
    if type(audio_track) is not int or audio_track < 0 or (info["audio"] and audio_track >= len(info["audio"])):
        raise ResolverError("Faixa de áudio inválida.")
    actual_start, actual_end = max(0, start-before), min(info["duration"], end+after)
    try:
        rate = Fraction(str(fps or info["video"].get("avg_frame_rate") or "24"))
        if not 1 <= float(rate) <= 240:
            raise ValueError()
    except (ValueError, ZeroDivisionError):
        raise ResolverError("FPS inválido; informe --fps, por exemplo 24000/1001.") from None
    # MOV preserves source color metadata; HDR is not silently interpreted as SDR.
    filters = ["scale=trunc(iw/2)*2:trunc(ih/2)*2", "fps=%s" % rate]
    args = [executable("ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
            "-protocol_whitelist", "file,pipe", "-ss", str(actual_start), "-i", str(source),
            "-t", str(actual_end-actual_start), "-map", "0:%s" % info["video"]["index"]]
    if info["audio"]:
        args += ["-map", "0:a:%d" % audio_track]
    args += ["-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn", "-vf", ",".join(filters)]
    if preset == "prores":
        args += ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", "-vendor", "apl0", "-c:a", "pcm_s24le"]
    elif preset == "dnxhr":
        args += ["-c:v", "dnxhd", "-profile:v", "dnxhr_hqx", "-pix_fmt", "yuv422p10le", "-c:a", "pcm_s24le"]
    else:
        args += ["-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k"]
    for key, option in [("color_primaries", "-color_primaries"), ("color_transfer", "-color_trc"), ("color_space", "-colorspace")]:
        if info["video"].get(key) not in (None, "unknown", "unspecified"):
            args += [option, str(info["video"][key])]
    args += ["-ar", "48000", "-movflags", "+faststart", str(target)]
    # Conservative upper-bound estimate avoids starting huge editorial renders on a full disk.
    estimated = max(64*1024*1024, int(info["video"]["width"] * info["video"]["height"] * float(rate) * (actual_end-actual_start)))
    if shutil.disk_usage(target.parent).free < estimated + 512*1024*1024:
        raise ResolverError("Espaço insuficiente para renderizar o clipe com segurança.")
    run(args)
    output = probe(target)
    tolerance = max(0.12, 2/float(rate))
    if abs(output["duration"] - (actual_end-actual_start)) > tolerance:
        raise ResolverError("Duração do clipe gerado não corresponde ao intervalo solicitado.")
    if bool(output["audio"]) != bool(info["audio"]):
        raise ResolverError("A validação de áudio do clipe falhou.")
    return {"requested_start": start, "requested_end": end,
            "margin_before": before, "margin_after": after,
            "actual_start": actual_start, "actual_end": actual_end,
            "requested_in_clip": start-actual_start, "requested_out_clip": end-actual_start,
            "fps": str(rate), "preset": preset, "audio_track": audio_track,
            "color_policy": "preserve_source_metadata", "probe": output}
