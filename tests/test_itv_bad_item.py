"""One bad post, page, repository or pick costs at most itself, and a pass cannot run for ever
(ITV-PILOT-HARDENING).

Offline and synthetic. Time bounds are CPU seconds, so a busy host does not fail them.
    python3 -m pytest tests/test_itv_bad_item.py -v"""
import json
import os
import subprocess
import sys
import textwrap
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import itv_pilot  # noqa: E402

from itv import approval, drive_intake, intake, proposal  # noqa: E402
from itv import audit as audit_module  # noqa: E402
from itv import routes as r  # noqa: E402
from itv.audit import audit_post, latest_audit, run_requests  # noqa: E402
from itv.records import Claim, ExportDocument, digest  # noqa: E402
from test_approval import no_network  # noqa: E402,F401
from test_audit import (GOOD, NOW, PROFILE, Web, entity, post_of, reg,  # noqa: E402,F401
                        repo_pages, repo_search, synthetic)
from test_itv_pilot import (REPO, SHORTCODE, SKILL_NAME, Cloud, Pilot,  # noqa: E402
                            add_report, report)
from test_proposal import (PLUGIN_REPO, SKILL_REPO, Web as Repository, audited,  # noqa: E402
                           messages, registry, run)
from test_routes import Transport, build, reply  # noqa: E402
from test_workflow_change import home  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def cpu_under(seconds):
    began = time.process_time()
    yield
    assert time.process_time() - began < seconds


def failing(name):
    """An error that no lane expects, raised for one named thing only."""
    raise RuntimeError(f"unexpected for {name}")


# --- reading text written by strangers -------------------------------------------------------

