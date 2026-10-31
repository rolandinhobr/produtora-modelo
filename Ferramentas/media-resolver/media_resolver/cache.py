"""Shared content-addressed buffer. Cleanup has no API for project directories."""
from contextlib import contextmanager, closing
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid
from .util import ResolverError, private_dir, atomic_json, lock, file_hash, digest


class Cache:
    def __init__(self, root, ttl_days=14):
        self.root = private_dir(root).resolve()
        self.objects = private_dir(self.root / "objects")
        self.parts = private_dir(self.root / "partial")
        self.locks = private_dir(self.root / "locks")
        self.ttl = float(ttl_days) * 86400
        marker = self.root / ".media-resolver-cache.json"
        with lock(self.locks / "schema.lock"):
            if marker.exists():
                if json.loads(marker.read_text()).get("owner") != "media-resolver-v1":
                    raise ResolverError("Diretório não pertence ao Media Resolver.")
            else:
                if list(self.objects.iterdir()) or list(self.parts.iterdir()):
                    raise ResolverError("Cache sem identificação e com arquivos existentes; escolha um diretório vazio.")
                atomic_json(marker, {"owner": "media-resolver-v1"})
            self.db = self.root / "index.sqlite3"
            if self.db.is_symlink():
                raise ResolverError("Índice de cache não pode ser link simbólico.")
            with closing(self.connect()) as db:
                db.executescript("""
                    PRAGMA journal_mode=WAL;
                    CREATE TABLE IF NOT EXISTS blobs (
                      sha TEXT PRIMARY KEY, size INTEGER NOT NULL,
                      last_used REAL NOT NULL, probe TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS entries (
                      key TEXT PRIMARY KEY, media_id TEXT NOT NULL, candidate_id TEXT NOT NULL,
                      source_id TEXT NOT NULL, sha TEXT NOT NULL,
                      provenance TEXT NOT NULL, created REAL NOT NULL);
                    CREATE INDEX IF NOT EXISTS media_lookup ON entries(media_id);
                """)
            self.db.chmod(0o600)

    def connect(self):
        db = sqlite3.connect(str(self.db), timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def object_path(self, sha):
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise ResolverError("Hash inválido no índice de cache.")
        return self.objects / (sha + ".media")

    def safe_object(self, path):
        return (path.parent == self.objects and not path.is_symlink() and
                path.is_file() and path.resolve().parent == self.objects and path.stat().st_nlink == 1)

    @contextmanager
    def episode_lock(self, media_id):
        with lock(self.locks / ("episode-" + digest(media_id) + ".lock")):
            yield

    def find(self, media_id, allowed_ids, candidate_id=None):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT e.*, b.size, b.last_used, b.probe FROM entries e JOIN blobs b ON e.sha=b.sha WHERE e.media_id=? ORDER BY b.last_used DESC", (media_id,)).fetchall()
        for row in rows:
            if row["source_id"] in allowed_ids and (candidate_id is None or row["candidate_id"] == candidate_id):
                return dict(row)
        return None

    @contextmanager
    def lease(self, entry):
        sha = entry["sha"]
        with lock(self.locks / ("blob-" + sha + ".lock")):
            path = self.object_path(sha)
            if not self.safe_object(path) or path.stat().st_size != entry["size"] or file_hash(path) != sha:
                with closing(self.connect()) as db, db:
                    db.execute("DELETE FROM entries WHERE sha=?", (sha,))
                    db.execute("DELETE FROM blobs WHERE sha=?", (sha,))
                yield None
                return
            self.touch(sha)
            try:
                yield {"path": path, "sha256": sha, "size": entry["size"],
                       "probe": json.loads(entry["probe"]),
                       "provenance": json.loads(entry["provenance"])}
            finally:
                # A long render renews at completion as well as at its start.
                self.touch(sha)

    def touch(self, sha):
        with closing(self.connect()) as db, db:
            db.execute("UPDATE blobs SET last_used=? WHERE sha=?", (time.time(), sha))

    @contextmanager
    def acquire(self, media, candidate, downloader, probe):
        uid = uuid.uuid4().hex
        temp = self.parts / (uid + ".part")
        with lock(self.locks / ("partial-" + uid + ".lock")):
            try:
                details = downloader(temp)
                media_probe = probe(temp)
                sha = file_hash(temp)
                size = temp.stat().st_size
                provenance = {"source": candidate.public(), "acquisition": details}
                with lock(self.locks / ("blob-" + sha + ".lock")):
                    destination = self.object_path(sha)
                    if destination.exists():
                        if not self.safe_object(destination):
                            raise ResolverError("Objeto de cache inesperado; não será substituído.")
                        if file_hash(destination) != sha:
                            os.replace(temp, destination)
                    else:
                        os.replace(temp, destination)
                    now = time.time()
                    with closing(self.connect()) as db, db:
                        db.execute("INSERT OR REPLACE INTO blobs VALUES (?,?,?,?)", (sha, size, now, json.dumps(media_probe)))
                        db.execute("INSERT OR REPLACE INTO entries VALUES (?,?,?,?,?,?,?)",
                            (digest(media.video_id + candidate.key), media.video_id, candidate.key,
                             candidate.source_id, sha, json.dumps(provenance), now))
                    try:
                        yield {"path": destination, "sha256": sha, "size": size,
                               "probe": media_probe, "provenance": provenance}
                    finally:
                        self.touch(sha)
            finally:
                if temp.exists() and not temp.is_symlink():
                    temp.unlink()

    def status(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT sha,size,last_used FROM blobs ORDER BY last_used DESC").fetchall()
        return [{"sha256": r["sha"], "bytes": r["size"], "last_used": r["last_used"],
                 "expires_at": r["last_used"] + self.ttl} for r in rows]

    def cleanup(self, apply=False, now=None):
        now = time.time() if now is None else now
        report = {"dry_run": not apply, "expired": [], "removed": [], "busy": [], "unsafe": [], "partials": [], "orphans": []}
        with closing(self.connect()) as db:
            expired = db.execute("SELECT sha FROM blobs WHERE last_used <= ?", (now-self.ttl,)).fetchall()
        for row in expired:
            sha = row["sha"]
            try:
                with lock(self.locks / ("blob-" + sha + ".lock"), blocking=False):
                    # Recheck after acquiring lock: a reuse may have renewed the TTL.
                    with closing(self.connect()) as db, db:
                        fresh = db.execute("SELECT last_used FROM blobs WHERE sha=?", (sha,)).fetchone()
                        if not fresh or fresh[0] > now-self.ttl:
                            continue
                        path = self.object_path(sha)
                        if path.is_symlink() or (path.exists() and not self.safe_object(path)):
                            report["unsafe"].append(sha)
                            continue
                        report["expired"].append(sha)
                        if apply:
                            if path.exists():
                                path.unlink()
                            db.execute("DELETE FROM entries WHERE sha=?", (sha,))
                            db.execute("DELETE FROM blobs WHERE sha=?", (sha,))
                            report["removed"].append(sha)
            except BlockingIOError:
                report["busy"].append(sha)
        # Only our UUID partial files, older than TTL, and without a live writer.
        for path in self.parts.glob("*.part"):
            if not re.fullmatch(r"[0-9a-f]{32}\.part", path.name) or path.is_symlink():
                continue
            try:
                with lock(self.locks / ("partial-" + path.stem + ".lock"), blocking=False):
                    if path.exists() and path.stat().st_mtime <= now-self.ttl:
                        report["partials"].append(path.name)
                        if apply:
                            path.unlink()
            except BlockingIOError:
                continue
        # Recover a crash between publishing an object and committing its index.
        for path in self.objects.glob("*.media"):
            if not re.fullmatch(r"[0-9a-f]{64}\.media", path.name) or not self.safe_object(path):
                continue
            try:
                with lock(self.locks / ("blob-" + path.stem + ".lock"), blocking=False):
                    with closing(self.connect()) as db:
                        registered = db.execute("SELECT 1 FROM blobs WHERE sha=?", (path.stem,)).fetchone()
                    if not registered and path.exists() and path.stat().st_mtime <= now-self.ttl:
                        report["orphans"].append(path.stem)
                        if apply:
                            path.unlink()
            except BlockingIOError:
                continue
        return report
