"""Export an editor timeline for another editor's NLE, as Final Cut Pro 7 XML ("xmeml"). Premiere Pro imports this
format with the most fidelity: clips with their in and out points, dissolves, volume and its keyframes, and markers.
Resolve reads it too. With it goes a folder of the media, so the sequence relinks on any machine.

    <out>/                   premiere/ or resolve/ (`nle`) next to the timeline
        <title>.xml          in Premiere: File > Import…; in Resolve: File > Import > Timeline…; one sequence
        resolve_names.py     (resolve only) names and colours the tracks and clips, which Resolve doesn't read
        README.txt           what is where, how to relink, what is approximate
        export.json          the report: tracks, files, warnings
        media/               one folder, so relinking one file relinks them all:
            pic_*            each shot's render (or source), and the stills and overlays
            snd_*            every sound source as 48 kHz 24-bit stereo WAV, decoded the way the project's mixer does
            pad_*            a sound that starts between two frames with nothing before it in its file, with silence ahead
                             up to the frame, so its attack isn't cut
            bounce_*         clips whose processing an NLE can't rebuild (reverse, varispeed, ramps, filters, pan)
            ref_*            the approved mix and its stems, the mix of this edit, and the rendered video

Several timelines can go into one folder (parallel cuts of the same piece): one XML each, the media shared, and a
README that lists them all. Re-exporting one never removes a file another XML of the folder uses.

On the picture track a clip marked `black` is a gap (the NLE shows black), a still (png, jpeg, tiff) lasts as long as
its clip, and a clip's own `fade_in`/`fade_out` (from and to black) are Opacity keyframes. Tracks of kind `overlay`
(titles, images over the picture) go on V2 and up, with their alpha and their fades; the rendered video, when the
timeline's `reference` names it, sits switched off on the top track.

Volume comes from the project's own mixer when its adapter has `levels`: each clip's gain over the timeline,
including its volume, fades, automation, ducking, bus and loudness gain. Otherwise it comes from the timeline's
fields, without ducking. Processed clips come from the adapter's `bounce` when it has one, else from ffmpeg, which
approximates the filters and drops ramps and sweeps.

Premiere's own conventions, followed here:
- stereo clips sit on "exploded" track pairs (one per channel), which Premiere joins back into one stereo track;
- keyframe times count frames from the start of the media, not from the clip's in point;
- `pproTicksIn` and `pproTicksOut` hold sub-frame source times. Premiere uses them, so narration lands to the
  sample.

For Resolve (`nle="resolve"`, checked on Resolve 21.1) the pairs stay two mono tracks, so each clip gets an Audio Pan
filter to its channel's side; Resolve rounds the sub-frame in points to the frame.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote

from .. import adapter
from .store import Session

TICKS = 254016000000                  # Premiere's time unit: ticks per second
SR = 48000
LEVEL_MAX = 3.98109                   # +12 dB, the ceiling of Premiere's Audio Levels
FLOOR_DB = -60.0
PROCESSING = ("reverse", "ramp", "highpass", "lowpass", "lowpass_env", "pan")
LABEL = {"picture": "Lavender", "narration": "Cerulean", "music": "Caribbean", "sfx": "Mango",
         "reference": "Brown", "stale": "Rose", "overlay": "Iris"}
STILL_SECONDS = 3600                  # what a still lasts as media: longer than any clip made of it
# Resolve reads neither track names nor labels from the XML: resolve_names.py sets these clip colours instead
RESOLVE_COLOR = {"Lavender": "Violet", "Cerulean": "Blue", "Caribbean": "Teal", "Mango": "Orange", "Brown": "Brown",
                 "Rose": "Pink", "Iris": "Purple"}
NLES = ("premiere", "resolve")


class ExportError(SystemExit):
    pass


# ---------------------------------------------------------------------------------------------------------- media
def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,pix_fmt,channels,sample_rate,width,height:format=duration,format_name",
                        "-of", "json", str(path)], capture_output=True, text=True)
    d = json.loads(r.stdout or "{}")
    fmt = d.get("format", {})
    out = {"duration": float(fmt.get("duration") or 0)}
    for st in d.get("streams", []):
        if st.get("codec_type") == "video" and "width" not in out:
            out.update(width=int(st["width"]), height=int(st["height"]))
            if fmt.get("format_name", "").endswith("_pipe") or fmt.get("format_name") == "image2":
                out.update(still=True, duration=STILL_SECONDS)       # an image: it lasts as long as its clip
            if re.match(r"(rgba|argb|bgra|abgr|ya|yuva|gbrap)", st.get("pix_fmt") or ""):
                out["alpha"] = True
        if st.get("codec_type") == "audio" and "channels" not in out:
            out.update(channels=int(st.get("channels") or 2), sample_rate=int(st.get("sample_rate") or 0))
    return out


def fresh(dst: Path, src: Path) -> bool:
    return dst.exists() and dst.stat().st_size > 0 and dst.stat().st_mtime >= src.stat().st_mtime


def ffmpeg(*args) -> None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise ExportError(f"super-parallax: ffmpeg failed: {r.stderr.strip()[-600:]}")


def to_wav(src: Path, dst: Path, af: str | None = None, pre: list | None = None) -> Path:
    """Any sound as 48 kHz 24-bit stereo WAV (a mono source on both channels at full level, as the mixer reads it)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(*(pre or []), "-i", src, *(["-af", af] if af else []), "-ac", 2, "-ar", SR, "-c:a", "pcm_s24le", dst)
    return dst


def processed(c: dict) -> bool:
    return any(c.get(k) for k in PROCESSING) or (c.get("rate") or 1.0) != 1.0


def file_url(p: Path, remap: tuple | None = None) -> str:
    """file://localhost/… as Premiere writes it; with remap (package folder, its path on the editor's machine) the
    path the file will have there"""
    p = p.resolve()
    if remap and remap[0] in p.parents:
        return "file://localhost" + quote(remap[1].rstrip("/") + "/" + p.relative_to(remap[0]).as_posix())
    return "file://localhost" + quote(str(p))


def interp(pts, t, default=0.0):
    if not pts:
        return default
    pts = sorted(pts)
    if t <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if t <= b:
            return va + (vb - va) * ((t - a) / (b - a) if b > a else 0)
    return pts[-1][1]


def fallback_curve(c: dict, tr: dict, at: float, length: float) -> list:
    """dB over a clip's span from the timeline's own fields (volume, track volume, automation, sin² fades); no
    ducking: that needs the project's mixer (`levels`)."""
    base = (c.get("gain_db") or 0.0) + (tr.get("gain_db") or 0.0)
    nar = tr.get("id") == "narration"
    fi, fo = c.get("fade_in", 0.01 if nar else 0.005), c.get("fade_out", 0.03 if nar else 0.01)
    env = c.get("env") or []
    ts = {at, at + length, *[at + fi * k / 6 for k in range(7)], *[at + length - fo * k / 6 for k in range(7)],
          *[p[0] for p in env if at < p[0] < at + length]}
    pts = []
    for t in sorted(x for x in ts if at <= x <= at + length):
        db = base + interp(env, t)
        for u in ((t - at) / fi if fi > 0 else 1.0, (at + length - t) / fo if fo > 0 else 1.0):
            if u < 1:
                db += 20 * math.log10(max(1e-9, math.sin(math.pi / 2 * max(0.0, u)) ** 2))
        pts.append([t, max(FLOOR_DB, db)])
    return pts


def lanes(items: list[dict]) -> list[list[dict]]:
    """Clips that overlap go to separate tracks (greedy, by start frame)."""
    out: list[list[dict]] = []
    for it in sorted(items, key=lambda x: (x["S"], x["E"])):
        for lane in out:
            if lane[-1]["E"] <= it["S"]:
                lane.append(it)
                break
        else:
            out.append([it])
    return out


