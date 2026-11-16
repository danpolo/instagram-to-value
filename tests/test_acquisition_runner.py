"""Smoke tests for scripts/acquisition_gate.py (DATA-003 live runner).

No Instagram and no real yt-dlp or gallery-dl: the "tools" are tiny scripts written to tmp_path
that behave like the two tools' outputs. They check the runner's wiring, not the live tools:
anonymous argv, a scrubbed environment, spaced requests, the exit code from the evaluator.
    python3 -m pytest tests/test_acquisition_runner.py -v"""
import json
import sys

import pytest

import acquisition_gate as runner
from itv.acquisition_gate import credential_use

CODES = ("AAAAAAAAAAA", "BBBBBBBBBBB", "CCCCCCCCCCC")

_COMMON = """
args = sys.argv[1:]
if "--version" in args:
    print("9.9.9")
    sys.exit(0)
code = args[-1].rstrip("/").rsplit("/", 1)[-1]
with open(CALLS, "a") as f:
    f.write(NAME + " " + code + "\\n")
with open(ENVDUMP, "w") as f:
    json.dump(dict(os.environ), f)
if code in FAIL:
    print("ERROR: [Instagram] " + code + ": login required", file=sys.stderr)
    sys.exit(1)
rid = WRONG.get(code, code)
"""
_YTDLP = """
base = args[args.index("-o") + 1].replace("%(id)s.%(ext)s", rid)
open(base + ".mp4", "wb").write(b"x" * 2048)
json.dump({"id": rid, "channel": "creator_x", "uploader_id": "123", "description": "a caption",
           "timestamp": 1788000000, "duration": 12.5}, open(base + ".info.json", "w"))
"""
_GALLERYDL = """
base = args[args.index("-D") + 1] + "/" + rid + "_01"
open(base + ".mp4", "wb").write(b"y" * 4096)
json.dump({"post_shortcode": rid, "username": "creator_x", "description": "a caption",
           "post_date": "2026-08-28 20:02:57", "video_duration": 7.5}, open(base + ".mp4.json", "w"))
"""


def _fake_tool(tmp_path, name, body, fail=(), wrong=None):
    path = tmp_path / name
    path.write_text(
        f"#!{sys.executable}\nimport json, os, sys\n"
        f"NAME, FAIL, WRONG = {name!r}, {set(fail)!r}, {dict(wrong or {})!r}\n"
        f"CALLS, ENVDUMP = {str(tmp_path / 'calls.txt')!r}, {str(tmp_path / 'env.json')!r}\n"
        + _COMMON + body)
    path.chmod(0o755)
    return str(path)


def _run(tmp_path, reels=CODES, ytdlp_fail=(), gallerydl_fail=(), wrong=None, extra=()):
    corpus = tmp_path / "corpus.json"
    corpus.write_text(json.dumps({"reels": [
        {"url": f"https://www.instagram.com/reel/{code}/", "note": f"creator_{code}, spoken"}
        for code in reels]}))
    out, sleeps = tmp_path / "run", []
    code = runner.main(
        ["--corpus", str(corpus), "--out", str(out), "--spacing", "7",
         "--yt-dlp", _fake_tool(tmp_path, "yt-dlp", _YTDLP, ytdlp_fail, wrong),
         "--gallery-dl", _fake_tool(tmp_path, "gallery-dl", _GALLERYDL, gallerydl_fail), *extra],
        sleep=sleeps.append)
    results = out / "results.json"
    return code, (json.loads(results.read_text()) if results.exists() else None), out, sleeps


def test_every_reel_acquired_passes_with_artifacts_and_anonymous_attempts(tmp_path):
    code, record, out, _ = _run(tmp_path)
    assert code == 0 and record["gate"]["passed"]
    assert record["tools"] == {"yt-dlp": "9.9.9", "gallery-dl": "9.9.9"}
    for item in CODES:
        first, second = record["results"][item]["attempts"]
        assert (first["tool"], second["tool"]) == ("yt-dlp", "gallery-dl")
        assert all(credential_use(a) is None for a in (first, second))
        assert first["artifacts"] == {
            "reel_id": item, "creator_id": "creator_x", "caption": "a caption",
            "published_at": "2026-08-29T10:40:00Z",
            "media": {"path": f"{item}/yt-dlp/{item}.mp4", "bytes": 2048, "duration_s": 12.5}}
        assert second["artifacts"]["media"]["bytes"] == 4096
    table = (out / "results.md").read_text()
    assert "**Gate: PASS**: 3 of 3" in table and all(item in table for item in CODES)


