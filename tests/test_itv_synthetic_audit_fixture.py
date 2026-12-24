"""An invented replacement for fixtures/itv_saved_audit, safe for the public repository (AC-20).

The same 15 ordinals and cases, run through the same code path as AC-20 in test_itv_pilot. No
handle, shortcode, URL, repository name or caption line of the real set may appear in it; that
comparison is local and is skipped where the real folder is absent.
    python3 -m pytest tests/test_itv_synthetic_audit_fixture.py -v"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import test_itv_pilot as pilot_tests  # noqa: E402
import test_pointers  # noqa: E402
from test_workflow_change import home  # noqa: E402,F401

FIXTURES = Path(__file__).parent / "fixtures"
SYNTHETIC = FIXTURES / "itv_saved_audit_synthetic"
REAL = FIXTURES / "itv_saved_audit"

ORDINALS = [1, 2, 3, 5, 6, 14, 18, 21, 22, 28, 29, 47, 48, 54, 55]
NAMED = {
    1: {"pennytrim"},
    2: set(),
    3: {"pennytrim", "qzk", "vxduct", "velmor"},
    5: {"drillloop"},
    6: {"note-linking rules"},
    14: {"quick zorb squeeze"},
    18: {"corralo", "vexly.dev", "slatepad"},
    21: {"claude-satchel", "chore warden", "polyrelay", "slackspace", "claude code kickstart"},
    22: {"orrery"},
    28: {"knotwork", "slatepad"},
    29: {"knotwork"},
    47: {"knotwork", "ui/ux turbo kit", "claude lintwave", "clipforge", "office suite terminal"},
    48: {"knotwork", "slatepad"},
    54: {"knotwork", "slatepad"},
    55: {"knotwork"},
}
# What AC-20 ends with on the frozen real set (counts only).
POSTS = {"compare": 9, "defer": 3, "shortlist": 2, "comment_bait": 1}
BY_ORDINAL = {1: "compare", 2: "comment_bait", 3: "compare", 5: "shortlist", 6: "shortlist",
              14: "compare", 18: "defer", 21: "defer", 22: "defer", 28: "compare", 29: "compare",
              47: "compare", 48: "compare", 54: "compare", 55: "compare"}
AUDITS = {"compare": 3, "defer": 14, "shortlist": 2, "no_action": 2}
TABLES = {"post": 15, "entity": 21, "audit": 21, "approval": 0, "trial": 0, "outbox": 2,
          "claim": 14, "entity_save": 30}

# The code always seeds Dan's two installed tools under their real names
# (itv.workflow_profile.SEEDED_TOOLS). The real set mentions both, so they merge; the invented
# owned tools come from the invented profile and leave those two seeds as extra entities.
SYNTHETIC_TABLES = TABLES | {"entity": 23}

# Words of the workflow itself (assistants and vendors), not discoveries or repository names.
_AMBIENT = {"ai", "claude", "claude ai", "claude ai skills", "claude code", "anthropic",
            "microsoft"}
_PLACEHOLDERS = {"", "none seen"}       # what the report writes for an empty field
_SHINGLE = 6


def load(folder, name):
    return json.loads((folder / name).read_text("utf-8"))


def rows_of(folder):
    return {row["ordinal"]: row for row in load(folder, "entries.json")}


def normal(text):
    return " ".join(text.casefold().split())


def words(text):
    return re.findall(r"[a-z0-9]+", text.casefold())


def shingles(text):
    found = words(text)
    return {" ".join(found[i:i + _SHINGLE]) for i in range(len(found) - _SHINGLE + 1)}


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def leaks(real, synthetic):
    """(kind, real value) for everything of `real` that any file of `synthetic` repeats."""
    texts = []
    for path in sorted(synthetic.rglob("*")):
        if path.is_file():
            raw = path.read_text("utf-8")
            texts += strings(json.loads(raw)) if path.suffix == ".json" else [raw]
    assert texts, f"nothing to check in {synthetic}"            # an absent set is not a clean one
    text = normal("\n".join(texts))
    runs = set().union(*map(shingles, texts))

    rows = list(rows_of(real).values())
    wanted = set()
    for row in rows:
        prose = [row[f] for f in ("title", "summary", "details", "caption") if row.get(f)]
        for handle in [row["creator"], *re.findall(r"@[\w.]+", " ".join(prose))]:
            wanted.add(("handle", handle.strip("@.")))
        wanted.add(("shortcode", row["url"].rstrip("/").rsplit("/", 1)[1]))
        for url in [row["url"], *re.findall(r"(?:https?://|github\.com/)\S+", " ".join(prose))]:
            wanted.add(("url", url.rstrip("/.,;)")))
        # Usernames and people written without an @.
        for match in re.finditer(r"\bby (?:user '([\w.-]+)'|([A-Z][a-z]+ [A-Z][a-z]+))",
                                 " ".join(prose)):
            wanted.add(("handle", match.group(1) or match.group(2)))
        for field in prose:
            for line in re.split(r"(?<=[.!?;])\s+|\n", field):
                if normal(line.strip(" .;")) not in _PLACEHOLDERS:
                    wanted.add(("caption line", line.strip(" .;")))
    for answer in load(real, "completions.json").values():
        for pointer in answer["pointers"]:
            if normal(pointer["name"]) not in _AMBIENT:
                wanted.add(("name", pointer["name"]))

    found = []
    for kind, value in sorted(wanted):
        if kind == "name":
            hit = re.search(rf"(?<![a-z0-9]){re.escape(normal(value))}(?![a-z0-9])", text)
        else:
            hit = normal(value) in text
        if hit:
            found.append((kind, value))
    for row in rows:
        for field in ("title", "summary", "details", "caption"):
            found += [("word run", run) for run in sorted(shingles(row.get(field, "")) & runs)]
    return found


# --- shape -----------------------------------------------------------------------------------

def test_same_shape_and_cases():
    rows = rows_of(SYNTHETIC)
    answers = load(SYNTHETIC, "completions.json")
    assert sorted(rows) == ORDINALS and sorted(map(int, answers)) == ORDINALS
    assert all(list(row) == ["ordinal", "tab", "title", "url", "creator", "media_type",
                             "category", "scope", "summary", "details"] for row in rows.values())
    codes = [row["url"].rstrip("/").rsplit("/", 1)[1] for row in rows.values()]
    assert codes == [f"SynAudit{n:02d}" for n in rows]
    assert all(re.fullmatch(r"@synthetic_\w+", row["creator"]) for row in rows.values())
    for same in ((6, 14), (47, 54)):                            # the repeated creators
        assert len({rows[n]["creator"] for n in same}) == 1
    assert len({row["creator"] for row in rows.values()}) == 13
    assert [n for n, row in rows.items() if "/p/" in row["url"]] == [47, 54]
    assert [n for n, row in rows.items() if row["media_type"] == "Carousel"] == [47, 54]
    assert rows[22]["summary"] == "" and rows[22]["details"] == "none seen"      # blank row
    assert rows[1]["details"].endswith(", and")                 # cut off between words
    assert rows[28]["details"][-1].isalpha()                    # cut off inside a word


# --- the same path as AC-20 ------------------------------------------------------------------

def run_ac20(tmp_path, home, monkeypatch, folder, *, pages=None):
    """test_itv_pilot's AC-20 report, doubles and pass, over the rows of `folder`."""
    rows = rows_of(folder)
    monkeypatch.setattr(test_pointers, "ROWS", rows)
    monkeypatch.setattr(test_pointers, "ANSWERS",
                        {int(k): v for k, v in load(folder, "completions.json").items()})
    monkeypatch.setattr(pilot_tests, "ROWS", rows)
    cloud = pilot_tests.Recorded()
    profile = pilot_tests.PROFILE
    if pages:
        cloud.pages.update(load(pages, "pages.json")["pages"])
        cloud.searches.update(load(pages, "searches.json"))
        cloud.answers.update(load(pages, "answers.json"))
        profile = (pages / "WORKFLOW-PROFILE.md").read_text("utf-8")

    pilot = pilot_tests.Pilot(tmp_path, home, cloud, secrets=False, profile=profile)
    pilot_tests.add_report(pilot.drive, "saved", pilot_tests.saved_audit_report())
    assert pilot.run() == 0

    codes = {n: row["url"].rstrip("/").rsplit("/", 1)[1] for n, row in rows.items()}
    posts = pilot.posts()
    assert set(posts) == set(codes.values())
    return pilot, codes, {n: posts[code] for n, code in codes.items()}


