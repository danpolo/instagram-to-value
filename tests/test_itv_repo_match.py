"""Evidence-based repository matching and non-tool filtering.

Offline and 100% invented data: zero real posts, handles, shortcodes, or real entity repositories.
    python3 -m pytest -n 0 tests/test_itv_repo_match.py -v"""
import json

import pytest

from itv.audit import _context, audit_entity, latest_audit
from itv.pointers import extract
from itv.records import EntityType, ParsedEntry, PointerCandidate
from test_audit import (EMPTY, NOW, PROFILE, Web, entity, post_of, reg,  # noqa: F401
                        repo_pages, repo_search, save)


def _page(text, content_type="text/html"):
    return {"content_type": content_type, "text": text}


def _json_page(data):
    return {"content_type": "application/json", "text": json.dumps(data)}


def _repo(owner, name, readme, **meta):
    return repo_pages(name, readme, owner=owner, **meta)


def _audit(reg, name, web, *, summary="", details="", caption="", type="tool", resolved=True,
           ordinal=950):
    entry = ParsedEntry(url=f"https://www.instagram.com/p/SynMatch{ordinal:02d}/",
                        ordinal=ordinal, title=name, summary=summary, details=details,
                        caption=caption)
    completion = {"pointers": [{"name": name, "type": type, "resolved": resolved}], "claims": []}
    post_id = save(reg, entry, completion)
    ent = reg.find_entity(name, type)
    if ent is None:
        ent_id = reg.upsert_entity(
            PointerCandidate(name, EntityType(type), resolved=resolved), source="test").id
        reg.link_save(ent_id, post_id, summary or caption or name)
        ent = reg.get_entity(ent_id)
    # Clear any URL extracted by pointers.register so _identify tests context/search matching too.
    if ent["repo_url"] or ent["homepage_url"]:
        with reg.transaction() as conn:
            conn.execute("UPDATE entity SET repo_url = NULL, homepage_url = NULL WHERE id = ?",
                         (ent["id"],))
    outcome = audit_entity(reg, ent["id"], routes=web, profile_text=PROFILE, now=NOW)
    return outcome, latest_audit(reg, ent["id"]), reg.get_entity(ent["id"])


def _extract_names(entry, *pointers):
    items = [{"name": p, "type": "tool", "resolved": True} if isinstance(p, str) else p
             for p in pointers]
    return extract(entry, complete=lambda prompt, schema: {"pointers": items, "claims": []})


def _entry(summary="", details="", caption="", title="t"):
    return ParsedEntry(url="https://www.instagram.com/p/SynMatch01/", title=title,
                       summary=summary, details=details, caption=caption)


# --- 1. direct post link & owner/repo extraction and matching (0 searches) --------------------

def test_schemeless_doc_url_after_label_binds_in_extract_and_audit(reg):
    caption = "Two fixes: Syntax Plugins: code.claude.com/docs/en/plugins/syntax"
    got = _extract_names(_entry(caption=caption), "Syntax Plugins")
    assert [(p.name, p.homepage_url) for p in got.pointers] == [
        ("Syntax Plugins", "https://code.claude.com/docs/en/plugins/syntax")]

    pages = {
        "https://code.claude.com/docs/en/plugins/syntax": _page(
            "<h1>Syntax Plugins</h1><p>Configure language plugins for Claude Code.</p>"),
        **_repo("syntax-plugins", "syntax-plugins", "# Audio plugins\nDSP suite.\n"),
    }
    web = Web(pages, {"Syntax Plugins github": [
        {"url": "https://github.com/syntax-plugins/syntax-plugins", "title": "audio", "snippet": ""}]})
    outcome, audit, ent = _audit(reg, "Syntax Plugins", web, caption=caption)
    assert outcome.status == "researched"
    assert ent["homepage_url"] == "https://code.claude.com/docs/en/plugins/syntax"
    assert ent["repo_url"] is None
    assert web.searched == []
    assert audit["findings"]["identity"]["status"] == "verified"


