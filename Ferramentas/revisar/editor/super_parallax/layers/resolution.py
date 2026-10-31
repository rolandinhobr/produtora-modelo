"""The resolution check of a whole cut: every image layer of every shot, at its largest on screen, against the
delivered picture (4K unless the project's "deliver" says otherwise).

For each shot of the timeline's picture tracks (with the cut's own scene query), the layer inspector runs; each image
layer's largest scale is then read in delivered pixels:

- **below HD**: drawn larger than its own pixels even in a 1920-wide picture. Soft in every version: fix it now.
- **HD only**: holds 1080p, soft at the delivered size. Fix it before delivery.
- **holds**: drawn at its own pixels or smaller.
- **blurred**: the scene blurs it (a CSS blur of at least one of its own pixels), so its resolution doesn't show.

A file used in several shots is listed once, at its worst. The scene is sampled over its whole duration, so a shot
the cut uses only part of may be judged by a moment it doesn't show (the time is given: check it).
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import adapter
from ..util import write_json, write_text
from . import inspect
from ..upscale import label, lookup

HD = 1920
TOL = 1.02        # up to 2% over is invisible: it counts as holding


def tier(hd: float, out: float, blur_px: float = 0) -> str:
    if out > TOL and blur_px >= 1:
        return "blurred"
    return "below HD" if hd > TOL else "HD only" if out > TOL else "holds"


def run(timeline: str | None = None, samples: int = 25, deliver: int | None = None, project: str | None = None,
        log=print) -> tuple[Path, str, list[dict]]:
    root, cfg = adapter.project(project)
    tl_path = Path(timeline).resolve() if timeline else root / cfg.get("timeline", "")
    if not tl_path.is_file():
        raise SystemExit(f"super-parallax: no timeline (give one, or set \"timeline\" in {root / adapter.CONFIG})")
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    deliver = deliver or adapter.deliver(cfg)[0]
    shots = [c for tr in tl.get("tracks", []) if tr.get("kind") == "picture" for c in tr.get("clips", [])
             if c.get("scene") and not c.get("disabled")]
    worst: dict[str, dict] = {}
    seen = set()
    for c in shots:
        key = (c["scene"], c.get("query") or "")
        if key in seen:
            continue
        seen.add(key)
        log(f"  {c['scene']}" + (f" ?{key[1]}" if key[1] else ""))
        out, _, _ = inspect.run(c["scene"], key[1], samples, project=str(root), deliver=deliver)
        res = json.loads((out / "layers.json").read_text(encoding="utf-8"))
        fw = res["frame"][0]
        for r in res["layers"]:
            if r.get("max_scale_t") is None or not r.get("size") or r.get("seen_frac", 1) == 0:
                continue
            row = {"layer": r["name"], "src": r.get("src"), "size": r["size"], "kind": r["kind"],
                   "on_screen": r.get("seen_frac"), "t": r["max_scale_t"], "shot": c.get("label") or c["scene"],
                   "scene": c["scene"], "query": key[1], "hd": round(r["max_scale"] * HD / fw, 3),
                   "out": round(r["max_scale"] * deliver / fw, 3)}
            if r.get("blur_px"):
                row["blur_px"] = r["blur_px"]
            row["tier"] = tier(row["hd"], row["out"], row.get("blur_px", 0))
            up = lookup(r.get("src"))
            if up:
                row["upscaled"] = {"model": up["model"], "factor": up["factor"], "from_size": up["from_size"]}
            row["need_hd"] = round(r["size"][0] * row["hd"]) if row["hd"] > TOL else None
            row["need_out"] = round(r["size"][0] * row["out"])
            k = row["src"] or f"{c['scene']}:{r['name']}"
            rank = lambda x: (x["tier"] != "blurred", x["out"])     # a blurred use never hides a sharp one
            if k in worst:
                worst[k]["shots"].append(row["shot"])
                if rank(row) <= rank(worst[k]):
                    continue
                row["shots"] = worst[k]["shots"]
            else:
                row["shots"] = [row["shot"]]
            worst[k] = row
    rows = sorted(worst.values(), key=lambda r: (r["tier"] == "blurred", -r["out"]))
    folder = root / ".superparallax" / "resolution"
    folder.mkdir(parents=True, exist_ok=True)
    text = digest(rows, tl.get("title") or tl_path.stem, deliver, len(seen))
    write_text(folder / "RESOLUTION.md", text)
    write_json(folder / "resolution.json", {"timeline": str(tl_path), "deliver": deliver, "layers": rows})
    return folder, text, rows


def digest(rows: list[dict], title: str, deliver: int, n_shots: int) -> str:
    def line(r):
        on = r["on_screen"]
        on = "–" if on is None else f"{on * 100:.0f}%" if on >= 0.01 else f"{on * 100:.2f}%"
        need = f"{r['need_hd']} for HD, " if r.get("need_hd") else ""
        name = r["layer"] + (f" · {label(r['upscaled'])}" if r.get("upscaled") else "")
        return (f"| {name} | {', '.join(dict.fromkeys(r['shots']))} | {r['size'][0]}×{r['size'][1]} | {on} | "
                f"{r['hd']:.2f}× | {r['out']:.2f}× at {r['t']:g} s | {need}{r['need_out']} for {deliver} |")
    counts = {t: sum(r["tier"] == t for r in rows) for t in ("below HD", "HD only", "holds", "blurred")}
    out = [f"# Resolution · {title} · {n_shots} shots · {len(rows)} image layers on screen · delivered {deliver} wide",
           f"below HD {counts['below HD']} · HD only {counts['HD only']} · holds {counts['holds']} · "
           f"blurred by the scene {counts['blurred']} · AI upscales {sum(1 for r in rows if r.get('upscaled'))}",
           "Scale = how much larger than its own pixels a layer is drawn, at its largest (1.00× = pixel for pixel). "
           "Width needed = the layer's width in pixels for it to hold.", ""]
    head = ["| layer | shots | pixels | on screen | at 1920 | at delivery | width needed |",
            "|---|---|---|---|---|---|---|"]
    for t, why in (("below HD", "soft even in a 1080p picture: fix now"),
                   ("HD only", f"holds 1080p, soft at {deliver}: fix before delivery")):
        sel = [r for r in rows if r["tier"] == t]
        if sel:
            out += [f"## {t} ({len(sel)}): {why}", "", *head, *map(line, sel), ""]
    ok = [r["layer"] for r in rows if r["tier"] == "holds"]
    if ok:
        out += [f"## holds ({len(ok)})", ", ".join(ok), ""]
    ups = [r for r in rows if r.get("upscaled")]
    if ups:
        out += [f"## AI upscales ({len(ups)}): no bigger file exists; say so to the director, and check them for "
                "invented detail", ", ".join(f"{r['layer']} ({', '.join(dict.fromkeys(r['shots']))}, "
                                             f"×{r['upscaled']['factor']:g} {r['upscaled']['model']})" for r in ups), ""]
    bl = [r for r in rows if r["tier"] == "blurred"]
    if bl:
        out += [f"## blurred by the scene ({len(bl)}): softer than any upscale, so their pixels don't show",
                ", ".join(f"{r['layer']} ({r['out']:.2f}×, blur {r['blur_px']:g} px of its own)" for r in bl), ""]
    return "\n".join(out)