def audit_counts(pilot):
    return Counter(row["disposition"] for row in pilot.rows("SELECT disposition FROM audit"))


def test_reaches_the_same_dispositions_as_ac20(tmp_path, home, monkeypatch):
    pilot, codes, dispositions = run_ac20(tmp_path, home, monkeypatch, SYNTHETIC, pages=SYNTHETIC)

    assert dispositions == BY_ORDINAL and Counter(dispositions.values()) == POSTS
    assert audit_counts(pilot) == AUDITS
    assert {t: pilot.count(t) for t in TABLES} == SYNTHETIC_TABLES
    assert (len(pilot.cloud.searched), len(pilot.cloud.prompts)) == (19, 5)
    named = {n: {row["name"].lower() for row in pilot.rows(
                 "SELECT e.display_name AS name FROM entity_save s"
                 " JOIN entity e ON e.id = s.entity_id JOIN post p ON p.id = s.post_id"
                 " WHERE p.external_id = ?", code)} for n, code in codes.items()}
    assert named == NAMED                                       # nothing invented, nothing lost

    [knotwork] = pilot.rows("SELECT id, lifecycle FROM entity WHERE lower(display_name) ="
                            " 'knotwork'")
    assert knotwork["lifecycle"] == "Untried"
    assert "counters" in {row["stance"] for row in pilot.rows(
        "SELECT stance FROM claim WHERE entity_id = ?", knotwork["id"])}
    for name in ("corralo", "polyrelay"):                       # already owned: not researched
        [audit] = pilot.rows("SELECT a.disposition, a.findings_json FROM audit a JOIN entity e"
                             " ON e.id = a.entity_id WHERE lower(e.display_name) = ?", name)
        assert audit["disposition"] == "no_action"
        assert not json.loads(audit["findings_json"])["researched"]
    settled = pilot.footprint()
    assert pilot.run() == 0
    assert pilot.footprint() == settled


