"""SearXNG engine selection, empty-result Tavily fallback, and direct GitHub API fetches.

Offline and invented data only.
    python3 -m pytest -n 0 tests/test_itv_search_engines.py -v"""
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from itv import routes as r  # noqa: E402
from test_itv_silent_holds import Setup  # noqa: E402
from test_routes import (KEYS, SEARXNG, TAVILY, Transport, build,  # noqa: E402
                         fixture, no_network, reply)  # noqa: F401


def _query(url):
    return parse_qs(urlsplit(url).query)


def test_searxng_default_engines_and_custom_config(tmp_path):
    cfg = r.Config()
    assert cfg.searxng_engines == ("duckduckgo", "google cse", "yahoo")
    assert "bing" not in cfg.searxng_engines and "yandex" not in cfg.searxng_engines

    t = Transport().on(SEARXNG, fixture("searxng"))
    build(tmp_path / "default", t).search("maple parser")
    params = _query(t.urls()[0])
    assert params["q"] == ["maple parser"]
    assert params["format"] == ["json"]
    assert params["engines"] == ["duckduckgo,google cse,yahoo"]

    for idx, (engines, expected) in enumerate((
        (("duckduckgo", "yahoo"), "duckduckgo,yahoo"),
        (" duckduckgo , yahoo ", "duckduckgo,yahoo"),
        ((), None),
        ("", None),
        (None, None),
    )):
        tc = Transport().on(SEARXNG, fixture("searxng"))
        build(tmp_path / f"cfg-{idx}", tc, searxng_engines=engines).search("birch lint")
        q = _query(tc.urls()[0])
        assert q["format"] == ["json"]
        if expected is None:
            assert "engines" not in q
        else:
            assert q["engines"] == [expected]


def test_pilot_check_sends_same_searxng_engines_request(tmp_path, capsys):
    setup = Setup(tmp_path).ready()
    code, _, out = setup.check(capsys)
    assert code == 0, out
    [(method, url)] = setup.search.asked
    assert method == "GET"
    assert url == r.searxng_search_url("test")
    assert _query(url) == {
        "q": ["test"],
        "format": ["json"],
        "engines": ["duckduckgo,google cse,yahoo"],
    }


@pytest.mark.parametrize("body", [
    b'{"results": [], "unresponsive_engines": []}',
    b'{"results": []}',
    b'{"results": [{"title": "no url"}], "unresponsive_engines": []}',
], ids=["empty-list", "missing-unresponsive", "results-without-url"])
def test_empty_searxng_with_no_failed_engine_tries_tavily(tmp_path, body):
    t = (Transport()
         .on(SEARXNG, reply(200, body, "application/json"))
         .on(TAVILY, fixture("tavily")))
    out = build(tmp_path, t).search("maple parser")
    assert out["route"] == "tavily"
    assert out["results"][0]["url"] == "https://example.org/docs"
    assert len(t.calls) == 2
    payload = json.loads(t.calls[-1]["body"])
    assert payload["search_depth"] == "basic" and payload["auto_parameters"] is False


@pytest.mark.parametrize("mode, tavily_reply, config_over, use_keys, expected_calls", [
    ("missing_key", None, {}, {}, 1),
    ("cap_requests", fixture("tavily"), {"tavily_requests_per_day": 0}, KEYS, 1),
    ("cap_credits", fixture("tavily"), {"tavily_credits_per_month": 0}, KEYS, 1),
    ("http_503", reply(503), {}, KEYS, 2),
    ("timeout", r.TransportError("timeout"), {}, KEYS, 2),
    ("bad_response", reply(200, b"<html>", "text/html"), {}, KEYS, 2),
], ids=["missing-key", "cap-requests", "cap-credits", "http-503", "timeout", "bad-response"])
def test_empty_searxng_keeps_empty_success_when_tavily_cannot_answer(
    tmp_path, mode, tavily_reply, config_over, use_keys, expected_calls
):
    t = Transport().on(SEARXNG, reply(200, b'{"results": [], "unresponsive_engines": []}',
                                      "application/json"))
    if tavily_reply is not None:
        t.on(TAVILY, tavily_reply)
    looked_up = []

    def spy_secret(name):
        looked_up.append(name)
        return use_keys.get(name)

    routes = r.Routes(ledger=r.Ledger(tmp_path / f"{mode}.json"), transport=t,
                      load_secret=spy_secret, config=r.Config(**config_over))
    out = routes.search("maple parser")
    assert out == {"route": "searxng", "results": []}
    assert "TAVILY_API_KEY" in looked_up
    assert len(t.calls) == expected_calls


def test_unresponsive_engines_still_defers_when_tavily_cannot_answer(tmp_path):
    t = Transport().on(
        SEARXNG,
        reply(200, b'{"results": [], "unresponsive_engines": [["google cse", "too many requests"]]}',
              "application/json"),
    )
    with pytest.raises(r.RouteDeferred) as e:
        build(tmp_path, t, keys={}).search("maple parser")
    assert e.value.reasons == {
        "searxng": "engines_unresponsive",
        "tavily": "missing_key:TAVILY_API_KEY",
    }
    assert _query(t.urls()[0])["engines"] == ["duckduckgo,google cse,yahoo"]
