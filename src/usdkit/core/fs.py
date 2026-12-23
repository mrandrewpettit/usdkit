"""File helpers that cope with sync clients (Synology, Dropbox, ...) on asset folders."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager


def copy_with_retry(src: str, dst: str, attempts: int = 5) -> None:
    """Copy src over dst, retrying while a sync client briefly locks the destination."""
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    for attempt in range(attempts):
        try:
            shutil.copyfile(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.5 * 2**attempt)


@contextmanager
def temp_dir(prefix: str = "usdkit_") -> Iterator[str]:
    """Temporary folder that is removed afterwards."""
    path = tempfile.mkdtemp(prefix=prefix)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
