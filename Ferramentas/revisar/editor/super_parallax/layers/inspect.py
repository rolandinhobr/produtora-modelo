"""`super-parallax layers`: describe a scene (through the project's adapter, or from a description file), analyse
it, write the sheet, the digest (LAYERS.md) and a Gradient Review context, and optionally open the review."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .. import adapter
from ..upscale import label, lookup
from ..util import write_json, write_text
from .analyze import analyse, load_description
from .sheet import col_name, make_sheet


def _k(px: int) -> str:
    return f"{px / 1e6:.1f}M" if px >= 1e6 else f"{px / 1e3:.0f}k" if px >= 1e3 else str(px)


def cells(bbox, grid) -> str:
    """A layer-fraction bbox as grid cells, e.g. 'B3–F5'."""
    if not bbox or not grid:
        return ""
    gc, gr = grid["cols"], grid["rows"]
    c0, c1 = min(gc - 1, int(bbox[0] * gc)), min(gc - 1, int(max(bbox[0], bbox[2] - 1e-6) * gc))
    r0, r1 = min(gr - 1, int(bbox[1] * gr)), min(gr - 1, int(max(bbox[1], bbox[3] - 1e-6) * gr))
    a, b = f"{col_name(c0)}{r0 + 1}", f"{col_name(c1)}{r1 + 1}"
    return a if a == b else f"{a}–{b}"


def frame_area(bbox) -> str:
    if not bbox:
        return ""
    return f"x {bbox[0] * 100:.0f}–{bbox[2] * 100:.0f}%, y {bbox[1] * 100:.0f}–{bbox[3] * 100:.0f}% of the frame"


def digest(res: dict, out: Path, grids: dict, review_cmd: str) -> str:
    L = res["layers"]
    head = (f"# Layers · {res['scene']} · {len(L)} layers · {res['duration']:g} s ({len(res['times'])} samples) · "
            f"frame {res['frame'][0]}×{res['frame'][1]}")
    lines = [head]
    if res.get("query"):
        lines.append(f"query: `{res['query']}`")
    lines += [f"sheet: `{out / 'sheet.jpg'}`: every layer alone on a grid (columns A…, rows 1…); darker = never on "
              "screen; magenta = fill the camera shows",
              f"for the director: `{review_cmd}` (Gradient Review, one panel per layer)", "",
              "| # | layer | kind | z | size | on screen | fill shown | largest scale |",
              "|---|-------|------|---|------|-----------|------------|---------------|"]
    others = [r for r in L if r["kind"] not in ("image", "draw") or r["screen"]]
    for r in L:
        if r in others:
            continue
        kind = ("drawn by code" if r["kind"] == "draw" else "object" if r.get("role") == "object" else "painted")
        if r.get("animated"):
            kind += ", moves"
        if r.get("masked"):
            kind += ", CSS mask"
        up = lookup(r.get("src"))
        if up:
            kind += f", {label(up)}"
        size = f"{r['size'][0]}×{r['size'][1]}" if r.get("size") else "–"
        if r.get("analysed"):
            on = f"{r['seen_frac'] * 100:.0f}%" if r["seen_frac"] >= 0.01 else f"{r['seen_frac'] * 100:.2f}%"
            fill = "–" if r.get("role") != "plate" or r.get("masked") else (
                f"{_k(r['fill_on_px'])} px ({cells(r['fill_on_bbox'], grids.get(r['name']))})" if r.get("fill_on_px") else "0")
            sc = scale_text(r, res)
        else:
            on, fill, sc = "–", "–", scale_text(r, res) if r.get("max_scale_t") is not None else "–"
        z = f"{r['z']:g}" if isinstance(r.get("z"), (int, float)) else "–"
        lines.append(f"| {r['i'] + 1} | {r['name']} | {kind} | {z} | {size} | {on} | {fill} | {sc} |")
    if others:
        n_html = sum(1 for r in others if r["kind"] == "html" and not r["screen"])
        n_scr = sum(1 for r in others if r["screen"])
        bits = ([f"{n_html} markup layer{'s' if n_html > 1 else ''} (opaque ones count as cover)"] if n_html else []) + \
               ([f"{n_scr} on the screen itself (titles, overlays, effects)"] if n_scr else [])
        lines.append(f"\nalso in the scene, not analysed: {' · '.join(bits)}")
    look = []
    for w in res["warnings"]:
        if w["kind"] == "unseen":
            why = ("the layers in front cover it for the whole shot, so the depth it was cut for is lost. Merge it into "
                   "a neighbour or re-cut." if w.get("role") == "plate" else
                   "it is hidden or outside the frame for the whole shot: drop it, or put it where it shows.")
            look.append(f"- **{w['layer']} is almost never on screen** ({w['frac'] * 100:.2f}%, ~{_k(w['px'])} px): {why}")
        elif w["kind"] == "hole":
            when = f"{w['t0']:g} s" if w["t0"] == w["t1"] else f"{w['t0']:g}–{w['t1']:g} s"
            bg = res.get("background")
            look.append(f"- **hole at {when}**: up to {w['frac'] * 100:.1f}% of the frame has no layer "
                        f"({frame_area(w['bbox'])}, worst at {w['worst_t']:g} s): the background"
                        f"{f' ({bg})' if bg else ''} shows. Fine if that's the intended backdrop.")
        elif w["kind"] == "doubled":
            look.append(f"- **doubled: {w['back']} repeats {w['front']}** at the first frame over {w['frac'] * 100:.1f}% of "
                        f"the frame ({frame_area(w['bbox'])}), and the camera later shows that copy: it will slide out "
                        f"from under {w['front']} as a ghost. Cut it out of {w['back']} (or fill it).")
        elif w["kind"] == "upscaled":
            out = res.get("out_scale", 1)
            where = f"{w['scale_out']:.2f}× in the delivered {res['frame'][0] * out:g}-wide picture" if out != 1 else \
                f"{w['scale_out']:.2f}×"
            look.append(f"- **upscaled: {w['layer']}** is drawn at up to {where}, at {w['t']:g} s: soft. Find a bigger "
                        "file, or tell the director (see “Every image must hold 4K” in the skill).")
    fills = [r for r in L if r.get("fill_on_px")]
    if fills:
        look.append("- fill the camera shows (magenta on the sheet; check it looks painted): " + "; ".join(
            f"{r['name']} {_k(r['fill_on_px'])} px at {cells(r['fill_on_bbox'], grids.get(r['name']))}" for r in fills))
    na = [r["name"] for r in L if not r.get("analysed") and r["kind"] == "draw"]
    if na:
        look.append(f"- not mapped: {', '.join(na)} (drawn by code: they count as cover for the layers behind, "
                    "nothing else)")
    blind = [r["name"] for r in L if r["kind"] == "draw" and r.get("size") and r.get("max_scale_t") is None]
    if blind:
        look.append(f"- resolution unknown: {', '.join(blind)} (drawn by code from an image, but its draw doesn't return "
                    "`{affine}`, so where the image lands isn't known)")
    lines += ["", "## Look at", *(look or ["- nothing: no holes, no doubled content, nothing upscaled"]), "",
              "Grid cells name places on the sheet. A Gradient Review mark comes back in its panel's fractions: "
              "multiply by the layer's size for pixels."]
    return "\n".join(lines) + "\n"


def scale_text(r: dict, res: dict) -> str:
    out = res.get("out_scale", 1)
    return f"{r['max_scale']:.2f}× at {r['max_scale_t']:g} s" + (
        f" ({r['max_scale_out']:.2f}× at {res['frame'][0] * out:g} wide)" if out != 1 else "")


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:60]


def run(scene: str, query: str = "", samples: int = 25, desc_file: str | None = None, out_dir: str | None = None,
        project: str | None = None, deliver: int | None = None) -> tuple[Path, str, Path]:
    """-> (output folder, digest text, review command). deliver: the delivered picture's width (default: the project's
    "deliver", else 3840: 4K)"""
    cfg = {}
    if desc_file or scene.endswith(".json"):
        dpath = Path(desc_file or scene).expanduser().resolve()
        desc = load_description(dpath)
        base = dpath.parent
        out = Path(out_dir).expanduser().resolve() if out_dir else dpath.parent / (dpath.stem + ".layers")
    else:
        root, cfg = adapter.project(project)
        out = (Path(out_dir).expanduser().resolve() if out_dir else
               root / ".superparallax" / "layers" / (scene + (f"__{slug(query)}" if query else "")))
        out.mkdir(parents=True, exist_ok=True)
        dpath = out / "scene.json"
        adapter.run(root, cfg, "describe", scene=scene, query=query, samples=samples, out=dpath)
        desc = load_description(dpath)
        base = root
    out.mkdir(parents=True, exist_ok=True)
    res = analyse(desc, base, out_scale=(deliver or adapter.deliver(cfg)[0]) / desc.get("frame", [1920, 1080])[0])
    ctx = make_sheet(res, out / "sheet.jpg")
    grids = ctx.pop("grids")
    write_json(out / "context.json", ctx)
    title = f"Layers · {res['scene']}" + (f" · {query}" if query else "")
    review = f"gradient-review open {out / 'sheet.jpg'} --title \"{title}\" --context {out / 'context.json'}"
    text = digest(res, out, grids, review)
    write_text(out / "LAYERS.md", text)
    write_json(out / "layers.json", {k: v for k, v in res.items() if not k.startswith("_")} | {"grids": grids})
    return out, text, out / "sheet.jpg"


def open_review(out: Path, title: str, no_browser: bool = False) -> str:
    gr = shutil.which("gradient-review")
    if not gr:
        return "(gradient-review is not installed; open the sheet yourself)"
    args = [gr, "open", str(out / "sheet.jpg"), "--title", title, "--context", str(out / "context.json")]
    if no_browser:
        args.append("--no-browser")
    res = subprocess.run(args, capture_output=True, text=True)
    return (res.stdout or res.stderr).strip()
