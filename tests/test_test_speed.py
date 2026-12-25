"""Tests skip the wait for the disk (conftest.py); a normal run does not."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from itv.registry import Registry

ROOT = Path(__file__).resolve().parents[1]
OFF, FULL = 0, 2


def synchronous(tmp_path):
    with Registry(tmp_path / "registry.db") as registry:
        return registry._conn.execute("PRAGMA synchronous").fetchone()[0]


def test_tests_do_not_wait_for_the_disk(tmp_path):
    assert synchronous(tmp_path) == OFF
    assert os.fsync.__module__ == "conftest"


@pytest.mark.durable
def test_a_durable_test_keeps_the_real_waits(tmp_path):
    assert synchronous(tmp_path) == FULL
    assert os.fsync.__module__ == "posix"


def test_a_normal_run_keeps_the_real_waits(tmp_path):
    script = ("import os, sys\n"
              "from itv.registry import Registry\n"
              "with Registry(sys.argv[1]) as r:\n"
              "    print(r._conn.execute('PRAGMA synchronous').fetchone()[0],\n"
              "          os.fsync.__module__, 'conftest' in sys.modules)\n")
    done = subprocess.run([sys.executable, "-c", script, str(tmp_path / "registry.db")],
                          cwd=ROOT, capture_output=True, text=True, check=True)
    assert done.stdout.split() == [str(FULL), "posix", "False"]
