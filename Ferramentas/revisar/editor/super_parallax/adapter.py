"""How a project plugs in: `superparallax.json` at its root names the commands that run its own engine.

    {"frame": [1920, 1080],
     "describe": "node engine/describe.mjs {scene} --query {query} --samples {samples} --out {out}",
     "still": "node engine/still.mjs {scene} --t {t} --query {query} --out {outdir}"}

Placeholders are filled with shell-quoted values; commands run from the project root. See PLAN.md.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from pathlib import Path

CONFIG = "superparallax.json"
STAGE_DIR = Path(__file__).resolve().parent.parent / "stage"     # the engine: stage.js, frame.html, lib/, render.mjs
RENDER = STAGE_DIR / "render.mjs"


def deliver(cfg: dict) -> list[int]:
    """the delivered picture's size: the project's "deliver", else 4K"""
    return list(cfg.get("deliver") or [3840, 2160])


def builtin(cfg: dict, key: str) -> str | None:
    """With "stage": {"scenes": …}, the tool's own renderer stands in for `describe` and `still`."""
    if not isinstance(cfg.get("stage"), dict):
        return None
    node = f"node {shlex.quote(str(RENDER))}"
    return {"describe": node + " describe {scene} --query {query} --samples {samples} --out {out}",
            "still": node + " still {scene} --t {t} --query {query} --out {outdir}"}.get(key)


class AdapterError(SystemExit):
    pass


def find_project(start: Path | str | None = None) -> Path | None:
    p = Path(start or Path.cwd()).expanduser().resolve()
    for d in (p, *p.parents):
        if (d / CONFIG).is_file():
            return d
    return None


def load(root: Path) -> dict:
    try:
        return json.loads((root / CONFIG).read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise AdapterError(f"super-parallax: {root / CONFIG} is not valid JSON: {e}")


def project(start=None) -> tuple[Path, dict]:
    root = find_project(start)
    if not root:
        raise AdapterError(f"super-parallax: no {CONFIG} here or in any parent folder. A project plugs in with one; "
                           f"see PLAN.md (\"How a project plugs in\").")
    return root, load(root)


def command(root: Path, cfg: dict, key: str, template: str | None = None, **values) -> str:
    """The project's `key` command (or the given template) with the placeholders filled in (shell-quoted)."""
    template = template or cfg.get(key) or builtin(cfg, key)
    if not template:
        raise AdapterError(f"super-parallax: {root / CONFIG} has no \"{key}\" command")
    missing = set(re.findall(r"\{(\w+)\}", template)) - set(values)
    if missing:
        raise AdapterError(f"super-parallax: the \"{key}\" command uses unknown placeholders: {sorted(missing)}")
    return template.format(**{k: shlex.quote(str(v)) for k, v in values.items()})


def env(root: Path) -> dict:
    """The environment the project's commands run in: temporary files (headless Chrome's profiles, ffmpeg's and
    Python's temp files) go to <project>/.superparallax/tmp, never to the system disk's /tmp."""
    tmp = Path(root) / ".superparallax" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    return {**os.environ, "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)}


NICE = 10


def gentle() -> None:
    """preexec_fn for long jobs (renders, mixes): low CPU priority, so the person's computer stays responsive"""
    try:
        os.nice(NICE)
    except OSError:
        pass


def render_command(cfg: dict, version: str = "src") -> str | None:
    """`render` is one command (it renders the shots' default version) or {version: command}, e.g.
    {"src": "… --only {shots}", "2160p": "… --only {shots} --scale 2"}."""
    r = cfg.get("render")
    if isinstance(r, str):
        return r if version == "src" else None
    return (r or {}).get(version)


def stage_url(cfg: dict, scene: str, query: str = "", prefix: str = "/") -> str | None:
    """The frame page for a scene, for a browser. With "stage": {"scenes": "scenes", "css": [...]}, the tool's own
    /sp/frame.html, loading the project's files under `prefix` (where the server serves the project root). With an
    older "stage": "engine/frame.html?scene={scene}&{query}", the project's own page, relative to the root. The
    query is already URL-encoded."""
    from urllib.parse import quote
    t = cfg.get("stage")
    if not t:
        return None
    if isinstance(t, dict):
        scenes = str(t.get("scenes", "scenes")).strip("/")
        css = ",".join(prefix + str(c).lstrip("/") for c in t.get("css", []))
        url = f"/sp/frame.html?scene={quote(f'{prefix}{scenes}/{scene}.js')}" + (f"&css={quote(css)}" if css else "")
        return url + (f"&{query}" if query else "")
    url = t.replace("{scene}", quote(scene)).replace("{query}", query or "")
    return re.sub(r"[?&]+$", "", url.replace("?&", "?").replace("&&", "&"))


def run(root: Path, cfg: dict, key: str, **values) -> list[str]:
    """Run the project's `key` command with the placeholders filled in; return its non-empty stdout lines."""
    cmd = command(root, cfg, key, **values)
    res = subprocess.run(cmd, shell=True, cwd=root, capture_output=True, text=True, env=env(root))
    if res.returncode:
        raise AdapterError(f"super-parallax: the project's \"{key}\" command failed ({res.returncode}):\n  {cmd}\n"
                           f"{(res.stderr or res.stdout).strip()[-1500:]}")
    return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