def test_explicit_owner_repo_far_from_github_and_open_source_cue():
    caption = (
        "About 12,000 stars landed on these GitHub repos in 7 days. "
        "Here is a longer description of the workflow and why people like it so much: "
        "try northstar/kestrel for orchestration. "
        "Open source: oldorg/sparrow for quick notes."
    )
    got = _extract_names(_entry(caption=caption), "northstar/kestrel", "Sparrow")
    by_name = {p.name: p.repo_url for p in got.pointers}
    assert by_name == {
        "northstar/kestrel": "https://github.com/northstar/kestrel",
        "sparrow": "https://github.com/oldorg/sparrow",
    }


def test_explicit_owner_repo_entity_follows_rename_with_zero_searches(reg):
    renamed = {
        "full_name": "neworg/sparrow", "html_url": "https://github.com/neworg/sparrow",
        "fork": False, "archived": False, "pushed_at": "2026-12-01T00:00:00Z",
        "open_issues_count": 1, "owner": {"login": "neworg"}, "license": {"spdx_id": "MIT"},
    }
    pages = {
        "https://api.github.com/repos/oldorg/sparrow": _json_page(renamed),
        "https://raw.githubusercontent.com/neworg/sparrow/HEAD/README.md": _page(
            "# Sparrow\nSparrow is a Claude Code skill for notes.\n", "text/plain"),
    }
    web = Web(pages)
    outcome, audit, ent = _audit(
        reg, "oldorg/sparrow", web,
        caption="Open source: oldorg/sparrow builds quick research notes.")
    assert outcome.status == "researched"
    assert ent["repo_url"] == "https://github.com/neworg/sparrow"
    assert web.searched == []


def test_plain_name_entity_resolves_explicit_owner_repo_in_context_with_zero_searches(reg):
    pages = _repo("northstar", "kestrel",
                  "# Kestrel\nKestrel is a Claude Code workflow tool.\n")
    web = Web(pages)
    _, _, ent = _audit(reg, "Kestrel", web,
                       caption="Open source: northstar/kestrel keeps agent tasks organized.")
    assert ent["repo_url"] == "https://github.com/northstar/kestrel"
    assert web.searched == []


def test_parenthesized_unrelated_repo_still_does_not_bind_name():
    got = _extract_names(
        _entry(details="Canvas-Mode (https://github.com/acme/bundle-pack) for layouts."),
        "Canvas-Mode")
    assert {p.name: p.repo_url for p in got.pointers} == {
        "Canvas-Mode": "",
        "bundle-pack": "https://github.com/acme/bundle-pack",
    }


# --- 2. owner + repo & owner page evidence (<= 1 search) --------------------------------------

