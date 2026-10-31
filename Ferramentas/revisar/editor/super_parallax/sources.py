"""Fetch the biggest file a source offers, and record where it came from.

    super-parallax fetch SOURCE [--name SLUG] [--out DIR] [--manifest FILE] [--canvas N] [--info]
    super-parallax fetch --add FILE --page URL [--license L] [--title T] [--artist A] [--date D] [--credit C]

SOURCE is any of:
- **Wikimedia Commons:** a File: page, "File:Name.jpg", or an upload.wikimedia.org link (a thumbnail too). The
  original is fetched, never a thumbnail.
- **IIIF:** a manifest, an info.json or an image service, at full size. With a manifest, the largest canvas is
  fetched, or the one given with --canvas N. This covers Gallica (its ark: links work too), Paris Musées, Wellcome,
  and many museums and libraries.
- **The Met:** an object page (metmuseum.org/art/collection/search/ID). The open-access original is fetched.
- **Any direct image link,** as it is.

The Library of Congress now puts a browser check in front of scripts, and the tool never gets around one. Download
its largest file (usually the TIFF) in a browser, then record it with --add.

Every fetch appends one JSON line to the manifest (default: <out>/manifest.jsonl): slug, file, title, artist, date,
license, credit, page, source_url, orig_size, source and fetched. A file whose long edge is under 3840 px is flagged,
since it can't fill a 4K frame (see "Every image must hold 4K" in the skill). --info prints what a source offers
(size, licence) without downloading.
"""
from __future__ import annotations

import datetime
import html
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageFile

from . import __version__

Image.MAX_IMAGE_PIXELS = None
UA = f"SuperParallax/{__version__} (documentary image research tool; python-urllib)"
UA_LIBRARY = f"Mozilla/5.0 (compatible; SuperParallax/{__version__}; documentary image research)"   # Gallica wants one
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
MET_API = "https://collectionapi.metmuseum.org/public/collection/v1/objects/"
FOUR_K = 3840


class FetchError(SystemExit):
    pass


@dataclass
class Found:
    url: str
    source: str
    title: str = ""
    artist: str = ""
    date: str = ""
    license: str = ""
    credit: str = ""
    page: str = ""
    size: tuple | None = None            # as the source states it, when it does
    ua: str = UA
    notes: list = field(default_factory=list)


# ---------------------------------------------------------------- HTTP
def http(url: str, ua: str = UA, timeout: int = 60, head: int | None = None) -> bytes:
    """GET (or only the first `head` bytes), with polite backoff on 429 and 5xx"""
    headers = {"User-Agent": ua, **({"Range": f"bytes=0-{head - 1}"} if head else {})}
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
                return r.read(head) if head else r.read()
        except urllib.error.HTTPError as e:
            body = e.read(2000).decode("utf-8", "replace")
            if e.code == 403 and ("Just a moment" in body or "challenge" in body.lower()):
                raise FetchError(f"super-parallax: {urllib.parse.urlparse(url).netloc} answers scripts with a browser "
                                 "check, and the tool never gets around one. Download the file in a browser (its largest "
                                 "version), then record it: super-parallax fetch --add FILE --page URL")
            if e.code not in (429, 500, 502, 503, 504) or k == 4:
                raise FetchError(f"super-parallax: {url} answered {e.code} {e.reason}")
            time.sleep(float(e.headers.get("Retry-After") or 0) or 2 * 2 ** k)
        except urllib.error.URLError as e:
            if k == 4:
                raise FetchError(f"super-parallax: can't reach {url}: {e.reason}")
            time.sleep(2 * 2 ** k)


def get_json(url: str, ua: str = UA) -> dict:
    data = http(url, ua)
    try:
        return json.loads(data)
    except ValueError:
        raise FetchError(f"super-parallax: {url} didn't answer with JSON")


