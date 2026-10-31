import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time


class ResolverError(Exception):
    """Only sanitized, user-facing messages belong in this exception."""


class AcquisitionPending(ResolverError):
    """The existing remote job must be resumed, not replaced with another download."""


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def private_dir(path):
    path = Path(path).expanduser()
    if path.is_symlink():
        raise ResolverError("Diretório privado não pode ser um link simbólico.")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)
    return path


def atomic_json(path, value):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@contextlib.contextmanager
def lock(path, blocking=True):
    fd = os.open(str(path), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield
    finally:
        os.close(fd)


def seconds(value):
    try:
        if isinstance(value, str) and ":" in value:
            parts = value.split(":")
            if len(parts) not in (2, 3) or any(float(x) < 0 for x in parts):
                raise ValueError()
            if any(float(x) >= 60 for x in parts[1:]):
                raise ValueError()
            n = 0.0
            for p in parts:
                n = n * 60 + float(p)
        else:
            n = float(value)
        if not math.isfinite(n) or n < 0:
            raise ValueError()
        return n
    except (TypeError, ValueError):
        raise ResolverError("Tempo inválido; use segundos ou HH:MM:SS.mmm.") from None


def slug(value):
    return re.sub(r"[^\w.-]+", "_", str(value), flags=re.UNICODE).strip("._")[:90] or "clip"


def clean_label(value):
    value = re.sub(r"(?:https?://|magnet:\?)\S+", "[endereço protegido]", str(value))
    value = re.sub(r"[A-Za-z0-9_-]{40,}", "[identificador protegido]", value)
    return value[:500]


def utc(ts=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if ts is None else ts))
