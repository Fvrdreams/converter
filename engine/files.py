"""Temporary outputs and collision-free publishing."""
import os
import shutil
import time
import uuid
from pathlib import Path


def temp_beside(folder, suffix):
    return Path(folder) / f".recast-{uuid.uuid4().hex}{suffix}"


def publish(temp, folder, stem, suffix):
    """Rename temp to the first free name. os.rename never overwrites on Windows,
    so two jobs finishing together cannot take the same name."""
    n = denied = 0
    while True:
        dest = Path(folder) / f"{stem}{f' ({n})' if n else ''}{suffix}"
        if dest.exists():
            n += 1
            continue
        try:
            os.rename(temp, dest)
            return dest
        except FileExistsError:
            n += 1
        except PermissionError:  # antivirus or sync client briefly holding the file
            denied += 1
            if denied > 20:
                raise
            time.sleep(0.1)


def discard(path):
    """Remove one of our own temporary outputs."""
    path = Path(path)
    for _ in range(20):
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
            return
        except OSError:
            time.sleep(0.1)
