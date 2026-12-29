"""Traps for the repository matching: temporary failures, and names that only look right. Invented data."""
import time

import pytest

from itv import routes
from itv.audit import _extract_headings
from test_itv_repo_match import (EMPTY, Web, _audit, _entry, _extract_names, _json_page,  # noqa: F401
                                 _page, _repo, latest_audit, reg)


def _hits(name, *urls):
    return {f"{name} github": [{"url": u, "title": "", "snippet": ""} for u in urls]}


class Flaky(Web):
    """A web on which some addresses fail for a passing reason."""

    def __init__(self, *args, down=(), **kw):
        super().__init__(*args, **kw)
        self.down = down

    def fetch(self, url, *, exact=False):
        if any(part in url for part in self.down):
            raise routes.RouteDeferred(
                {"direct": "http_403"} if exact else {"direct": "http_403", "jina": "timeout"})
        return super().fetch(url, exact=exact)


TWINS = {**_repo("alpha", "mintleaf", "# Mintleaf\nTidies markdown prose.\n"),
         **_repo("beta", "mintleaf", "# Mintleaf\nTidies markdown tables.\n")}
TWIN_HITS = _hits("Mintleaf", "https://github.com/alpha/mintleaf", "https://github.com/beta/mintleaf")


@pytest.mark.parametrize("down", ["api.github.com/repos/beta", "githubusercontent.com/beta"])
def test_an_unreadable_twin_defers_instead_of_leaving_one_winner(reg, down):
    outcome, audit, ent = _audit(reg, "Mintleaf", Flaky(TWINS, TWIN_HITS, down=[down]),
                                 summary="Mintleaf tidies markdown.")
    assert (outcome.status, audit, ent["repo_url"]) == ("deferred", None, None)


def test_a_rate_limit_is_not_reported_as_no_primary_source(reg):
    outcome, audit, _ = _audit(reg, "Mintleaf", Flaky(TWINS, TWIN_HITS, down=["api.github.com"]),
                               summary="Mintleaf tidies markdown.")
    assert (outcome.status, audit) == ("deferred", None)


def test_an_unreadable_unrelated_result_does_not_block_the_match(reg):
    web = Flaky(TWINS, _hits("Mintleaf", "https://github.com/alpha/mintleaf",
                             "https://gitlab.com/some/list"), down=["gitlab.com"])
    _, _, ent = _audit(reg, "Mintleaf", web, summary="Mintleaf tidies markdown.")
    assert ent["repo_url"] == "https://github.com/alpha/mintleaf"


def test_a_slash_phrase_without_a_repository_cue_is_not_an_address(reg):
    pages = _repo("vision", "language", "# Language\nOld homework.\n")
    _, _, ent = _audit(reg, "vision/language", Web(pages), summary="A vision/language model.")
    assert ent["repo_url"] is None


@pytest.mark.parametrize("text", [
    "Alternative to Bramble: https://github.com/other/thicket",
    "Works with Bramble -> https://github.com/other/thicket",
])
def test_a_link_labelled_with_more_than_the_name_belongs_to_something_else(reg, text):
    got = _extract_names(_entry(caption=text), "Bramble")
    assert {p.name: p.repo_url for p in got.pointers}["Bramble"] == ""
    pages = _repo("other", "thicket", "# Thicket\nScraping.\n")
    _, _, ent = _audit(reg, "Bramble", Web(pages), caption=text)
    assert ent["repo_url"] is None


def test_a_package_of_the_same_name_about_something_else_is_no_evidence(reg):
    pages = {"https://registry.npmjs.org/tarnish/latest": _json_page(
                 {"name": "tarnish", "repository": {"url": "https://github.com/old/tarnish-js"}}),
             **_repo("old", "tarnish-js", "# tarnish\nDraws sepia photographs on canvas.\n")}
    hits = _hits("Tarnish", "https://www.npmjs.com/package/tarnish")
    _, _, ent = _audit(reg, "Tarnish", Web(pages, hits), summary="Tarnish audits agent memory.")
    assert ent["repo_url"] is None


def test_a_package_entry_does_not_outweigh_an_equally_good_repository(reg):
    pages = {"https://registry.npmjs.org/tarnish/latest": _json_page(
                 {"name": "tarnish", "repository": {"url": "https://github.com/old/tarnish-js"}}),
             **_repo("old", "tarnish-js", "# tarnish\nMemory profiler for canvas.\n"),
             **_repo("new", "tarnish", "# Tarnish\nAudits agent memory.\n")}
    hits = _hits("Tarnish", "https://www.npmjs.com/package/tarnish", "https://github.com/new/tarnish")
    _, audit, _ = _audit(reg, "Tarnish", Web(pages, hits), summary="Tarnish audits agent memory.")
    assert audit["findings"]["identity"]["status"] == "ambiguous"


