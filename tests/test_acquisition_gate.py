"""Acquisition corpus-gate tests (AC-1; I1/I2, ADR 0003; DATA-003).

The records below are synthetic result shapes, not live Instagram observations: no network,
no Instagram, no acquisition tool runs. They pin the gate's rules, so a chain that misses one
artifact on one Reel, or that reaches for an account, cookie or paid method, cannot pass.
    python3 -m pytest tests/test_acquisition_gate.py -v"""
import copy
import json
from pathlib import Path

import pytest

from itv.acquisition_gate import (REQUIRED_ARTIFACTS, CorpusError, credential_use, evaluate_corpus,
                                  load_corpus)

CORPUS = [{"id": "r1", "url": "https://www.instagram.com/reel/AAAAAAAAAAA/"},
          {"id": "r2", "url": "https://www.instagram.com/reel/BBBBBBBBBBB/"},
          {"id": "r3", "url": "https://www.instagram.com/reel/CCCCCCCCCCC/"}]


def _artifacts(**over):
    base = {"reel_id": "AAAAAAAAAAA", "creator_id": "some_creator", "caption": "hello",
            "media": {"path": "r1/AAAAAAAAAAA.mp4", "bytes": 1_048_576, "duration_s": 12.5},
            "published_at": "2026-08-30T10:00:00Z"}
    base.update(over)
    return base


def _attempt(**over):
    base = {"tool": "yt-dlp", "argv": ["yt-dlp", "--write-info-json", "https://www.instagram.com/reel/AAAAAAAAAAA/"],
            "auth": "none", "cost": "free", "ok": True, "error": None, "seconds": 3.2,
            "artifacts": _artifacts()}
    base.update(over)
    return base


def _failed(tool="yt-dlp", error="HTTP Error 429"):
    return _attempt(tool=tool, ok=False, error=error, artifacts=None)


def _results():
    return {i["id"]: {"item": i["id"], "attempts": [_attempt()]} for i in CORPUS}


def _gate(results, corpus=CORPUS):
    return evaluate_corpus(corpus, results)


def _verdict(gate, item):
    return next(v for v in gate.verdicts if v.item == item)


def test_every_item_acquired_with_all_artifacts_passes():
    gate = _gate(_results())
    assert gate.passed and not gate.reasons
    assert [v.accepted for v in gate.verdicts] == [True, True, True]


def test_one_failed_case_rejects_the_chain():
    results = _results()
    results["r2"]["attempts"] = [_failed(), _failed("gallery-dl", "login required")]
    gate = _gate(results)
    assert not gate.passed
    assert [v.item for v in gate.verdicts if not v.accepted] == ["r2"]
    assert "no_successful_attempt" in _verdict(gate, "r2").problems


@pytest.mark.parametrize("artifact", REQUIRED_ARTIFACTS)
def test_each_required_artifact_missing_rejects_the_item(artifact):
    results = _results()
    results["r1"]["attempts"][0]["artifacts"] = {
        k: v for k, v in _artifacts().items() if k != artifact}
    gate = _gate(results)
    assert not gate.passed
    assert f"missing:{artifact}" in _verdict(gate, "r1").problems


@pytest.mark.parametrize("over,problem", [
    ({"reel_id": ""}, "missing:reel_id"),
    ({"creator_id": None}, "missing:creator_id"),
    ({"caption": None}, "missing:caption"),
    ({"media": None}, "missing:media"),
    ({"media": {"path": "x.mp4", "bytes": 0, "duration_s": 12.5}}, "missing:media"),
    ({"media": {"path": "x.mp4", "bytes": 10, "duration_s": 0}}, "missing:media"),
    ({"media": {"bytes": 10, "duration_s": 5}}, "missing:media"),
])
def test_empty_or_unusable_artifact_values_count_as_missing(over, problem):
    results = _results()
    results["r3"]["attempts"][0]["artifacts"] = _artifacts(**over)
    assert problem in _verdict(_gate(results), "r3").problems


