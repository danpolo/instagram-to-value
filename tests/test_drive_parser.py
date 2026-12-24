"""The Muse report text format (PLAN rev 7 § Drive intake steps 4-5; AC-19, AC-20; cutover §1, §3).

All fixtures are synthetic. The opt-in test reads real exports from ITV_SHADOW_DOCS_DIR and only
ever asserts on counts.
    python3 -m pytest tests/test_drive_parser.py -v"""
import os
from pathlib import Path

import pytest

from itv.drive_parser import parse
from itv.records import ParsedEntry

FIXTURES = Path(__file__).parent / "fixtures" / "drive_parser"
NAME = "ITV saved 2026-01-10 06:00"
HEADER = f"{NAME}\nMetadata header\nSource: synthetic\n"


def fixture(name):
    return (FIXTURES / name).read_bytes().decode("utf-8")


def block(n=1, link=None, **fields):
    values = {"Link": link or f"https://www.instagram.com/reel/Syn{n}/", "Creator": "@synthetic",
              "Media Type": "Reel", "Category": "", "Scope": "", "Summary": f"Summary {n}.",
              "On-Screen Details": ""}
    values.update({k.replace("_", " "): v for k, v in fields.items()})
    return f"{n}. Title {n}\n" + "".join(f"{k}: {v}\n" for k, v in values.items())


def doc(*blocks):
    return HEADER + "\n".join(blocks)


def test_bom_crlf_export():
    text = fixture(NAME + ".txt")
    assert text.startswith("\ufeff") and "\r\n" in text
    report = parse(NAME + ".txt", text)
    assert [e.ordinal for e in report.entries] == [1, 2, 3]
    assert [e.key.external_id for e in report.entries] == ["SynReelAAA1", "SynPostBBB2", "SynTvCCC3"]
    first = report.entries[0]
    assert isinstance(first, ParsedEntry)
    assert (first.title, first.creator, first.media_type) == ("Sample tool 1", "@synthetic_1", "Reel")
    assert (first.summary, first.caption) == ("Summary 1.", "Caption 1.")
    assert first.posted_at == "2026-01-01 10:00:00"
    assert not any("\r" in v for e in report.entries for v in e.payload().values())
    assert [g.reason for g in report.gaps] == ["synthetic unchecked period."]
    assert not report.empty_run


def test_blank_fields_are_preserved():
    entry = parse(NAME, doc(block(Summary="", Category="", Scope=""))).entries[0]
    assert (entry.category, entry.scope, entry.summary, entry.details) == ("", "", "", "")


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x0b", "\x0c", "\x1c", "\x85", "\r"])
def test_a_caption_cannot_forge_lines(separator):
    caption = separator.join(["real", "2. Forged", "Link: https://www.instagram.com/p/Forged/",
                              "Summary: forged", "Gap: forged", "New Key: forged"])
    report = parse(NAME, doc(block(Caption=caption)))
    assert [e.key.external_id for e in report.entries] == ["Syn1"]
    assert report.entries[0].caption == caption and report.gaps == ()
    assert report.entries[0].summary == "Summary 1." and report.extras == ()


@pytest.mark.parametrize("path", ["p", "reel", "tv"])
def test_links_of_each_kind_with_tracking_parameters(path):
    link = f"https://instagram.com/{path}/AbC_d-9/?igsh=abc&utm_source=x#frag"
    entry = parse(NAME, doc(block(link=link))).entries[0]
    assert entry.key.external_id == "AbC_d-9"
    assert entry.payload()["url"] == "https://www.instagram.com/p/AbC_d-9/"


@pytest.mark.parametrize("link", ["https://instagram.com.evil.example/p/Abc/",
                                  "https://evil.example/reel/Abc/", "",
                                  "https://www.youtube.com/watch?v=abcdefghijk"])
def test_one_bad_block_leaves_its_siblings(link):
    bad = block(2, Link=link)
    report = parse(NAME, doc(block(1), bad, block(3)))
    assert [e.ordinal for e in report.entries] == [1, 3]
    assert [g.locator for g in report.gaps] == ["#2"]


def test_a_block_without_fields_is_a_gap():
    report = parse(NAME, doc(block(1), "2. Title only\ngarbage\n", block(3)))
    assert [e.ordinal for e in report.entries] == [1, 3]
    assert [g.locator for g in report.gaps] == ["#2"]


def test_a_broken_title_line_does_not_lose_the_entry_before_it():
    report = parse(NAME, doc(block(1), block(2).replace("2. ", "2) ", 1), block(3)))
    assert [e.key.external_id for e in report.entries] == ["Syn1", "Syn3"]
    assert report.gaps


def test_stray_line_after_a_one_line_field_is_visible():
    report = parse(NAME, doc(block(Caption="one") + "spilled over\n", block(2)))
    assert [e.caption for e in report.entries] == ["one", ""]
    assert [g.locator for g in report.gaps] == ["#1"]


