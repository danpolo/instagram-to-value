"""Puts the repo root and scripts/ on sys.path so tests/ can import `itv` and `quota_router`,
and lets tests skip the wait for the disk to confirm each write."""
import os
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))


@pytest.fixture(autouse=True)
def _no_disk_waits(request, monkeypatch):
    """No test survives a power cut, so none needs fsync. `@pytest.mark.durable` keeps it.

    Only this process: a command a test starts runs as it would normally.
    """
    if request.node.get_closest_marker("durable"):
        return
    connect = sqlite3.connect

    def connect_without_sync(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.execute("PRAGMA synchronous = OFF")
        return db

    def skip_sync(fd):
        pass

    monkeypatch.setattr(sqlite3, "connect", connect_without_sync)
    monkeypatch.setattr(os, "fsync", skip_sync)
    monkeypatch.setattr(os, "fdatasync", skip_sync)
