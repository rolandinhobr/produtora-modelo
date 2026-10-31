"""What the agent reads. One pass, no images, only what needs a decision.

Untouched items are counted, not listed (they are the default: usable). Changes since the previous
round carry "(was …)", so a second round reads as a diff without a separate section.
"""
from __future__ import annotations

from . import LEGEND, RATINGS, SCORE
from ..util import short_time
from .store import snapshot

LABEL_W = 10


def _q(text: str) -> str:
    return f"“{text}”"


def _name(r) -> str:
    return r or "untouched"


def counts(spec: dict, snap: dict) -> dict:
    c = {k: 0 for k in RATINGS}
    for iid in spec["items"]:
        r = (snap.get(iid) or [None])[0]
        if r:
            c[r] += 1
    c["untouched"] = len(spec["items"]) - sum(c[k] for k in RATINGS)
    return c


def _counts_line(spec, snap, changed: int | None, since: int | None) -> str:
    c = counts(spec, snap)
    parts = [f"{k} {c[k]}" for k in (*RATINGS, "untouched")]
    line = f"{len(spec['items'])} images: " + " · ".join(parts)
    if changed is not None and since:
        line += f" · {changed} changed since round {since}"
    return line


def _section_lines(sec: dict, snap: dict, prev: dict | None, show_untouched: bool) -> list[str]:
    ids = [it["id"] for it in sec["items"]]
    head = f"## {sec['title'] or sec['id']} ({len(ids)})"

    def entry(iid):
        r, note = (snap.get(iid) or [None, None])
        s = iid + (f" {_q(note)}" if note else "")
        if prev is not None:
            pr = (prev.get(iid) or [None])[0]
            if pr != r:
                s += f" (was {_name(pr)})"
        return s

    groups = {k: [] for k in RATINGS}
    untouched, noted, cleared = [], [], []
    for iid in ids:
        r, note = (snap.get(iid) or [None, None])
        if r:
            groups[r].append(iid)
        else:
            untouched.append(iid)
            pr = (prev.get(iid) or [None])[0] if prev is not None else None
            if pr:
                cleared.append(iid)
            elif note:
                noted.append(iid)
    if not any(groups.values()) and not noted and not cleared and not show_untouched:
        return []  # listed together on one line by digest()
    out = [head]
    for k in RATINGS:
        if groups[k]:
            out.append(f"{k:<{LABEL_W}}" + ", ".join(entry(i) for i in groups[k]))
    if cleared:
        out.append(f"{'cleared':<{LABEL_W}}" + ", ".join(entry(i) for i in cleared))
    if noted:
        out.append(f"{'note':<{LABEL_W}}" + ", ".join(entry(i) for i in noted))
    rest = [i for i in untouched if i not in cleared and i not in noted]
    if rest:
        out.append(f"{'untouched':<{LABEL_W}}" + (", ".join(rest) if show_untouched else str(len(rest))))
    return out


def digest(board, spec: dict, doc: dict, round_n: int | None = None, show_untouched: bool = False) -> str:
    rounds = doc["rounds"]
    if round_n:
        rnd = rounds[round_n - 1]
        snap, prev = rnd["snapshot"], (rounds[round_n - 2]["snapshot"] if round_n > 1 else None)
        by = f" by {rnd['by']}" if rnd.get("by") else ""
        head = [f"# Board {_q(spec['title'])} · round {round_n}, sent {short_time(rnd['sent'])}{by}",
                f"folder: {board.dir}/"]
        if rnd.get("message"):
            head.append(f"message with it: {_q(rnd['message'])}")
        changed = (sum(1 for k in set(snap) | set(prev) if snap.get(k) != prev.get(k)) if prev is not None else None)
        since = round_n - 1
    else:
        snap = snapshot(doc["ratings"])
        prev = rounds[-1]["snapshot"] if rounds else None
        pending = board.unsent_changes(doc)
        state = (f"current ratings, {pending} change{'s' if pending != 1 else ''} not sent yet" if pending
                 else (f"as sent in round {rounds[-1]['n']}" if rounds else "nothing sent yet"))
        head = [f"# Board {_q(spec['title'])} · {state}", f"folder: {board.dir}/"]
        changed, since = (pending, rounds[-1]["n"]) if rounds and pending else (None, None)
    lines = head + [_counts_line(spec, snap, changed, since), LEGEND, ""]
    quiet = []
    for sec in spec["sections"]:
        sec_lines = _section_lines(sec, snap, prev, show_untouched)
        if sec_lines:
            lines += sec_lines
        else:
            quiet.append(f"{sec['title'] or sec['id']} ({len(sec['items'])})")
    if quiet:
        lines.append("## all untouched: " + " · ".join(quiet))
    lines += ["", "more: BOARD.md (always current) · ratings.json (for scripts) · "
                  f"`super-parallax board usable {board.dir}` (ranked picks per section)"]
    return "\n".join(lines) + "\n"


def ratings_export(board, spec: dict, doc: dict) -> dict:
    rated, untouched = {}, []
    for sec in spec["sections"]:
        for it in sec["items"]:
            e = doc["ratings"].get(it["id"]) or {}
            if e.get("r") or e.get("note"):
                rated[it["id"]] = {"rating": e.get("r"), "note": e.get("note"), "section": sec["id"],
                                   "file": it["path"], "license": it["license"], "source": it["source"]}
            if not e.get("r"):
                untouched.append(it["id"])
    return {"board": spec["title"], "folder": str(board.dir), "updated": doc.get("updated"),
            "last_round": doc["rounds"][-1]["n"] if doc["rounds"] else 0,
            "unsent_changes": board.unsent_changes(doc), "legend": LEGEND,
            "rated": rated, "untouched": untouched}


def usable(spec: dict, doc: dict, section: str | None = None) -> list[dict]:
    """Per section: usable items best first (love, like, untouched, dislike), vetoed ones set apart."""
    out = []
    for sec in spec["sections"]:
        if section and section not in (sec["id"], sec["title"]):
            continue
        ranked, vetoed = [], []
        for pos, it in enumerate(sec["items"]):
            r = (doc["ratings"].get(it["id"]) or {}).get("r")
            (vetoed if r == "veto" else ranked).append((-SCORE[r], pos, it["id"], r, it["path"]))
        ranked.sort()
        out.append({"section": sec["id"], "title": sec["title"],
                    "usable": [{"id": i, "rating": r, "file": p} for _, _, i, r, p in ranked],
                    "vetoed": [i for _, _, i, _, _ in vetoed]})
    return out


def usable_text(picks: list[dict]) -> str:
    lines = []
    for s in picks:
        lines.append(f"## {s['title'] or s['section']}")
        items = ", ".join(u["id"] + (f" ({u['rating']})" if u["rating"] else "") for u in s["usable"])
        lines.append(items or "(nothing usable)")
        if s["vetoed"]:
            lines.append("vetoed: " + ", ".join(s["vetoed"]))
    return "\n".join(lines) + "\n"