def download(url: str, dest: Path, ua: str = UA) -> None:
    part = dest.with_name(dest.name + ".part")
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=120) as r, \
                    open(part, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            part.replace(dest)
            return
        except urllib.error.HTTPError as e:                 # only what may pass is worth another try
            part.unlink(missing_ok=True)
            if e.code not in (429, 500, 502, 503, 504) or k == 3:
                raise FetchError(f"super-parallax: the download of {url} failed: {e.code} {e.reason}")
            time.sleep(3 * 2 ** k)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            part.unlink(missing_ok=True)
            if k == 3:
                raise FetchError(f"super-parallax: the download of {url} failed: {e}")
            time.sleep(3 * 2 ** k)


def size_of_remote(url: str, ua: str = UA) -> tuple | None:
    """an image's pixel size from the start of its file, without downloading all of it"""
    p = ImageFile.Parser()
    try:
        p.feed(http(url, ua, head=512 * 1024))
        return p.image.size if p.image else None
    except Exception:
        return None


# ---------------------------------------------------------------- the sources
def strip(s) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def clean(s: str) -> str:
    from .board.spec import clean as board_clean       # Commons' residue: "1825date QS:…", doubled names
    return board_clean(strip(s))


def kind_of(src: str) -> str:
    s = src.strip()
    if s.startswith("File:") or re.search(r"commons\.wikimedia\.org/wiki/File:|upload\.wikimedia\.org/wikipedia/commons/", s):
        return "commons"
    if "metmuseum.org" in s:
        return "met"
    if re.search(r"(^|\.)loc\.gov/", s):
        return "loc"
    if "gallica.bnf.fr/ark:" in s and "/iiif/" not in s:
        return "gallica"
    if re.search(r"/iiif/|info\.json$|manifest(\.json)?/?$|/manifest/?\??", s):
        return "iiif"
    return "direct"


def commons_title(src: str) -> str:
    s = src.strip()
    if s.startswith("File:"):
        return s
    m = re.search(r"commons\.wikimedia\.org/wiki/(File:[^?#]+)", s)
    if m:
        return urllib.parse.unquote(m.group(1)).replace("_", " ")
    m = re.search(r"upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?#]+)", s)
    if m:
        return "File:" + urllib.parse.unquote(m.group(1)).replace("_", " ")
    raise FetchError(f"super-parallax: not a Commons file: {src}")


def commons(src: str) -> Found:
    title = commons_title(src)
    q = urllib.parse.urlencode({"action": "query", "titles": title, "prop": "imageinfo", "format": "json",
                                "formatversion": "2", "iiprop": "url|size|mime|extmetadata"})
    pages = get_json(f"{COMMONS_API}?{q}")["query"]["pages"]
    if not pages or pages[0].get("missing") or not pages[0].get("imageinfo"):
        raise FetchError(f"super-parallax: Commons has no {title}")
    ii = pages[0]["imageinfo"][0]
    m = ii.get("extmetadata", {})
    g = lambda k: m.get(k, {}).get("value", "")
    return Found(url=ii["url"], source="Wikimedia Commons", title=strip(g("ObjectName")) or title[5:].rsplit(".", 1)[0],
                 artist=clean(g("Artist")), date=clean(g("DateTimeOriginal")), license=strip(g("LicenseShortName")),
                 credit=strip(g("Credit"))[:300], page=ii.get("descriptionurl", ""), size=(ii["width"], ii["height"]))


def met(src: str) -> Found:
    m = re.search(r"(?:search|objects)/(\d+)", src) or re.search(r"(\d{3,})", src)
    if not m:
        raise FetchError(f"super-parallax: no Met object number in {src}")
    d = get_json(MET_API + m.group(1))
    url = d.get("primaryImage") or ""
    if not url:
        raise FetchError(f"super-parallax: the Met offers no image of object {m.group(1)}"
                         + ("" if d.get("isPublicDomain") else " (it isn't in its open access)"))
    f = Found(url=url, source="The Metropolitan Museum of Art", title=d.get("title", ""),
              artist=d.get("artistDisplayName", ""), date=d.get("objectDate", ""),
              license="CC0 (The Met Open Access)" if d.get("isPublicDomain") else "not open access: check the rights",
              credit=d.get("creditLine", ""), page=d.get("objectURL", ""))
    if not d.get("isPublicDomain"):
        f.notes.append("The Met doesn't list this object as public domain: check the rights before using it.")
    return f


def iiif_full(info: dict) -> tuple[str, tuple]:
    """the full-size image URL of an image service's info.json, and its size"""
    sid = (info.get("id") or info.get("@id") or "").rstrip("/")
    ctx = json.dumps(info.get("@context", ""))
    w, h = info.get("width"), info.get("height")
    mw, mh, ma = info.get("maxWidth"), info.get("maxHeight"), info.get("maxArea")
    if w and h and (mw or mh or ma):                     # the server caps the size it hands out
        k = min(1, (mw or w) / w, (mh or h) / h, ((ma or w * h) / (w * h)) ** 0.5)
        w, h = round(w * k), round(h * k)
    if "image/3" in ctx:
        return f"{sid}/full/max/0/default.jpg", (w, h)
    if "image-api/1" in ctx or "image/1" in ctx:          # Gallica still speaks IIIF 1.1
        return f"{sid}/full/full/0/native.jpg", (w, h)
    return f"{sid}/full/full/0/default.jpg", (w, h)


def _label(v) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, dict):                              # v3 language maps
        vals = next(iter(v.values()), [])
        return vals[0] if vals else ""
    if isinstance(v, list) and v:
        return _label(v[0].get("@value") if isinstance(v[0], dict) else v[0])
    return ""


