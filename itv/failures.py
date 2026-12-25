"""One bad post, tool, pick or proposal costs at most itself, and is retried a few times only.

    with failures.working(registry, item, now=now, what=label):   # the work of one item
        ...
    failures.record(registry, item, error, now=now, what=label)   # an error nobody expected

An item is `post:<id>`, `entity:<id>`, `pick:<intent key>`, `proposal:<entity id>`, `scan:<post id>`
or `video:<reference key>` (the last two are only counted here when the process ends). The error is
counted, printed by type and place (never its message, which may quote private values) and listed by
`itv_pilot.py status`. After MAX_TRIES the item is left alone until `itv_pilot.py retry`, or until
`version` (what the work starts from) changes. An item that was being worked on when the process
ended is charged a try by `interrupted`. One runner at a time.
"""
import json
import traceback
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from itv.records import utc_iso

NAMESPACE = "failures"
MAX_TRIES = 3
_RUNNING = "running:"


def get(registry, item, version=""):
    """What is recorded against the item, or None."""
    found = registry.get_state(NAMESPACE, item)
    return found if found and found["version"] == version else None


def given_up(registry, item, version=""):
    found = get(registry, item, version)
    return bool(found) and found["tries"] >= MAX_TRIES


def clear(registry, item):
    if registry.get_state(NAMESPACE, item):
        registry.set_state(NAMESPACE, item, None)


def _count(registry, item, error, where, *, now, what, version):
    tries = (get(registry, item, version) or {}).get("tries", 0) + 1
    what = "".join(c for c in " ".join(str(what).split())
                   if unicodedata.category(c)[0] != "C")[:200]
    found = {"tries": tries, "error": error, "where": where, "at": utc_iso(now), "what": what,
             "version": version}
    registry.set_state(NAMESPACE, item, found)
    return found


def record(registry, item, error, *, now, what, version=""):
    """Count one failed try; returns what is now recorded."""
    frames = traceback.extract_tb(error.__traceback__)
    where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames[-4:]))
    print(f"FAILED {item}: {type(error).__name__} at {where}", flush=True)
    return _count(registry, item, type(error).__name__, where, now=now, what=what,
                  version=version)


@contextmanager
def working(registry, item, *, what, version=""):
    """Note which item is being worked on. The note stays only if the process ends inside."""
    key = _RUNNING + item
    registry.set_state(NAMESPACE, key, {"what": what, "version": version})
    try:
        yield
    except Exception:
        registry.set_state(NAMESPACE, key, None)
        raise
    registry.set_state(NAMESPACE, key, None)


def _rows(registry):
    with registry.transaction() as conn:
        rows = conn.execute("SELECT key, value_json FROM lane_state WHERE namespace = ?"
                            " ORDER BY key", (NAMESPACE,)).fetchall()
    return [(row["key"], found) for row in rows if (found := json.loads(row["value_json"]))]


def recorded(registry):
    """[(item, record)] for everything that has failed and not worked since."""
    return [(key, found) for key, found in _rows(registry) if not key.startswith(_RUNNING)]


def interrupted(registry, *, now):
    """Charge a try to what was being worked on when the last process ended. Returns the items.

    A post is charged only when nothing inside it was running: one tool must not cost the post."""
    marks = [(key.removeprefix(_RUNNING), found) for key, found in _rows(registry)
             if key.startswith(_RUNNING)]
    inner = any(not item.startswith("post:") for item, _ in marks)
    charged = []
    for item, mark in marks:
        if not (inner and item.startswith("post:")):
            print(f"FAILED {item}: did not finish", flush=True)
            _count(registry, item, "did not finish", "", now=now, what=mark["what"],
                   version=mark["version"])
            charged.append(item)
        registry.set_state(NAMESPACE, _RUNNING + item, None)
    return charged