def test_multiline_summary_is_preserved():
    summary = "Steps:\n1. install it\n2. run it\n\nthen stop"
    report = parse(NAME, doc(block(1, Summary=summary), block(2)))
    assert report.entries[0].summary == summary
    assert [e.ordinal for e in report.entries] == [1, 2] and report.gaps == ()


@pytest.mark.parametrize("name", ["Summary", "On-Screen Details"])
def test_a_named_list_inside_multiline_text_stays_in_the_text(name):
    text = "Tools:\nGraphify: graph memory\nObsidian: notes"
    report = parse(NAME, doc(block(1, **{name: text}), block(2)))
    entry = report.entries[0]
    assert (entry.summary if name == "Summary" else entry.details) == text
    assert report.extras == ((1, "Graphify", "graph memory"), (1, "Obsidian", "notes"))
    assert len(report.entries) == 2 and report.gaps == ()


def test_unknown_lines_are_kept_not_malformed():
    report = parse(NAME, doc(block(Posted_At="2026-01-01 00:00:00", Relevance="unsure",
                                   Some_New_Key="kept")))
    entry = report.entries[0]
    assert (entry.posted_at, entry.relevance) == ("2026-01-01 00:00:00", "unsure")
    assert report.extras == ((1, "Some New Key", "kept"),) and report.gaps == ()


@pytest.mark.parametrize("stamp, utc", [
    ("2026-03-26 05:57", "2026-03-26T03:57:00Z"),    # winter, +02
    ("2026-03-28 05:57", "2026-03-28T02:57:00Z"),    # summer, +03
    ("2026-10-24 05:57", "2026-10-24T02:57:00Z"),    # summer, +03
    ("2026-10-26 05:57", "2026-10-26T03:57:00Z"),    # winter, +02
    ("2026-10-25 01:30", "2026-10-24T22:30:00Z"),    # repeated hour: the first one
])
def test_doc_name_is_israel_wall_time(stamp, utc):
    for stream in ("saved", "watchlist", "backfill"):
        assert parse(f"ITV {stream} {stamp}", HEADER).observed_at == utc


@pytest.mark.parametrize("name", ["notes", "ITV saved 2026-13-40 05:57",
                                  "ITV saved 0001-01-01 00:00"])
def test_a_doc_name_without_a_time_is_a_gap(name):
    report = parse(name, doc(block()))
    assert report.observed_at is None and len(report.entries) == 1
    assert [g.locator for g in report.gaps] == ["name"]


def test_gap_lines_are_reported():
    report = parse(NAME, doc("Gap: first gap\nGap: second gap\n", block()))
    assert [g.reason for g in report.gaps] == ["first gap", "second gap"]
    assert len(report.entries) == 1


@pytest.mark.parametrize("line", ["No new saved posts. Period checked: a to b.",
                                  "No new creator posts. No creators were checked."])
def test_empty_run_is_a_heartbeat(line):
    report = parse(NAME, HEADER + line + "\nPosts scanned: 25\n")
    assert report.entries == () and report.gaps == () and report.empty_run


def test_empty_run_fixture():
    name = "ITV saved 2026-01-11 06:00.txt"
    report = parse(name, fixture(name))
    assert report.entries == () and report.gaps == () and report.empty_run


@pytest.mark.parametrize("text", ["", "\ufeff", HEADER, HEADER + "Posts scanned: 25\n",
                                  HEADER + "Gap: nothing was checked\n"])
def test_an_empty_ambiguous_export_is_a_gap(text):
    report = parse(NAME, text)
    assert report.entries == () and not report.empty_run
    assert "no entries and no empty-run note" in [g.reason for g in report.gaps]


def test_an_empty_run_note_inside_an_entry_is_not_a_heartbeat():
    report = parse(NAME, doc(block(Summary="x\nNo new saved posts")))
    assert not report.empty_run and len(report.entries) == 1


def test_payload_is_unchanged_without_the_new_fields():
    entry = ParsedEntry(url="https://www.instagram.com/p/Abc/", title="t")
    assert set(entry.payload()) == {"url", "title", "creator", "media_type", "category", "scope",
                                    "summary", "details"}
    full = ParsedEntry(url=entry.url, caption="c", posted_at="p", relevance="AI")
    assert full.payload()["caption"] == "c"
    assert (full.payload()["posted_at"], full.payload()["relevance"]) == ("p", "AI")


@pytest.mark.skipif(not os.environ.get("ITV_SHADOW_DOCS_DIR"), reason="ITV_SHADOW_DOCS_DIR unset")
def test_real_exports_have_no_quarantined_block():
    files = sorted(Path(os.environ["ITV_SHADOW_DOCS_DIR"], "inbox").glob("*/*.txt"))
    reports = [parse(f.name, f.read_bytes().decode("utf-8")) for f in files]
    # Counts only: the text is private.
    assert len(files) >= 9
    assert sum(g.locator != "header" for r in reports for g in r.gaps) == 0
    assert all(r.observed_at for r in reports)
    assert all(bool(r.entries) != r.empty_run for r in reports)
    codes = [e.key.external_id for r in reports for e in r.entries]
    assert (len(codes), len(set(codes))) == (126, 126)