META_KEYS = {"title": r"^(title|titre|titel|t[ií]tulo)", "artist": r"^(author|auteur|creator|cr[ée]ateur|artist|artiste)",
             "date": r"^(date|datation)", "license": r"^(rights?|droits|license|licence|copyright)"}


def iiif_meta(items) -> dict:
    """title, artist, date and licence from a IIIF metadata list (labels in English or French)"""
    out = {}
    for it in items or []:
        lab, val = _label(it.get("label")).strip().lower(), it.get("value")
        val = "; ".join(strip(_label(v) if not isinstance(v, str) else v) for v in val) if isinstance(val, list) else \
            strip(_label(val))
        for k, rx in META_KEYS.items():
            if k not in out and val and re.search(rx, lab):
                out[k] = val[:300]
    return out


def iiif(src: str, canvas: int | None = None, ua: str = UA_LIBRARY) -> Found:
    url = src if not re.search(r"/iiif/[^?]+/f\d+/?$", src) else src.rstrip("/") + "/info.json"
    d = get_json(url, ua)
    meta: dict = {}
    if "width" in d and ("@id" in d or "id" in d) and "sequences" not in d and "items" not in d:
        images = [{"area": 0, "service": d.get("id") or d.get("@id"), "info": d}]
    else:
        meta = {"title": _label(d.get("label"))}
        meta.update({k: v for k, v in iiif_meta(d.get("metadata")).items() if v})
        lic = d.get("license") or _label(d.get("rights"))
        if lic:
            meta.setdefault("license", lic)
        att = d.get("attribution") or (d.get("requiredStatement") or {}).get("value")
        meta["credit"] = strip(_label(att))
        canvases = d["sequences"][0]["canvases"] if "sequences" in d else d.get("items", [])
        images = []
        for c in canvases:
            res = c["images"][0]["resource"] if "images" in c else c["items"][0]["items"][0]["body"]   # Presentation 2 or 3
            svc = res.get("service") or {}
            svc = svc[0] if isinstance(svc, list) else svc
            images.append({"area": (c.get("width") or 0) * (c.get("height") or 0), "service": svc.get("@id") or svc.get("id"),
                           "direct": res.get("@id") or res.get("id"), "size": (c.get("width"), c.get("height")),
                           "meta": iiif_meta(c.get("metadata"))})
        if not images:
            raise FetchError(f"super-parallax: no images in the manifest {src}")
    pick = images[canvas - 1] if canvas else max(images, key=lambda im: im["area"])
    for k, v in (pick.get("meta") or {}).items():
        meta.setdefault(k, v)
    if pick.get("service"):
        info = pick.get("info") or get_json(pick["service"].rstrip("/") + "/info.json", ua)
        full, size = iiif_full(info)
    else:                                                  # no image service: the canvas's own image, as it is
        full, size = pick["direct"], tuple(pick["size"]) if all(pick["size"]) else None
    f = Found(url=full, source=f"IIIF ({urllib.parse.urlparse(full).netloc})", page=src, size=size, ua=ua,
              **{k: meta.get(k, "") for k in ("title", "artist", "date", "license", "credit")})
    if len(images) > 1 and not canvas:
        f.notes.append(f"the manifest has {len(images)} images: took the largest (--canvas N for another)")
    if "gallica" in full:
        f.notes.append("Gallica's terms: free for non-commercial reuse; commercial reuse needs the BnF's licence "
                       "(https://gallica.bnf.fr/edit/und/conditions-dutilisation-des-contenus-de-gallica)")
    return f


def resolve(src: str, canvas: int | None = None) -> Found:
    k = kind_of(src)
    if k == "commons":
        return commons(src)
    if k == "met":
        return met(src)
    if k == "loc":
        raise FetchError("super-parallax: the Library of Congress answers scripts with a browser check, and the tool "
                         "never gets around one. Open the item in a browser, download its largest file (the TIFF), "
                         "then record it: super-parallax fetch --add FILE --page URL")
    if k == "gallica":
        ark = re.search(r"ark:/\d+/[\w.]+?(?=[./?#]|$)", src).group(0)
        return iiif(f"https://gallica.bnf.fr/iiif/{ark}/manifest.json", canvas)
    if k == "iiif":
        return iiif(src, canvas)
    return Found(url=src, source=urllib.parse.urlparse(src).netloc, page=src)


