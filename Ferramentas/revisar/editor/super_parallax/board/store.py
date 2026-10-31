"""A board on disk: the agent's board.json plus the tool's state.json, BOARD.md and ratings.json.

Every change - from the page (through the server) or from the CLI - goes through Board.apply(op):
directory lock -> load -> op -> atomic write -> regenerate BOARD.md and ratings.json.

state.json ("super-parallax/board/1"):
    rev        bumped on every change
    ratings    {item id: {"r": "love"|"like"|"dislike"|"veto"|null, "note": str|null, "at": iso}}
    rounds     [{"n", "sent", "by", "message", "snapshot": {id: [r, note]}, "items": [ids], "read", "read_by"}]
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import RATINGS, spec as spec_mod
from ..util import Lock, now_iso, pid_alive, write_json, write_text

SCHEMA = "super-parallax/board/1"


def board_id(board_dir: Path) -> str:
    return hashlib.sha1(str(board_dir.resolve()).encode()).hexdigest()[:12]


def resolve_dir(path) -> Path:
    """A board is a folder with board.json; accept the folder or the board.json inside it."""
    p = Path(path).expanduser().resolve()
    if p.name == "board.json" or (p.suffix == ".json" and p.is_file()):
        if p.name != "board.json":
            raise SystemExit(f"super-parallax: a board is a folder holding board.json (got {p.name})")
        p = p.parent
    return p


def snapshot(ratings: dict) -> dict:
    return {k: [v.get("r"), v.get("note")] for k, v in ratings.items() if v.get("r") or v.get("note")}


class Board:
    def __init__(self, path):
        self.dir = resolve_dir(path)
        self.spec_path = self.dir / "board.json"
        self.state_path = self.dir / "state.json"
        self.digest_path = self.dir / "BOARD.md"
        self.ratings_path = self.dir / "ratings.json"
        self.waiting_path = self.dir / ".waiting"
        self.id = board_id(self.dir)
        self._spec = None
        self._spec_mtime = None

    # ------------------------------------------------------------------ io
    def spec(self) -> dict:
        m = self.spec_mtime()
        if self._spec is None or m != self._spec_mtime:
            self._spec, self._spec_mtime = spec_mod.load(self.dir), m
        return self._spec

    def spec_mtime(self) -> float:
        try:
            return self.spec_path.stat().st_mtime
        except FileNotFoundError:
            return 0.0

    def load(self) -> dict:
        try:
            doc = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            doc = {"schema": SCHEMA, "rev": 0, "created": now_iso(), "ratings": {}, "rounds": []}
        doc.setdefault("ratings", {})
        doc.setdefault("rounds", [])
        return doc

    def _write(self, doc: dict, bump: bool = True) -> None:
        if bump:
            doc["rev"] = doc.get("rev", 0) + 1
            doc["updated"] = now_iso()
        write_json(self.state_path, doc)
        self.write_outputs(doc)

    def write_outputs(self, doc: dict | None = None) -> None:
        from .digest import digest, ratings_export
        doc = doc if doc is not None else self.load()
        try:
            spec = self.spec()
        except spec_mod.SpecError:
            return  # keep the last good outputs while board.json is being edited
        write_text(self.digest_path, digest(self, spec, doc))
        write_json(self.ratings_path, ratings_export(self, spec, doc))

    # ------------------------------------------------------------------ ops
    def apply(self, op: dict) -> tuple[dict, dict]:
        kind = op.get("op")
        fn = getattr(self, f"_op_{kind}", None)
        if not fn:
            raise ValueError(f"unknown op: {kind!r}")
        self.dir.mkdir(parents=True, exist_ok=True)
        with Lock(self.dir):
            doc = self.load()
            result = fn(doc, op) or {}
            self._write(doc)
        return doc, result

    def _item(self, op: dict) -> str:
        iid = op.get("id")
        if iid not in self.spec()["items"]:
            raise KeyError(f"no item {iid!r} on this board")
        return iid

    def _set(self, doc: dict, iid: str, **fields) -> None:
        e = {**doc["ratings"].get(iid, {}), **fields, "at": now_iso()}
        if e.get("r") or e.get("note"):
            doc["ratings"][iid] = e
        else:
            doc["ratings"].pop(iid, None)

    def _op_rate(self, doc, op):
        r = op.get("rating") or None
        if r is not None and r not in RATINGS:
            raise ValueError(f"rating must be one of {', '.join(RATINGS)} or null")
        self._set(doc, self._item(op), r=r)

    def _op_note(self, doc, op):
        text = " ".join(str(op.get("text") or "").split())[:500] or None
        self._set(doc, self._item(op), note=text)

    def _op_send(self, doc, op):
        spec = self.spec()
        n = len(doc["rounds"]) + 1
        doc["rounds"].append({
            "n": n, "sent": now_iso(), "by": op.get("by") or "", "message": str(op.get("message") or "").strip(),
            "snapshot": snapshot(doc["ratings"]), "items": list(spec["items"]),
        })
        return {"round": n}

    def _op_read(self, doc, op):
        marked = []
        for r in doc["rounds"]:
            if not r.get("read"):
                r["read"], r["read_by"] = now_iso(), op.get("by") or ""
                marked.append(r["n"])
        return {"read": marked}

    # ------------------------------------------------------------------ queries
    def unsent_changes(self, doc: dict) -> int:
        last = doc["rounds"][-1]["snapshot"] if doc["rounds"] else {}
        cur = snapshot(doc["ratings"])
        return sum(1 for k in set(last) | set(cur) if last.get(k) != cur.get(k))

    def waiting(self) -> dict | None:
        try:
            w = json.loads(self.waiting_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return None
        return w if pid_alive(w.get("pid")) else None
