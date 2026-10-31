"""The editor view's data: a project's timeline (written by its plan script) and the director's edits beside it.

    edit/part1/
        timeline.json   super-parallax/timeline/1, written by the project's plan script (never by this tool)
        edits.json      super-parallax/edits/1, written by this tool: the director's changes, per clip id, plus rounds

An edit is cumulative and keyed by the clip's stable id: {"dt": +0.40, "gain_db": -3, "mute": true, "disable": true,
"trim_in": 0.5, "trim_out": 0.2, "fade_in": 1.2, "fade_out": 0.8, "query": {"frame": "0:1.2,0,0", "hide": "veil"}}.
Three more shape the cut itself: "split": [source times] cuts a clip in parts (<id>~1, <id>~2, ... each with edits of
its own, and splittable again), "after": "<id>" puts a shot right after another (the gap closes, the rest ripples) and
"remove": true takes a shot out closing the gap. A clip that was split no longer exists in the timeline, only its
parts do, but its own id still takes edits (the parts inherit them): `known_ids`.
A whole track's edit is kept apart, under `tracks`: {"music": {"gain_db": -2, "mute": true}}.
The project's plan script applies them after its own computation, so edits survive the agent recomputing
everything, and re-exports the timeline. Every change goes through Session.apply(op), under a directory lock.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .. import adapter
from ..util import Lock, now_iso, short_time, write_json

T_SCHEMA = "super-parallax/timeline/1"
E_SCHEMA = "super-parallax/edits/1"
FIELDS = {"dt": float, "gain_db": float, "mute": bool, "disable": bool, "trim_in": float, "trim_out": float,
          "fade_in": float, "fade_out": float, "query": dict,
          "src": str, "src_from": float,   # src: troca o arquivo do som por uma alternativa (src_from: onde ela começa)
          "split": list, "after": str, "remove": bool}
TRACK_FIELDS = {"gain_db": float, "mute": bool}
PART = "~"                                                       # joins a clip's id to its part number: shot.4~2
NUMS = ("dt", "gain_db", "trim_in", "trim_out", "src_from")      # 0 means "as the plan has it", so it drops out



class TimelineError(SystemExit):
    pass


def fmt_t(t) -> str:
    if t is None:
        return "–"
    m, s = divmod(abs(float(t)), 60)
    return f"{'-' if t < 0 else ''}{int(m)}:{s:05.2f}"


class Session:
    def __init__(self, timeline: Path | str):
        p = Path(timeline).expanduser().resolve()
        self.timeline_path = p
        self.dir = p.parent
        self.edits_path = self.dir / "edits.json"
        self.id = hashlib.sha1(str(p).encode()).hexdigest()[:12]
        self.root = adapter.find_project(self.dir) or self.dir

    # ------------------------------------------------------------------ the timeline (read only)
    def timeline(self) -> dict:
        try:
            t = json.loads(self.timeline_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise TimelineError(f"super-parallax: no timeline at {self.timeline_path}")
        except json.JSONDecodeError as e:
            raise TimelineError(f"super-parallax: {self.timeline_path} is not valid JSON: {e}")
        if t.get("schema") != T_SCHEMA:
            raise TimelineError(f"super-parallax: {self.timeline_path} is not a timeline (schema {T_SCHEMA})")
        return t

    def timeline_mtime(self) -> float:
        try:
            return self.timeline_path.stat().st_mtime
        except FileNotFoundError:
            return 0.0

    def clips(self, tl: dict | None = None) -> dict:
        tl = tl or self.timeline()
        out = {}
        for tr in tl.get("tracks", []):
            for c in tr.get("clips", []):
                out[c["id"]] = {**c, "track": tr["id"], "kind": tr.get("kind")}
        return out

    def known_ids(self, tl: dict | None = None) -> set:
        """Every id an edit may name: the timeline's clips and the clips they were split from (`a~1~2` comes from `a~1`,
        which comes from `a`)."""
        ids = set(self.clips(tl))
        for cid in list(ids):
            ids.update(ancestors(cid))
        return ids

    def problems(self, tl: dict | None = None) -> list[str]:
        tl = tl or self.timeline()
        errs, seen = [], set()
        for tr in tl.get("tracks", []):
            if "id" not in tr or "kind" not in tr:
                errs.append(f"a track without id/kind: {json.dumps(tr)[:80]}")
                continue
            for c in tr.get("clips", []):
                cid = c.get("id")
                if not cid:
                    errs.append(f"track {tr['id']}: a clip without an id")
                elif cid in seen:
                    errs.append(f"clip id {cid!r} appears twice (ids must be unique and stable)")
                seen.add(cid)
                if tr["kind"] == "audio" and not all(k in c for k in ("src", "from", "to", "at")):
                    errs.append(f"{cid}: an audio clip needs src, from, to and at")
                if tr["kind"] == "picture" and not all(k in c for k in ("start", "end")):
                    errs.append(f"{cid}: a picture clip needs start and end")
        return errs

    def path(self, p: str | None) -> Path | None:
        if not p:
            return None
        q = Path(p)
        return q if q.is_absolute() else (self.root / q)

    # ------------------------------------------------------------------ the edits
    def load(self) -> dict:
        try:
            doc = json.loads(self.edits_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            doc = {}
        doc.setdefault("schema", E_SCHEMA)
        doc.setdefault("clips", {})
        doc.setdefault("tracks", {})
        doc.setdefault("rounds", [{"n": 1, "opened": now_iso(), "sent": None}])
        doc.setdefault("rev", 0)
        return doc

    def apply(self, op: dict) -> tuple[dict, dict]:
        with Lock(self.dir):
            doc = self.load()
            fn = OPS.get(op.get("op"))
            if not fn:
                raise ValueError(f"unknown op {op.get('op')!r}; known: {sorted(OPS)}")
            result = fn(self, doc, op) or {}
            doc["rev"] = doc.get("rev", 0) + 1
            doc["updated"] = now_iso()
            write_json(self.edits_path, doc)
        return doc, result

    def unsent(self, doc: dict | None = None) -> list[str]:
        doc = doc or self.load()
        return changes(last_snapshot(doc), state(doc))


def ancestors(cid: str) -> list[str]:
    parts = cid.split(PART)
    return [PART.join(parts[:i]) for i in range(1, len(parts))]


def lost_moves(edits: dict, known: set) -> list[tuple[str, str]]:
    """Shots moved to just after a clip that is not in the timeline (any more): (shot, target). The plan leaves them
    where they were, so they are reported, never applied in silence."""
    return [(cid, v["after"]) for cid, v in edits.items()
            if isinstance(v, dict) and cid in known and v.get("after") not in (None, "^") and v["after"] not in known]


def state(doc: dict) -> dict:
    """Everything the director has set, in one dict: clips by id, tracks as "track:<id>"."""
    return {**doc.get("clips", {}), **{f"track:{k}": v for k, v in doc.get("tracks", {}).items()}}


def last_snapshot(doc: dict) -> dict:
    sent = [r for r in doc["rounds"] if r.get("sent")]
    return sent[-1].get("snapshot", {}) if sent else {}


def changes(before: dict, after: dict) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


# ---------------------------------------------------------------------- operations
def _clean(values: dict, fields: dict = FIELDS) -> dict:
    out = {}
    for k, v in values.items():
        if k not in fields:
            raise ValueError(f"unknown edit field {k!r}; known: {sorted(fields)}")
        if v is None:                        # null clears a field
            continue
        if k == "query":
            if not isinstance(v, dict):
                raise ValueError("query must be an object of scene query keys")
            v = {str(a): str(b) for a, b in v.items() if b is not None}
            if v:
                out[k] = v
            continue
        if k == "split":
            if not isinstance(v, (list, tuple)):
                raise ValueError("split must be a list of source times")
            ts = sorted({round(float(t), 4) for t in v if t is not None})
            if any(t < 0 for t in ts):
                raise ValueError("split times must not be negative")
            if ts:
                out[k] = ts
            continue
        v = fields[k](v)
        if k == "after":
            v = v.strip()
        if k in NUMS:
            v = round(v, 3)
            if abs(v) < 1e-4:
                continue
        elif k in ("fade_in", "fade_out"):
            v = round(max(0.0, v), 3)
        elif not v:
            continue
        out[k] = v
    return out


def _set_one(s: Session, clips: dict, cid: str, values: dict, known: set) -> dict:
    """Merge `values` into the edit of `cid` in `clips` (the edits document's clips). Validates before touching it."""
    if cid not in known:
        raise KeyError(f"no clip {cid!r} in the timeline")
    new = dict(values or {})
    tgt = new.get("after")
    if tgt:
        if tgt != "^" and tgt not in known:
            raise KeyError(f"no clip {tgt!r} in the timeline")
        if tgt == cid or tgt.startswith(cid + PART):
            raise ValueError(f"{cid} cannot go after itself")
    cur = clips.get(cid, {})
    if isinstance(new.get("query"), dict):     # query keys merge; an empty value or null removes the key
        q = {**cur.get("query", {}), **new["query"]}
        new["query"] = {k: v for k, v in q.items() if v not in (None, "")} or None
    vals = _clean({**cur, **new})
    if vals:
        clips[cid] = vals
    else:
        clips.pop(cid, None)
    return vals


def op_set_clip(s: Session, doc, op):
    cid = op["clip"]
    vals = _set_one(s, doc["clips"], cid, op.get("values", {}), s.known_ids())
    return {"clip": cid, "values": vals}


def op_set_clips(s: Session, doc, op):
    """Several clips at once (split every track at the playhead; re-anchor what hung on a shot that moves): all or
    none, and one undo for the page."""
    items = op.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("set_clips needs a list of items")
    known, clips = s.known_ids(), json.loads(json.dumps(doc["clips"]))
    done = [{"clip": it["clip"], "values": _set_one(s, clips, it["clip"], it.get("values", {}), known)} for it in items]
    doc["clips"] = clips
    return {"clips": done}


def op_reset_clip(s: Session, doc, op):
    doc["clips"].pop(op["clip"], None)
    return {"clip": op["clip"]}


def op_set_track(s: Session, doc, op):
    tid = op["track"]
    if tid not in {t.get("id") for t in s.timeline().get("tracks", [])}:
        raise KeyError(f"no track {tid!r} in the timeline")
    vals = _clean({**doc["tracks"].get(tid, {}), **op.get("values", {})}, TRACK_FIELDS)
    if vals:
        doc["tracks"][tid] = vals
    else:
        doc["tracks"].pop(tid, None)
    return {"track": tid, "values": vals}


def op_send(s: Session, doc, op):
    rnd = doc["rounds"][-1]
    rnd.update(sent=now_iso(), by=op.get("by"), snapshot=json.loads(json.dumps(state(doc))),
               changed=changes(last_snapshot({"rounds": doc["rounds"][:-1]}), state(doc)))
    if (op.get("message") or "").strip():
        rnd["message"] = op["message"].strip()
    doc["rounds"].append({"n": rnd["n"] + 1, "opened": now_iso(), "sent": None})
    return {"round": rnd["n"], "changed": len(rnd["changed"])}


def op_read(s: Session, doc, op):
    for r in doc["rounds"]:
        if r.get("sent") and not r.get("read"):
            r["read"], r["read_by"] = now_iso(), op.get("by", "agent")
    return {}


OPS = {"set_clip": op_set_clip, "set_clips": op_set_clips, "reset_clip": op_reset_clip, "set_track": op_set_track, "send": op_send,
       "read": op_read}


# ---------------------------------------------------------------------- the digest
def _frame_text(v: str) -> str:
    keys = []
    for part in filter(None, v.split(";")):
        t, _, rest = part.partition(":")
        s, x, y = (rest.split(",") + ["0", "0"])[:3]
        keys.append(f"{float(s) * 100:.0f}% {float(x):+.0f},{float(y):+.0f} px at {float(t):.2f} s")
    return "framing " + (" → ".join(keys) if keys else "removed")


def _query_text(before: dict, after: dict) -> list[str]:
    bits = []
    for k in sorted(set(before) | set(after)):
        b, a = before.get(k), after.get(k)
        if a == b:
            continue
        if k == "hide":
            was, now = set(filter(None, (b or "").split(","))), set(filter(None, (a or "").split(",")))
            if now - was:
                bits.append("hid layer(s) " + ", ".join(sorted(now - was)))
            if was - now:
                bits.append("showed layer(s) " + ", ".join(sorted(was - now)) + " again")
        elif k == "frame":
            bits.append(_frame_text(a or ""))
        else:
            bits.append(f"scene query {k}={a}" if a is not None else f"scene query {k} removed")
    return bits


def describe(cid: str, before: dict, after: dict, clip: dict | None) -> str:
    if cid.startswith("track:"):
        tid = cid.split(":", 1)[1]
        if not after:
            return f"track {tid}: back to the plan"
        bits = []
        if after.get("gain_db", 0.0) != before.get("gain_db", 0.0):
            bits.append(f"whole track volume {after.get('gain_db', 0.0):+.1f} dB from the plan")
        if after.get("mute") != before.get("mute"):
            bits.append("whole track muted" if after.get("mute") else "unmuted")
        return f"track {tid}: " + ", ".join(bits)
    label = f" “{clip['label']}”" if clip and clip.get("label") else ""
    where = ""
    if clip:
        at = clip.get("at", clip.get("start"))
        where = f" (now at {fmt_t(at)})" if at is not None else ""
    if not after:
        return f"reset    {cid}{label}: back to the plan"
    bits = []
    db, da = before.get("dt", 0.0), after.get("dt", 0.0)
    if da != db:
        bits.append(f"moved {da - db:+.2f} s{where}" + (f", {da:+.2f} s from the plan in all" if db else ""))
    gb, ga = before.get("gain_db", 0.0), after.get("gain_db", 0.0)
    if ga != gb:
        bits.append(f"volume {ga - gb:+.1f} dB" + (f" ({ga:+.1f} dB from the plan)" if gb else ""))
    if after.get("mute") != before.get("mute"):
        bits.append("muted" if after.get("mute") else "unmuted")
    if after.get("disable") != before.get("disable"):
        bits.append("switched off" if after.get("disable") else "back on")
    if after.get("remove") != before.get("remove"):
        bits.append("removed, the gap closed" if after.get("remove") else "back in")
    if after.get("after") != before.get("after"):
        a = after.get("after")
        bits.append(("moved to the start" if a == "^" else f"moved to just after {a}") if a else "back to its place in the order")
    if after.get("split") != before.get("split"):
        a = after.get("split") or []
        bits.append(f"split into {len(a) + 1} parts ({cid}~1…) at source time {', '.join(f'{t:.2f}' for t in a)} s"
                    if a else "joined again")
    for k, what in (("trim_in", "head"), ("trim_out", "tail")):
        b, a = before.get(k, 0.0), after.get(k, 0.0)
        if a != b:
            bits.append(f"{'trimmed' if a > 0 else 'lengthened'} {abs(a):.2f} s at the {what}" if a else
                        f"{what} back to the plan")
    for k, what in (("fade_in", "fade-in"), ("fade_out", "fade-out")):
        if after.get(k) != before.get(k):
            bits.append(f"{what} {after[k]:.2f} s" if k in after else f"{what} back to the plan")
    if after.get("src") != before.get("src"):
        bits.append(f"sound replaced by {Path(after['src']).name}" + (f" from {after['src_from']:.2f} s" if after.get("src_from") else "")
                    if after.get("src") else "back to the original sound")
    bits += _query_text(before.get("query", {}), after.get("query", {}))
    return f"{cid}{label}: " + ", ".join(bits)


def round_digest(s: Session, doc: dict, n: int) -> str:
    rnd = next(r for r in doc["rounds"] if r["n"] == n)
    prev = next((r for r in reversed(doc["rounds"]) if r["n"] < n and r.get("sent")), None)
    before, after = (prev or {}).get("snapshot", {}), rnd.get("snapshot", {})
    try:
        tl = s.timeline()
        clips, title = s.clips(tl), tl.get("title", s.timeline_path.parent.name)
    except TimelineError:
        clips, title = {}, s.timeline_path.parent.name
    ids = changes(before, after)
    ids.sort(key=lambda k: (k.startswith("track:"), k))
    lines = [f"# Edits · {title} · round {n}, sent {short_time(rnd.get('sent'))}"
             + (f" by {rnd['by']}" if rnd.get("by") else ""),
             f"timeline: `{s.timeline_path}` · edits: `{s.edits_path}`"]
    if rnd.get("message"):
        lines.append(f"message with it: “{rnd['message']}”")
    lines.append("")
    if not ids:
        lines.append("✓ no changes: the reviewer is happy with the timing as it is")
    for cid in ids:
        lines.append("- " + describe(cid, before.get(cid, {}), after.get(cid, {}), clips.get(cid)))
    stale = [c for c in clips.values() if c.get("kind") == "picture" and c.get("stale") and not c.get("disabled")]
    if stale:
        lines.append("\nshots to render again (their render no longer matches the plan):")
        lines += [f"- {c['id']}: {c['stale']}" for c in stale]
    known = set(clips)
    for cid in list(known):
        known.update(ancestors(cid))
    gone = [cid for cid in after if cid not in known and not cid.startswith("track:")]
    if gone:
        lines.append(f"\n⚠ edits for clips no longer in the timeline (not applied): {', '.join(gone)}")
    lost = [f"{cid} after {tgt}" for cid, tgt in lost_moves(after, known)]
    if lost:
        lines.append(f"\n⚠ moves to just after a clip that is no longer in the timeline (not applied): {', '.join(lost)}")
    lines += ["", "The plan applies `clips` (and `tracks`) from edits.json by id (dt adds to where the plan put the clip,",
              "so it keeps its anchor). The editor already re-ran the plan: render the cut and mix again to hear and see them.",
              "split / after / remove reshape the cut: a split clip's id still takes edits and its parts (`id~1`, `id~2`)",
              "inherit them; `after` is where a shot was dropped, `remove` closes the gap it leaves."]
    return "\n".join(lines) + "\n"