# ---------------------------------------------------------------- fetch, record
def slugify(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return "_".join(re.findall(r"[a-z0-9]+", s))[:48].strip("_") or "image"


def ext_for(url: str, head: bytes = b"") -> str:
    """the extension of what the file is (its first bytes), else of its link"""
    for magic, e in ((b"\xff\xd8", ".jpg"), (b"\x89PNG", ".png"), (b"II*\x00", ".tif"), (b"MM\x00*", ".tif"),
                     (b"GIF8", ".gif"), (b"\x00\x00\x00\x0cjP", ".jp2")):
        if head.startswith(magic):
            return e
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    e = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    return {".jpeg": ".jpg", ".tiff": ".tif"}.get(e, e) if e in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp") else ".jpg"


def record(manifest: Path, row: dict) -> None:
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def summary(row: dict) -> str:
    w, h = row["orig_size"]
    line = f"{row['file']}: {w}×{h} · {row['license'] or 'licence unknown'} · {row['source']}"
    if max(w, h) < FOUR_K:
        line += f"\n  smaller than 4K: its long edge is {max(w, h)} px, under {FOUR_K}. Look for a bigger file, or tell " \
                "the director (\"Every image must hold 4K\")"
    return line


def fetch(src: str, out: Path | str = ".", name: str | None = None, manifest: Path | str | None = None,
          canvas: int | None = None, info_only: bool = False, log=print) -> dict:
    f = resolve(src, canvas)
    if info_only:
        size = f.size or size_of_remote(f.url, f.ua)
        row = {"title": f.title, "source": f.source, "source_url": f.url, "license": f.license, "page": f.page,
               "orig_size": list(size) if size else None, "notes": f.notes}
        w = max(size) if size else None
        log(f"{f.title or f.url}\n  {f'{size[0]}×{size[1]}' if size else 'size unknown'} · {f.license or 'licence unknown'}"
            f" · {f.source}\n  {f.url}" + (f"\n  smaller than 4K (long edge {w} px)" if w and w < FOUR_K else "")
            + "".join(f"\n  {n}" for n in f.notes))
        return row
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    slug = name or slugify(f.title or Path(urllib.parse.urlparse(f.url).path).stem)
    tmp = out / f".{slug}.download"
    download(f.url, tmp, f.ua)
    with open(tmp, "rb") as fh:
        head = fh.read(16)
    dest = out / (slug + ext_for(f.url, head))
    tmp.replace(dest)
    with Image.open(dest) as im:
        size = im.size
    row = {"slug": slug, "file": dest.name, "title": f.title, "artist": f.artist, "date": f.date,
           "license": f.license, "credit": f.credit, "page": f.page, "source_url": f.url, "orig_size": list(size),
           "source": f.source, "fetched": datetime.date.today().isoformat(), "by": f"super-parallax {__version__}"}
    if f.size and tuple(f.size) != tuple(size):
        f.notes.append(f"the source said {f.size[0]}×{f.size[1]}, the file is {size[0]}×{size[1]}")
    if f.notes:
        row["notes"] = f.notes
    record(Path(manifest) if manifest else out / "manifest.jsonl", row)
    log(summary(row) + "".join(f"\n  {n}" for n in f.notes))
    return row


def add(file: Path | str, page: str, manifest: Path | str | None = None, title: str = "", artist: str = "",
        date: str = "", license: str = "", credit: str = "", log=print) -> dict:
    """record a file that was downloaded by hand (a browser check, a museum's download button)"""
    file = Path(file)
    with Image.open(file) as im:
        size = im.size
    row = {"slug": file.stem, "file": file.name, "title": title, "artist": artist, "date": date, "license": license,
           "credit": credit, "page": page, "source_url": page, "orig_size": list(size),
           "source": f"{urllib.parse.urlparse(page).netloc or 'by hand'} (downloaded by hand)",
           "fetched": datetime.date.fromtimestamp(file.stat().st_mtime).isoformat(), "by": f"super-parallax {__version__}"}
    if not license:
        row["notes"] = ["no licence recorded: check it at the page"]
    record(Path(manifest) if manifest else file.parent / "manifest.jsonl", row)
    log(summary(row) + ("\n  no licence recorded: check it at the page" if not license else ""))
    return row