# ---------------------------------------------------------------------------------------------------------- xml
def el(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, {k.replace("__", "."): str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = str(text)
    return e


def rate(parent, fps):
    r = el(parent, "rate")
    el(r, "timebase", fps)
    el(r, "ntsc", "FALSE")
    return r


def timecode(parent, fps):
    tc = el(parent, "timecode")
    rate(tc, fps)
    el(tc, "string", "00:00:00:00")
    el(tc, "frame", 0)
    el(tc, "displayformat", "NDF")


class Files:
    """<file> definitions: complete the first time a file is used, a bare reference after that."""

    def __init__(self, fps, remap=None):
        self.fps, self.ids, self.n, self.remap = fps, {}, 0, remap

    def add(self, parent, path: Path, info: dict):
        key = str(path.resolve())
        if key in self.ids:
            el(parent, "file", id=self.ids[key])
            return self.ids[key]
        self.n += 1
        fid = self.ids[key] = f"file-{self.n}"
        f = el(parent, "file", id=fid)
        el(f, "name", path.name)
        el(f, "pathurl", file_url(path, self.remap))
        rate(f, self.fps)
        el(f, "duration", max(1, round(info["duration"] * self.fps)))
        timecode(f, self.fps)
        m = el(f, "media")
        if info.get("width"):
            v = el(m, "video")
            sc = el(v, "samplecharacteristics")
            rate(sc, self.fps)
            el(sc, "width", info["width"])
            el(sc, "height", info["height"])
            el(sc, "anamorphic", "FALSE")
            el(sc, "pixelaspectratio", "square")
            el(sc, "fielddominance", "none")
        if info.get("channels"):
            a = el(m, "audio")
            sc = el(a, "samplecharacteristics")
            el(sc, "depth", 24)
            el(sc, "samplerate", info.get("sample_rate") or SR)
            el(a, "channelcount", info["channels"])
        return fid


def dissolve(track, start, end, alignment, fps):
    t = el(track, "transitionitem")
    el(t, "start", start)
    el(t, "end", end)
    el(t, "alignment", alignment)
    rate(t, fps)
    e = el(t, "effect")
    el(e, "name", "Cross Dissolve")
    el(e, "effectid", "Cross Dissolve")
    el(e, "effectcategory", "Dissolve")
    el(e, "effecttype", "transition")
    el(e, "mediatype", "video")
    el(e, "wipecode", 0)
    el(e, "wipeaccuracy", 100)
    el(e, "startratio", 0)
    el(e, "endratio", 1)
    el(e, "reverse", "FALSE")


def levels_filter(item, keys, static):
    f = el(item, "filter")
    e = el(f, "effect")
    el(e, "name", "Audio Levels")
    el(e, "effectid", "audiolevels")
    el(e, "effectcategory", "audiolevels")
    el(e, "effecttype", "audiolevels")
    el(e, "mediatype", "audio")
    p = el(e, "parameter", authoringApp="PremierePro")
    el(p, "parameterid", "level")
    el(p, "name", "Level")
    el(p, "valuemin", 0)
    el(p, "valuemax", LEVEL_MAX)
    el(p, "value", f"{static:.6g}")
    for when, v in keys:
        k = el(p, "keyframe")
        el(k, "when", when)
        el(k, "value", f"{v:.6g}")


def pan_filter(item, value):
    """Audio Pan as a filter of its own, the way Resolve writes and reads it: -1 hard left, +1 hard right"""
    f = el(item, "filter")
    e = el(f, "effect")
    el(e, "name", "Audio Pan")
    el(e, "effectid", "audiopan")
    el(e, "effecttype", "audiopan")
    el(e, "mediatype", "audio")
    el(e, "effectcategory", "audiopan")
    p = el(e, "parameter")
    el(p, "name", "Pan")
    el(p, "parameterid", "pan")
    el(p, "value", value)
    el(p, "valuemin", -1)
    el(p, "valuemax", 1)


def opacity_filter(item, keys):
    """Opacity, keyframed: `when` counts frames from the start of the media, as Audio Levels does"""
    f = el(item, "filter")
    e = el(f, "effect")
    el(e, "name", "Opacity")
    el(e, "effectid", "opacity")
    el(e, "effectcategory", "motion")
    el(e, "effecttype", "motion")
    el(e, "mediatype", "video")
    p = el(e, "parameter", authoringApp="PremierePro")
    el(p, "parameterid", "opacity")
    el(p, "name", "opacity")
    el(p, "valuemin", 0)
    el(p, "valuemax", 100)
    el(p, "value", f"{keys[0][1]:.6g}")
    for when, v in keys:
        k = el(p, "keyframe")
        el(k, "when", when)
        el(k, "value", f"{v:.6g}")


def fade_keys(start: float, end: float, fade_in, fade_out, S: int, E: int, in_f: int, fps: int) -> list:
    """A clip's fades from and to black (an overlay's in and out) as Opacity keyframes [(media frame, %)]: the value at
    each of its frames S..E-1, as a renderer's fade gives it (0 on the first frame of a fade in, 1/n on the last of a fade
    out of n frames), keeping only the corners. start/end are the clip's own times in seconds (an overlay's may fall
    between frames); in_f is the media frame on frame S."""
    if not (fade_in or fade_out) or E <= S:
        return []

    def op(x):
        t, v = x / fps, 1.0
        if fade_in:
            v = min(v, (t - start) / fade_in)
        if fade_out:
            v = min(v, (end - t) / fade_out)
        return 100.0 * min(1.0, max(0.0, v))
    pts = [(x, op(x)) for x in range(S, E)]
    keep = [p for i, p in enumerate(pts)
            if i in (0, len(pts) - 1) or abs(2 * p[1] - pts[i - 1][1] - pts[i + 1][1]) > 0.01]
    if all(v >= 100.0 for _, v in keep):
        return []
    return [(in_f + x - S, round(v, 4)) for x, v in keep]


def lin(db: float) -> float:
    return 0.0 if db <= FLOOR_DB + 0.5 else min(LEVEL_MAX, 10 ** (db / 20))


# ---------------------------------------------------------------------------------------------------------- export
def stale_for(c: dict, version: str) -> str | None:
    """why a shot's render in this version doesn't match the plan (or is missing)"""
    if version == "src":
        return c.get("stale") or (None if c.get("src") else "not rendered yet")
    if version not in (c.get("versions") or {}):
        return f"no {version} render yet"
    return (c.get("versions_stale") or {}).get(version)


def render_now(sess: Session, cfg: dict, version: str, scenes: list[str], log=print) -> None:
    """Render these shots in this version with the project's `render` command, then re-run its plan."""
    cmd = adapter.command(sess.root, cfg, "render", template=adapter.render_command(cfg, version),
                          shots=",".join(scenes), timeline=sess.timeline_path, version=version)
    log(f"rendering {len(scenes)} shot(s) at {version}: {', '.join(scenes)}")
    proc = subprocess.Popen(cmd, shell=True, cwd=sess.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, preexec_fn=adapter.gentle, env=adapter.env(sess.root))
    tail = []
    for line in proc.stdout:
        tail = (tail + [line.rstrip()])[-30:]
        if line.strip():
            log("  " + line.strip()[-160:])
    if proc.wait():
        raise ExportError("super-parallax: the project's render command failed:\n" + "\n".join(tail))
    if cfg.get("plan"):
        adapter.run(sess.root, cfg, "plan", timeline=sess.timeline_path)


def export(sess: Session, out: Path | str | None = None, version: str = "best", in_place: bool = False,
           path_prefix: str | None = None, render: bool = True, log=print, nle: str = "premiere") -> dict:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise ExportError("super-parallax: the export needs ffmpeg and ffprobe on the PATH")
    if nle not in NLES:
        raise ExportError(f"super-parallax: export for {' or '.join(NLES)}, not {nle}")
    tl, root = sess.timeline(), sess.root
    cfg = adapter.load(root) if (root / adapter.CONFIG).exists() else {}
    fps = int(round(tl.get("fps", 24)))
    if abs(tl.get("fps", 24) - fps) > 1e-6:
        raise ExportError(f"super-parallax: the export handles whole frame rates only (the timeline says {tl.get('fps')})")
    title = tl.get("title") or sess.dir.name
    slug = re.sub(r"[^\w.-]+", "_", title, flags=re.UNICODE).strip("_") or "sequence"
    out = Path(out).expanduser().resolve() if out else sess.dir / nle
    media = out / "media"
    media.mkdir(parents=True, exist_ok=True)
    F = lambda t: int(round(t * fps))                                                      # noqa: E731
    length_f = F(tl["length"])
    warnings, notes = [], []
    infos: dict[str, dict] = {}

    def info(p: Path) -> dict:
        k = str(p)
        if k not in infos:
            infos[k] = probe(p)
        return infos[k]

    def place(src: Path, prefix: str) -> Path:
        """the file the XML points at: copied into the package (unless in place)"""
        if in_place:
            return src
        dst = media / f"{prefix}_{src.name}"
        same = dst.exists() and dst.stat().st_size == src.stat().st_size and \
            abs(dst.stat().st_mtime - src.stat().st_mtime) < 1           # a copy2 of this very file
        if not same:
            shutil.copy2(src, dst)
        return dst

    # ---- picture: each shot's render, cut at its start, dissolving into the next; a black is a gap -----------------
    def picture(tl_):
        pt = next((t for t in tl_.get("tracks", []) if t.get("kind") == "picture"), {"clips": []})
        return sorted([c for c in pt.get("clips", []) if not c.get("disabled")], key=lambda c: c["start"])

    shots = picture(tl)
    film = lambda: [c for c in shots if not c.get("black")]                             # noqa: E731
    size = lambda v: int((re.findall(r"\d+", v) or ["0"])[0])                          # noqa: E731
    if version == "best":                  # the largest version every shot has, or that the project can render
        can = {v for v in (cfg.get("render") or {}) if isinstance(cfg.get("render"), dict) and v != "src"}
        have = set.intersection(*[set((c.get("versions") or {})) for c in film()]) if film() else set()
        options = (have | can) if render else have
        version = max(options, key=size) if options else "src"
    todo = {c["scene"]: stale_for(c, version) for c in film() if c.get("scene") and stale_for(c, version)}
    if todo and render and adapter.render_command(cfg, version):
        render_now(sess, cfg, version, sorted(todo), log)
        tl = sess.timeline()
        shots = picture(tl)
    if version != "src" and any(version not in (c.get("versions") or {}) for c in film()):
        missing = [c["id"] for c in film() if version not in (c.get("versions") or {})]
        raise ExportError(f"super-parallax: no {version} render for {', '.join(missing)}; render them first or use "
                          f"--version src")
    log(f"picture: {len(film())} shots ({version})" + (f", {len(shots) - len(film())} black" if len(film()) < len(shots) else ""))
    pic_items = []
    for k, c in enumerate(shots):
        if c.get("black"):                 # a gap: the shot before it ends where it starts
            pic_items.append({"c": c, "black": True})
            continue
        p = sess.path(c["versions"][version] if version != "src" else c.get("src"))
        if not p or not p.exists():
            warnings.append(f"{c['id']}: no render{f' ({p})' if p else ''}: a gap in the picture")
            continue
        why = stale_for(c, version)
        if why:
            c = {**c, "stale": why}
            warnings.append(f"{c['id']}: the {version} render is out of date ({why}): render it again, then export again")
        elif c.get("stale"):
            c = {k: v for k, v in c.items() if k != "stale"}       # only the other version was out of date
        pic_items.append({"c": c, "path": place(p, "pic"), "src": p})
    frame = tl.get("frame") or [1920, 1080]
    first = next((it for it in pic_items if not it.get("black") and not info(it["src"]).get("still")), None)
    if first:
        i0 = info(first["src"])
        frame = [i0.get("width", frame[0]), i0.get("height", frame[1])]
    frames_of = lambda p: round(info(p)["duration"] * fps)                              # noqa: E731

    # ---- sound: sources as WAV, processed clips bounced, each clip's volume curve ---------------------------------
    levels, bounced = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        if cfg.get("levels"):
            log("levels: from the project's mixer")
            lv = Path(tmp) / "levels.json"
            adapter.run(root, cfg, "levels", out=lv)
            levels = json.loads(lv.read_text())
        else:
            notes.append("Volume comes from the timeline's fields; ducking under the voice isn't in it (the project's "
                         "adapter has no `levels`).")
        if cfg.get("bounce"):
            log("bounces: from the project's mixer")
            bd = Path(tmp) / "bounce"
            adapter.run(root, cfg, "bounce", outdir=bd)
            bounced = {p.stem: p for p in files_in(bd, ".wav")}
            for k_, p in list(bounced.items()):
                keep = Path(tmp) / "keep" / p.name
                keep.parent.mkdir(exist_ok=True)
                shutil.move(p, keep)
                bounced[k_] = keep

        audio_tracks = [t for t in tl.get("tracks", []) if t.get("kind") == "audio"]
        converted: dict[str, Path] = {}

        def source_wav(src: Path) -> Path:
            k_ = str(src)
            if k_ not in converted:
                if in_place and src.suffix.lower() == ".wav":
                    converted[k_] = src
                else:
                    name = f"snd_{src.stem}.wav"
                    if any(p.name == name for p in converted.values()):
                        name = f"snd_{src.stem}_{hashlib.sha1(k_.encode()).hexdigest()[:6]}.wav"
                    dst = media / name
                    if not fresh(dst, src):
                        to_wav(src, dst)
                    converted[k_] = dst
            return converted[k_]

        sound = {}
        n_bounced = n_padded = 0
        for tr in audio_tracks:
            items = []
            for c in tr.get("clips", []):
                src = sess.path(c.get("src"))
                if not src or not src.exists():
                    warnings.append(f"{c['id']}: its source is missing ({src})")
                    continue
                at, rate_ = float(c["at"]), float(c.get("rate") or 1.0)
                muted = bool(c.get("muted") or tr.get("muted"))
                if processed(c):
                    # the processed sound alone, starting on a frame: silence before it up to that frame
                    S = math.floor(at * fps + 1e-9)
                    pad = at - S / fps
                    dst = media / f"bounce_{c['id']}.wav"
                    if c["id"] in bounced:
                        to_wav(bounced[c["id"]], dst, af=f"adelay={pad * 1000:.3f}|{pad * 1000:.3f}" if pad > 1e-6 else None)
                    else:
                        dst = fallback_bounce(c, src, dst, pad, warnings)
                    n_bounced += 1
                    in_sec, dur = 0.0, info(dst)["duration"]
                    end_t = S / fps + dur
                    path = dst
                else:
                    path = source_wav(src)
                    dur_src = info(path)["duration"]
                    frm = float(c.get("from") or 0.0)
                    to = float(c["to"]) if c.get("to") is not None else dur_src
                    S = int(round(at * fps))
                    in_sec = frm + (S / fps - at)
                    if in_sec < 0:
                        # its file has nothing before `from` to start on that frame: a copy with silence ahead, up
                        # to the frame before, so the attack isn't cut
                        S = math.floor(at * fps + 1e-9)
                        pad = at - S / fps
                        path = media / f"pad_{c['id']}.wav"
                        to_wav(src, path, af=f"adelay={pad * 1000:.3f}|{pad * 1000:.3f}" if pad > 1e-6 else None,
                               pre=["-ss", f"{frm:.6f}", "-to", f"{to:.6f}"])
                        in_sec = 0.0
                        n_padded += 1
                    end_t = at + (to - frm)
                E = max(S + 1, int(round(end_t * fps)))
                curve = levels.get("clips", {}).get(c["id"]) if not muted else None
                if curve is None:
                    curve = fallback_curve(c, tr, at, end_t - at)
                    if levels and not muted:
                        warnings.append(f"{c['id']}: not in the mixer's levels; volume from the timeline's fields")
                items.append({"c": c, "tr": tr, "path": path, "S": S, "E": E, "in": in_sec, "curve": curve,
                              "muted": muted})
            sound[tr["id"]] = items

        # ---- reference: the approved mix and stems, and the mix of this edit --------------------------------------
        refs = []
        ref = tl.get("reference") or {}
        for name, p in ([("approved mix", ref.get("mix"))] + [(f"approved {k}", v) for k, v in (ref.get("stems") or {}).items()]):
            p = sess.path(p) if p else None
            if p and p.exists():                     # `from`: where the timeline's 0 is in them (a part of a longer cut)
                refs.append({"name": f"REFERENCE {name} ({ref.get('label', '')})".replace(" ()", ""), "path": place(p, "ref"),
                             "from": F(ref.get("from") or 0)})
        doc = sess.load()
        if (doc.get("clips") or doc.get("tracks")) and cfg.get("mix"):
            log("reference: rendering the mix of this edit")
            mx = media / f"ref_{slug}_this_edit"
            adapter.run(root, cfg, "mix", out=mx, timeline=sess.timeline_path)
            if Path(f"{mx}.wav").exists():
                refs.insert(0, {"name": "REFERENCE mix of this edit", "path": Path(f"{mx}.wav")})

    # ---- the sequence ---------------------------------------------------------------------------------------------
    xm = ET.Element("xmeml", version="4")
    seq = el(xm, "sequence", id="sequence-1", explodedTracks="true")
    el(seq, "uuid", str(uuid.uuid5(uuid.NAMESPACE_URL, str(sess.timeline_path))))
    el(seq, "duration", length_f)
    rate(seq, fps)
    el(seq, "name", title)
    m = el(seq, "media")
    files = Files(fps, (out, path_prefix) if path_prefix else None)
    ids = {"clip": 0}

    def clipitem(track, name, path, start, end, in_f, out_f, label, enabled=True, ticks=None, stereo=None, ch=None,
                 alpha=False):
        ids["clip"] += 1
        it = el(track, "clipitem", id=f"clipitem-{ids['clip']}", **({"premiereChannelType": stereo} if stereo else {}))
        inf = info(path)
        el(it, "masterclipid", f"masterclip-{hashlib.sha1(str(path).encode()).hexdigest()[:10]}")
        el(it, "name", name)
        el(it, "enabled", "TRUE" if enabled else "FALSE")
        el(it, "duration", max(1, round(inf["duration"] * fps)))
        rate(it, fps)
        el(it, "start", start)
        el(it, "end", end)
        el(it, "in", in_f)
        el(it, "out", out_f)
        el(it, "pproTicksIn", ticks[0] if ticks else in_f * (TICKS // fps))
        el(it, "pproTicksOut", ticks[1] if ticks else out_f * (TICKS // fps))
        if inf.get("width"):
            el(it, "alphatype", "straight" if alpha and inf.get("alpha") else "none")
            el(it, "pixelaspectratio", "square")
            el(it, "anamorphic", "FALSE")
        files.add(it, path, inf)
        if ch:
            st = el(it, "sourcetrack")
            el(st, "mediatype", "audio")
            el(st, "trackindex", ch)
        lb = el(it, "labels")
        el(lb, "label2", label)
        return it

    # video
    v = el(m, "video")
    fmt = el(v, "format")
    sc = el(fmt, "samplecharacteristics")
    rate(sc, fps)
    el(sc, "width", frame[0])
    el(sc, "height", frame[1])
    el(sc, "anamorphic", "FALSE")
    el(sc, "pixelaspectratio", "square")
    el(sc, "fielddominance", "none")
    el(sc, "colordepth", 24)
    vt = el(v, "track", MZ__TrackName="Picture")
    layout = {"timeline": title, "video": [{"name": "Picture", "clips": []}], "audio": []}   # for resolve_names.py
    fade_in_f, fade_out_f = F(tl.get("fade_in") or 0), F(tl.get("fade_out") or 0)
    # each cut's dissolve (frames into shot k), fitted to the picture the shot before it really has past the cut:
    # the renders round their own lengths, so a dissolve can come up a frame short
    dis = [0] * len(pic_items)
    for k in range(1, len(pic_items)):
        a_, b_ = pic_items[k - 1], pic_items[k]["c"]
        if a_.get("black") or b_.get("black"):
            continue
        want = F(b_.get("xf") or 0) if b_.get("transition") != "cut" else 0
        room = frames_of(a_["src"]) - F(a_["c"].get("src_from") or 0) - (F(b_["start"]) - F(a_["c"]["start"]))
        dis[k] = max(0, min(want, room))
        if want - dis[k] > 1:
            warnings.append(f"{b_['id']}: its dissolve is {dis[k]} frames instead of {want}: the shot before it ends "
                            f"{want - dis[k]} frames early")
    n_faded = 0
    for k, it in enumerate(pic_items):
        if it.get("black"):
            continue
        c = it["c"]
        nxt = pic_items[k + 1]["c"] if k + 1 < len(pic_items) else None
        S, E = F(c["start"]), F(nxt["start"]) if nxt else length_f
        din, dout = dis[k], dis[k + 1] if nxt else 0
        in0 = F(c.get("src_from") or 0)
        avail = frames_of(it["src"])
        if in0 + (E - S) > avail:                      # the render ends before the next cut: a gap until it
            warnings.append(f"{c['id']}: the render is {in0 + (E - S) - avail} frame(s) short of its place in the cut; "
                            f"a gap until the next shot")
            E = S + max(1, avail - in0)
        start = S + din // 2 if din else S
        end = E + dout // 2 if dout else E
        in_f, out_f = in0 + (start - S), in0 + (end - S)
        s_val, e_val = start, end
        if din:
            s_val, in_f = -1, in_f - din // 2
        if dout:
            e_val, out_f = -1, out_f + (dout - dout // 2)
        if k == 0 and fade_in_f >= 2:
            dissolve(vt, S, S + fade_in_f, "start-black", fps)
            s_val = -1
        last = k == len(pic_items) - 1
        if last and fade_out_f >= 2:
            e_val = -1
        lab = LABEL["stale" if c.get("stale") else "picture"]
        item = clipitem(vt, c.get("label") or c["id"], it["path"], s_val, e_val, in_f, out_f, lab)
        keys = fade_keys(S / fps, E / fps, c.get("fade_in"), c.get("fade_out"), S, E, in0, fps)
        if keys:                                       # the shot's own fades from and to black
            opacity_filter(item, keys)
            n_faded += 1
        layout["video"][0]["clips"].append({"name": c.get("label") or c["id"], "color": RESOLVE_COLOR[lab]})
        if dout:
            dissolve(vt, E, E + dout, "center", fps)
        if last and fade_out_f >= 2:
            dissolve(vt, E - fade_out_f, E, "end-black", fps)
    el(vt, "enabled", "TRUE")
    el(vt, "locked", "FALSE")

    # overlays (titles, images over the picture): V2 and up, with their alpha and their fades as Opacity keyframes
    report_overlays = []
    for tr in [t for t in tl.get("tracks", []) if t.get("kind") == "overlay"]:
        items = []
        for c in tr.get("clips", []):
            p = sess.path(c.get("src"))
            if c.get("disabled") or tr.get("muted"):
                continue
            if not p or not p.exists():
                warnings.append(f"{c['id']}: its image is missing ({p})")
                continue
            S, E = F(c["start"]), min(F(c["end"]), length_f)
            if E > S:
                items.append({"c": c, "path": place(p, "pic"), "S": S, "E": E})
        ls = lanes(items)
        for i, lane in enumerate(ls):
            name = f"{tr.get('label') or tr['id']}{f' {i + 1}' if len(ls) > 1 else ''}"
            t = el(v, "track", MZ__TrackName=name)
            lt = {"name": name, "clips": []}
            for x in lane:
                c, in0 = x["c"], F(x["c"].get("src_from") or 0)
                item = clipitem(t, c.get("label") or c["id"], x["path"], x["S"], x["E"], in0, in0 + x["E"] - x["S"],
                                LABEL["overlay"], alpha=True)
                keys = fade_keys(c["start"], c["end"], c.get("fade_in"), c.get("fade_out"), x["S"], x["E"], in0, fps)
                if keys:
                    opacity_filter(item, keys)
                lt["clips"].append({"name": c.get("label") or c["id"], "color": RESOLVE_COLOR[LABEL["overlay"]]})
            el(t, "enabled", "TRUE")
            el(t, "locked", "FALSE")
            layout["video"].append(lt)
        report_overlays.append({"track": tr["id"], "label": tr.get("label"), "clips": len(items), "lanes": len(ls)})

    # the rendered video, switched off on the top track, to compare
    ref_video = sess.path((tl.get("reference") or {}).get("video"))
    if ref_video and ref_video.exists():
        name = f"REFERENCE video ({ref_video.stem})"
        t = el(v, "track", MZ__TrackName="Reference")
        n = min(length_f, frames_of(ref_video))
        clipitem(t, name, place(ref_video, "ref"), 0, n, 0, n, LABEL["reference"], enabled=False)
        el(t, "enabled", "TRUE")
        el(t, "locked", "FALSE")
        layout["video"].append({"name": "Reference", "clips": [{"name": name, "color": RESOLVE_COLOR[LABEL["reference"]]}]})
        refs.append({"name": name, "video": True})

    # audio: every lane of every track as an exploded stereo pair
    a = el(m, "audio")
    el(a, "numOutputChannels", 2)
    af = el(a, "format")
    asc = el(af, "samplecharacteristics")
    el(asc, "depth", 24)
    el(asc, "samplerate", SR)
    outs = el(a, "outputs")
    for i in (1, 2):
        g = el(outs, "group")
        el(g, "index", i)
        el(g, "numchannels", 1)
        el(g, "downmix", 0)
        ch_ = el(g, "channel")
        el(ch_, "index", i)
    report_tracks = []

    def stereo_pair(name, lane_items, emit):
        # Premiere joins each pair back into one stereo track; Resolve keeps two mono tracks, so each clip is panned
        # to its channel's side (centred, the stereo image would collapse and the level shift by up to 3 dB)
        for ch in (1, 2):
            t = el(a, "track", MZ__TrackName=name, currentExplodedTrackIndex=ch - 1, totalExplodedTrackCount=2,
                   premiereTrackType="Stereo")
            lt = {"name": f"{name} {'L' if ch == 1 else 'R'}", "pan": -1 if ch == 1 else 1, "clips": []}
            for x in lane_items:
                lt["clips"].append(emit(t, x, ch))
                if nle == "resolve":
                    pan_filter(t.findall("clipitem")[-1], lt["pan"])
            layout["audio"].append(lt)
            el(t, "enabled", "TRUE")
            el(t, "locked", "FALSE")
            el(t, "outputchannelindex", ch)

    def emit_clip(t, x, ch):
        c, n = x["c"], x["E"] - x["S"]
        in_f = int(round(x["in"] * fps))
        ticks = (int(round(x["in"] * TICKS)), int(round((x["in"] + n / fps) * TICKS)))
        name, lab = f"{c['id']} · {c.get('label', '')}".strip(" ·"), LABEL.get(x["tr"]["id"], "Iris")
        it = clipitem(t, name, x["path"], x["S"], x["E"], in_f, in_f + n, lab, enabled=not x["muted"], ticks=ticks,
                      stereo="stereo", ch=ch)
        keys, static = keyframes(x, fps)
        levels_filter(it, keys, static)
        return {"start": x["S"], "name": name, "color": RESOLVE_COLOR[lab]}

    for tr in audio_tracks:
        ls = lanes(sound.get(tr["id"], []))
        for i, lane in enumerate(ls):
            stereo_pair(f"{tr.get('label') or tr['id']}{f' {i + 1}' if len(ls) > 1 else ''}", lane, emit_clip)
        report_tracks.append({"track": tr["id"], "label": tr.get("label"), "lanes": len(ls),
                              "clips": sum(len(x) for x in ls),
                              "muted": sum(1 for x in sound.get(tr["id"], []) if x["muted"])})

    def emit_ref(t, r, ch):
        n = min(length_f, round(info(r["path"])["duration"] * fps) - r["from"])
        it = clipitem(t, r["name"], r["path"], 0, n, r["from"], r["from"] + n, LABEL["reference"], enabled=False,
                      stereo="stereo", ch=ch)
        levels_filter(it, [], 1.0)
        return {"start": 0, "name": r["name"], "color": RESOLVE_COLOR[LABEL["reference"]]}

    for r in refs:
        if not r.get("video"):
            stereo_pair(r["name"], [r], emit_ref)

    # markers: the timeline's, and the shots to render again
    for mk in next((t.get("items", []) for t in tl.get("tracks", []) if t.get("kind") == "markers"), []):
        mm = el(seq, "marker")
        el(mm, "comment", "")
        el(mm, "name", mk.get("label", ""))
        el(mm, "in", F(mk["t"]))
        el(mm, "out", -1)
    for it in pic_items:
        if it["c"].get("stale"):
            mm = el(seq, "marker")
            el(mm, "comment", it["c"]["stale"])
            el(mm, "name", f"RENDER AGAIN: {it['c'].get('label') or it['c']['id']}")
            el(mm, "in", F(it["c"]["start"]))
            el(mm, "out", -1)

    xml_path = out / f"{slug}.xml"
    used = {Path(u).name for u in files.ids}
    for other in out.glob("*.xml"):                    # the other sequences of this folder keep their media
        if other.name != xml_path.name and not is_junk(other.name):
            used |= xml_media(other)
    for f in media.iterdir():
        if f.is_file() and not f.name.startswith(".") and f.name not in used:
            f.unlink()
    ET.indent(xm, space="\t")
    xml_path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'
                        + ET.tostring(xm, encoding="unicode") + "\n", encoding="utf-8")
    check(xml_path)
    names = out / "resolve_names.py"
    if nle == "resolve":
        names.write_text(RESOLVE_NAMES.replace("TITLE", title.replace('"', "'"))
                         .replace("LAYOUT_JSON", repr(json.dumps(layout, ensure_ascii=False))), encoding="utf-8")
    elif names.exists():
        names.unlink()

    n_shots = sum(1 for i in pic_items if not i.get("black"))
    rep = {"schema": "super-parallax/export/1", "nle": nle, "format": "fcp7-xml (xmeml 4)", "made": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "title": title, "xml": str(xml_path), "timeline": str(sess.timeline_path), "fps": fps, "frame": frame,
           "length": length_f,
           "picture": {"version": version, "shots": n_shots, "blacks": len(pic_items) - n_shots, "faded": n_faded,
                       "overlays": report_overlays, "stale": [i["c"]["id"] for i in pic_items if i["c"].get("stale")]},
           "sound": {"tracks": report_tracks, "bounced": n_bounced, "padded": n_padded,
                     "levels": "the project's mixer" if levels else "the timeline's fields (no ducking)",
                     "master_gain_db": levels.get("gain_db")},
           "reference": [r["name"] for r in refs], "in_place": in_place, "path_prefix": path_prefix,
           "layout": layout, "warnings": warnings, "notes": notes}
    below, ups, res_note = resolution_of(sess.root, sess.timeline_path)
    rep["warnings"] += below
    rep["notes"].append(res_note)
    rep["upscaled"] = ups
    for w in below:
        log(f"WARNING: {w}")
    before = {}
    try:                                    # where an earlier export of this folder was shared: the link still holds
        before = json.loads((out / "export.json").read_text(encoding="utf-8"))
        if before.get("shared"):
            rep["shared"] = before["shared"]
    except (OSError, ValueError):
        pass
    # the folder's sequences: the parallel cuts exported into it before (while their XML is there), and this one
    seqs = [r for r in (before.get("package") or ([before] if before.get("xml") else []))
            if (out / Path(r["xml"]).name).exists()]
    me = {k: v for k, v in rep.items() if k not in ("package", "shared")}
    at = next((i for i, r in enumerate(seqs) if Path(r["xml"]).name == xml_path.name), None)
    if at is None:
        seqs.append(me)
    else:
        seqs[at] = me
    if len(seqs) > 1:
        rep["package"] = seqs
    (out / "export.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "README.txt").write_text(package_text(seqs, readme), encoding="utf-8")
    (out / "LEIA-ME.txt").write_text(package_text(seqs, leia_me, pt=True), encoding="utf-8")
    scrub(out)
    return rep


def xml_media(xml_path: Path) -> set:
    """the names of the files an XML points at"""
    try:
        root = ET.parse(xml_path).getroot()
    except (OSError, ET.ParseError):
        return set()
    return {unquote(e.text or "").rstrip("/").rsplit("/", 1)[-1] for e in root.iter("pathurl")}


def package_text(reps: list, one, pt: bool = False) -> str:
    """A folder's README: one sequence's, or the list of its sequences and then each one's."""
    if len(reps) == 1:
        return one(reps[0], reps[0]["frame"])
    head = ([f"Esta pasta tem {len(reps)} sequências da mesma peça, um XML para cada, com a mídia junta em media/:"] if pt
            else [f"This folder holds {len(reps)} sequences of the same piece, one XML each, sharing media/:"])
    head += [f"  - {Path(r['xml']).name}: {r['title']}" for r in reps]
    head += ["", "Importe cada XML do mesmo jeito; abaixo, o que há em cada um." if pt else
             "Import each XML the same way; below, what each one holds.", ""]
    sep = "\n" + "=" * 100 + "\n\n"
    return "\n".join(head) + sep + sep.join(one(r, r["frame"]) for r in reps)


# macOS's own files, which never belong in a package: every "._x" (the AppleDouble file macOS writes beside each file on
# an exFAT or FAT drive, for its extended attributes), and these
JUNK = (".DS_Store", ".AppleDouble", "__MACOSX", ".Spotlight-V100", ".fseventsd", ".Trashes")


def is_junk(name: str) -> bool:
    return name.startswith("._") or name in JUNK


def files_in(folder: Path, suffix: str = "") -> list[Path]:
    """a folder's files, without macOS's junk (on exFAT every file has a `._x` twin, which also ends in .wav…)"""
    return sorted(f for f in Path(folder).iterdir() if f.is_file() and not is_junk(f.name) and f.name.endswith(suffix))


def scrub(folder: Path) -> int:
    """delete macOS's junk from a package, so it never travels with it (a copy, a zip, an upload)"""
    n = 0
    for f in sorted(Path(folder).rglob("*"), key=lambda p: -len(p.parts)):
        if is_junk(f.name) and (f.is_file() or f.is_symlink()):
            f.unlink()
            n += 1
        elif is_junk(f.name) and f.is_dir():
            shutil.rmtree(f)
            n += 1
    return n


def keyframes(x: dict, fps: int) -> tuple[list, float]:
    """The clip's volume curve as Audio Levels keyframes: `when` in frames from the start of the media (Premiere's
    convention), one per frame at most, with a key on the clip's first and last frame."""
    S, E, in_sec = x["S"], x["E"], x["in"]
    pts = sorted((t, db) for t, db in x["curve"])
    if not pts:
        return [], 1.0
    t0, t1 = S / fps, E / fps
    inside = [(t, db) for t, db in pts if t0 < t < t1]
    seq = [(t0, interp(pts, t0)), *inside, (t1, interp(pts, t1))]
    if max(db for _, db in seq) - min(db for _, db in seq) < 0.1:
        return [], lin(seq[0][1])
    keys: dict[int, float] = {}
    for t, db in seq:
        when = int(round((in_sec + (t - t0)) * fps))
        keys[when] = lin(db)                             # within one frame, the later value wins
    out = sorted(keys.items())
    return out, out[0][1]


def fallback_bounce(c: dict, src: Path, dst: Path, pad: float, warnings: list) -> Path:
    """Without the project's bounce: ffmpeg's take on the clip's processing (the ramp and the filter sweep are left
    out, and its filters are not the mixer's)."""
    frm = float(c.get("from") or 0.0)
    pre = ["-ss", f"{frm:.6f}"] + (["-to", f"{float(c['to']):.6f}"] if c.get("to") is not None else [])
    chain = []
    r = float(c.get("rate") or 1.0)
    if r != 1.0:
        chain += [f"asetrate={SR * r:.3f}", f"aresample={SR}"]
    if c.get("reverse"):
        chain.append("areverse")
    if c.get("highpass"):
        chain.append(f"highpass=f={c['highpass']}")
    if c.get("lowpass"):
        chain.append(f"lowpass=f={c['lowpass']}")
    if c.get("pan"):
        p = (float(c["pan"]) + 1) * math.pi / 4
        chain.append(f"pan=stereo|c0={math.cos(p) * 1.414:.4f}*c0|c1={math.sin(p) * 1.414:.4f}*c1")
    if pad > 1e-6:
        chain.append(f"adelay={pad * 1000:.3f}|{pad * 1000:.3f}")
    left = [k for k in ("ramp", "lowpass_env") if c.get(k)]
    if left:
        warnings.append(f"{c['id']}: bounced without its {' and '.join(left)} (no `bounce` in the project's adapter)")
    return to_wav(src, dst, af=",".join(chain) or None, pre=pre)


def check(xml_path: Path) -> None:
    """The file parses, every clip's file is defined before it is referenced, and clip ids are unique."""
    root = ET.parse(xml_path).getroot()
    seen, defined = set(), set()
    for it in root.iter("clipitem"):
        if it.get("id") in seen:
            raise ExportError(f"super-parallax: export bug: clip id {it.get('id')} twice")
        seen.add(it.get("id"))
        f = it.find("file")
        if f is None:
            raise ExportError(f"super-parallax: export bug: {it.get('id')} has no file")
        if f.find("pathurl") is not None:
            defined.add(f.get("id"))
        elif f.get("id") not in defined:
            raise ExportError(f"super-parallax: export bug: {f.get('id')} used before it is defined")


def resolution_of(root: Path, timeline: Path) -> tuple[list[str], list[dict], str]:
    """what the project's last resolution check (`super-parallax resolution`) says: the layers below HD (warnings),
    the AI upscales, and a one-line summary"""
    f = Path(root) / ".superparallax" / "resolution" / "resolution.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], [], ("No resolution check on record (`super-parallax resolution`): the images weren't checked "
                        "against the delivered size.")
    rows = data.get("layers", [])
    when = datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    other = "" if Path(data.get("timeline", "")) == Path(timeline) else f" (of another timeline: {data.get('timeline')})"
    shots = lambda r: ", ".join(dict.fromkeys(r.get("shots") or []))
    below = [f"{r['layer']} ({shots(r)}) is below HD: drawn at {r['hd']:.2f}x its own pixels even in a 1920-wide "
             "picture, so it looks soft in every version" for r in rows if r.get("tier") == "below HD"]
    ups = [{"layer": r["layer"], "shots": list(dict.fromkeys(r.get("shots") or [])), **r["upscaled"]}
           for r in rows if r.get("upscaled")]
    n = lambda t: sum(1 for r in rows if r.get("tier") == t)
    note = (f"Resolution check of {when}{other}: {n('below HD')} layer(s) below HD, {n('HD only')} holding HD but not "
            f"{data.get('deliver', 3840)} wide, {len(ups)} AI upscale(s).")
    return below, ups, note


RESOLVE_NAMES = '''"""Super Parallax: names and colours the tracks and clips of "TITLE" in DaVinci Resolve.

Resolve reads neither track names nor clip colours from an FCP7 XML. Run this once, after File > Import > Timeline...,
with that timeline open: Workspace > Console, choose Py3, and type
    exec(open("/path/to/resolve_names.py").read())
It also pans each clip to its channel's side, as the XML already does: running it again changes nothing.
"""
import json

LAYOUT = json.loads(LAYOUT_JSON)

try:
    resolve
except NameError:
    import DaVinciResolveScript as bmd
    resolve = bmd.scriptapp("Resolve")
project = resolve.GetProjectManager().GetCurrentProject()
timelines = [project.GetTimelineByIndex(i) for i in range(1, project.GetTimelineCount() + 1)]
tl = project.GetCurrentTimeline()                   # the open one, if it is this cut (imported twice: "<title> 2")
if not (tl and tl.GetName().startswith(LAYOUT["timeline"])):
    tl = next((t for t in timelines if t.GetName() == LAYOUT["timeline"]), None) or tl
t0 = tl.GetStartFrame()
done, missing = 0, []
for kind in ("video", "audio"):
    for i, want in enumerate(LAYOUT[kind], 1):
        if i > tl.GetTrackCount(kind):
            missing.append(f"{kind} track {i}")
            continue
        tl.SetTrackName(kind, i, want["name"])
        items = [x for x in tl.GetItemListInTrack(kind, i) or [] if x.GetMediaPoolItem()]
        if kind == "video":
            pairs = zip(items, want["clips"])
        else:                                   # sounds by where they start, in frames from the timeline's start
            at = {c["start"]: c for c in want["clips"]}
            pairs = [(x, at.get(int(round(x.GetStart() - t0)))) for x in items]
        for x, c in pairs:
            if not c:
                continue
            x.SetName(c["name"])
            x.SetClipColor(c["color"])
            if kind == "audio":
                x.SetProperties({"AudioPan": 100.0 * want["pan"]})
            done += 1
result = {"timeline": tl.GetName(), "clips": done, "missing": missing}
print(f"{tl.GetName()}: {done} clips named and coloured" + (f"; not found: {', '.join(missing)}" if missing else ""))
'''


def picture_lines(pic: dict, pt: bool) -> list:
    """the README's lines on the blacks, the fades and the tracks over the picture, when the sequence has them"""
    out = []
    if pic.get("blacks"):
        out.append(f"             {pic['blacks']} preto(s): vazios na V1 (o editor mostra preto)" if pt else
                   f"            {pic['blacks']} black(s): gaps on V1 (the NLE shows black)")
    if pic.get("faded"):
        out.append(f"             {pic['faded']} plano(s) com fade de ou para o preto: keyframes de Opacidade no clipe" if pt else
                   f"            {pic['faded']} shot(s) fade from or to black: Opacity keyframes on the clip")
    v = 2
    for o in pic.get("overlays") or []:
        tracks = f"V{v}" if o["lanes"] <= 1 else f"V{v}-V{v + o['lanes'] - 1}"
        out.append(f"  {tracks:<10} {o.get('label') or o['track']}: {o['clips']} clipe(s) por cima da imagem, com a "
                   f"transparência; entrada e saída em keyframes de Opacidade" if pt else
                   f"  {tracks:<9} {o.get('label') or o['track']}: {o['clips']} clip(s) over the picture, with their "
                   f"alpha; in and out as Opacity keyframes")
        v += max(1, o["lanes"])
    return out


def readme(rep: dict, frame) -> str:
    snd, resolve = rep["sound"], rep.get("nle") == "resolve"
    xml, prefix = Path(rep["xml"]).name, rep.get("path_prefix")
    if resolve:
        open_it = [
            f"  In DaVinci Resolve: File > Import > Timeline..., choose {xml}, and keep \"Automatically import source",
            f"  clips into media pool\" on. You get one timeline ({frame[0]}x{frame[1]}, {rep['fps']} fps, 48 kHz).",
            *(["  The paths in it are already where the folder will be: " + prefix] if prefix else
              ["  If the media shows as offline (it will on another computer): in the Media Pool, select every clip,",
               "  right-click > Relink Selected Clips... and choose the media/ folder: every file is in it."]),
            "  Resolve reads neither track names nor clip colours from the XML. To get them, with the timeline open:",
            "  Workspace > Console, choose Py3, and type",
            f"    exec(open(\"{prefix or '<this folder>'}/resolve_names.py\").read())",
        ]
    else:
        open_it = [
            f"  In Premiere: File > Import..., choose {xml}. You get a bin with one sequence",
            f"  ({frame[0]}x{frame[1]}, {rep['fps']} fps, 48 kHz).",
            *(["  The paths in it are already where the folder will be: " + prefix] if prefix else
              ["  If the media shows as offline (it will on another computer): in the Link Media dialog, locate the first",
               "  file in media/ and keep \"Relink others automatically\" on: every file is in that one folder."]),
            "  For DaVinci Resolve, ask for the Resolve version of this folder: there, this one plays stereo centred.",
        ]
    lines = [
        f"{rep['title']}: the cut for {'DaVinci Resolve' if resolve else 'Premiere Pro'}",
        f"Made {rep['made'][:16].replace('T', ' ')} by Super Parallax from {rep['timeline']}",
        "",
        "OPEN IT",
        *open_it,
        "",
        "WHAT IS IN THE " + ("TIMELINE" if resolve else "SEQUENCE"),
        f"  V1        the picture: every shot's render ({rep['picture']['version']}), with its dissolves",
        *picture_lines(rep["picture"], pt=False),
    ]
    for t in snd["tracks"]:
        lines.append(f"  {t.get('label') or t['track']:<9} {t['clips']} clips on {t['lanes']} stereo track(s)"
                     + (" (two mono tracks each, L and R, panned)" if resolve else "")
                     + (f", {t['muted']} switched off (muted in the edit)" if t["muted"] else ""))
    for r in rep["reference"]:
        lines.append(f"  {r}: switched off; turn it on to compare")
    lines += [
        "",
        "SOUND",
        "  Every clip is the original sound with its in and out points, so you can slip, trim and extend it.",
        f"  Volume is on each clip as Audio Levels keyframes, from {snd['levels']}: the clip's own volume, its fades,",
        "  its automation, the ducking under the narration, the track's level and the loudness gain"
        + (f" ({snd['master_gain_db']:+.2f} dB)." if snd.get("master_gain_db") is not None else "."),
        f"  {snd['bounced']} clips carry processing an editor can't rebuild (reversed, varispeed, a filter or its sweep,",
        "  a pan): they are bounced (media/bounce_*), with the processing in the file, so you can still move, trim",
        "  and fade them.",
        "  Not reproduced: the mixer's final limiter (peaks may go about 1 dB higher). The reference mix is exact.",
        "  Sounds start on the nearest frame: one may land up to half a frame from where the mix has it."
        if resolve else "  Narration lands to the sample (Premiere reads the sub-frame in points); other NLEs round to the frame.",
        *([f"  {snd['padded']} sounds start between two frames with nothing before them in their file: they come with",
           "  silence ahead up to that frame (media/pad_*), so their attack isn't cut."] if snd.get("padded") else []),
    ]
    if rep["picture"]["stale"]:
        lines += ["", "OUT OF DATE",
                  "  These shots' renders don't match the cut any more (there's a RENDER AGAIN marker on each):",
                  *[f"  - {s}" for s in rep["picture"]["stale"]]]
    if rep.get("upscaled"):
        lines += ["", "IMAGES ENLARGED BY AI",
                  "  No bigger original of these exists anywhere we looked; they were enlarged with an AI model",
                  "  (Upscayl) and checked by eye. Tell us if one looks wrong:",
                  *[f"  - {u['layer']} ({', '.join(u['shots'])}): x{u['factor']:g}" for u in rep["upscaled"]]]
    if rep["warnings"]:
        lines += ["", "WARNINGS", *[f"  - {w}" for w in rep["warnings"]]]
    if rep["notes"]:
        lines += ["", "NOTES", *[f"  - {n}" for n in rep["notes"]]]
    return "\n".join(lines) + "\n"


def leia_me(rep: dict, frame) -> str:
    """README.txt in Brazilian Portuguese, for an editor who reads it first (LEIA-ME.txt)."""
    snd = rep["sound"]
    origem = "do mixer do projeto" if snd["levels"] == "the project's mixer" else "dos campos da timeline (sem ducking)"
    nomes = {"narration": "narração", "music": "música", "sfx": "efeitos"}
    resolve = rep.get("nle") == "resolve"
    xml, prefix = Path(rep["xml"]).name, rep.get("path_prefix")
    if resolve:
        abrir = [
            f"  No DaVinci Resolve: File > Import > Timeline..., escolha {xml} e deixe marcado \"Automatically import",
            f"  source clips into media pool\". Entra uma timeline ({frame[0]}x{frame[1]}, {rep['fps']} fps, 48 kHz).",
            *(["  Os caminhos dentro dele já apontam para onde a pasta vai ficar: " + prefix] if prefix else
              ["  Se a mídia aparecer offline (em outro computador vai aparecer): no Media Pool, selecione todos os",
               "  clipes, clique com o botão direito > Relink Selected Clips... e escolha a pasta media/: está tudo nela."]),
            "  O Resolve não lê do XML os nomes das faixas nem as cores dos clipes. Para tê-los, com a timeline aberta:",
            "  Workspace > Console, escolha Py3 e digite",
            f"    exec(open(\"{prefix or '<esta pasta>'}/resolve_names.py\").read())",
        ]
    else:
        abrir = [
            f"  No Premiere: Arquivo > Importar... (File > Import...), escolha {xml}. Entra um bin com uma",
            f"  sequência ({frame[0]}x{frame[1]}, {rep['fps']} fps, 48 kHz).",
            *(["  Os caminhos dentro dele já apontam para onde a pasta vai ficar: " + prefix] if prefix else
              ["  Se a mídia aparecer offline (em outro computador vai aparecer): na janela Vincular mídia (Link Media),",
               "  localize o primeiro arquivo da pasta media/ e deixe marcado \"Revincular outros automaticamente\"",
               "  (Relink others automatically): todos os arquivos estão nessa mesma pasta."]),
            "  Para o DaVinci Resolve, peça a versão desta pasta para o Resolve: nele, esta toca o estéreo no centro.",
        ]
    lines = [
        f"{rep['title']}: o corte para o {'DaVinci Resolve' if resolve else 'Premiere Pro'}",
        f"Feito em {rep['made'][:16].replace('T', ' ')} pelo Super Parallax a partir de {rep['timeline']}",
        "",
        "COMO ABRIR",
        *abrir,
        "",
        "O QUE ESTÁ NA " + ("TIMELINE" if resolve else "SEQUÊNCIA"),
        f"  V1         a imagem: o render de cada plano ({rep['picture']['version']}), com as fusões (dissolves)",
        *picture_lines(rep["picture"], pt=True),
    ]
    for t in snd["tracks"]:
        lines.append(f"  {t.get('label') or nomes.get(t['track'], t['track']):<10} {t['clips']} clipes em {t['lanes']} faixa(s) estéreo"
                     + (" (cada uma, duas faixas mono, L e R, com pan)" if resolve else "")
                     + (f", {t['muted']} desligado(s) (mudos na edição)" if t["muted"] else ""))
    for r in rep["reference"]:
        lines.append(f"  {r}: desligada; ligue para comparar")
    lines += [
        "",
        "SOM",
        "  Cada clipe é o som original com seus pontos de entrada e saída: dá para deslizar, aparar e estender.",
        f"  O volume está em cada clipe como keyframes de Audio Levels, vindos {origem}: o volume do próprio",
        "  clipe, os fades, a automação, o ducking sob a narração, o nível da faixa e o ganho de loudness"
        + (f" ({snd['master_gain_db']:+.2f} dB).".replace(".", ",", 1) if snd.get("master_gain_db") is not None else "."),
        f"  {snd['bounced']} clipes têm processamento que o editor não refaz (invertido, varispeed, filtro ou varredura",
        "  de filtro, pan): vêm renderizados (media/bounce_*), com o processamento no arquivo; ainda dá para mover,",
        "  aparar e fazer fade.",
        "  Não reproduzido: o limitador final do mixer (os picos podem passar cerca de 1 dB). A mixagem de",
        "  referência é exata.",
        *(["  Os sons começam no quadro mais próximo: um pode cair até meio quadro de onde a mixagem o põe."] if resolve else
          ["  A narração cai na amostra exata (o Premiere lê pontos de entrada abaixo do quadro); outros editores",
           "  arredondam para o quadro."]),
        *([f"  {snd['padded']} sons começam entre dois quadros sem nada antes deles no arquivo: vêm com silêncio na frente",
           "  até esse quadro (media/pad_*), para o ataque não ser cortado."] if snd.get("padded") else []),
    ]
    if rep["picture"]["stale"]:
        lines += ["", "DESATUALIZADOS",
                  "  Os renders destes planos não batem mais com o corte (há um marcador RENDER AGAIN em cada um):",
                  *[f"  - {x}" for x in rep["picture"]["stale"]]]
    if rep.get("upscaled"):
        lines += ["", "IMAGENS AMPLIADAS POR IA",
                  "  Não achamos original maior destas imagens; foram ampliadas com um modelo de IA (Upscayl) e",
                  "  conferidas a olho. Avise se alguma parecer errada:",
                  *[f"  - {u['layer']} ({', '.join(u['shots'])}): x{u['factor']:g}" for u in rep["upscaled"]]]
    if rep["warnings"]:
        lines += ["", "AVISOS (em inglês)", *[f"  - {w}" for w in rep["warnings"]]]
    return "\n".join(lines) + "\n"
