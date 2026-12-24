"""Nothing of a real Instagram post may sit in the public repository.

Two things: the invented stand-in for fixtures/itv_audit/row58.json, run through the same listicle
tests as the real row, and a check of every tracked file for Instagram shortcodes and private
document links. The tree check skips while the real folders are still tracked.
    python3 -m pytest tests/test_itv_public_tree.py -v"""
import json
import re
import subprocess
from pathlib import Path

import pytest

import test_audit
from test_audit import reg  # noqa: F401
from test_itv_synthetic_audit_fixture import shingles, strings

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "tests/fixtures/itv_audit_synthetic/row58.json"
REAL = ROOT / "tests/fixtures/itv_audit/row58.json"
REAL_PATHS = ["tests/fixtures/itv_saved_audit", "tests/fixtures/itv_audit/row58.json", "artifacts"]


def row58(path):
    return json.loads(path.read_text("utf-8"))


# --- the invented row 58 ----------------------------------------------------------------------

@pytest.mark.parametrize("case", ["test_caps_listicle_fanout",
                                  "test_cap_holds_across_a_budget_interruption"])
def test_invented_row58_passes_the_listicle_cases(case, reg, monkeypatch):  # noqa: F811
    monkeypatch.setattr(test_audit, "ROW58", row58(SYNTHETIC))
    getattr(test_audit, case)(reg)


@pytest.mark.skipif(not REAL.is_file(), reason="the real row is not in this checkout")
def test_invented_row58_has_the_shape_of_the_real_one_and_nothing_of_it():
    real, made = row58(REAL), row58(SYNTHETIC)
    assert made.keys() == real.keys() and made["entry"].keys() == real["entry"].keys()
    assert len(made["named"]) == len(real["named"])
    assert [p["name"] for p in made["completion"]["pointers"]] == made["named"]
    for field in ("ordinal", "tab", "media_type", "category", "scope"):
        assert made["entry"][field] == real["entry"][field]
    text = " ".join(strings(made)).casefold()
    assert real["entry"]["creator"].strip("@").casefold() not in text
    assert real["entry"]["url"].rstrip("/").rsplit("/", 1)[1].casefold() not in text
    for field in ("title", "summary", "details"):
        assert not shingles(real["entry"][field]) & set().union(*map(shingles, strings(made)))


# --- the tracked tree -------------------------------------------------------------------------

LINK = re.compile(r"instagram\.com/(?:[\w.]+/)?(?:p|reels?|tv)/([\w-]+)")
# A real shortcode is 11 characters and, for the years ITV reads, starts with B, C or D.
BARE = re.compile(r"(?<![\w-])[BCD][\w-]{10}(?![\w-])", re.ASCII)
DOCUMENT = re.compile(r"(?:docs|drive)\.google\.com/[\w/]*?/(?:d|folders)/([\w-]{25,})")
# The numeric form of a post's shortcode, as Instagram's API and gallery-dl write it.
MEDIA_ID = re.compile(r"(?<!\d)\d{19}(?!\d)")
# Visibly invented codes: shorter than a real one, marked Syn or FAKE, or one repeated letter.
INVENTED = re.compile(r"(?i:syn|fake).*|.{1,9}|(.)\1+")
# (file, token) that only looks like a shortcode. Keep each with its reason.
ALLOWED = set()


def looks_random(token):
    """Tells a shortcode from an 11-letter word such as a class or constant name."""
    if not (re.search(r"[a-z]", token) and re.search(r"[A-Z]", token)):
        return False
    case_changes = re.findall(r"(?=[a-z][A-Z]|[A-Z][a-z])", token)
    return bool(re.search(r"\d|[A-Z]{2}|_[a-z]{4}", token)) or len(case_changes) >= 5


def findings(files):
    """Sorted (path, kind, token) for every real-looking identifier in (path, text) pairs."""
    found = set()
    for path, text in files:
        for code in LINK.findall(text):
            if not INVENTED.fullmatch(code):
                found.add((path, "link", code))
        for code in BARE.findall(text):
            if looks_random(code) and not INVENTED.fullmatch(code):
                found.add((path, "shortcode", code))
        for number in MEDIA_ID.findall(text):
            found.add((path, "media id", number))
        for doc in DOCUMENT.findall(text):
            found.add((path, "document link", doc))
    return sorted(f for f in found if (f[0], f[2]) not in ALLOWED)


def tracked(*paths):
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", *paths],
                         capture_output=True, check=True).stdout.decode()
    return [p for p in out.split("\0") if p]


def test_the_tree_check_catches_each_kind():
    code = "Dq7x" + "KmPw2Za"                    # assembled so this file stays clean
    page = "https://www.instagram." + "com/p/" + code + "/"
    doc = "https://docs.google." + "com/document/d/" + "1a" * 20 + "/edit"
    assert [kind for _, kind, _ in findings([("x.md", f"{page} {doc}")])] == [
        "document link", "link", "shortcode"]
    assert findings([("x.md", f"post {code} seen")]) == [("x.md", "shortcode", code)]
    assert findings([("x.md", "DriveConfig Description DATA-REPORT BBBBBBBBBBB SynAudit001 "
                              "instagram." + "com/reel/AbC_d-1/")]) == []


@pytest.mark.parametrize("code", ["Dz" + "HoLiMuTaP", "Dz" + "kemWQotul", "Dz_" + "muroKTip",
                                  "Dzo" + "-FEmupol", "Dz_" + "piloMabe"])
def test_the_tree_check_catches_bare_codes_without_digits(code):
    assert findings([("x.md", f"post {code} seen")]) == [("x.md", "shortcode", code)]


def test_the_tree_check_catches_numeric_ids_and_drive_folders():
    media = "39" + "12345678" * 2 + "0"          # a shortcode is only this number in base 64
    folder = "https://drive.google." + "com/drive/u/0/folders/" + "1a" * 16
    assert findings([("x.md", f"id {media}")]) == [("x.md", "media id", media)]
    assert findings([("x.md", folder)]) == [("x.md", "document link", "1a" * 16)]
    assert findings([("x.md", "at 1788000000 or 1788000000000, sha " + "1" * 40)]) == []


def test_no_tracked_file_names_a_real_post():
    if tracked(*REAL_PATHS):
        pytest.skip("the real folders are still tracked (before the switch)")
    files = [(p, (ROOT / p).read_text("utf-8", errors="replace"))
             for p in tracked() if (ROOT / p).is_file()]
    assert findings(files) == []