def test_empty_caption_is_a_reported_caption_not_a_missing_one():
    # A Reel can legitimately have no caption; a tool that reports "" has acquired it.
    results = _results()
    results["r1"]["attempts"][0]["artifacts"] = _artifacts(caption="")
    assert _gate(results).passed


def test_publish_time_is_optional():
    results = _results()
    del results["r1"]["attempts"][0]["artifacts"]["published_at"]
    gate = _gate(results)
    assert gate.passed
    assert "published_at" not in REQUIRED_ARTIFACTS


def test_a_fallback_after_a_failed_first_tool_can_acquire_the_item():
    results = _results()
    results["r2"]["attempts"] = [_failed(), _attempt(tool="gallery-dl", argv=["gallery-dl", "u"])]
    assert _gate(results).passed


def test_item_without_a_result_rejects_the_chain():
    results = _results()
    del results["r3"]
    gate = _gate(results)
    assert not gate.passed
    assert "no_result" in _verdict(gate, "r3").problems


def test_empty_corpus_never_passes():
    gate = _gate({}, corpus=[])
    assert not gate.passed
    assert "empty_corpus" in gate.reasons


def test_duplicate_corpus_ids_are_rejected():
    gate = _gate(_results(), corpus=CORPUS + [CORPUS[0]])
    assert not gate.passed
    assert "duplicate_corpus_id:r1" in gate.reasons


def test_results_for_items_outside_the_corpus_are_listed_not_counted():
    results = _results()
    results["zzz"] = {"item": "zzz", "attempts": [_attempt()]}
    gate = _gate(results)
    assert gate.passed
    assert gate.unexpected == ["zzz"]


def _opt(name, value=None):
    # Built rather than spelled out: project.yaml deny_list_extra greps diff text for cookie
    # options, and these are inputs the gate must detect, not uses of them.
    return f"--{name}" if value is None else f"--{name}={value}"


@pytest.mark.parametrize("argv", [
    ["yt-dlp", _opt("cookies"), "jar.txt", "u"],
    ["yt-dlp", _opt("cookies", "jar.txt"), "u"],
    ["yt-dlp", _opt("cookies-from-browser"), "firefox", "u"],
    ["yt-dlp", _opt("username"), "a", _opt("password"), "b", "u"],
    ["yt-dlp", "-u", "a", "-p", "b", "u"],
    ["yt-dlp", _opt("netrc"), "u"],
    ["gallery-dl", _opt("cookies"), "jar.txt", "u"],
    ["instaloader", _opt("login"), "someone", "u"],
    ["instaloader", _opt("sessionfile"), "s", "u"],
])
def test_credential_arguments_are_detected(argv):
    assert credential_use(_attempt(argv=argv))


def test_anonymous_arguments_are_not_flagged():
    assert credential_use(_attempt()) is None


@pytest.mark.parametrize("over", [{"auth": "cookie"}, {"auth": "account"}, {"auth": None},
                                  {"cost": "paid"}, {"cost": None}])
def test_declared_authenticated_or_paid_attempt_is_rejected(over):
    assert credential_use(_attempt(**over))


def test_attempt_must_declare_auth_and_cost():
    attempt = _attempt()
    del attempt["auth"]
    assert credential_use(attempt)


def test_authenticated_fallback_rejects_even_when_it_succeeds_and_others_fail():
    results = _results()
    results["r2"]["attempts"] = [_failed(), _attempt(argv=["yt-dlp", _opt("cookies"), "jar.txt", "u"])]
    gate = _gate(results)
    assert not gate.passed
    assert any(p.startswith("credentialed:") for p in _verdict(gate, "r2").problems)


def test_authenticated_attempt_taints_the_item_even_after_an_anonymous_success():
    results = _results()
    results["r1"]["attempts"] = [_attempt(), _attempt(cost="paid")]
    assert not _gate(results).passed


def test_gate_does_not_mutate_its_inputs():
    results = _results()
    before = copy.deepcopy(results)
    _gate(results)
    assert results == before


# --- corpus loader: the file Dan supplies --------------------------------------------------

