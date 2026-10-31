"""A careful AI upscale of a layer, for when no bigger file exists (see "Every image must hold 4K" in the skill).

It runs Upscayl's engine (`upscayl-bin`, an open-source Real-ESRGAN build: https://github.com/upscayl/upscayl-ncnn) with
a 4× model, then scales the result to the width asked for. Transparent layers keep their alpha: the colours are bled
out under the transparent parts first (so the model sees no hard edge against black), and the alpha is resized
smoothly. Which model is faithful depends on the material; compare them on a crop before choosing:

- `high-fidelity-4x`: paintings (keeps brushwork, no invented outlines);
- `remacri-4x`: photographic or generated images, and etchings (natural texture);
- `ultrasharp-4x`: crisp, but invents outlines and texture; rarely right for art.

Where it looks: $SUPER_PARALLAX_UPSCALER (the binary), else `upscayl-bin` on the PATH; models in
$SUPER_PARALLAX_UPSCALE_MODELS, else a `models` folder beside the binary's own folder (bin/../models).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from .adapter import gentle
from .guard import Slots, capacity

MODELS = ("high-fidelity-4x", "remacri-4x", "ultrasharp-4x")


class UpscaleError(SystemExit):
    pass


def engine() -> tuple[str, Path]:
    exe = os.environ.get("SUPER_PARALLAX_UPSCALER") or shutil.which("upscayl-bin")
    if not exe or not Path(exe).exists():
        raise UpscaleError("super-parallax: upscaling needs Upscayl's engine, `upscayl-bin` "
                           "(https://github.com/upscayl/upscayl-ncnn/releases), on the PATH or in "
                           "$SUPER_PARALLAX_UPSCALER, with its models (https://github.com/upscayl/upscayl, "
                           "resources/models) in a `models` folder beside its own folder")
    real = Path(exe).resolve()
    env = os.environ.get("SUPER_PARALLAX_UPSCALE_MODELS")
    models = Path(env) if env else next((p for p in (real.parent.parent / "models", real.parent / "models")
                                         if p.is_dir()), real.parent.parent / "models")
    return str(real), models


def bleed(im: Image.Image) -> Image.Image:
    """the RGBA image with its colours spread under its transparent parts (push-pull), fully opaque"""
    levels = [im]
    while max(levels[-1].size) > 1:                      # down to one pixel: the average colour, under everything
        w, h = levels[-1].size
        levels.append(levels[-1].convert("RGBa").resize((max(1, w // 2), max(1, h // 2)), Image.Resampling.BOX)
                      .convert("RGBA"))
    fill = levels[-1].copy()
    fill.putalpha(255)
    for lv in reversed(levels[:-1]):
        fill = fill.resize(lv.size, Image.Resampling.BILINEAR)
        fill.alpha_composite(lv)
        fill.putalpha(255)
    return fill


def upscale(src: Path | str, dst: Path | str, width: int, model: str = "high-fidelity-4x", work: Path | None = None,
            log=print) -> tuple[int, int]:
    """src → dst at `width` px wide (any height by the aspect). Returns the new size."""
    exe, models = engine()
    if not (models / f"{model}.param").exists():
        have = sorted(p.stem for p in models.glob("*.param"))
        raise UpscaleError(f"super-parallax: no model {model!r} in {models} (there: {', '.join(have) or 'none'})")
    src, dst = Path(src), Path(dst)
    im = Image.open(src)
    im.load()
    alpha = im.convert("RGBA").getchannel("A") if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info else None
    if alpha is not None and alpha.getextrema()[0] == 255:
        alpha = None
    rgb = bleed(im.convert("RGBA")).convert("RGB") if alpha is not None else im.convert("RGB")
    W, H = rgb.size
    size = (int(width), max(1, round(H * width / W)))
    if size[0] > 4 * W:
        raise UpscaleError(f"super-parallax: {src.name} is {W} px wide; a 4× model reaches {4 * W}, not {size[0]}")
    work = Path(work) if work else dst.parent
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work, prefix=".upscale-") as tmp:
        a, b = Path(tmp) / "in.png", Path(tmp) / "out.png"
        rgb.save(a)
        log(f"  {src.name}: {W}×{H} → {size[0]}×{size[1]} ({size[0] / W:.2f}×, {model})")
        # the GPU is the model's whole working space: every render slot, at low priority
        with Slots(capacity(), f"upscale {src.name}", log=log):
            r = subprocess.run([exe, "-i", str(a), "-o", str(b), "-m", str(models), "-n", model, "-s", "4"],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, preexec_fn=gentle)
        if r.returncode or not b.exists():
            raise UpscaleError(f"super-parallax: the upscale failed: {(r.stderr or r.stdout).strip()[-600:]}")
        out = Image.open(b).convert("RGB").resize(size, Image.Resampling.LANCZOS)
    if alpha is not None:
        out = out.convert("RGBA")
        out.putalpha(alpha.resize(size, Image.Resampling.BICUBIC))
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, **({"quality": 90, "method": 5} if dst.suffix.lower() == ".webp" else {}))
    record(dst, src, (W, H), size, model)
    return size


REGISTRY = "upscaled.json"


def record(dst: Path | str, src: Path | str, src_size, size, model: str) -> None:
    """note the upscale in upscaled.json beside it (by name without extension, so its .png and .webp share it), so
    the resolution check, the layer inspector and the export can say that the image is one"""
    import datetime
    import json
    from . import __version__
    dst = Path(dst)
    reg = dst.parent / REGISTRY
    try:
        data = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    try:                                      # where it came from, relative to it when that's nearby
        frm = os.path.relpath(Path(src).resolve(), dst.parent.resolve())
    except ValueError:
        frm = str(src)
    data[dst.stem] = {"from": frm, "from_size": list(src_size), "size": list(size), "model": model,
                      "factor": round(size[0] / src_size[0], 2),
                      "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                      "tool": f"super-parallax {__version__}"}
    reg.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def lookup(path: Path | str | None) -> dict | None:
    """the upscale this image is, if it is one"""
    import json
    if not path:
        return None
    path = Path(path)
    try:
        return json.loads((path.parent / REGISTRY).read_text(encoding="utf-8")).get(path.stem)
    except (OSError, ValueError):
        return None


def label(info: dict) -> str:
    return f"AI upscale ×{info['factor']:g} ({info['model']})"
