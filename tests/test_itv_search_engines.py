"""SearXNG engine selection, empty-result Tavily fallback, and direct GitHub API fetches.

Offline and invented data only.
    python3 -m pytest -n 0 tests/test_itv_search_engines.py -v"""
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from itv import audit as a  # noqa: E402
from itv import routes as r  # noqa: E402
from itv.records import ParsedEntry  # noqa: E402
from itv.registry import Registry  # noqa: E402
from test_audit import NOW, PROFILE, entity, latest_audit, save  # noqa: E402
from test_itv_silent_holds import Setup  # noqa: E402
from test_routes import (GEMINI, JINA, KEYS, SEARXNG, TAVILY, Transport, build,  # noqa: E402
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


MAPLE_API = "https://api.github.com/repos/acme/maple-tool"
MAPLE_README = "https://raw.githubusercontent.com/acme/maple-tool/HEAD/README.md"
GONE_API = "https://api.github.com/repos/acme/gone-tool"
JINA_MARKDOWN = b"Title: Not Found\nMarkdown Content:\nNot JSON"
MAPLE_META = {
    "full_name": "acme/maple-tool",
    "html_url": "https://github.com/acme/maple-tool",
    "fork": False,
    "archived": False,
    "pushed_at": "2026-12-01T00:00:00Z",
    "open_issues_count": 0,
    "owner": {"login": "acme"},
    "license": {"spdx_id": "MIT"},
}
MAPLE_README_TEXT = (
    "# maple-tool\nmaple-tool is a Claude Code plugin that parses maple files on Linux and macOS.\n"
)


def _gemini_ok():
    answer = {
        "summary_quotes": [
            "maple-tool is a Claude Code plugin that parses maple files on Linux and macOS."
        ],
        "claim_quotes": [],
        "risk_quotes": [],
        "overlaps": [],
        "alternatives": [],
    }
    body = json.dumps({
        "status": "completed",
        "usage": {"total_tokens": 50},
        "steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(answer)}]}],
    }).encode("utf-8")
    return reply(200, body, "application/json")


def _maple_transport(*, releases=None, issues=None, readme=None, jina=None):
    return (
        Transport()
        .on(MAPLE_API, reply(200, json.dumps(MAPLE_META).encode("utf-8"), "application/json"))
        .on(f"{MAPLE_API}/releases/latest",
            releases or reply(404, b'{"message": "Not Found"}', "application/json"))
        .on(f"{MAPLE_API}/issues?state=open&per_page=10",
            issues or reply(200, b"[]", "application/json"))
        .on(MAPLE_README, readme or reply(200, MAPLE_README_TEXT.encode("utf-8"), "text/plain"))
        .on(GEMINI, _gemini_ok())
        .on(JINA, jina or reply(200, JINA_MARKDOWN, "text/plain"))
    )


def _make_entity(reg, name, *, repo_url="", ordinal=901):
    entry = ParsedEntry(
        url=f"https://www.instagram.com/p/SynSearch{ordinal:02d}/",
        ordinal=ordinal,
        title=name,
        summary=f"{name} parses files.",
    )
    pointer = {"name": name, "type": "tool", "resolved": True}
    save(reg, entry, {"pointers": [pointer], "claims": []})
    ent = entity(reg, name)
    if repo_url:
        reg.set_identity(ent["id"], repo_url=repo_url)
        ent = reg.get_entity(ent["id"])
    return ent


def test_github_api_no_release_404_ends_as_no_release_not_unchecked(tmp_path):
    t = _maple_transport()
    with Registry(":memory:") as reg:
        ent = _make_entity(reg, "maple-tool", repo_url="https://github.com/acme/maple-tool")
        outcome = a.audit_entity(reg, ent["id"], routes=build(tmp_path, t),
                                 profile_text=PROFILE, now=NOW)
        found = latest_audit(reg, ent["id"])
    assert outcome.status == "researched"
    assert found["findings"]["identity"]["latest_release"] is None
    assert "not checked: latest release" not in found["uncertainty"]
    assert not any(u.startswith(JINA) for u in t.urls())
    assert all(s["route"] == "direct" for s in found["findings"]["identity"]["sources"])


@pytest.mark.parametrize("status", [403, 429])
@pytest.mark.parametrize("path, what", [
    ("releases/latest", "latest release"),
    ("issues?state=open&per_page=10", "open issues"),
])
def test_github_api_rate_limit_on_optional_endpoints_notes_unchecked_without_jina(
    tmp_path, status, path, what
):
    over = {"releases": reply(status, b"{}", "application/json")} if path.startswith("releases") \
        else {"issues": reply(status, b"{}", "application/json")}
    t = _maple_transport(**over)
    with Registry(":memory:") as reg:
        ent = _make_entity(reg, "maple-tool", repo_url="https://github.com/acme/maple-tool")
        outcome = a.audit_entity(reg, ent["id"], routes=build(tmp_path, t),
                                 profile_text=PROFILE, now=NOW)
        found = latest_audit(reg, ent["id"])
    assert outcome.status == "researched"
    assert f"not checked: {what}" in found["uncertainty"]
    assert not any(u.startswith(JINA) for u in t.urls())


@pytest.mark.parametrize("status", [403, 429])
@pytest.mark.parametrize("mode", ["written", "search_candidate"])
def test_github_api_rate_limit_on_repo_metadata_defers_without_jina(tmp_path, status, mode):
    t = (
        Transport()
        .on(MAPLE_API, reply(status, b"{}", "application/json"))
        .on(MAPLE_README, reply(200, MAPLE_README_TEXT.encode("utf-8"), "text/plain"))
        .on(SEARXNG, reply(200, json.dumps({
            "results": [{"url": "https://github.com/acme/maple-tool", "title": "maple-tool",
                         "content": ""}],
            "unresponsive_engines": [],
        }).encode("utf-8"), "application/json"))
        .on(JINA, reply(200, JINA_MARKDOWN, "text/plain"))
    )
    repo_url = "https://github.com/acme/maple-tool" if mode == "written" else ""
    with Registry(":memory:") as reg:
        ent = _make_entity(reg, "maple-tool", repo_url=repo_url)
        outcome = a.audit_entity(reg, ent["id"], routes=build(tmp_path, t),
                                 profile_text=PROFILE, now=NOW)
        found = latest_audit(reg, ent["id"])
    assert outcome.status == "deferred"
    assert found is None
    assert not any(u.startswith(JINA) for u in t.urls())


def test_github_api_404_on_repo_metadata_is_unresolved_without_jina_while_readme_still_uses_jina(
    tmp_path
):
    gone_t = (
        Transport()
        .on(GONE_API, reply(404, b'{"message": "Not Found"}', "application/json"))
        .on(JINA, reply(200, JINA_MARKDOWN, "text/plain"))
    )
    with Registry(":memory:") as reg:
        gone = _make_entity(reg, "gone-tool", repo_url="https://github.com/acme/gone-tool")
        outcome = a.audit_entity(reg, gone["id"], routes=build(tmp_path / "gone", gone_t),
                                 profile_text=PROFILE, now=NOW)
        found = latest_audit(reg, gone["id"])
    assert outcome.status == "researched"
    assert outcome.disposition == "defer"
    assert found["findings"]["identity"]["status"] == "unresolved"
    assert not any(u.startswith(JINA) for u in gone_t.urls())

    readme_t = _maple_transport(
        readme=reply(403, b"forbidden", "text/plain"),
        jina=reply(200, MAPLE_README_TEXT.encode("utf-8"), "text/plain"),
    )
    with Registry(":memory:") as reg:
        maple = _make_entity(reg, "maple-tool", repo_url="https://github.com/acme/maple-tool",
                             ordinal=902)
        outcome = a.audit_entity(reg, maple["id"], routes=build(tmp_path / "maple", readme_t),
                                 profile_text=PROFILE, now=NOW)
        found = latest_audit(reg, maple["id"])
    assert outcome.status == "researched"
    assert "not checked: latest release" not in found["uncertainty"]
    assert f"{JINA}{MAPLE_README}" in readme_t.urls()
    assert not any("api.github.com" in u for u in readme_t.urls() if u.startswith(JINA))


@pytest.mark.parametrize("url", ["https://api.github.com:abc/x", "https://api.github.com:99999/x"])
def test_an_address_with_an_unreadable_port_is_not_the_github_api(url):
    assert a._is_github_api(url) is False