def test_owner_plus_repo_name_matches_alder_moss_skills(reg):
    pages = {
        **_repo("aldermoss", "skills", "# Skills\nSkills for real engineers in Claude Code.\n"),
        "https://github.com/aldermoss": _page('<a href="/aldermoss/skills">skills</a>'),
    }
    searches = {"Alder Moss Skills github": [
        {"url": "https://github.com/aldermoss/skills", "title": "aldermoss/skills", "snippet": ""},
        {"url": "https://github.com/aldermoss", "title": "aldermoss", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, audit, ent = _audit(reg, "Alder Moss Skills", web,
                           summary="Grills your plan and writes specs for coding agents.")
    assert ent["repo_url"] == "https://github.com/aldermoss/skills"
    assert len(web.searched) == 1
    assert audit["findings"]["identity"]["status"] == "verified"


def test_tool_by_owner_matches_owner_slug(reg):
    pages = _repo("cobalt", "lint-guard-skill",
                  "# lint-guard\nA coding-agent skill for multi-phase linting.\n")
    searches = {"Lint Guard Skill by Cobalt github": [
        {"url": "https://github.com/cobalt/lint-guard-skill",
         "title": "cobalt/lint-guard-skill", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "Lint Guard Skill by Cobalt", web,
                       summary="Maps your code and verifies lint findings with fresh agents.")
    assert ent["repo_url"] == "https://github.com/cobalt/lint-guard-skill"
    assert len(web.searched) == 1


def test_pluralized_org_plus_repo_matches(reg):
    pages = _repo("vesperas", "skills",
                  "# Skills\nVespera's public repository of agent skills.\n")
    searches = {"Vespera Skills github": [
        {"url": "https://github.com/vesperas/skills", "title": "vesperas/skills", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "Vespera Skills", web,
                       summary="Vespera's own skills for documents and spreadsheets.")
    assert ent["repo_url"] == "https://github.com/vesperas/skills"
    assert len(web.searched) == 1


def test_owner_page_discovers_repo_when_search_only_returns_profile(reg):
    pages = {
        "https://github.com/velalabs": _page(
            '<a href="/velalabs/vela-formatter">vela-formatter</a>'
            '<a href="/velalabs/other-project">other-project</a>'),
        **_repo("velalabs", "vela-formatter",
                "# Vela Formatter\nFormats agent output cleanly for Claude Code.\n"),
    }
    searches = {"Vela Formatter github": [
        {"url": "https://github.com/velalabs", "title": "VelaLabs", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "Vela Formatter", web,
                       summary="Vela Formatter by VelaLabs formats agent output.")
    assert ent["repo_url"] == "https://github.com/velalabs/vela-formatter"
    assert len(web.searched) == 1


def test_an_owner_named_like_the_tool_does_not_settle_a_tie(reg):
    pages = {
        **_repo("glintai", "glint", "# Glint\nGlint gives coding agents lasting memory.\n"),
        **_repo("bob", "glint", "# Glint\nGlint analyzes browser history artifacts.\n"),
        "https://github.com/glintai": _page('<a href="/glintai/glint">glint</a>'),
    }
    searches = {"glint github": [
        {"url": "https://github.com/glintai/glint", "title": "glintai/glint", "snippet": ""},
        {"url": "https://github.com/glintai", "title": "glintai", "snippet": ""},
        {"url": "https://github.com/bob/glint", "title": "bob/glint", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, audit, ent = _audit(reg, "glint", web,
                           summary="glint gives your agent memory that lasts between sessions.")
    assert audit["findings"]["identity"]["status"] == "ambiguous"
    assert ent["repo_url"] is None
    assert len(web.searched) == 1


# --- 3. README naming the tool & suffix variants (<= 1 search) --------------------------------

def test_suffix_variant_mcp_with_readme_title_and_context_matches(reg):
    pages = _repo("dev", "beacon-mesh-mcp",
                  "# beacon-mesh\nLet your Claude Code sessions discover each other and chat.\n")
    searches = {"Beacon-Mesh github": [
        {"url": "https://github.com/dev/beacon-mesh-mcp", "title": "dev/beacon-mesh-mcp", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "Beacon-Mesh", web,
                       summary="Open-source tool for Claude Code sessions to message peers.")
    assert ent["repo_url"] == "https://github.com/dev/beacon-mesh-mcp"
    assert len(web.searched) == 1


def test_non_matching_repo_name_with_readme_h1_and_context_matches(reg):
    pages = _repo("quickwork", "cli",
                  '<h1 align="center">qwk</h1>\nOne CLI for team mail, docs and calendars.\n')
    searches = {"QWK github": [
        {"url": "https://github.com/quickwork/cli", "title": "quickwork/cli", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "QWK", web,
                       summary="Open-source tool for Claude Code: QWK team mail and calendars CLI.")
    assert ent["repo_url"] == "https://github.com/quickwork/cli"
    assert len(web.searched) == 1


def test_readme_section_match_beats_unrelated_homonym_owner_equals_repo(reg):
    pages = {
        **_repo("CinderKit", "CinderKit",
                '<h1 align="center">Background</h1>\nInteractive 3D astronomy visualization software.\n'),
        **_repo("lab", "forge-suite",
                "## ForgeSuite\n#### CinderKit — learn and reuse skills\n"
                "Self-evolving skills for AI agents using fewer tokens after task performance.\n"),
    }
    searches = {"CinderKit github": [
        {"url": "https://github.com/CinderKit/CinderKit", "title": "CinderKit/CinderKit", "snippet": ""},
        {"url": "https://github.com/lab/forge-suite", "title": "lab/forge-suite", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, audit, ent = _audit(
        reg, "CinderKit", web,
        summary="Open-source CinderKit creates self-evolving skills for AI agents with fewer tokens.")
    assert ent["repo_url"] == "https://github.com/lab/forge-suite"
    sources = [s["url"] for s in audit["findings"]["identity"]["sources"]]
    assert not any("CinderKit/CinderKit" in u for u in sources)


def test_one_sided_suffix_prevents_matching_different_suffix_repo(reg):
    pages = {
        **_repo("scrapekitai", "scrapekit-ai",
                "# ScrapeKitAI\nPython scraper powered by AI agents.\n"),
        **_repo("scrapekitai", "scrapekit-mcp",
                "# ScrapeKit MCP\nModel Context Protocol server for ScrapeKit.\n"),
    }
    searches = {"ScrapeKitAI github": [
        {"url": "https://github.com/scrapekitai/scrapekit-ai", "title": "scrapekit-ai", "snippet": ""},
        {"url": "https://github.com/scrapekitai/scrapekit-mcp", "title": "scrapekit-mcp", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "ScrapeKitAI", web,
                       summary="ScrapeKitAI scrapes websites into structured data.")
    assert ent["repo_url"] == "https://github.com/scrapekitai/scrapekit-ai"
    assert len(web.searched) == 1


# --- 4. package registry entry evidence (<= 1 search) -----------------------------------------

def test_npm_package_registry_resolves_via_bin_and_repository(reg):
    pages = {
        "https://registry.npmjs.org/@north/toolkit/latest": _json_page({
            "name": "@north/toolkit",
            "bin": {"kestrel-cli": "dist/cli.js"},
            "repository": {"type": "git", "url": "git+https://github.com/north/toolkit.git"},
        }),
        **_repo("north", "toolkit",
                "# Toolkit\nProvides the kestrel-cli command for agent workflows.\n"),
    }
    searches = {"kestrel-cli github": [
        {"url": "https://www.npmjs.com/package/@north/toolkit",
         "title": "@north/toolkit - npm", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "kestrel-cli", web,
                       summary="kestrel-cli manages agent workflows from the terminal.")
    assert ent["repo_url"] == "https://github.com/north/toolkit"
    assert len(web.searched) == 1


def test_pypi_package_registry_resolves_monorepo_source(reg):
    pages = {
        "https://pypi.org/pypi/tarn-scan/json": _json_page({
            "info": {
                "name": "tarn-scan",
                "project_urls": {"Source": "https://github.com/crag/tarn-monorepo"},
            },
        }),
        **_repo("crag", "tarn-monorepo",
                "# Tarn Monorepo\nIncludes tarn-scan static analysis for coding agents.\n"),
    }
    searches = {"tarn-scan github": [
        {"url": "https://pypi.org/project/tarn-scan/", "title": "tarn-scan - PyPI", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "tarn-scan", web,
                       summary="tarn-scan runs static analysis on agent code.")
    assert ent["repo_url"] == "https://github.com/crag/tarn-monorepo"
    assert len(web.searched) == 1


def test_pkg_go_dev_registry_resolves_repo(reg):
    pages = _repo("crag", "boulder",
                  "# boulder\nFast Go task runner for coding agents.\n")
    searches = {"boulder github": [
        {"url": "https://pkg.go.dev/github.com/crag/boulder",
         "title": "boulder package", "snippet": ""},
    ]}
    web = Web(pages, searches)
    _, _, ent = _audit(reg, "boulder", web,
                       summary="boulder is a Go task runner for coding agents.")
    assert ent["repo_url"] == "https://github.com/crag/boulder"
    assert len(web.searched) == 1


# --- 5. rejection of loose matches, homonyms, and wrong vendor docs ---------------------------

def test_loose_substring_match_is_rejected_and_not_in_sources(reg):
    pages = _repo("someone", "Tidal-Charts-Half-Folded",
                  "# Tidal Charts Half Folded\nCourse notes for university students.\n")
    searches = {"Half folded github": [
        {"url": "https://github.com/someone/Tidal-Charts-Half-Folded",
         "title": "Tidal-Charts-Half-Folded", "snippet": ""},
    ]}
    web = Web(pages, searches)
    outcome, audit, ent = _audit(
        reg, "Half folded", web,
        summary="A Claude Code mod called Half folded tracks unfinished tasks in a session.")
    assert outcome.disposition == "defer"
    assert audit["findings"]["identity"]["status"] == "unresolved"
    assert audit["findings"]["identity"]["reason"] == "no primary source found"
    assert ent["repo_url"] is None
    assert audit["findings"]["identity"]["sources"] == []


def test_unrelated_homonym_without_link_is_rejected(reg):
    pages = _repo("trellis-plugins", "trellis-plugins",
                  "# ABOUT\nOpen-source Linux audio DSP plugin collection for JACK and LV2.\n")
    searches = {"Trellis plugins github": [
        {"url": "https://github.com/trellis-plugins/trellis-plugins",
         "title": "trellis-plugins", "snippet": ""},
    ]}
    web = Web(pages, searches)
    outcome, audit, ent = _audit(
        reg, "Trellis plugins", web,
        summary="Use Trellis plugins to reduce coding agent token spend.")
    assert outcome.disposition == "defer"
    assert audit["findings"]["identity"]["status"] == "unresolved"
    assert ent["repo_url"] is None
    assert audit["findings"]["identity"]["sources"] == []


def test_alternative_to_or_like_readme_trap_is_rejected(reg):
    pages = _repo("other", "kex",
                  "# Kex\nA Vex-like decision engine alternative to Vex for local workflows.\n")
    searches = {"Vex github": [
        {"url": "https://github.com/other/kex", "title": "other/kex", "snippet": ""},
    ]}
    web = Web(pages, searches)
    outcome, audit, ent = _audit(reg, "Vex", web,
                                 summary="Vex is a fast decision model for browser agents.")
    assert outcome.disposition == "defer"
    assert audit["findings"]["identity"]["status"] == "unresolved"
    assert ent["repo_url"] is None


def test_wrong_vendor_doc_for_technique_is_rejected(reg):
    pages = {
        "https://learn.microsoft.com/windows/power-nap": _page(
            "<h1>Power Requests</h1><p>Prevents entering low-power nap mode on Windows.</p>"),
    }
    searches = {"nap mode official documentation": [
        {"url": "https://learn.microsoft.com/windows/power-nap",
         "title": "Power requests", "snippet": ""},
    ]}
    web = Web(pages, searches)
    outcome, audit, ent = _audit(
        reg, "nap mode", web, type="technique",
        summary="Microsoft's open-source OptTool lets coding agents use nap mode overnight "
                "to draft improved rules and keep edits that score higher.")
    assert outcome.disposition == "defer"
    assert audit["findings"]["identity"]["status"] == "unresolved"
    assert audit["findings"]["identity"]["reason"] == "no official documentation found"
    assert ent["homepage_url"] is None
    assert audit["findings"]["identity"]["sources"] == []


# --- 6. equal-weight ties stay undecided ------------------------------------------------------

def test_two_equal_same_named_repos_stay_ambiguous(reg):
    pages = {
        **_repo("alpha", "mintleaf", "# Mintleaf\nA Claude skill that tidies UI layouts.\n"),
        **_repo("beta", "mintleaf", "# Mintleaf\nAn agent skill that tidies markdown prose.\n"),
    }
    searches = {"Mintleaf github": [
        {"url": "https://github.com/alpha/mintleaf", "title": "alpha/mintleaf", "snippet": ""},
        {"url": "https://github.com/beta/mintleaf", "title": "beta/mintleaf", "snippet": ""},
    ]}
    web = Web(pages, searches)
    outcome, audit, ent = _audit(reg, "Mintleaf", web,
                                 summary="Mintleaf removes repetitive AI tells.")
    assert outcome.disposition == "defer"
    assert audit["findings"]["identity"]["status"] == "ambiguous"
    assert audit["findings"]["identity"]["candidates"] == [
        "https://github.com/alpha/mintleaf", "https://github.com/beta/mintleaf"]
    assert ent["repo_url"] is None


def test_exact_repo_and_suffix_mcp_wrapper_tie_stays_ambiguous(reg):
    pages = {
        **_repo("upstream", "bramble",
                "# Bramble\nAdaptive web scraping library with a built-in MCP server.\n"),
        **_repo("other", "bramble-mcp",
                "# Bramble MCP Server\nA Model Context Protocol server for web scraping.\n"),
    }
    searches = {"Bramble MCP github": [
        {"url": "https://github.com/upstream/bramble", "title": "upstream/bramble", "snippet": ""},
        {"url": "https://github.com/other/bramble-mcp", "title": "other/bramble-mcp", "snippet": ""},
    ]}
    web = Web(pages, searches)
    outcome, audit, ent = _audit(
        reg, "Bramble MCP", web,
        summary="Bramble MCP adapts when websites change layout for scraping.")
    assert outcome.disposition == "defer"
    assert audit["findings"]["identity"]["status"] == "ambiguous"
    assert ent["repo_url"] is None


# --- 7. non-tool filtering & keeping ordinary tool names --------------------------------------

@pytest.mark.parametrize("name", ["Python", "Rust", "TypeScript", "JavaScript", "Go", "SQL", "Bash"])
def test_languages_are_not_tools(name):
    entry = _entry(summary=f"This project uses {name} for speed.")
    got = _extract_names(entry, name)
    assert got.pointers == ()


@pytest.mark.parametrize("name", [
    "OpenAI", "Kubernetes", "Headless Chrome", "Docker", "Cursor", "Codex",
    "claudecode", "AWS", "Linux", "Chrome", "YouTube", "Reddit",
])
def test_big_platforms_are_not_tools_even_without_hashtag(name):
    entry = _entry(summary=f"Runs alongside {name} on the team setup.")
    got = _extract_names(entry, name)
    assert got.pointers == ()


@pytest.mark.parametrize("name", [
    "prompt", "prompts", "prompt technique", "coding technique",
    "a prompt", "system prompt", "agent workflow", "new AI tools", "free coding tool",
])
def test_bare_phrases_are_not_tools(name):
    entry = _entry(summary=f"Shares {name} for daily coding.")
    got = _extract_names(entry, {"name": name, "type": "technique", "resolved": False})
    assert got.pointers == ()


@pytest.mark.parametrize("phrase", [
    "You skipped this step: ... Finish it today.",
    "Always write failing tests first.",
    "Check every edge case before you stop",
])
def test_quoted_sentences_are_not_tools(phrase):
    entry = _entry(summary=f'Press Enter and it writes "{phrase}" into the box.')
    got = _extract_names(entry, {"name": phrase, "type": "prompt_rule", "resolved": True})
    assert got.pointers == ()


@pytest.mark.parametrize("item", [
    {"name": "Half folded", "type": "tool", "resolved": True},
    {"name": "Trowel", "type": "tool", "resolved": True},
    {"name": "Clear Desk", "type": "tool", "resolved": True},
    {"name": "Polish Skill", "type": "tool", "resolved": True},
    {"name": "Security Audit Skill by Cobalt", "type": "tool", "resolved": True},
    {"name": "note-linking rules", "type": "prompt_rule", "resolved": True},
    {"name": "verification skills", "type": "technique", "resolved": False},
    {"name": "context linter", "type": "tool", "resolved": False},
])
def test_ordinary_name_real_tools_are_kept(item):
    entry = _entry(summary=f"Uses '{item['name']}' during coding sessions.")
    got = _extract_names(entry, item)
    assert [p.name for p in got.pointers] == [item["name"]]


# --- 8. invented benchmark matrix (>= 15 cases, zero wrong) -----------------------------------

BENCHMARK_CASES = [
    # (name, type, context, searches, pages, expected_status, expected_target)
    ("Alder Moss Skills", "tool", "Plan reviews and tests for agents.",
     {"Alder Moss Skills github": [{"url": "https://github.com/aldermoss/skills", "title": "skills", "snippet": ""}]},
     _repo("aldermoss", "skills", "# Skills\nAgent workflow skills.\n"),
     "verified", "https://github.com/aldermoss/skills"),
    ("Guard Skill by Cobalt", "tool", "Finds vulnerabilities with fresh agents.",
     {"Guard Skill by Cobalt github": [{"url": "https://github.com/cobalt/guard-skill", "title": "guard", "snippet": ""}]},
     _repo("cobalt", "guard-skill", "# guard-skill\nSecurity review skill.\n"),
     "verified", "https://github.com/cobalt/guard-skill"),
    ("northstar/kestrel", "tool", "Open source: northstar/kestrel runs tasks.",
     {},
     _repo("northstar", "kestrel", "# Kestrel\nTask runner.\n"),
     "verified", "https://github.com/northstar/kestrel"),
    ("oldorg/sparrow", "tool", "Open source: oldorg/sparrow takes notes.",
     {},
     {"https://api.github.com/repos/oldorg/sparrow": _json_page({
         "full_name": "neworg/sparrow", "html_url": "https://github.com/neworg/sparrow",
         "fork": False, "archived": False, "pushed_at": "2026-12-01T00:00:00Z",
         "open_issues_count": 0, "owner": {"login": "neworg"}, "license": {"spdx_id": "MIT"}}),
      "https://raw.githubusercontent.com/neworg/sparrow/HEAD/README.md": _page("# Sparrow\nNotes.\n", "text/plain")},
     "verified", "https://github.com/neworg/sparrow"),
    ("Beacon-Mesh", "tool", "Claude Code instances message each other.",
     {"Beacon-Mesh github": [{"url": "https://github.com/dev/beacon-mesh-mcp", "title": "beacon-mesh-mcp", "snippet": ""}]},
     _repo("dev", "beacon-mesh-mcp", "# beacon-mesh\nLet Claude Code instances talk.\n"),
     "verified", "https://github.com/dev/beacon-mesh-mcp"),
    ("QWK", "tool", "Team mail and docs CLI for coding agents.",
     {"QWK github": [{"url": "https://github.com/quickwork/cli", "title": "cli", "snippet": ""}]},
     _repo("quickwork", "cli", "<h1>qwk</h1>\nTeam mail and docs CLI.\n"),
     "verified", "https://github.com/quickwork/cli"),
    ("kestrel-cli", "tool", "Terminal agent helper.",
     {"kestrel-cli github": [{"url": "https://www.npmjs.com/package/@north/toolkit", "title": "npm", "snippet": ""}]},
     {"https://registry.npmjs.org/@north/toolkit/latest": _json_page({
         "name": "@north/toolkit", "bin": {"kestrel-cli": "cli.js"},
         "repository": {"url": "git+https://github.com/north/toolkit.git"}}),
      **_repo("north", "toolkit", "# Toolkit\nAgent helper CLI.\n")},
     "verified", "https://github.com/north/toolkit"),
    ("tarn-scan", "tool", "Static checks for codebases.",
     {"tarn-scan github": [{"url": "https://pypi.org/project/tarn-scan/", "title": "pypi", "snippet": ""}]},
     {"https://pypi.org/pypi/tarn-scan/json": _json_page({
         "info": {"name": "tarn-scan", "project_urls": {"Source": "https://github.com/crag/tarn-monorepo"}}}),
      **_repo("crag", "tarn-monorepo", "# Tarn\nStatic checks.\n")},
     "verified", "https://github.com/crag/tarn-monorepo"),
    ("boulder", "tool", "Go runner for agents.",
     {"boulder github": [{"url": "https://pkg.go.dev/github.com/crag/boulder", "title": "pkg", "snippet": ""}]},
     _repo("crag", "boulder", "# boulder\nGo runner.\n"),
     "verified", "https://github.com/crag/boulder"),
    ("Vela Formatter", "tool", "Vela Formatter by VelaLabs cleans output.",
     {"Vela Formatter github": [{"url": "https://github.com/velalabs", "title": "velalabs", "snippet": ""}]},
     {"https://github.com/velalabs": _page('<a href="/velalabs/vela-formatter">vela-formatter</a>'),
      **_repo("velalabs", "vela-formatter", "# Vela Formatter\nCleans agent output.\n")},
     "verified", "https://github.com/velalabs/vela-formatter"),
    ("CinderKit", "tool", "Self-evolving skills for AI agents using fewer tokens.",
     {"CinderKit github": [
         {"url": "https://github.com/CinderKit/CinderKit", "title": "CinderKit", "snippet": ""},
         {"url": "https://github.com/lab/forge-suite", "title": "forge-suite", "snippet": ""}]},
     {**_repo("CinderKit", "CinderKit", "<h1>Background</h1>\nAstronomy simulator.\n"),
      **_repo("lab", "forge-suite", "#### CinderKit — skill engine\nSelf-evolving skills for AI agents, fewer tokens.\n")},
     "verified", "https://github.com/lab/forge-suite"),
    ("Half folded", "tool", "Claude Code mod tracking unfinished tasks.",
     {"Half folded github": [{"url": "https://github.com/other/Tide-Half-Folded", "title": "math", "snippet": ""}]},
     _repo("other", "Tide-Half-Folded", "# Tide Half Folded\nHomework notes.\n"),
     "unresolved", None),
    ("Trellis plugins", "tool", "Cut coding agent token spend.",
     {"Trellis plugins github": [{"url": "https://github.com/trellis-plugins/trellis-plugins", "title": "audio", "snippet": ""}]},
     _repo("trellis-plugins", "trellis-plugins", "# ABOUT\nLinux audio DSP suite.\n"),
     "unresolved", None),
    ("Vex", "tool", "Decision model for browser agents.",
     {"Vex github": [{"url": "https://github.com/other/kex", "title": "kex", "snippet": ""}]},
     _repo("other", "kex", "# Kex\nA Vex-like decision engine alternative to Vex.\n"),
     "unresolved", None),
    ("Mintleaf", "tool", "Removes repetitive AI tells.",
     {"Mintleaf github": [
         {"url": "https://github.com/alpha/mintleaf", "title": "a", "snippet": ""},
         {"url": "https://github.com/beta/mintleaf", "title": "b", "snippet": ""}]},
     {**_repo("alpha", "mintleaf", "# Mintleaf\nTidies UI tells.\n"),
      **_repo("beta", "mintleaf", "# Mintleaf\nTidies prose tells.\n")},
     "ambiguous", None),
    ("Syntax Plugins", "tool", "Syntax Plugins: code.claude.com/docs/en/plugins/syntax",
     {},
     {"https://code.claude.com/docs/en/plugins/syntax": _page("<h1>Syntax Plugins</h1><p>Docs.</p>")},
     "verified", "https://code.claude.com/docs/en/plugins/syntax"),
]


def test_invented_benchmark_has_zero_wrong_and_respects_search_budget():
    from itv.registry import Registry
    right = wrong = undecided = 0
    for idx, (name, type_, ctx, searches, pages, exp_status, exp_target) in enumerate(BENCHMARK_CASES, 1):
        with Registry(":memory:") as tmp:
            web = Web(pages, searches)
            _, audit, ent = _audit(tmp, name, web, summary=ctx, type=type_, ordinal=idx)
            assert len(web.searched) <= 1, (name, web.searched)
            status = audit["findings"]["identity"]["status"]
            target = ent["repo_url"] or ent["homepage_url"]
            if exp_status == "verified":
                if status == "verified" and target == exp_target:
                    right += 1
                elif status == "verified":
                    wrong += 1
                else:
                    undecided += 1
            else:
                if status == exp_status and target is None:
                    right += 1
                elif status == "verified":
                    wrong += 1
                else:
                    undecided += 1
    assert len(BENCHMARK_CASES) >= 15
    assert wrong == 0 and right == len(BENCHMARK_CASES) and undecided == 0
