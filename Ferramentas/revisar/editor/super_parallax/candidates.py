"""Candidates: render a scene's variants at the camera's real framing (plus close-ups), side by side for a pick.

The director's rule: "first we fix it, then we render". Before any video, show a few genuinely different fixes as
stills, at the size the audience will see them and close up, and let the director choose one.

    super-parallax candidates SCENE --t 8 --vary haze=0,0.1,0.2 [--query soft=0.8] [--crop 0.3,0.1,0.7,0.5]
    super-parallax candidates SCENE --t 8 --variant "now=" --variant "mirrored=balloon=flip" …

Stills come from the project's `still` command (superparallax.json); the grid and the pick come from Gradient
Review's `compare`, whose answer buttons are the variant labels.
"""
from __future__ import annotations

import datetime
import itertools
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from . import adapter
from .util import write_json

MAX = 12


def merge_query(base: str, extra: str) -> str:
    """base, then extra's keys on top; a key given empty in extra (e.g. "haze=") is removed: the scene's default."""
    q = dict(parse_qsl(base or "", keep_blank_values=True))
    for k, v in parse_qsl(extra or "", keep_blank_values=True):
        if v == "":
            q.pop(k, None)
        else:
            q[k] = v
    return urlencode(q, safe=",.:/")


def variants_from(vary: list[str], named: list[str], base: str, labels: list[str] | None) -> list[dict]:
    out = []
    for spec in named or []:
        label, _, q = spec.partition("=")
        if not label:
            raise SystemExit(f"super-parallax: --variant wants LABEL=QUERY, got {spec!r}")
        out.append({"label": label.strip(), "change": q, "query": merge_query(base, q)})
    if vary:
        axes = []
        for v in vary:
            key, _, values = v.partition("=")
            if not key or not _:
                raise SystemExit(f"super-parallax: --vary wants KEY=a,b,c, got {v!r}")
            axes.append([(key, x) for x in values.split(",")])
        for combo in itertools.product(*axes):
            change = "&".join(f"{k}={x}" for k, x in combo)
            out.append({"label": None, "change": change, "query": merge_query(base, change)})
    if not out:
        raise SystemExit("super-parallax: nothing to compare: give --vary KEY=a,b,c or --variant LABEL=QUERY (twice or more)")
    if len(out) > MAX:
        raise SystemExit(f"super-parallax: {len(out)} variants; keep it to {MAX} or fewer (the director picks one)")
    if labels:
        if len(labels) != len(out):
            raise SystemExit(f"super-parallax: {len(out)} variants but {len(labels)} labels")
        for v, lab in zip(out, labels):
            v["label"] = lab
    for i, v in enumerate(out):
        v["label"] = v["label"] or chr(65 + i)
    return out


def parse_crop(s: str | None):
    if not s:
        return None
    v = [float(x) for x in s.split(",")]
    if len(v) != 4 or not (0 <= v[0] < v[2] <= 1 and 0 <= v[1] < v[3] <= 1):
        raise SystemExit("super-parallax: --crop wants x0,y0,x1,y1 as fractions of the frame (0..1)")
    return v


def run(scene: str, times: list[float], vary: list[str], named: list[str], base: str = "", crop: str | None = None,
        labels: list[str] | None = None, ask: str | None = None, out_dir: str | None = None,
        project: str | None = None, review: bool = True, no_browser: bool = False, cols: int | None = None,
        jobs: int = 2) -> dict:
    root, cfg = adapter.project(project)
    vs = variants_from(vary, named, base, labels)
    box = parse_crop(crop)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(out_dir).expanduser().resolve() if out_dir else root / ".superparallax" / "candidates" / f"{scene}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    tlist = ",".join(f"{t:g}" for t in times)

    def render(v):
        d = out / v["label"].replace("/", "_")
        d.mkdir(exist_ok=True)
        lines = adapter.run(root, cfg, "still", scene=scene, t=tlist, query=v["query"], outdir=d)
        # the command prints the images it wrote (other chatter is fine): one per time, in order
        paths = [Path(x) if Path(x).is_absolute() else root / x for x in lines]
        files = [f for f in paths if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and f.exists()][-len(times):]
        if len(files) != len(times):
            raise SystemExit(f"super-parallax: the still command printed {len(files)} image path(s) for {len(times)} "
                             f"time(s):\n  " + "\n  ".join(lines[-6:]))
        return files

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        for v, files in zip(vs, ex.map(render, vs)):
            v["stills"] = [str(f) for f in files]

    cells, cell_labels, meanings = [], [], []
    for v in vs:
        for t, f in zip(times, v["stills"]):
            at = f" · {t:g} s" if len(times) > 1 else ""
            cells.append(f)
            cell_labels.append(v["label"] + at)
            meanings.append(f"variant {v['label']}: {v['change'] or '(the scene as it is)'} · t {t:g} s")
            if box:
                from PIL import Image
                with Image.open(f) as im:
                    W, H = im.size
                    c = im.crop((round(box[0] * W), round(box[1] * H), round(box[2] * W), round(box[3] * H)))
                    cf = Path(f).with_name(Path(f).stem + "_close.png")
                    c.save(cf)
                v.setdefault("closeups", []).append(str(cf))
                cells.append(str(cf))
                cell_labels.append(f"{v['label']} close{at}")
                meanings.append(f"variant {v['label']}, close-up of x {box[0]:g}–{box[2]:g}, y {box[1]:g}–{box[3]:g} "
                                f"of the frame · t {t:g} s")
    if cols is None:
        per = len(times) * (2 if box else 1)
        cols = (4 if len(vs) > 2 else 2) if per == 2 and len(times) == 1 else (per if per > 1 else None)
    manifest = {"scene": scene, "times": times, "base_query": base, "crop": box, "folder": str(out),
                "variants": [{k: v[k] for k in ("label", "change", "query", "stills", "closeups") if k in v} for v in vs]}
    write_json(out / "candidates.json", manifest)
    if review:
        gr = shutil.which("gradient-review")
        if not gr:
            manifest["review"] = "(gradient-review is not installed: the stills are in the folder)"
        else:
            args = [gr, "compare", *cells, "--labels", *cell_labels, "--choices", *[v["label"] for v in vs],
                    "--meanings", *meanings, "--out", str(out / "compare.jpg"),
                    "--title", f"Candidates · {scene}" + (f" · {tlist} s" if tlist else ""),
                    "--ask", ask or "Which one?"]
            if cols:
                args += ["--cols", str(cols)]
            if no_browser:
                args.append("--no-browser")
            res = subprocess.run(args, capture_output=True, text=True)
            if res.returncode:
                raise SystemExit(f"super-parallax: gradient-review compare failed:\n{res.stderr.strip()[-1200:]}")
            manifest["review"] = res.stdout.strip()
            write_json(out / "candidates.json", manifest)
    return manifest
