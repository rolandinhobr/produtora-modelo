"""Pixel sizes, thumbnails and browser-friendly copies, cached in <board>/.cache/.

Uses Pillow when it is importable, else macOS `sips`. With neither, browser-friendly originals are
served as they are and their sizes are measured by the page.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..util import write_json

BROWSER_OK = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
THUMB_BOX = (960, 1600)        # a board column is at most ~480 css px wide on a big screen, at 2x
VIEW_MAX = 4096                 # long edge of the copy made for formats a browser can't show
VIEW_MAX_BYTES = 40 << 20       # originals above this get a copy too, so the full view opens quickly
CACHE_VERSION = 1
_PREPARE = threading.Lock()  # the server prepares from several request threads

try:
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = None  # museum scans are big; these are the agent's own files
    BACKEND = "pillow"
except Exception:  # pragma: no cover - depends on the machine
    Image = ImageOps = None
    BACKEND = "sips" if sys.platform == "darwin" and shutil.which("sips") else "none"


# ---------------------------------------------------------------------- backends
def _pil_open(src: Path):
    im = Image.open(src)
    w, h = im.size
    if (im.getexif() or {}).get(274) in (5, 6, 7, 8):  # EXIF orientation: rotated 90°
        w, h = h, w
    return im, w, h


def _pil_rgb(im):
    if im.mode in ("I;16", "I;16B", "I;16L", "I"):
        im = im.point(lambda v: v / 256).convert("L")
    alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    return im.convert("RGBA" if alpha else "RGB"), alpha


def _pil_resized(src: Path, box: tuple[int, int], dst_stem: Path) -> tuple[Path, int, int, int, int]:
    im, w, h = _pil_open(src)
    with im:
        im.draft("RGB", box)  # fast reduced-size decode for JPEG
        im = ImageOps.exif_transpose(im)
        im, alpha = _pil_rgb(im)
        im.thumbnail(box, Image.LANCZOS)
        dst = dst_stem.with_suffix(".png" if alpha else ".jpg")
        if alpha:
            im.save(dst, "PNG", optimize=True)
        else:
            im.save(dst, "JPEG", quality=86, progressive=True, optimize=True)
        return dst, w, h, im.width, im.height


def _sips_size(src: Path) -> tuple[int, int] | None:
    out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(src)],
                         capture_output=True, text=True).stdout
    vals = {}
    for line in out.splitlines()[1:]:  # first line is the file path
        k, _, v = line.partition(":")
        if v.strip().isdigit():
            vals[k.strip()] = int(v)
    if "pixelWidth" in vals and "pixelHeight" in vals:
        return vals["pixelWidth"], vals["pixelHeight"]
    return None


def _sips_resized(src: Path, box: tuple[int, int], dst_stem: Path) -> tuple[Path, int, int, int, int]:
    size = _sips_size(src)
    if not size:
        raise RuntimeError(f"sips can't read {src.name}")
    w, h = size
    k = min(1.0, box[0] / w, box[1] / h)
    dst = dst_stem.with_suffix(".jpg")
    subprocess.run(["sips", "-Z", str(max(round(w * k), round(h * k))), "-s", "format", "jpeg",
                    "-s", "formatOptions", "86", str(src), "--out", str(dst)], capture_output=True, check=True)
    tw, th = _sips_size(dst) or (round(w * k), round(h * k))
    return dst, w, h, tw, th


def resized(src: Path, box: tuple[int, int], dst_stem: Path):
    """-> (dst, orig_w, orig_h, w, h). Writes a JPEG (or PNG when the image has transparency)."""
    if BACKEND == "pillow":
        try:
            return _pil_resized(src, box, dst_stem)
        except Exception:
            if not shutil.which("sips"):
                raise
    if BACKEND in ("pillow", "sips"):
        return _sips_resized(src, box, dst_stem)
    raise RuntimeError("no image backend (install Pillow)")


# ---------------------------------------------------------------------- cache
class Cache:
    def __init__(self, board_dir: Path):
        self.dir = board_dir / ".cache"
        self.index_path = self.dir / "index.json"

    def load(self) -> dict:
        try:
            idx = json.loads(self.index_path.read_text(encoding="utf-8"))
            return idx if idx.get("v") == CACHE_VERSION else {"v": CACHE_VERSION, "items": {}}
        except (FileNotFoundError, json.JSONDecodeError):
            return {"v": CACHE_VERSION, "items": {}}

    def _entry(self, item: dict) -> dict:
        src = Path(item["path"])
        st = src.stat()
        entry = {"src": str(src), "mtime": int(st.st_mtime), "bytes": st.st_size}
        if BACKEND == "none":
            entry.update(w=0, h=0, tw=0, th=0, thumb=None, view=None)
            return entry
        (self.dir / "thumbs").mkdir(parents=True, exist_ok=True)
        dst, w, h, tw, th = resized(src, THUMB_BOX, self.dir / "thumbs" / item["id"])
        entry.update(w=w, h=h, tw=tw, th=th, thumb=str(dst.relative_to(self.dir)), view=None)
        if src.suffix.lower() not in BROWSER_OK or st.st_size > VIEW_MAX_BYTES:
            (self.dir / "view").mkdir(parents=True, exist_ok=True)
            vdst, *_ = resized(src, (VIEW_MAX, VIEW_MAX), self.dir / "view" / item["id"])
            entry["view"] = str(vdst.relative_to(self.dir))
        return entry

    def prepare(self, items: list[dict], progress=None) -> dict:
        """Make sure every item has a size and a thumbnail; only changed files are redone."""
        with _PREPARE:
            return self._prepare(items, progress)

    def _prepare(self, items: list[dict], progress=None) -> dict:
        idx = self.load()
        cur = idx["items"]
        todo = []
        for it in items:
            e = cur.get(it["id"])
            try:
                st = Path(it["path"]).stat()
            except FileNotFoundError:
                continue
            if (not e or e.get("src") != it["path"] or e.get("mtime") != int(st.st_mtime)
                    or e.get("bytes") != st.st_size or (e.get("thumb") and not (self.dir / e["thumb"]).exists())):
                todo.append(it)
        if todo:
            done = 0
            with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as pool:
                for it, res in zip(todo, pool.map(self._safe_entry, todo)):
                    done += 1
                    if res is not None:
                        cur[it["id"]] = res
                    if progress:
                        progress(done, len(todo), it["id"], res)
            self.dir.mkdir(parents=True, exist_ok=True)
            write_json(self.index_path, idx, indent=None)
        return cur

    def _safe_entry(self, item):
        try:
            return self._entry(item)
        except Exception as e:  # a broken file must not break the board
            return {"src": item["path"], "error": f"{type(e).__name__}: {e}", "mtime": 0, "bytes": 0}