@pytest.mark.skipif(not REAL.is_dir(), reason="the real fixture is not in this checkout")
def test_counts_still_match_the_real_set(tmp_path, home, monkeypatch):
    pilot, _, dispositions = run_ac20(tmp_path, home, monkeypatch, REAL)

    assert dispositions == BY_ORDINAL
    assert audit_counts(pilot) == AUDITS
    assert {t: pilot.count(t) for t in TABLES} == TABLES


# --- nothing real ----------------------------------------------------------------------------

def test_the_leak_check_catches_each_kind(tmp_path):
    """Both folders invented here, so this runs where the real one is absent."""
    real, synthetic = tmp_path / "real", tmp_path / "synthetic"
    real.mkdir(), synthetic.mkdir()
    (real / "entries.json").write_text(json.dumps([{
        "ordinal": 1, "creator": "@made.up_one", "url": "https://www.instagram.com/p/MadeUp123/",
        "title": "Seven little words that make a title", "summary": "A short line.",
        "details": "none seen", "caption": "A repo by user 'madeupowner', built by Zed Quux."}]))
    (real / "completions.json").write_text(json.dumps(
        {"1": {"pointers": [{"name": "Blorptool"}, {"name": "Claude Code"}]}}))
    out = synthetic / "entries.json"
    out.write_text(json.dumps(["Claude Code, none seen, blorptools"]))
    assert leaks(real, synthetic) == []

    out.write_text(json.dumps(["madeupowner"]))
    assert leaks(real, synthetic) == [("handle", "madeupowner")]
    out.write_text(json.dumps(["zed quux"]))
    assert leaks(real, synthetic) == [("handle", "Zed Quux")]

    out.write_text(json.dumps(["by MADE.UP_ONE see madeup123 with blorptool",
                               "a short  line", "little words that make a title"]))
    assert {kind for kind, _ in leaks(real, synthetic)} == {
        "handle", "shortcode", "name", "caption line", "word run"}


@pytest.mark.skipif(not REAL.is_dir(), reason="the real fixture is not in this checkout")
def test_nothing_of_the_real_set_is_in_the_synthetic_one():
    assert leaks(REAL, SYNTHETIC) == []
