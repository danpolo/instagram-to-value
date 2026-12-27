"""`itv_pilot.py status` prints outside text to a terminal, so it prints plain characters only.

    python3 -m pytest tests/test_itv_status_output.py -v"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402

from itv.records import parse_post_url  # noqa: E402
from itv.registry import Registry  # noqa: E402

ODD = "a\x1b[2J\x9b\r\x07\u202eb"          # terminal and direction controls


def test_status_prints_no_control_characters(capsys, monkeypatch):
    monkeypatch.setattr(itv_pilot, "_to_propose", lambda registry: [(
        {"display_name": f"name-{ODD}"},
        {"status": "fetch_failed", "retry_at": "2026-12-27T10:00:00+00:00", "tries": 1})])
    monkeypatch.setattr(itv_pilot.references, "summary", lambda registry: {"found": 1})
    monkeypatch.setattr(itv_pilot.references, "records", lambda registry: [
        {"state": "waiting", "title": f"title-{ODD}", "author": f"author-{ODD}",
         "reason": f"why-{ODD}", "origins": []}])
    monkeypatch.setattr(itv_pilot.references, "channels", lambda registry: [
        {"creator": f"channel-{ODD}", "channel_url": "https://www.youtube.com/@invented"}])
    with Registry(":memory:") as registry:
        post = registry.upsert_post(parse_post_url("https://www.instagram.com/reel/AbC/"),
                                    selected=True).id
        registry.set_disposition(post, f"state-{ODD}")
        itv_pilot.status(registry)

    out = capsys.readouterr().out
    assert [c for c in out if c != "\n" and not c.isprintable()] == []
    for label in ("name", "title", "author", "why", "channel", "state"):
        assert f"{label}-a[2Jb" in out
