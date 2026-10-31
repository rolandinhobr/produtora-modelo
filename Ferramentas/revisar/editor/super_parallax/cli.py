"""super-parallax — tools for agents making 2.5D documentary animations with a human director.

Casting board (vetted candidate images; the director reacts: love / like / dislike / veto):

    super-parallax board init  DIR --from MANIFEST|IMAGE_DIR [--title T]   start DIR/board.json from a manifest
    super-parallax board check BOARD                  validate board.json, probe sizes, make thumbnails
    super-parallax board open  BOARD [--wait]         check, then print the board's URL (starts the server)
    super-parallax board wait  BOARD                  block until the director presses Send (returns at once if a
                                                      sent round hasn't been read yet); print that round
    super-parallax board show  BOARD [--all|--json|--round N]   the current digest (BOARD.md)
    super-parallax board usable BOARD [--section S] [--json]    usable items per section, best first
    super-parallax board forget BOARD                 drop it from the home list (keeps its files)

Stage (the 2.5D engine; scenes are ES modules that import /sp/stage.js and /sp/lib/*.js):

    super-parallax stage still SCENE --t 0[,2] [--scale 2] [--query Q] [--out DIR]     PNG stills
    super-parallax stage video SCENE --from 0 --to 12 [--speed S] [--scale 2] [--out F] an H.264 render
    super-parallax stage describe SCENE [--samples 25] [--out F]                        the scene description
    super-parallax stage init [DIR]                                                    "stage" + a first scene

Layer inspector (a project plugs in with superparallax.json; see PLAN.md):

    super-parallax layers SCENE [--query Q] [--samples N] [--review]   every layer alone on a grid, what the camera
                                                      shows of each, holes, doubled content, upscaling; digest LAYERS.md
    super-parallax layers DESCRIPTION.json            the same from a scene description file

Candidates (first fix, then render):

    super-parallax candidates SCENE --t 8 --vary KEY=a,b,c [--query BASE] [--crop x0,y0,x1,y1]
                              [--variant LABEL=QUERY …] [--ask "…"]     stills of each variant side by side,
                                                      with close-ups, opened in Gradient Review for a pick

Editor view (the cut as tracks; the director moves, trims, mutes; see PLAN.md, phase 3):

    super-parallax edit open [TIMELINE]               the page (TIMELINE defaults to superparallax.json's "timeline")
    editor edit inbox [DIR…]                  the rounds the director sent, as a digest (marks them read)
    super-parallax edit show [TIMELINE]               every edit in force now, and what's not sent yet
    super-parallax edit check [TIMELINE]              validate the timeline the project wrote
    super-parallax edit export [TIMELINE…] [--for premiere|resolve] [--out DIR] [--version best|src|2160p] [--in-place]
                               [--path-prefix P]      the cut for Premiere Pro or DaVinci Resolve (FCP7 XML), with its
                                                      media in one folder (several timelines: one XML each, in --out)
    super-parallax edit share [TIMELINE…] [--for premiere|resolve] [--to REMOTE:FOLDER] [--no-export]
                                                      export, upload with rclone, print a link

Any heavy or new job (a script, an ffmpeg graph): a render slot, nice, paused while memory pressure is high, stopped
(exit 75) past its memory budget or when pressure turns critical:

    super-parallax guard [--budget MB] [--slots N] [--patience S] -- CMD …

    super-parallax list | serve | stop

BOARD is a folder holding board.json (or the path of that board.json). See skill/SKILL.md.
"""
from __future__ import annotations

import argparse
import atexit
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from . import APP, DEFAULT_PORT, __version__, adapter, state_dir


def port() -> int:
    return int(os.environ.get("SUPER_PARALLAX_PORT", DEFAULT_PORT))


# ---------------------------------------------------------------------- server management
def ping(p: int | None = None) -> dict | None:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{p or port()}/api/ping", timeout=0.6) as r:
            info = json.loads(r.read())
            return info if info.get("app") == APP else None
    except Exception:
        return None