@pytest.mark.parametrize("piece", ["<", "<script>", "<style ", "<a b "])
def test_a_large_irregular_page_is_read_in_linear_time(reg, piece):
    post_of(reg, "zed")
    web = Web(repo_pages("zed", GOOD), repo_search("zed"))
    page = piece * (160_000 // len(piece))
    web.pages["https://example.com/"] = {"content_type": "text/html", "text": page}
    with cpu_under(3):
        audit_module._Web(web, NOW).fetch("https://example.com/")


def test_a_page_keeps_its_visible_text_and_loses_tags_and_scripts():
    web = Web({"https://example.com/": {"content_type": "text/html", "text": (
        "<p class='a'>one &amp; two</p><SCRIPT type=x>hidden()</Script><style>b{}</style>"
        "three < four <script>never closed")}})
    text = audit_module._Web(web, NOW).fetch("https://example.com/")
    assert " ".join(text.split()) == "one & two three never closed"


def test_a_page_longer_than_the_cap_is_cut(monkeypatch):
    monkeypatch.setattr(audit_module, "MAX_PAGE_CHARS", 100)
    web = Web({"https://example.com/": {"content_type": "text/plain", "text": "x" * 500}})
    assert len(audit_module._Web(web, NOW).fetch("https://example.com/")) == 100


def test_a_long_front_matter_line_is_read_in_linear_time():
    # A line that cannot be a name, after many spaces.
    text = "---\nname:" + " " * 1500 + "a'b\n---\nbody\n"
    with cpu_under(2):
        assert proposal._skill_name(text, "skills/tidy-notes/", "acme/tidy") == "tidy-notes"


@pytest.mark.parametrize("line, expected", [
    ("name: tidy-notes", "tidy-notes"), ('name: "tidy-notes"  ', "tidy-notes"),
    ("name:\t'tidy-notes'\r", "tidy-notes"), ("description: x", "folder")])
def test_the_declared_skill_name_is_still_read(line, expected):
    assert proposal._skill_name(f"---\n{line}\n---\n", "skills/folder/", "a/b") == expected


@pytest.mark.parametrize("charset", ["raw_unicode_escape", "unicode_escape", "utf-7", "idna",
                                     "undefined", "punycode", "rot13", "no-such-codec",
                                     "bad\x00name"])
def test_a_server_cannot_choose_an_unusual_decoder(tmp_path, charset):
    body = b"\\ud800 +2AA- ok-" + b"a" * 100_000
    t = Transport().on("https://example.com/", reply(200, body, f"text/plain; charset={charset}"))
    with cpu_under(3):
        page = build(tmp_path, t).fetch("https://example.com/")
    assert page["text"] == body.decode("utf-8")
    digest(page["text"])


@pytest.mark.parametrize("charset, encoded", [("ISO-8859-1", "latin-1"), ("windows-1252", "cp1252"),
                                              ("UTF-16", "utf-16"), ("Shift_JIS", "shift_jis")])
def test_common_text_encodings_are_still_honoured(tmp_path, charset, encoded):
    word = "テキスト" if encoded == "shift_jis" else "héllo"
    t = Transport().on("https://example.com/",
                       reply(200, word.encode(encoded), f"text/plain; charset={charset}"))
    assert build(tmp_path, t).fetch("https://example.com/")["text"] == word


@pytest.mark.parametrize("target", ["http://[", "//[bad", "https://[::1"])
def test_an_unreadable_redirect_is_refused_like_any_bad_address(tmp_path, target):
    t = Transport().on("https://example.com/", reply(302, location=target))
    with pytest.raises(r.UnsafeURL):
        build(tmp_path, t).fetch("https://example.com/")


# --- one bad entity or pick ------------------------------------------------------------------

class OneBroken(Web):
    """Every search for `bad` raises an error no lane expects."""

    bad = "yak"

    def search(self, query, max_results=5):
        if query.startswith(f"{self.bad} "):
            failing(self.bad)
        return super().search(query, max_results)


def two_tools():
    return OneBroken(repo_pages("zed", GOOD), repo_search("zed"))


def run_post(reg, post_id, web):
    return audit_post(reg, post_id, routes=web, profile_text=PROFILE, now=NOW)


def test_one_failing_entity_does_not_stop_the_others_and_is_given_up(reg, capsys):
    post_id = post_of(reg, "yak", "zed")
    yak = entity(reg, "yak")["id"]

    result = run_post(reg, post_id, two_tools())

    assert latest_audit(reg, entity(reg, "zed")["id"])
    assert result.failed == (yak,) and result.disposition is None
    assert f"FAILED entity:{yak}: RuntimeError at " in capsys.readouterr().out

    for _ in range(2):
        result = run_post(reg, post_id, two_tools())
    assert result.failed == ()                  # given up: the post can finish
    assert result.disposition and "yak" in reg.get_post(post_id)["disposition_reason"]
    capsys.readouterr()
    assert run_post(reg, post_id, two_tools()).failed == ()
    assert "FAILED" not in capsys.readouterr().out


def test_a_post_whose_only_entity_is_given_up_still_gets_an_outcome(reg):
    post_id = post_of(reg, "yak")
    for _ in range(3):
        result = run_post(reg, post_id, two_tools())
    assert result.disposition == "unresolved"
    assert "could not be researched" in reg.get_post(post_id)["disposition_reason"]


def test_one_failing_pick_does_not_stop_the_later_picks(reg):
    post_id = post_of(reg, "yak", "zed")
    for name in ("yak", "zed"):
        reg.add_intent(f"pick:{name}", "audit_request",
                       {"post_id": post_id, "entity_id": entity(reg, name)["id"]})

    def pick():
        run_requests(reg, routes=two_tools(), profile_text=PROFILE, now=NOW)
        return {i["key"]: i for i in reg.intents(kind="audit_request")}

    first = pick()
    assert first["pick:zed"]["state"] == "done" and first["pick:yak"]["state"] == "pending"
    pick()
    third = pick()["pick:yak"]
    assert third["state"] == "failed" and third["result"]["gave_up"] == "RuntimeError"
    assert pick()["pick:yak"]["state"] == "failed"


# --- one bad repository ----------------------------------------------------------------------

def marketplace(text):
    return Repository({**PLUGIN_REPO, ".claude-plugin/marketplace.json": text})


@pytest.mark.parametrize("text", [
    json.dumps({"name": "m", "plugins": [{"name": 7, "source": "./plugin"}]}),
    json.dumps({"name": "m", "plugins": [{"name": ["x"]}, {"name": None}]}),
    '{"plugins": ' + "[" * 30_000 + "]" * 30_000 + "}",
])
def test_a_malformed_marketplace_is_a_stored_outcome(registry, home, text):
    item = audited(registry)
    outcome = run(registry, item, marketplace(text), home)
    assert outcome.status in ("no_recipe", "refused")
    assert proposal.last_outcome(registry, item)["status"] == outcome.status


@pytest.mark.parametrize("path, status", [("SKILL.md", "no_recipe"),
                                          ("skills/tidy-notes/SKILL.md", "no_recipe")])
def test_a_directory_named_like_a_skill_file_is_not_one(registry, home, path, status):
    web = Repository({"README.md": "# x\n", path: "", f"{path}/inner.md": "x\n"},
                     modes={path: "040000"})
    listing = web.fetch

    def fetch(url, *, exact=False):
        page = listing(url, exact=exact)
        if "/git/trees/" in url:
            tree = json.loads(page["text"])
            for found in tree["tree"]:
                if found["path"] == path:
                    found["type"] = "tree"
            page["text"] = json.dumps(tree)
        return page

    web.fetch = fetch
    assert run(registry, audited(registry), web, home).status == status


# --- a match by name only --------------------------------------------------------------------

def card_for(reg, home, text):
    """The card for a tool that a post names, with or without a link to its repository."""
    name = SKILL_NAME
    post_id = post_of(reg, name, summary=text)
    web = synthetic(name, f"# {name}\n{GOOD}".replace("zed", name))
    run_post(reg, post_id, web)
    item = entity(reg, name)["id"]
    assert latest_audit(reg, item)["disposition"] == "shortlist"
    assert proposal.propose_change(reg, item, routes=Repository(SKILL_REPO), home=home,
                                   now=NOW).status == "proposed"   # its REPO is acme/tidy-notes
    return "\n".join(messages(reg))


def test_a_card_says_when_the_repository_was_matched_by_name_only(reg, home):
    card = card_for(reg, home, "A note keeper.")
    assert "Found by searching for the name; no saved post links this repository" in card
    assert f"https://github.com/acme/{SKILL_NAME}" in card


def test_a_linked_repository_is_not_called_a_name_match(reg, home):
    card = card_for(reg, home, f"See https://github.com/acme/{SKILL_NAME} today.")
    assert "Found by searching" not in card


def test_the_name_match_is_remembered_when_the_entity_is_audited_again(reg):
    post_id = post_of(reg, "zed")
    run_post(reg, post_id, synthetic("zed", GOOD))
    item = entity(reg, "zed")["id"]
    assert entity(reg, "zed")["repo_url"]        # now written down by the audit itself
    audit_module.audit_entity(reg, item, routes=synthetic("zed", GOOD), profile_text=PROFILE,
                              now=NOW, revisit="again")
    assert audit_module.MATCHED_BY_NAME in latest_audit(reg, item)["uncertainty"]


# --- the whole pass --------------------------------------------------------------------------

class Breaks(Cloud):
    """Reading the post titled `Broken` raises; so does the research of `beta-lint`."""

    def __init__(self):
        super().__init__()
        self.broken = {"Broken"}

    def search(self, query, max_results=5):
        if query.startswith("beta-lint "):
            failing("beta-lint")
        return super().search(query, max_results)


def bad_pilot(tmp_path, home):
    pilot = Pilot(tmp_path, home, Breaks(), backlog_until="2026-12-01T00:00:00Z")
    add_report(pilot.drive, "saved",
               report("saved", [("Broken", "alpha-mark."), ("Partly", "beta-lint and gamma-diff."),
                                ("Good", "delta-log saves time.")]))
    return pilot


def test_bad_items_are_retried_a_few_times_then_given_up_and_stay_visible(tmp_path, home, capsys):
    pilot = bad_pilot(tmp_path, home)

    assert [pilot.run() for _ in range(3)] == [1, 1, 1]
    out = capsys.readouterr().out
    assert out.count("KeyError") >= 3 and out.count("RuntimeError") >= 3
    assert pilot.posts()[SHORTCODE.format(3)]                    # the good post was done
    assert pilot.run() == 0                                      # nothing is retried for ever
    assert pilot.posts()[SHORTCODE.format(2)]
    told = pilot.messages()
    assert sum("is not tried again by itself" in m for m in told) == 2

    capsys.readouterr()
    itv_pilot.main(["status", "--data-dir", str(pilot.data)])
    status = capsys.readouterr().out
    assert "failed 3 times (KeyError" in status and "failed 3 times (RuntimeError" in status
    assert "beta-lint" in status

    pilot.cloud.broken = set()
    itv_pilot.main(["retry", "--data-dir", str(pilot.data)])
    pilot.run()
    assert pilot.posts()[SHORTCODE.format(1)]


def test_one_failing_proposal_does_not_stop_the_next(tmp_path, home, monkeypatch, capsys):
    pilot = Pilot(tmp_path, home, secrets=False)
    with pilot.registry() as found:
        first = audited(found, name="Alpha")
        second = audited(found, name="Beta")
    asked = []

    def propose(found, entity_id, **kwargs):
        asked.append(entity_id)
        if entity_id == first:
            failing("Alpha")
        return proposal.Outcome(entity_id, "no_recipe")

    monkeypatch.setattr(proposal, "propose_change", propose)
    assert pilot.run() == 1
    assert asked == [first, second]
    assert "FAILED proposal:" in capsys.readouterr().out
    for _ in range(3):
        pilot.run()
    assert asked.count(first) == 3


def test_an_item_that_was_running_when_the_pass_died_is_charged(tmp_path, home, capsys):
    pilot = bad_pilot(tmp_path, home)
    pilot.cloud.broken = set()

    class Killed(BaseException):
        pass

    original = pilot.cloud.complete

    def complete(prompt, schema):
        if '"Broken"' in prompt:
            raise Killed
        return original(prompt, schema)

    pilot.cloud.complete = complete
    for _ in range(3):
        with pytest.raises(Killed):
            pilot.run()
    capsys.readouterr()
    pilot.run()                                  # gets past it
    out = capsys.readouterr().out
    assert "did not finish" in out
    assert pilot.posts()[SHORTCODE.format(3)]
    assert any("did not finish" in m for m in pilot.messages())


HANG = """
    import fcntl, sys, time
    sys.path[:0] = [{root!r} + "/scripts", {root!r}]
    import itv_pilot

    lock = open(sys.argv[1], "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    print("locked", flush=True)
    with itv_pilot.time_limit(0.01):
        {hang}
"""


@pytest.mark.parametrize("hang", [
    "time.sleep(60)", "__import__('re').match(r'(a+)+b', 'a' * 60)"])
def test_the_time_limit_ends_a_hung_pass_and_frees_the_lock(tmp_path, hang):
    script = tmp_path / "hang.py"
    script.write_text(textwrap.dedent(HANG.format(root=str(ROOT), hang=hang)))
    lock = tmp_path / "pilot.lock"
    done = subprocess.run([sys.executable, str(script), str(lock)], capture_output=True,
                          text=True, timeout=45)
    assert done.returncode != 0 and "Timeout" in done.stderr
    import fcntl
    with lock.open("a") as again:
        fcntl.flock(again, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_every_pass_runs_under_the_time_limit(tmp_path, home, monkeypatch):
    seen = []

    @contextmanager
    def limit(minutes):
        seen.append(minutes)
        yield

    monkeypatch.setattr(itv_pilot, "time_limit", limit)
    pilot = Pilot(tmp_path, home, secrets=False)
    pilot.run()
    pilot.run("--time-limit", "5")
    assert seen == [itv_pilot.PASS_MINUTES, 5]


# --- the small ones --------------------------------------------------------------------------

def test_a_claim_list_too_long_for_the_model_is_cut_and_the_rest_stays_unverified(reg):
    post_id = post_of(reg, "zed")
    item = entity(reg, "zed")["id"]
    for n in range(300):
        reg.add_claim(Claim(f"zed does thing number {n} " + "word " * 20), entity_id=item,
                      post_id=post_id)
    web = synthetic("zed", GOOD)
    run_post(reg, post_id, web)
    assert len(web.prompts[0].encode()) < r.Config().max_prompt_bytes - 500
    claims = latest_audit(reg, item)["findings"]["claims"]
    assert len(claims) == 300 and {c["verification"] for c in claims} == {"unverified"}


def test_a_report_dated_in_the_future_does_not_silence_the_alarm(tmp_path, home):
    pilot = Pilot(tmp_path, home, secrets=False)
    add_report(pilot.drive, "saved", report("saved", [("Good", "delta-log.")]),
               modified="2099-01-01T00:00:00.000Z")
    pilot.run()
    pilot.clock.advance(days=4)
    pilot.run()
    assert any("no new saved report" in m for m in pilot.messages())


def test_one_report_cannot_flood_the_chat_with_gap_messages(reg):
    text = "ITV saved 2026-12-15 06:00\nNo new saved posts\n" + "".join(f"Gap: part {n} missing\n" for n in range(200))
    document = drive_intake.DriveDocument(
        stream="saved", doc_id="doc-gaps", modified_time=NOW, observed_at=NOW, text=text,
        path="inbox/saved/x", name="ITV saved 2026-12-15 06:00", revision="1")
    intake.ingest(reg, document)
    sent = [i["payload"]["text"] for i in reg.intents(kind="telegram_send")]
    assert len(sent) <= 6 and "195 more" in "\n".join(sent)


def test_many_numbered_lines_are_parsed_in_linear_time():
    from itv import drive_parser
    text = "1. a\nLink: x\n" + "".join(f"{n % 999 + 1}. b\n" for n in range(60_000))
    with cpu_under(5):
        drive_parser.parse("ITV saved 2026-12-15 06:00", text)


@pytest.mark.parametrize("text", [
    "1. a\nLink: x\nSummary: \u05d0\n" + "a\n" * 400_000,      # one long field
    "Link: x\n" * 40_000,                                      # entries without a title line
], ids=["one long field", "no title lines"])
def test_a_very_long_report_is_parsed_in_linear_time(text):
    from itv import drive_parser
    with cpu_under(8):
        drive_parser.parse("ITV saved 2026-12-15 06:00", text)


def test_a_multiline_field_keeps_its_lines_and_blanks():
    from itv import drive_parser
    text = ("1. a\nLink: https://www.instagram.com/p/AAA/\nSummary: one\ntwo\n\n\nTool: three\nfour\n"
            "Link: https://www.instagram.com/p/BBB/\nSummary: five\n")
    found = drive_parser.parse("ITV saved 2026-12-15 06:00", text)
    assert [e.summary for e in found.entries] == ["one\ntwo\n\n\nTool: three\nfour"]
    assert [g.locator for g in found.gaps] == ["after #1"]


def test_a_name_repeated_all_over_a_post_is_matched_in_linear_time():
    from itv import pointers
    from itv.records import ParsedEntry
    answer = {"pointers": [{"name": "zed", "type": "tool", "resolved": True}],
              "claims": [{"text": "zed", "stance": "supports", "about": ["zed"]}] * 20}
    entry = ParsedEntry(url="https://www.instagram.com/p/AAA/", title="t",
                        caption="zed is quick. " * 1_600)
    with cpu_under(4):
        found = pointers.extract(entry, complete=lambda prompt, schema: answer)
    assert len(found.claims) == 20 and all(c.pointer.name == "zed" for c in found.claims)


def test_a_page_with_an_absurd_character_number_is_still_read():
    web = Web({"https://example.com/": {"content_type": "text/html", "text": (
        "<p>one &amp; two</p>&#" + "1" * 5000 + ";")}})
    assert "two" in audit_module._Web(web, NOW).fetch("https://example.com/")
