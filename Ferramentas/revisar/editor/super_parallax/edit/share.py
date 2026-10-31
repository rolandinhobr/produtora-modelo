"""Send an export to another editor as a link, through a cloud drive, with rclone.

rclone talks to Google Drive (or Dropbox, OneDrive, S3, …) directly, so there is no sync client and nothing lands on
the system disk. The package folder is mirrored to <remote>/<title>, so a second share uploads only what changed.
Then a link is made that anyone who has it can open. The editor downloads the folder, or adds it to their own Drive,
imports the XML, and relinks once.

Setup, once per drive account (the person signs in in their browser; the token stays in rclone's config):

    rclone config create gdrive drive scope=drive.file     # drive.file: rclone sees only what it uploaded

Where to send: `--to gdrive:Folder`, or "share": "gdrive:Folder" in superparallax.json.

macOS's junk never travels: the "._x" files macOS writes beside every file on an exFAT drive, .DS_Store and the like
are deleted from the package, kept out of the upload, deleted from the drive if any got there, and the drive is
listed afterwards to prove it.
"""
from __future__ import annotations

import datetime
import json
import re
import shutil
import subprocess
from pathlib import Path

from .. import adapter
from .export import JUNK, is_junk, scrub


class ShareError(SystemExit):
    pass


SETUP = ("super-parallax: sharing needs rclone (https://rclone.org) on the PATH, with a remote for the drive, made "
         "once: `rclone config create gdrive drive scope=drive.file` (the person signs in in their browser)")


def share(package: Path, remote: str, root: Path | None = None, log=print) -> dict:
    package = Path(package)
    rep_path = package / "export.json"
    if not rep_path.exists():
        raise ShareError(f"super-parallax: {package} is not an export (no export.json); run `edit export` first")
    if not shutil.which("rclone"):
        raise ShareError(SETUP)
    rem = remote.split(":", 1)[0]
    remotes = subprocess.run(["rclone", "listremotes"], capture_output=True, text=True).stdout.split()
    if f"{rem}:" not in remotes:
        raise ShareError(f"super-parallax: rclone has no remote {rem!r} (it has: {', '.join(remotes) or 'none'}). "
                         + SETUP.split(": ", 1)[1])
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    # one sequence goes by its XML's name; a folder of parallel cuts, by the folder's
    dest = f"{remote.rstrip('/')}/{Path(rep['xml']).stem if len(rep.get('package') or [rep]) <= 1 else package.resolve().name}"
    env = adapter.env(root) if root else None
    log(f"uploading {package} → {dest}")
    scrub(package)                       # macOS writes "._x" files beside anything new on exFAT; none of them travel
    junk = ["._*", *JUNK, *(f"{j}/**" for j in JUNK), "*.tmp"]
    cmd = ["rclone", "sync", str(package), dest, *(a for j in junk for a in ("--exclude", j)),
           "--delete-excluded",          # and any that reached the drive before are deleted there
           "--transfers", "4", "--stats", "15s", "--stats-one-line", "--stats-log-level", "NOTICE",
           # a connection that goes quiet is dropped after a minute and retried (the default waits five)
           "--timeout", "60s", "--contimeout", "20s", "--low-level-retries", "20", "--retries", "5"]
    tail = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env) as proc:
        for line in proc.stdout:
            tail = (tail + [line.rstrip()])[-20:]
            if line.strip():
                log("  " + line.strip()[-160:])
    if proc.returncode:
        raise ShareError("super-parallax: the upload failed:\n" + "\n".join(tail))
    listed = subprocess.run(["rclone", "lsf", "-R", dest], capture_output=True, text=True, env=env)
    if listed.returncode:
        raise ShareError(f"super-parallax: uploaded, but the drive could not be listed: {listed.stderr.strip()[-400:]}")
    found = [f for f in listed.stdout.splitlines() if any(is_junk(part) for part in f.rstrip("/").split("/"))]
    if found:
        raise ShareError("super-parallax: macOS junk is on the drive after the upload: " + ", ".join(found[:10]))
    log(f"  on the drive: {sum(not f.endswith('/') for f in listed.stdout.splitlines())} files, no macOS junk")
    r = subprocess.run(["rclone", "link", dest], capture_output=True, text=True, env=env)
    before = rep.get("shared") or {}
    if r.returncode or not r.stdout.strip():
        err = (r.stderr or r.stdout).strip()
        if before.get("to") == dest and before.get("link"):
            # the folder was shared before, and its link covers what was just uploaded into it. Drive refuses to share
            # it again when it holds a file this app didn't make (someone added one): say so, keep the link
            foreign = re.search(r"child file (\S+?),", err)
            log("  the folder was already shared, and its link covers the new files. Drive wouldn't share it again"
                + (f": it holds a file this uploader didn't make (id {foreign.group(1)}), added by someone in Drive"
                   if foreign else f": {err[-200:]}"))
            link = before["link"]
        else:
            raise ShareError(f"super-parallax: uploaded, but no link could be made: {err[-400:]}")
    else:
        link = r.stdout.strip().splitlines()[-1]
    rep["shared"] = {"to": dest, "link": link, "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    rep_path.write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    scrub(package)
    return rep
