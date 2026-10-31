"""board.json: what the agent pins on the board. Load, validate, normalise; import from a manifest.

    {
      "title": "Harbour film · candidate images",
      "about": "Shown at the top of the board: what you're choosing for, anything to look out for.",
      "min_px": 1920,                  # long edge below this is flagged as a small scan (default 1920)
      "sections": [
        {"id": "harbour", "title": "The harbour", "line": "the narration line these are for", "note": "...",
         "items": [
           {"id": "harbour_1782", "file": "../img/harbour.jpg", "title": "View of the harbour",
            "artist": "J. Smith", "date": "1782", "license": "Public domain", "source": "https://...",
            "why": "the only view from the sea", "tags": ["in the cut"]}
         ]}
      ],
      "items": []                      # optional: items outside any section (shown last)
    }

Every item needs `file`, `license` and `source`: only vetted images go on a board.
Relative paths are relative to the board folder.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff", ".bmp", ".heic", ".avif"}
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]*$")
DEFAULT_MIN_PX = 1920


class SpecError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors))
        self.errors = errors


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def safe_id(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.\-]+", "_", s).strip("_.-")
    return s or "item"


def _text(v) -> str:
    return "" if v is None else str(v).strip()


def load(board_dir: Path) -> dict:
    """-> normalised spec. Raises SpecError with every problem found (not just the first)."""
    path = board_dir / "board.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SpecError([f"no board.json in {board_dir}"])
    except json.JSONDecodeError as e:
        raise SpecError([f"board.json: invalid JSON ({e})"])
    return normalise(raw, board_dir)


def normalise(raw: dict, board_dir: Path) -> dict:
    errors: list[str] = []
    if not isinstance(raw, dict):
        raise SpecError(["board.json must be an object with 'sections' and/or 'items'"])
    sections_raw = list(raw.get("sections") or [])
    if raw.get("items"):
        sections_raw.append({"id": "other", "title": "Other" if sections_raw else "", "items": raw["items"]})
    if not sections_raw:
        errors.append("the board has no items: add 'sections' (each with 'items') or 'items'")

    sections, seen_ids, seen_sections = [], {}, set()
    for si, s in enumerate(sections_raw, 1):
        title = _text(s.get("title"))
        sid = _text(s.get("id")) or slug(title) or f"s{si}"
        if sid in seen_sections:
            errors.append(f"section {sid!r}: duplicate section id")
        seen_sections.add(sid)
        items = []
        for ii, it in enumerate(s.get("items") or [], 1):
            where = f"section {sid!r}, item {ii}"
            if not isinstance(it, dict):
                errors.append(f"{where}: must be an object")
                continue
            file = _text(it.get("file"))
            iid = _text(it.get("id")) or (safe_id(Path(file).stem) if file else "")
            if iid:
                where = iid
            if not file:
                errors.append(f"{where}: missing 'file'")
            if iid and not ID_RE.match(iid):
                errors.append(f"{where}: id may only use letters, digits, '_', '.', '-'")
            if iid and iid in seen_ids:
                errors.append(f"{where}: duplicate id (also in section {seen_ids[iid]!r}); give each placement its own id")
            if iid:
                seen_ids[iid] = sid
            lic = _text(it.get("license") or it.get("licence"))
            src = _text(it.get("source"))
            if not lic:
                errors.append(f"{where}: missing 'license' (only vetted images go on a board)")
            if not src:
                errors.append(f"{where}: missing 'source' (the page where the licence can be checked)")
            p = None
            if file:
                p = Path(file).expanduser()
                p = (p if p.is_absolute() else board_dir / p).resolve()
                if not p.is_file():
                    errors.append(f"{where}: file not found: {p}")
                elif p.suffix.lower() not in IMAGE_EXT:
                    errors.append(f"{where}: not an image type the board can show: {p.suffix}")
            tags = it.get("tags") or []
            if isinstance(tags, str):
                tags = [tags]
            items.append({
                "id": iid, "path": str(p) if p else "", "file": file,
                "title": _text(it.get("title")) or (Path(file).stem.replace("_", " ") if file else iid),
                "artist": _text(it.get("artist")), "date": _text(it.get("date")),
                "license": lic, "source": src, "why": _text(it.get("why")),
                "tags": [_text(t) for t in tags if _text(t)], "section": sid,
            })
        sections.append({"id": sid, "title": title, "line": _text(s.get("line")), "note": _text(s.get("note")),
                         "items": items})
    if errors:
        raise SpecError(errors)
    try:
        min_px = int(raw.get("min_px") or DEFAULT_MIN_PX)
    except (TypeError, ValueError):
        raise SpecError(["min_px must be a number of pixels"])
    return {
        "title": _text(raw.get("title")) or board_dir.name,
        "about": _text(raw.get("about")),
        "min_px": min_px,
        "sections": sections,
        "items": {it["id"]: it for s in sections for it in s["items"]},
    }


# ---------------------------------------------------------------------- import
ALIASES = {
    "id": ("id", "slug"),
    "file": ("file", "path", "filename", "local"),
    "title": ("title", "label", "caption"),
    "artist": ("artist", "author", "creator", "by", "maker"),
    "date": ("date", "year", "created"),
    "license": ("license", "licence", "rights", "license_short"),
    "source": ("source", "page", "url", "source_url", "link"),
    "why": ("why", "reason", "note", "notes"),
}


def _pick(row: dict, key: str) -> str:
    for k in ALIASES[key]:
        if _text(row.get(k)):
            return _text(row[k])
    return ""


def clean(s: str) -> str:
    """Strip HTML (also a tag cut off mid-way) and Wikimedia Commons template residue
    ('1825date QS:P,+1825…', 'wga QS:…', 'Unknown authorUnknown author')."""
    s = html.unescape(re.sub(r"<[^>]*(?:>|$)", " ", s or ""))
    s = re.split(r"(?:date|wga)?\s*QS:", s)[0]
    s = " ".join(s.split())
    return "" if re.fullmatch(r"(?:unknown author\s*)+|\{?unknown\}?", s, flags=re.I) else s


# museum and archive suffixes/prefixes that Commons batch uploads put in file names
_TITLE_NOISE = [r"\s*-\s*Google Art Project(?:\s*\(\d+\))?$", r"\s*-\s*WGA\d+$", r"^Brooklyn Museum\s*-\s*",
                r"\s+MET\s+DP[\w-]*$", r"\s*LCCN\d+$", r"\s*-\s*btv1b\w+$"]


def clean_title(title: str, artist: str, file: str) -> str:
    t = clean(title)
    if t.lower().startswith("file:"):
        t = t[5:]
    t = re.sub(r"\.(jpe?g|png|tiff?|webp|gif|svg|pdf)$", "", t, flags=re.I).replace("_", " ").strip()
    for pat in _TITLE_NOISE:
        t = re.sub(pat, "", t, flags=re.I).strip()
    if artist and t.lower().startswith(artist.lower()):  # "Artist - Title" (Commons naming)
        rest = t[len(artist):].lstrip(" -–—,:")
        t = rest or t
    return t or Path(file).stem.replace("_", " ")


def read_manifest(src: Path) -> list[dict]:
    """A .jsonl / .json manifest (later rows win for the same file), or a folder of images."""
    src = src.expanduser().resolve()
    if src.is_dir():
        return [{"file": str(p)} for p in sorted(src.iterdir())
                if p.suffix.lower() in IMAGE_EXT and not p.name.startswith(".")]
    text = src.read_text(encoding="utf-8")
    if src.suffix == ".jsonl":
        rows = [json.loads(l) for l in text.splitlines() if l.strip()]
    else:
        data = json.loads(text)
        rows = data.get("items", []) if isinstance(data, dict) else data
    out: dict[str, dict] = {}
    for r in rows:
        f = _pick(r, "file")
        if not f:
            continue
        p = Path(f).expanduser()
        r = {**r, "file": str(p if p.is_absolute() else (src.parent / p).resolve())}
        out[r["file"]] = r
    return list(out.values())


def spec_from_rows(rows: list[dict], board_dir: Path, title: str = "") -> dict:
    items, used = [], set()
    for r in rows:
        file = _pick(r, "file")
        artist = clean(_pick(r, "artist"))
        iid = safe_id(_pick(r, "id") or Path(file).stem)
        base, n = iid, 2
        while iid in used:
            iid, n = f"{base}_{n}", n + 1
        used.add(iid)
        try:
            rel = Path(file).resolve().relative_to(board_dir.resolve())
            fpath = str(rel)
        except ValueError:
            import os
            fpath = os.path.relpath(Path(file).resolve(), board_dir.resolve())
        item = {"id": iid, "file": fpath, "title": clean_title(_pick(r, "title"), artist, file),
                "artist": artist, "date": clean(_pick(r, "date")),
                "license": clean(_pick(r, "license")), "source": _pick(r, "source")}
        why = clean(_pick(r, "why"))
        if why:
            item["why"] = why
        items.append(item)
    return {"title": title or board_dir.name, "about": "",
            "sections": [{"id": "all", "title": "All images", "line": "", "items": items}]}
