"""Temporary files of the tests go to the tool's own folder (.state/tmp), never to the system disk."""
import tempfile
from pathlib import Path

tempfile.tempdir = str(Path(__file__).resolve().parent.parent / ".state" / "tmp")
Path(tempfile.tempdir).mkdir(parents=True, exist_ok=True)