def test_a_reel_both_tools_fail_rejects_the_chain_and_nothing_else_is_tried(tmp_path):
    code, record, out, _ = _run(tmp_path, ytdlp_fail=["BBBBBBBBBBB"], gallerydl_fail=["BBBBBBBBBBB"])
    assert code == 1 and not record["gate"]["passed"]
    assert [v["item"] for v in record["gate"]["verdicts"] if not v["accepted"]] == ["BBBBBBBBBBB"]
    failed = record["results"]["BBBBBBBBBBB"]["attempts"]
    assert [a["tool"] for a in failed] == ["yt-dlp", "gallery-dl"]
    assert all(not a["ok"] and "login required" in a["error"] for a in failed)
    assert all(credential_use(a) is None for a in failed)
    table = (out / "results.md").read_text()
    assert "**Gate: FAIL**: 2 of 3" in table and "REJECTED" in table and "login required" in table


def test_gallery_dl_rescues_a_reel_yt_dlp_cannot_get(tmp_path):
    code, record, _, _ = _run(tmp_path, ytdlp_fail=["AAAAAAAAAAA"])
    assert code == 0 and record["gate"]["passed"]


def test_a_tool_returning_a_different_reel_is_not_accepted(tmp_path):
    code, record, _, _ = _run(tmp_path, reels=["AAAAAAAAAAA"], wrong={"AAAAAAAAAAA": "ZZZZZZZZZZZ"},
                              gallerydl_fail=["AAAAAAAAAAA"])
    assert code == 1
    assert "missing:reel_id" in record["gate"]["verdicts"][0]["problems"]


def test_tools_see_only_a_scrubbed_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("IG_SESSION_TOKEN", "secret")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/home/someone/.config")
    _, _, out, _ = _run(tmp_path, reels=["AAAAAAAAAAA"])
    seen = json.loads((tmp_path / "env.json").read_text())
    assert set(seen) == {"PATH", "LANG", "HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "TMPDIR"}
    assert seen["HOME"] == str(out.resolve() / "home")
    assert seen["XDG_CONFIG_HOME"].startswith(seen["HOME"])


def test_requests_are_spaced_but_not_before_the_first_or_after_the_last(tmp_path):
    _, _, _, sleeps = _run(tmp_path)
    assert sleeps == [7.0] * 5  # 3 Reels x 2 tools = 6 requests


@pytest.mark.parametrize("reels", [[], ["AAAAAAAAAAA", "AAAAAAAAAAA"]])
def test_empty_or_duplicated_corpus_is_refused_before_any_tool_runs(tmp_path, reels):
    code, record, out, _ = _run(tmp_path, reels=reels)
    assert code == 2 and record is None and not out.exists()
    assert not (tmp_path / "calls.txt").exists()


def test_a_missing_tool_is_refused_before_any_request(tmp_path):
    code, record, _, _ = _run(tmp_path, extra=["--yt-dlp", str(tmp_path / "absent")])
    assert code == 2 and record is None
    assert not (tmp_path / "calls.txt").exists()


def test_parsers_read_the_tools_metadata_keys():
    assert runner.parse_ytdlp_info({"id": "A", "uploader_id": "42", "description": ""}) == {
        "reel_id": "A", "creator_id": "42", "caption": "", "published_at": None, "duration_s": None}
    assert runner.parse_gallerydl_meta(
        {"post_shortcode": "A", "username": "u", "owner_id": "42", "post_date": "2026-08-28 20:02:57"}
    ) == {"reel_id": "A", "creator_id": "u", "caption": None,
          "published_at": "2026-08-28 20:02:57", "duration_s": None}