def test_an_owner_and_repo_that_only_spell_the_name_are_rejected(reg):
    pages = _repo("deepfold", "ledger", "# Ledger\nProtein chemistry homework.\n")
    _, _, ent = _audit(reg, "Deepfold Ledger",
                       Web(pages, _hits("Deepfold Ledger", "https://github.com/deepfold/ledger")),
                       summary="Deepfold Ledger tracks token spending per session.")
    assert ent["repo_url"] is None


def test_far_from_github_only_a_pair_the_model_named_is_a_repository():
    text = ("These GitHub projects trended. Here is a long sentence that puts distance between them: "
            "try northstar/kestrel on your frontend/backend split, with a full report of every "
            "input/cost figure.")
    got = _extract_names(_entry(caption=text), "northstar/kestrel")
    assert [p.repo_url for p in got.pointers] == ["https://github.com/northstar/kestrel"]


@pytest.mark.parametrize("name", ["Mr. Tidewater Tutor", "Dr. Lint"])
def test_a_title_with_a_dot_is_not_a_sentence(name):
    assert [p.name for p in _extract_names(_entry(summary=f"Try {name} today."), name).pointers] == [name]


@pytest.mark.parametrize("piece", ["<h1>", "<!--", "<img ", "<h1", "# "])
def test_a_hostile_readme_is_read_quickly(piece):
    started = time.perf_counter()
    _extract_headings(piece * (30_000 // len(piece)))
    assert time.perf_counter() - started < 0.5


@pytest.mark.parametrize("wrapper,readme", [
    ("tarnish-mcp", "# tarnish\nMCP server that audits agent memory with Tarnish.\n"),
    ("editor-pack", "# Tarnish: editor pack\nAudits agent memory.\n"),
])
def test_a_wrapper_does_not_tie_with_the_repository_of_that_name(reg, wrapper, readme):
    pages = {**_repo("maker", "tarnish", "# Tarnish\nAudits agent memory.\n"),
             **_repo("fan", wrapper, readme)}
    hits = _hits("Tarnish", f"https://github.com/fan/{wrapper}", "https://github.com/maker/tarnish")
    _, _, ent = _audit(reg, "Tarnish", Web(pages, hits), summary="Tarnish audits agent memory.")
    assert ent["repo_url"] == "https://github.com/maker/tarnish"


def test_a_lone_add_on_is_not_the_tool_itself(reg):
    pages = _repo("fan", "tarnish-skills", "# Tarnish Skills\nSkills that audit agent memory.\n")
    _, _, ent = _audit(reg, "Tarnish", Web(pages, _hits("Tarnish", "https://github.com/fan/tarnish-skills")),
                       summary="Tarnish audits agent memory.")
    assert ent["repo_url"] is None


def test_a_feature_heading_is_not_the_title_of_the_readme(reg):
    pages = _repo("fan", "graph-kit", "# Graph Kit\nMaps code for agents.\n## Tarnish\nAudits agent memory.\n")
    _, _, ent = _audit(reg, "Tarnish", Web(pages, _hits("Tarnish", "https://github.com/fan/graph-kit")),
                       summary="Tarnish audits agent memory.")
    assert ent["repo_url"] is None


def test_an_mcp_server_may_say_server_after_the_name(reg):
    pages = _repo("maker", "tarnish-mcp-server", "# Tarnish MCP Server\nAudits agent memory.\n")
    _, _, ent = _audit(reg, "Tarnish MCP",
                       Web(pages, _hits("Tarnish MCP", "https://github.com/maker/tarnish-mcp-server")),
                       summary="Tarnish MCP audits agent memory.")
    assert ent["repo_url"] == "https://github.com/maker/tarnish-mcp-server"


def test_a_longer_hyphenated_name_is_not_a_section_about_the_tool(reg):
    pages = _repo("fan", "code-tarnish-graph", "# code-tarnish-graph\nAudits agent memory leaks.\n")
    _, _, ent = _audit(reg, "Code Tarnish",
                       Web(pages, _hits("Code Tarnish", "https://github.com/fan/code-tarnish-graph")),
                       summary="Audits memory leaks.")
    assert ent["repo_url"] is None