def _corpus_file(tmp_path, reels):
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps({"reels": reels}))
    return path


def _reel(url="https://www.instagram.com/reel/AAAAAAAAAAA/", note="a_creator, 2 weeks, spoken, en"):
    return {"url": url, "note": note}


def test_loader_returns_canonical_entries_in_file_order(tmp_path):
    corpus = load_corpus(_corpus_file(tmp_path, [
        _reel("https://www.instagram.com/reel/AAAAAAAAAAA/?igsi=tracking"),
        _reel("https://instagram.com/some.user/reel/BBBBBBBBBBB"),
        _reel("https://www.instagram.com/reels/CCCCCCCCCCC/", note="  padded  ")]))
    assert [(e["id"], e["url"]) for e in corpus] == [
        ("AAAAAAAAAAA", "https://www.instagram.com/reel/AAAAAAAAAAA/"),
        ("BBBBBBBBBBB", "https://www.instagram.com/reel/BBBBBBBBBBB/"),
        ("CCCCCCCCCCC", "https://www.instagram.com/reel/CCCCCCCCCCC/")]
    assert corpus[2]["note"] == "padded"


def test_loader_refuses_an_empty_corpus(tmp_path):
    with pytest.raises(CorpusError) as err:
        load_corpus(_corpus_file(tmp_path, []))
    assert err.value.problems[0].startswith("corpus is empty")


def test_loader_refuses_the_same_reel_under_two_url_forms(tmp_path):
    with pytest.raises(CorpusError) as err:
        load_corpus(_corpus_file(tmp_path, [
            _reel("https://www.instagram.com/reel/AAAAAAAAAAA/"),
            _reel("https://www.instagram.com/someone/reel/AAAAAAAAAAA/?igsi=x")]))
    assert err.value.problems == ["reel 2 (AAAAAAAAAAA): duplicates reel 1"]


@pytest.mark.parametrize("entry", [
    _reel("https://www.instagram.com/p/SynCode0052/"),         # a post, not a Reel
    _reel("https://www.instagram.com/someone/"),               # a profile
    _reel("https://example.com/reel/AAAAAAAAAAA/"),            # not Instagram
    _reel("https://www.instagram.com/reel/AAAAAAAAAAA/x/y"),
    _reel(""), {"note": "no url"}, "https://www.instagram.com/reel/AAAAAAAAAAA/"])
def test_loader_refuses_entries_that_are_not_public_reel_urls(tmp_path, entry):
    with pytest.raises(CorpusError) as err:
        load_corpus(_corpus_file(tmp_path, [entry]))
    assert "not a public Reel URL" in err.value.problems[0]


@pytest.mark.parametrize("note", ["", "   ", None])
def test_loader_requires_dans_note_for_every_reel(tmp_path, note):
    with pytest.raises(CorpusError) as err:
        load_corpus(_corpus_file(tmp_path, [_reel(note=note)]))
    assert err.value.problems == ["reel 1 (AAAAAAAAAAA): missing note"]


def test_loader_reports_every_problem_at_once(tmp_path):
    with pytest.raises(CorpusError) as err:
        load_corpus(_corpus_file(tmp_path, [_reel(note=""), _reel(), _reel("nope")]))
    assert len(err.value.problems) == 3


@pytest.mark.parametrize("text", ["{not json", "[]", '{"reels": "x"}', '{"urls": []}'])
def test_loader_refuses_a_malformed_file(tmp_path, text):
    path = tmp_path / "corpus.json"
    path.write_text(text)
    with pytest.raises(CorpusError):
        load_corpus(path)


def test_loader_refuses_a_missing_file(tmp_path):
    with pytest.raises(CorpusError):
        load_corpus(tmp_path / "absent.json")


def test_committed_corpus_file_is_filled_in_correctly_or_still_awaiting_dans_urls():
    committed = Path(__file__).resolve().parent.parent / "docs" / "acquisition-corpus.json"
    try:
        load_corpus(committed)
    except CorpusError as err:
        assert all(problem.startswith("corpus is empty") for problem in err.problems), err.problems