def ensure_server() -> None:
    info = ping()
    if info and info.get("version") == __version__:
        return
    if info:  # another version is running: replace it
        try:
            os.kill(int(info["pid"]), signal.SIGTERM)
            time.sleep(0.4)
        except (ProcessLookupError, KeyError, ValueError):
            pass
    home = state_dir()
    home.mkdir(parents=True, exist_ok=True)
    log = open(home / "server.log", "ab")
    root = Path(__file__).resolve().parent.parent
    env = {**os.environ, "PYTHONPATH": str(root) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    subprocess.Popen([sys.executable, "-m", "super_parallax", "serve", "--port", str(port())],
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True, env=env)
    for _ in range(80):
        if ping():
            return
        time.sleep(0.1)
    raise SystemExit(f"{APP}: server did not start; see {home / 'server.log'}")


def open_url(url: str, app: str | None) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", "-a", app, url] if app else ["open", url], check=False)
    else:
        import webbrowser
        webbrowser.open(url)


# ---------------------------------------------------------------------- board commands
def _board(path: str):
    from .board.store import Board
    b = Board(path)
    if not b.spec_path.exists():
        raise SystemExit(f"{APP}: no board.json in {b.dir} (start one with `super-parallax board init`)")
    return b


def _checked(path: str, quiet: bool = False):
    """Validate board.json and prepare thumbnails. Exits with every problem listed."""
    from .board.images import BACKEND, Cache
    from .board.spec import SpecError
    b = _board(path)
    try:
        spec = b.spec()
    except SpecError as e:
        print(f"{APP}: board.json has {len(e.errors)} problem(s):", file=sys.stderr)
        for err in e.errors:
            print(f"  - {err}", file=sys.stderr)
        raise SystemExit(1)
    items = list(spec["items"].values())
    t0 = time.time()

    def progress(done, total, iid, res):
        if not quiet and (done == total or done % 10 == 0):
            print(f"  thumbnails {done}/{total}", file=sys.stderr, flush=True)

    idx = Cache(b.dir).prepare(items, progress)
    broken = [f"{i}: {idx[i]['error']}" for i in spec["items"] if idx.get(i, {}).get("error")]
    small = [f"{i} ({idx[i]['w']}×{idx[i]['h']})" for i in spec["items"]
             if not idx.get(i, {}).get("error") and 0 < max(idx[i]["w"], idx[i]["h"]) < spec["min_px"]]
    if not b.state_path.exists():
        b.write_outputs()
    info = {"board": b, "spec": spec, "broken": broken, "small": small, "secs": time.time() - t0,
            "backend": BACKEND}
    return info


def _report(info) -> None:
    spec = info["spec"]
    n, s = len(spec["items"]), len(spec["sections"])
    print(f"board: {info['board'].dir}/ · {n} images in {s} section{'s' if s != 1 else ''}")
    if info["small"]:
        print(f"small scans (long edge under {spec['min_px']} px): " + ", ".join(info["small"]))
    if info["broken"]:
        print("can't read: " + "; ".join(info["broken"]))
    if info["backend"] == "none":
        print("note: no Pillow and no sips; thumbnails are the originals (install Pillow for speed)")


def cmd_init(a):
    from .board.spec import read_manifest, spec_from_rows
    from .util import write_json
    d = Path(a.dir).expanduser().resolve()
    if d.name == "board.json":
        d = d.parent
    target = d / "board.json"
    if target.exists() and not a.force:
        raise SystemExit(f"{APP}: {target} exists (use --force to overwrite)")
    rows = read_manifest(Path(getattr(a, "from")))
    d.mkdir(parents=True, exist_ok=True)
    spec = spec_from_rows(rows, d, a.title or "")
    write_json(target, spec, indent=1)
    missing = [it["id"] for it in spec["sections"][0]["items"] if not it["license"] or not it["source"]]
    print(f"wrote {target} · {len(rows)} images in one section")
    print("next: group them into sections (title + the line each is for), add 'why' where it helps, then "
          f"`super-parallax board open {d}`")
    if missing:
        print(f"licence or source missing for {len(missing)}: " + ", ".join(missing[:20])
              + (" …" if len(missing) > 20 else ""))


def cmd_check(a):
    _report(_checked(a.board))


def cmd_open(a):
    from .server import register
    info = _checked(a.board, quiet=a.quiet)
    b = info["board"]
    register(b, info["spec"]["title"])
    ensure_server()
    url = f"http://127.0.0.1:{port()}/#/b/{b.id}"
    print(url)
    _report(info)
    print(f"digest: {b.digest_path}")
    if not a.no_browser:
        open_url(url, a.app)
    if a.wait:
        cmd_wait(argparse.Namespace(board=a.board, timeout=a.timeout, name=a.name, all=False))


def cmd_wait(a):
    from .board.digest import digest
    b = _board(a.board)
    flag = b.waiting_path

    def cleanup(*_):
        try:
            if json.loads(flag.read_text()).get("pid") == os.getpid():
                flag.unlink()
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    atexit.register(cleanup)
    signal.signal(signal.SIGTERM, lambda *x: sys.exit(143))
    from .util import now_iso
    flag.write_text(json.dumps({"pid": os.getpid(), "since": now_iso(), "name": a.name}))
    start = time.time()
    try:
        while True:
            doc = b.load()
            if any(not r.get("read") for r in doc["rounds"]):
                break
            if a.timeout and time.time() - start > a.timeout:
                print(f"{APP}: timed out waiting for the director", file=sys.stderr)
                sys.exit(2)
            time.sleep(1.0)
    finally:
        cleanup()
    doc, _ = b.apply({"op": "read", "by": a.name})
    print(digest(b, b.spec(), doc, round_n=doc["rounds"][-1]["n"], show_untouched=a.all), end="")


def cmd_show(a):
    from .board.digest import digest
    b = _board(a.board)
    doc = b.load()
    if a.json:
        from .board.digest import ratings_export
        print(json.dumps(ratings_export(b, b.spec(), doc), indent=1, ensure_ascii=False))
        return
    if a.round and not 0 < a.round <= len(doc["rounds"]):
        raise SystemExit(f"{APP}: no round {a.round} (sent so far: {len(doc['rounds'])})")
    print(digest(b, b.spec(), doc, round_n=a.round, show_untouched=a.all), end="")


def cmd_usable(a):
    from .board.digest import usable, usable_text
    b = _board(a.board)
    picks = usable(b.spec(), b.load(), a.section)
    if a.section and not picks:
        raise SystemExit(f"{APP}: no section {a.section!r}")
    print(json.dumps(picks, indent=1, ensure_ascii=False) if a.json else usable_text(picks), end="\n" if a.json else "")


def cmd_forget(a):
    from .board.store import Board
    from .server import forget
    print("forgotten" if forget(Board(a.board)) else "not in the list")


# ---------------------------------------------------------------------- general commands
def cmd_list(a):
    from .server import load_registry, summary
    items = [summary(k, v) for k, v in load_registry().items()]
    if not items:
        print("no boards yet")
    for s in sorted(items, key=lambda x: x.get("updated") or "", reverse=True):
        extra = (f"{s.get('rated', 0)}/{s.get('items', 0)} rated · {s.get('rounds', 0)} round(s) sent"
                 if s["exists"] else "missing")
        print(f"{s['id']}  {s['title']}  ·  {extra}  ·  {s['path']}")


def cmd_serve(a):
    from .server import serve
    serve(a.port or port())


def cmd_stop(a):
    info = ping()
    if not info:
        print("not running")
        return
    os.kill(int(info["pid"]), signal.SIGTERM)
    print(f"stopped {APP} {info['version']} (pid {info['pid']})")


EXAMPLE_SCENE = """// A scene for Super Parallax's stage: layers on planes at depth z, one camera, everything a function of t.
// Image layers: {src, z, box: [x, y, w, h]} (where the image sits in the 1920×1080 frame at rest; src relative to
// this folder). The camera moves every layer by (x, y) / z, so far planes (big z) move less; dolly pushes in.
import { track } from '/sp/stage.js';
import { glow, flicker } from '/sp/lib/fx.js';

export default {
  duration: 6,
  background: '#0e0b08',
  camera: track([[0, { x: 0, y: 0, dolly: 0 }], [6, { x: 160, y: -40, dolly: 0.12 }]]),
  layers: [
    { html: '', z: 8, css: { background: 'linear-gradient(#2a3442, #a8875a)' } },          // a sky (use a painting)
    glow({ x: 1300, y: 640, r: 260, z: 3, opacity: (t) => 0.5 + 0.4 * flicker(t, 3) }),       // firelight
  ],
};
"""


def cmd_stage(a):
    """The tool's renderer for a project's scenes: still, video and describe pass straight to stage/render.mjs."""
    if a.mode == "init":
        root = Path(a.args[0] if a.args else ".").resolve()
        cfgp = root / adapter.CONFIG
        cfg = json.loads(cfgp.read_text()) if cfgp.exists() else {}
        cfg.setdefault("frame", [1920, 1080])
        cfg.setdefault("stage", {"scenes": "scenes", "css": []})
        scenes = root / cfg["stage"]["scenes"]
        scenes.mkdir(parents=True, exist_ok=True)
        ex = scenes / "example.js"
        if not ex.exists():
            ex.write_text(EXAMPLE_SCENE)
        cfgp.write_text(json.dumps(cfg, indent=2) + "\n")
        print(f"{cfgp}\n{ex}\nrender a still: super-parallax stage still example --t 3")
        return
    if not (adapter.STAGE_DIR / "node_modules" / "puppeteer-core").exists():
        raise SystemExit(f"{APP}: the renderer isn't installed; run {adapter.STAGE_DIR.parent / 'install.sh'}")
    if a.mode in ("video", "probe"):
        # a long, heavy job: low priority, and render slots from the machine-wide pool (a 4K video takes four, a 1080p
        # one one), held through the exec until node exits
        from .guard import Slots, weight_for
        scale = float(a.args[a.args.index("--scale") + 1]) if "--scale" in a.args[:-1] else 1.0
        scene = a.args[0] if a.args else "?"
        Slots(weight_for(scale), f"stage {a.mode} {scene} at {round(1080 * scale)}p", inheritable=True).acquire()
        adapter.gentle()
    os.execvp("node", ["node", str(adapter.RENDER), a.mode, *a.args])


def cmd_guard(a):
    from .guard import run_guarded
    cmd = a.cmd_args[1:] if a.cmd_args[:1] == ["--"] else a.cmd_args
    if not cmd:
        raise SystemExit(f"{APP} guard: no command (super-parallax guard [--budget MB] -- CMD …)")
    raise SystemExit(run_guarded(cmd, a.budget, a.slots, a.patience, ride_high=a.ride_high))


def cmd_layers(a):
    from .layers.inspect import open_review, run
    out, text, _ = run(a.scene, a.query or "", a.samples, a.desc, a.out, a.project)
    print(text, end="")
    print(f"folder: {out}")
    if a.review:
        title = f"Layers · {Path(a.scene).stem}" + (f" · {a.query}" if a.query else "")
        print(open_review(out, title, a.no_browser))


def cmd_resolution(a):
    from .layers.resolution import run
    folder, text, rows = run(a.timeline, a.samples, a.deliver, a.project, log=lambda m: print(m, file=sys.stderr))
    print(text, end="")
    print(f"folder: {folder}")


def cmd_upscale(a):
    from .upscale import upscale
    src = Path(a.image)
    dst = Path(a.out) if a.out else src.with_name(f"{src.stem}_up{src.suffix}")
    work = None
    try:
        work = adapter.project()[0] / ".superparallax" / "tmp"       # temporary files off the system disk
    except adapter.AdapterError:
        pass
    size = upscale(src, dst, a.width, a.model, work)
    print(f"{dst} {size[0]}×{size[1]}")


def cmd_fetch(a):
    from .sources import add, fetch
    if a.add:
        if not a.page:
            raise SystemExit(f"{APP}: --add needs --page (where the file came from, to check its licence later)")
        add(a.add, a.page, a.manifest, a.title or "", a.artist or "", a.date or "", a.license or "", a.credit or "")
    elif a.source:
        fetch(a.source, a.out, a.name, a.manifest, a.canvas, a.info)
    else:
        raise SystemExit(f"{APP}: give a source to fetch, or --add FILE --page URL")


def cmd_candidates(a):
    from .candidates import run
    times = [float(x) for x in str(a.t).split(",")]
    m = run(a.scene, times, a.vary or [], a.variant or [], a.query or "", a.crop, a.labels, a.ask, a.out,
            a.project, not a.no_review, a.no_browser, a.cols, a.jobs)
    print(f"# Candidates · {m['scene']} · t {', '.join(f'{t:g}' for t in m['times'])} s · folder {m['folder']}")
    for v in m["variants"]:
        print(f"{v['label']:>10}  {v['change'] or '(as it is)':40}  query: {v['query'] or '-'}")
    if m.get("review"):
        print(m["review"])


EDIT_HINT = ("No need to wait: when the director presses Send, the page gives them a line to paste in your chat; then "
             "read it with `editor edit inbox`. Their edits are already in edits.json, and the plan reruns by itself.")


def _session(path: str | None):
    from .edit.store import Session
    if not path:
        root, cfg = adapter.project()
        if not cfg.get("timeline"):
            raise SystemExit(f"{APP}: give a timeline.json, or set \"timeline\" in {root / adapter.CONFIG}")
        path = str(root / cfg["timeline"])
    return Session(path)


def cmd_edit_open(a):
    from .server import register_edit
    sess = _session(a.timeline)
    tl = sess.timeline()
    probs = sess.problems(tl)
    if probs:
        print(f"{APP}: the timeline has {len(probs)} problem(s):", file=sys.stderr)
        for p in probs:
            print(f"  - {p}", file=sys.stderr)
        raise SystemExit(1)
    sid = register_edit(sess, a.title or tl.get("title") or sess.dir.name)
    ensure_server()
    url = f"http://127.0.0.1:{port()}/e/{sid}"
    print(url)
    print(f"edits: {sess.edits_path}")
    print(EDIT_HINT)
    if not a.no_browser:
        open_url(url, a.app)


def cmd_edit_inbox(a):
    from .edit.store import Session, round_digest
    from .server import load_registry
    roots = [Path(p).expanduser().resolve() for p in (a.paths or [os.getcwd()])]
    found = 0
    for entry in load_registry().values():
        if entry.get("kind") != "edit":
            continue
        tp = Path(entry["path"])
        if not a.all and not any(r == tp or r in tp.parents for r in roots):
            continue
        sess = Session(tp)
        if not sess.edits_path.exists():
            continue
        doc = sess.load()
        unread = [r["n"] for r in doc["rounds"] if r.get("sent") and not r.get("read")]
        if not unread:
            continue
        found += 1
        if a.peek:
            print(f"{entry.get('title') or tp.parent.name}: round(s) {', '.join(map(str, unread))} sent, unread\n  {tp}")
            continue
        for n in unread:
            print(round_digest(sess, doc, n))
        sess.apply({"op": "read", "by": a.name})
    if not found:
        print("no unread edits (" + ("anywhere" if a.all else " · ".join(map(str, roots))) + ")")


def cmd_edit_show(a):
    from .edit.store import describe
    sess = _session(a.timeline)
    from .edit.store import state
    doc, clips = sess.load(), sess.clips()
    print(f"# Edits in force · {sess.timeline_path}")
    now = state(doc)
    if not now:
        print("(none: the timeline is exactly the plan)")
    for cid, v in sorted(now.items(), key=lambda kv: (kv[0].startswith("track:"), kv[0])):
        print("- " + describe(cid, {}, v, clips.get(cid)))
    un = sess.unsent(doc)
    if un:
        print(f"\nnot sent yet: {', '.join(un)}")


def cmd_edit_check(a):
    sess = _session(a.timeline)
    tl = sess.timeline()
    probs = sess.problems(tl)
    n = sum(len(t.get("clips", [])) for t in tl.get("tracks", []))
    print(f"{sess.timeline_path}: {len(tl.get('tracks', []))} tracks, {n} clips"
          + ("" if not probs else f", {len(probs)} problem(s):"))
    for p in probs:
        print(f"  - {p}")
    if probs:
        raise SystemExit(1)


def cmd_edit_export(a):
    from .edit.export import export
    timelines = a.timeline or [None]
    if len(timelines) > 1 and not a.out:
        raise SystemExit(f"{APP}: several timelines go into one folder: say which with --out")
    for path in timelines:                 # parallel cuts: one XML each, the media shared in one folder
        sess = _session(path)
        rep = export(sess, a.out, a.version, a.in_place, a.path_prefix, render=not a.no_render,
                     log=lambda m: print(f"  {m}", file=sys.stderr), nle=a.nle)
        pic, snd = rep["picture"], rep["sound"]
        print(rep["xml"])
        print(f"picture: {pic['shots']} shots ({pic['version']}) · {rep['frame'][0]}x{rep['frame'][1]} at {rep['fps']} fps"
              + (f" · {pic['blacks']} black(s)" if pic.get("blacks") else "")
              + (f" · {sum(o['clips'] for o in pic['overlays'])} over the picture" if pic.get("overlays") else "")
              + (f" · {len(pic['stale'])} out of date: {', '.join(pic['stale'])}" if pic["stale"] else ""))
        print("sound: " + ", ".join(f"{t['track']} {t['clips']} clips on {t['lanes']} track(s)" for t in snd["tracks"])
              + f" · {snd['bounced']} bounced · volume from {snd['levels']}")
        if rep["reference"]:
            print("reference (switched off): " + "; ".join(rep["reference"]))
        for w in rep["warnings"]:
            print(f"warning: {w}")
    if rep.get("package"):
        print(f"the folder holds {len(rep['package'])} sequences: "
              + ", ".join(Path(r["xml"]).name for r in rep["package"]))
    if rep["nle"] == "resolve":
        print(f"In Resolve: File > Import > Timeline... and choose the .xml, then run resolve_names.py for the track "
              f"names and clip colours. The folder ({Path(rep['xml']).parent}) travels whole: README.txt (LEIA-ME.txt in "
              f"Portuguese) explains both. To send it as a link: super-parallax edit share --for resolve")
    else:
        print(f"In Premiere: File > Import... and choose the .xml. The folder ({Path(rep['xml']).parent}) travels whole: "
              f"README.txt (LEIA-ME.txt in Portuguese) explains relinking. To send it as a link: super-parallax edit share")
    return rep


def cmd_edit_share(a):
    from .edit.share import share
    sess = _session((a.timeline or [None])[0])
    root, cfg = sess.root, (adapter.load(sess.root) if (sess.root / adapter.CONFIG).exists() else {})
    to = a.to or os.environ.get("SUPER_PARALLAX_SHARE") or cfg.get("share")
    if not to:
        raise SystemExit(f"{APP}: where to? --to gdrive:Folder, or \"share\": \"gdrive:Folder\" in superparallax.json")
    if a.no_export:
        package = Path(a.out) if a.out else sess.dir / a.nle
    else:
        package = Path(cmd_edit_export(a)["xml"]).parent
    rep = share(package, to, root, log=lambda m: print(f"  {m}", file=sys.stderr))
    print(f"\nshared: {rep['shared']['link']}")
    print(f"  (on the drive: {rep['shared']['to']}; anyone with the link can open it; sharing again updates it in place)")


def main(argv=None):
    ap = argparse.ArgumentParser(prog=APP, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"{APP} {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    agent = os.environ.get("SUPER_PARALLAX_AGENT", "Claude")

    board = sub.add_parser("board", help="casting board: the director reacts to candidate images")
    bsub = board.add_subparsers(dest="bcmd", required=True)

    s = bsub.add_parser("init", help="start DIR/board.json from a manifest (.jsonl/.json) or a folder of images")
    s.add_argument("dir")
    s.add_argument("--from", required=True, metavar="MANIFEST")
    s.add_argument("--title")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    s = bsub.add_parser("check", help="validate board.json, probe sizes, make thumbnails")
    s.add_argument("board")
    s.set_defaults(fn=cmd_check)

    s = bsub.add_parser("open", help="check, then open the board in the browser")
    s.add_argument("board")
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--app", help="browser app, e.g. 'Google Chrome' or Safari")
    s.add_argument("--wait", action="store_true", help="then block until the director sends")
    s.add_argument("--timeout", type=float)
    s.add_argument("--quiet", action="store_true", help="no progress lines")
    s.add_argument("--name", default=agent)
    s.set_defaults(fn=cmd_open)

    s = bsub.add_parser("wait", help="block until the director presses Send; print that round")
    s.add_argument("board")
    s.add_argument("--timeout", type=float)
    s.add_argument("--all", action="store_true", help="list untouched items too")
    s.add_argument("--name", default=agent)
    s.set_defaults(fn=cmd_wait)

    s = bsub.add_parser("show", help="print the current digest")
    s.add_argument("board")
    s.add_argument("--all", action="store_true", help="list untouched items too")
    s.add_argument("--round", type=int, help="as sent in round N")
    s.add_argument("--json", action="store_true", help="ratings.json instead")
    s.set_defaults(fn=cmd_show)

    s = bsub.add_parser("usable", help="usable items per section, best first; vetoed set apart")
    s.add_argument("board")
    s.add_argument("--section", help="section id or title")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_usable)

    s = bsub.add_parser("forget", help="drop a board from the home list (keeps its files)")
    s.add_argument("board")
    s.set_defaults(fn=cmd_forget)

    s = sub.add_parser("stage", help="render a scene with the built-in stage: still, video, describe; or init a project",
                       description="super-parallax stage still SCENE --t 0[,2] [--scale 2] [--query Q] [--out DIR]\n"
                                   "super-parallax stage video SCENE --from 0 --to 12 [--speed 1] [--crf 20] [--scale 2] [--query Q] [--out F]\n"
                                   "super-parallax stage describe SCENE [--samples 25] [--query Q] [--out F]\n"
                                   "super-parallax stage init [DIR]   (superparallax.json's \"stage\" and a first scene)",
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    s.add_argument("mode", choices=["still", "video", "describe", "probe", "init"])
    s.add_argument("args", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_stage)

    s = sub.add_parser("layers", help="layer inspector: the sheet, the reveal map and the warnings for one scene")
    s.add_argument("scene", help="the scene's name (via the project's describe command) or a description .json")
    s.add_argument("--query", help="the scene's query string (variants, options)")
    s.add_argument("--samples", type=int, default=25, help="sample times through the shot (default 25)")
    s.add_argument("--desc", help="read this scene description instead of running the project's describe")
    s.add_argument("--out", help="output folder (default: <project>/.superparallax/layers/<scene>)")
    s.add_argument("--project", help="project folder (default: found from here upward)")
    s.add_argument("--review", action="store_true", help="open the sheet in Gradient Review for the director's marks")
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(fn=cmd_layers)

    s = sub.add_parser("resolution", help="every image layer of a cut against the delivered size (4K): below HD, "
                       "HD only, holds")
    s.add_argument("timeline", nargs="?", help="the cut's timeline.json (default: the project's \"timeline\")")
    s.add_argument("--samples", type=int, default=25, help="sample times through each shot (default 25)")
    s.add_argument("--deliver", type=int, help="the delivered picture's width (default: the project's \"deliver\", "
                   "else 3840)")
    s.add_argument("--project", help="project folder (default: found from here upward)")
    s.set_defaults(fn=cmd_resolution)

    s = sub.add_parser("fetch", help="the biggest file a source offers (Commons, IIIF, Gallica, the Met, a link), "
                       "with its licence and size in a manifest")
    s.add_argument("source", nargs="?", help="a Commons file page or File: name, a IIIF manifest or info.json, a "
                   "Gallica ark: link, a Met object page, or a direct image link")
    s.add_argument("--name", help="the file's name, without extension (default: from its title)")
    s.add_argument("--out", default=".", help="folder to save into (default: here)")
    s.add_argument("--manifest", help="the JSONL manifest to append to (default: <out>/manifest.jsonl)")
    s.add_argument("--canvas", type=int, help="which image of a IIIF manifest (1, 2, …; default: the largest)")
    s.add_argument("--info", action="store_true", help="only say what the source offers (size, licence)")
    s.add_argument("--add", metavar="FILE", help="record a file downloaded by hand (with --page)")
    s.add_argument("--page", help="with --add: the page it came from")
    for k in ("title", "artist", "date", "license", "credit"):
        s.add_argument(f"--{k}", help=f"with --add: its {k}")
    s.set_defaults(fn=cmd_fetch)

    s = sub.add_parser("guard", help="run any heavy or new job safely: a render slot, nice, paused while memory "
                       "pressure is high, stopped (exit 75) past its memory budget or on critical pressure")
    s.add_argument("--budget", type=int, default=3000, help="MB the job's process tree may use (default 3000)")
    s.add_argument("--slots", type=int, default=1, help="render slots it takes (default 1 of the pool; 0: none, for a "
                   "small job that shouldn't wait behind renders)")
    s.add_argument("--patience", type=float, default=60, help="s of high memory pressure before it stops (default 60)")
    s.add_argument("--ride-high", action="store_true", help="keep running through high (not critical) memory "
                   "pressure: only when the person has said go ahead")
    s.add_argument("cmd_args", nargs=argparse.REMAINDER, help="-- CMD …")
    s.set_defaults(fn=cmd_guard)

    s = sub.add_parser("upscale", help="a careful AI upscale of an image or layer (alpha kept), when no bigger file exists")
    s.add_argument("image")
    s.add_argument("--width", type=int, required=True, help="the width wanted, in px (up to 4× the image's)")
    s.add_argument("--model", default="high-fidelity-4x", help="high-fidelity-4x (paintings), remacri-4x (photos, "
                   "generated images, etchings), ultrasharp-4x")
    s.add_argument("--out", help="output file (default: <name>_up.<ext> beside it)")
    s.set_defaults(fn=cmd_upscale)

    s = sub.add_parser("candidates", help="render a scene's variants as stills, side by side for the director's pick")
    s.add_argument("scene")
    s.add_argument("--t", required=True, help="scene time(s) in seconds, e.g. 8 or 3,8,12")
    s.add_argument("--vary", action="append", metavar="KEY=a,b,c", help="query values to sweep (repeat for a grid)")
    s.add_argument("--variant", action="append", metavar="LABEL=QUERY", help="a named variant (repeatable); "
                   "LABEL= alone is the scene as it is")
    s.add_argument("--query", help="the base query every variant starts from")
    s.add_argument("--crop", help="also a close-up: x0,y0,x1,y1 as fractions of the frame")
    s.add_argument("--labels", nargs="+", help="names for the variants (default A, B, C…)")
    s.add_argument("--ask", help='the question (default "Which one?")')
    s.add_argument("--cols", type=int)
    s.add_argument("--jobs", type=int, default=2, help="renders at once (default 2)")
    s.add_argument("--out", help="folder (default <project>/.superparallax/candidates/<scene>-<time>)")
    s.add_argument("--project")
    s.add_argument("--no-review", action="store_true", help="only render the stills")
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(fn=cmd_candidates)

    edit = sub.add_parser("edit", help="editor view: the cut as tracks; the director moves, trims and mutes clips")
    esub = edit.add_subparsers(dest="ecmd", required=True)
    s = esub.add_parser("open", help="open the editor page for a timeline")
    s.add_argument("timeline", nargs="?")
    s.add_argument("--title")
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--app")
    s.set_defaults(fn=cmd_edit_open)
    s = esub.add_parser("inbox", help="the rounds the director sent, as a digest")
    s.add_argument("paths", nargs="*")
    s.add_argument("--all", action="store_true")
    s.add_argument("--peek", action="store_true")
    s.add_argument("--name", default=os.environ.get("SUPER_PARALLAX_AGENT", "Claude"))
    s.set_defaults(fn=cmd_edit_inbox)
    s = esub.add_parser("export", help="the cut for Premiere Pro or DaVinci Resolve (FCP7 XML), with its media in one folder")
    s.add_argument("timeline", nargs="*", help="timeline.json (default: superparallax.json's \"timeline\"); several "
                   "(parallel cuts) go into one --out folder, one XML each, the media shared")
    s.add_argument("--for", dest="nle", choices=("premiere", "resolve"), default="premiere",
                   help="the editor it opens in (default: premiere); resolve pans the stereo pairs and adds resolve_names.py")
    s.add_argument("--out", help="the folder to write (default: premiere/ or resolve/ next to the timeline)")
    s.add_argument("--version", default="best",
                   help="which render of the shots: best (the largest every shot has), src, or a label like 2160p")
    s.add_argument("--in-place", action="store_true",
                   help="point at the files where they are instead of copying them (same machine only)")
    s.add_argument("--path-prefix", help="where the folder will be on the editor's machine (e.g. /Users/ana/Jobs/"
                   "part1): the XML points there, so nothing needs relinking")
    s.add_argument("--no-render", action="store_true", help="don't render out-of-date shots first (they are marked)")
    s.set_defaults(fn=cmd_edit_export)
    s = esub.add_parser("share", help="export, upload the folder to a drive (rclone) and print a link to send")
    s.add_argument("timeline", nargs="*", help="timeline.json (default: superparallax.json's \"timeline\"); several, "
                   "as for export")
    s.add_argument("--to", help="rclone destination, e.g. gdrive:Infinitamente (default: superparallax.json's \"share\")")
    s.add_argument("--for", dest="nle", choices=("premiere", "resolve"), default="premiere", help="as for export")
    s.add_argument("--out", help="the export folder (default: premiere/ or resolve/ next to the timeline)")
    s.add_argument("--version", default="best", help="as for export")
    s.add_argument("--in-place", action="store_true", help=argparse.SUPPRESS)
    s.add_argument("--path-prefix", help=argparse.SUPPRESS)
    s.add_argument("--no-render", action="store_true", help="don't render out-of-date shots first")
    s.add_argument("--no-export", action="store_true", help="upload the folder as it is, without exporting again")
    s.set_defaults(fn=cmd_edit_share)
    s = esub.add_parser("show", help="every edit in force, and what is not sent yet")
    s.add_argument("timeline", nargs="?")
    s.set_defaults(fn=cmd_edit_show)
    s = esub.add_parser("check", help="validate a timeline")
    s.add_argument("timeline", nargs="?")
    s.set_defaults(fn=cmd_edit_check)

    s = sub.add_parser("list", help="boards on this machine")
    s.set_defaults(fn=cmd_list)
    s = sub.add_parser("serve", help="run the server in the foreground")
    s.add_argument("--port", type=int)
    s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("stop", help="stop the background server")
    s.set_defaults(fn=cmd_stop)

    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (KeyError, ValueError, TimeoutError) as e:
        raise SystemExit(f"{APP}: {e}")


if __name__ == "__main__":
    main()
