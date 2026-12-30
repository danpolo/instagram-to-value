#!/usr/bin/env python3
"""The Saved pilot: one bounded pass from Drive reports to dispositions, approved changes and
trials (PLAN rev 7 § Runtime entry points). Operator steps: docs/itv-pilot.md.

    itv_pilot.py run [--max-posts N]     # one pass, for cron; a second pass at once does nothing
    itv_pilot.py bot                     # the one Telegram consumer, with every lane's buttons
    itv_pilot.py status                  # every selected post: its disposition or why it waits
    itv_pilot.py retry                   # try again what was given up after repeated failures
    itv_pilot.py check                   # what is still missing before the first pass (read-only)
    itv_pilot.py observe FILE...         # session metadata (JSON) into the open trials, by hand
    itv_pilot.py decide FILE             # your decisions on posts: "<address> try|save|skip|clear"
    itv_pilot.py canary claude|agy       # the planner's live read-only check (one model launch)

One post, tool or pick that raises an unexpected error costs only itself (itv/failures.py), and a
pass ends itself after PASS_MINUTES.

A pass is, in order: read and store new reports; refresh the workflow profile; apply what Dan
approved; read the finished sessions in the harness logs into the open trials (metadata only); carry
out Keep, Revert and stops (these and the applies are never held back by quota: a restore must not
wait); answer his "change the plan" notes with a new version to approve, or why not (no model);
report expired requests and, where he tapped "Ask again", send a new version or why not (no model);
judge again the audits that could not tell which harnesses are there (no model);
read the videos that saved posts refer to and those Dan sent the bot (free routes only, within
their own daily caps);
research the selected posts that QuotaPulse allows; ask about at most one change. Watchlist posts are
stored and not processed. The pass only queues messages; the bot sends them. Every step is safe to
run again. A failed step makes the pass exit non-zero and is told to Dan once, and once more if it
fails again after it has worked. Posts he waits for that are held for want of quota or usage data
count as a failed step, told at most once a day. Every pass that leaves posts waiting logs how many
and why; after a day of that Dan is told, at most once a day.
"""
import argparse
import faulthandler
import fcntl
import json
import os
import sys
import time
import traceback
import unicodedata
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent), str(_HERE)]

import itv_bot  # noqa: E402
from itv import (approval, audit, decisions, drive_intake, failures, intake,  # noqa: E402
                 passive_trial, planner, pointers, proposal, references, session_records,
                 workflow_change, workflow_profile as wp)
from itv.change_plan import EVALUATION  # noqa: E402
from itv.quota import MANUAL, WATCH, Job, schedule  # noqa: E402
from itv.records import EntityType, Lifecycle, ParsedEntry, utc_iso  # noqa: E402
from itv.registry import Registry  # noqa: E402
from itv.routes import (Config, Ledger, RouteDeferred, Routes, http_send,  # noqa: E402
                        searxng_search_url)
from itv.telegram_workflow import KIND, queue_message  # noqa: E402
from quota_router import fetch_usage, pick_quota  # noqa: E402
from secrets_lib import DEFAULT_SECRETS, load_secret  # noqa: E402

DEFAULT_DATA_DIR = itv_bot.DEFAULT_DB.parent       # the bot, the pilot and the planner share it
NAMESPACE = "pilot"
MAX_POSTS = 20                  # research jobs per pass; the rest follow on the next
PROPOSAL_ATTEMPTS = 3           # repositories looked up per pass (GitHub allows 60 calls an hour)
PASS_MINUTES = 45               # an hourly pass still running then is stuck: it ends itself
WAITING_TOLD_AFTER = timedelta(days=1)      # posts waiting this long are told to Dan
_WAIT_NOTICES = ("no_route", "capacity", "unusable", "error:quota")    # already say posts wait
_KIND = {"post": "", "entity": "Researching ", "pick": "Your pick ",
         "proposal": "Preparing a change for ", "scan": "Reading the videos named in ",
         "video": "Reading the video "}
_OPEN = ("pending", "in_flight", "uncertain")
_CLOCK = "%H:%M:%S"
_ISRAEL = ZoneInfo("Asia/Jerusalem")
_SUBMITTED = ("EXISTS (SELECT 1 FROM post_evidence e WHERE e.post_id = p.id"
              " AND e.bot_update_id IS NOT NULL AND e.bot_update_id NOT LIKE 'ref:%')")


@contextmanager
def time_limit(minutes):
    """End the process after `minutes`, whatever it is doing, so its lock is freed. A C thread of
    the interpreter does it, so a stuck pattern or library call ends too; it prints where it was
    (file names and lines, never a value). What it was working on is charged a try next pass."""
    faulthandler.dump_traceback_later(minutes * 60, exit=True, file=sys.__stderr__)
    try:
        yield
    finally:
        faulthandler.cancel_dump_traceback_later()


def _israel(stamp):
    return f"{datetime.fromisoformat(stamp).astimezone(_ISRAEL):%Y-%m-%d %H:%M} Israel time"


def _day(stamp):
    return f"{datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone(_ISRAEL):%d %b %Y}"


def _failed(found):
    """"failed 3 times (KeyError at a.py:1)" """
    times = f"{found['tries']} time{'' if found['tries'] == 1 else 's'}"
    where = f" at {found['where']}" if found["where"] else ""
    return f"failed {times} ({found['error']}{where})"


def callbacks():
    """Every lane's Telegram buttons, for the single consumer."""
    return {**approval.callbacks(), **passive_trial.callbacks(), **workflow_change.callbacks()}


def _approvals(registry):
    """The newest version of every approval request."""
    with registry.transaction() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM approval a WHERE version ="
            " (SELECT max(version) FROM approval WHERE plan_id = a.plan_id) ORDER BY id")]


def _result(disposition, reasons):
    return f"{disposition.replace('_', ' ')}. {'; '.join(reasons)}"[:600]


def _checked_again(entity, found):
    """The end of a new check of a used tool: what he did with it, the result, what changed."""
    used = found["findings"]["used"]
    previous = used["previous"]
    now = found["disposition"], found["findings"]["verdict"]["reasons"]
    lines = [f"Checked {entity['display_name']} again. You had {used['status'].lower()} it "
             f"({_day(used['since'])}).", f"Now: {_result(*now)}"]
    if previous:
        was = previous["disposition"], previous["reasons"]
        lines.append(f"Same result as the check of {_day(previous['at'])}." if was == now else
                     f"Changed since the check of {_day(previous['at'])}, which said: "
                     f"{_result(*was)}")
    return "\n".join(lines)


def _naming(registry, entity_id):
    """The posts that name the entity, each with whether Dan sent its link himself."""
    with registry.transaction() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT p.id, p.selected, p.selected_at, " + _SUBMITTED + " AS submitted FROM post p"
            " JOIN entity_save s ON s.post_id = p.id WHERE s.entity_id = ?", (entity_id,))]


def _backlog(post, backlog_until):
    """Saved before the pilot started, and not a link Dan sent: it gets no reply."""
    return bool(backlog_until and not post["submitted"]
                and (post["selected_at"] or "") <= backlog_until)


def _decided_since(registry, entity_id, closed, backlog_until, checked=""):
    """True if a decided post names the tool and he has not saved it again after that. `checked`
    is the time of a new check he asked for: only a post decided after it counts then."""
    named = _naming(registry, entity_id)
    if checked:
        return any(references.decided_at(registry, p["id"]) > checked
                   for p in named if p["id"] in closed)
    last = max((p["selected_at"] or "" for p in named if p["id"] in closed), default=None)
    return last is not None and not any(
        p["id"] not in closed and p["selected"] and (p["selected_at"] or "") > last
        and not _backlog(p, backlog_until) for p in named)


def _backlog_only(registry, entity_id, backlog_until):
    """True if only his old backlog names the tool and he has not asked about it: nothing is
    said about it when there is no card."""
    entity = registry.get_entity(entity_id)
    return (all(_backlog(p, backlog_until) for p in _naming(registry, entity_id))
            and not any(i["payload"]["entity_id"] == entity_id
                        for i in registry.intents(kind="audit_request"))
            and not audit.checked_again(registry, entity,
                                        audit.latest_audit(registry, entity_id)))


def _to_propose(registry, backlog_until=None):
    """[(entity, its last proposal outcome)] for every shortlisted change not asked about yet.
    A tool that a decided post names is proposed only once he has saved it again since. A tool he
    has used is proposed only on a new check he asked for: that check wins over a post decided
    before it, and a card from before it does not count as asked."""
    carded = {}
    for row in _approvals(registry):
        carded[row["entity_id"]] = max(row["created_at"], carded.get(row["entity_id"], ""))
    closed = references.closed(registry)
    with registry.transaction() as conn:
        ever = [row[0] for row in conn.execute(
            "SELECT DISTINCT entity_id FROM audit WHERE disposition = 'shortlist'")]
    current = [last for last in (audit.latest_audit(registry, e) for e in ever)
               if last and last["disposition"] == "shortlist"]
    found = []
    for entity_id in (last["entity_id"] for last in sorted(current, key=lambda last: last["id"])):
        entity = registry.get_entity(entity_id)
        if not entity:
            continue
        found_by = audit.latest_audit(registry, entity_id)
        again = audit.checked_again(registry, entity, found_by)
        if _decided_since(registry, entity_id, closed, backlog_until,
                          found_by["at"] if again else ""):
            continue
        if not again and (entity["lifecycle"] != Lifecycle.UNTRIED or entity_id in carded):
            continue
        if again and carded.get(entity_id, "") >= found_by["at"]:
            continue
        last = proposal.last_outcome(registry, entity_id)
        if (last and last["status"] in ("no_recipe", "refused")
                and last["at"] >= audit.latest_audit(registry, entity_id)["at"]
                # Kept from him as backlog, and he has saved it since: tell him now.
                and not (last.get("quiet")
                         and not _backlog_only(registry, entity_id, backlog_until))):
            continue
        found.append((entity, last))
    return found


def _minutes(seconds):
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


class Progress:
    def __init__(self, total):
        self.total, self.done, self.began = total, 0, time.monotonic()

    def step(self, what):
        self.done += 1
        spent = time.monotonic() - self.began
        left = spent / self.done * (self.total - self.done)
        print(f"[{self.done}/{self.total} | {100 * self.done / self.total:.1f}% | elapsed "
              f"{_minutes(spent)} | ETA {_minutes(left)}] {what}", flush=True)


class Pass:
    """One `run`. Everything outside the data directory and the home is injected."""

    def __init__(self, registry, data_dir, *, secrets, drive_run, routes, now, usage, home,
                 command_run, isolation, probe, host):
        self.registry, self.data_dir, self.secrets = registry, data_dir, secrets
        self.drive_run, self.routes, self.now, self.usage = drive_run, routes, now, usage
        self.home, self.command_run, self.isolation = home, command_run, isolation
        self.probe, self.host = probe, host
        self.backlog_until = None
        self.failed = 0

    # --- telling -----------------------------------------------------------------------------

    def tell(self, key, text):
        queue_message(self.registry, f"{NAMESPACE}:{key}", text)

    def report(self, key, kind, text):
        """Tell Dan once per episode: a problem that comes back after `worked` is told again."""
        self.failed += 1
        since = self.registry.get_state(NAMESPACE, f"failing:{key}")
        if not since:
            since = self.now().isoformat()
            self.registry.set_state(NAMESPACE, f"failing:{key}", since)
        self.tell(f"error:{key}:{kind}:{since}", text)

    def worked(self, key):
        if self.registry.get_state(NAMESPACE, f"failing:{key}"):
            self.registry.set_state(NAMESPACE, f"failing:{key}", None)

    def fail(self, what, error, key, text):
        """Only the error's type and place leave here: its message may quote private values."""
        frames = traceback.extract_tb(error.__traceback__)
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames[-4:]))
        print(f"FAILED {what}: {type(error).__name__} at {where}", flush=True)
        self.report(key, type(error).__name__, text)

    def step(self, name, action):
        print(f"{self.now().astimezone():{_CLOCK}} {name}", flush=True)
        try:
            action()
            self.worked(name)
        except Exception as error:
            self.fail(name, error, name,
                      f"The pilot step '{name}' failed ({type(error).__name__}). It runs again "
                      "on the next pass; see the pilot log.")

    def wait(self, post_id, reason):
        self.registry.set_state(NAMESPACE, f"waiting:{post_id}", reason)

    # --- bad items and unfinished passes -----------------------------------------------------

    def begin(self):
        """Say that the last pass did not finish, and charge what it was working on."""
        since = self.registry.get_state(NAMESPACE, "running")
        self.registry.set_state(NAMESPACE, "unfinished", since)
        if since:
            print(f"the pass started {_israel(since)} did not finish", flush=True)
            self.tell(f"unfinished:{since}",
                      f"The pilot pass started {_israel(since)} did not finish: its time limit "
                      "ended it, or it was stopped. See the pilot log.")
        for item in failures.interrupted(self.registry, now=self.now()):
            kind, _, rest = item.partition(":")
            if kind == "post":
                self._tried(int(rest))          # behind the others, so they are not held up
        self.registry.set_state(NAMESPACE, "running", utc_iso(self.now()))

    def tell_given_up(self):
        for item, found in failures.recorded(self.registry):
            if found["tries"] >= failures.MAX_TRIES:
                self.tell(f"gave_up:{item}:{found['at']}",
                          f"{_KIND[item.partition(':')[0]]}{found['what']} {_failed(found)} and "
                          "is not tried again by itself. `itv_pilot.py retry` tries it again.")

    # --- intake ------------------------------------------------------------------------------

    def read_reports(self):
        config = drive_intake.load_config(self.data_dir / "drive.json")
        self.backlog_until = config.backlog_until
        if config.backlog_until is None and all(
                load_secret(name, self.secrets)
                for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_CHAT_ID")):
            print("FAILED intake: backlog_until is not set", flush=True)
            self.report("backlog", "unset",
                        "No report was read: set backlog_until in drive.json, or every old post "
                        "would send you a result. The running bot picks the change up.")
            return
        self.worked("backlog")
        result = drive_intake.poll(config, self.registry, run=self.drive_run, now=self.now(),
                                   workdir=self.data_dir / "drive")
        for document in result.documents:
            try:
                intake.ingest(self.registry, document)
                self.worked(f"doc:{document.doc_id}")
            except Exception as error:
                self.fail("a report", error, f"doc:{document.doc_id}",
                          f"A {document.stream} report could not be stored "
                          f"({type(error).__name__}). It will be read again.")
        print(f"  {len(result.documents)} report(s) read, {len(result.gaps)} read gap(s)",
              flush=True)

    # --- the profile -------------------------------------------------------------------------

    def profile(self):
        """The refreshed workflow profile's text, or None (told) when it cannot be trusted."""
        path = wp.profile_path(self.data_dir)
        try:
            wp.refresh_profile(path, self.registry, now=self.now(), probe=self.probe,
                               home=self.home, host=self.host)
            text = path.read_text(encoding="utf-8")
            self.worked("profile")
            return text
        except (wp.ProfileError, OSError, UnicodeDecodeError) as error:
            self.fail("workflow profile", error, "profile",
                      f"The workflow profile failed its check, so research and proposals wait. "
                      f"Fix {path.name} in the ITV data directory.")
            return None

    # --- approved changes and trials ---------------------------------------------------------

    def retry_restores(self):
        """Before the applies: a change that is restored no longer holds the next one back."""
        workflow_change.retry_restores(self.registry, home=self.home, run=self.command_run,
                                       now=self.now())

    def apply_approved(self):
        for intent in self.registry.intents(kind=approval.APPROVED_KIND):
            payload = intent["payload"]
            try:
                self._apply(intent, payload)
                self.worked(f"apply:{payload['effect_key']}")
            except approval.NotApproved:
                if self.registry.claim_intent(intent["key"]):
                    self.registry.settle_intent(intent["key"], "failed", {"error": "not approved"})
                self.tell(f"not_approved:{payload['effect_key']}",
                          f"{payload['plan_id']} v{payload['version']} was not applied: its "
                          "approval no longer stands (it expired or the plan changed). Nothing "
                          "was changed.")
            except Exception as error:
                self.fail(payload["plan_id"], error, f"apply:{payload['effect_key']}",
                          f"{payload['plan_id']} v{payload['version']} could not be applied "
                          f"({type(error).__name__}). Check the pilot log before anything else.")

    def _apply(self, intent, payload):
        plan_id, plan_hash = payload["plan_id"], payload["plan_hash"]
        if payload["scope"] == EVALUATION:
            if intent["state"] not in _OPEN:
                return
            outcome = workflow_change.run_isolated(
                self.registry, plan_id, plan_hash, isolation=self.isolation, home=self.home,
                now=self.now())
            if outcome.state != workflow_change.BUSY:
                self.tell(f"evaluation:{payload['effect_key']}:{outcome.state}",
                          f"Evaluation of {plan_id}: {outcome.state}. {outcome.reason}".strip())
            return
        if intent["state"] in _OPEN:
            workflow_change.apply_change(self.registry, plan_id, plan_hash, home=self.home,
                                         run=self.command_run, now=self.now())
        record = workflow_change.trace(self.registry, payload["effect_key"])
        if record and record["state"] == workflow_change.APPLIED:
            self._start_trial(payload["effect_key"])

    def _start_trial(self, effect_key):
        """Also after a crash between the apply and here: both calls are safe to repeat."""
        trial_id = passive_trial.start_trial(self.registry, effect_key, now=self.now())
        with self.registry.transaction() as conn:
            trial = conn.execute(
                "SELECT t.state, t.result_json, a.plan_json FROM trial t"
                " JOIN approval a ON a.id = t.approval_id WHERE t.id = ?", (trial_id,)).fetchone()
        if trial["state"] != passive_trial.OBSERVING or "smoke" in json.loads(trial["result_json"]):
            return
        plan = approval.ChangePlan.from_json(trial["plan_json"])
        passed = passive_trial._still_applied(plan, self.home) and self._skills_load(plan)
        passive_trial.record_smoke(
            self.registry, trial_id, passed,
            f"{'approved files are in place' if passed else 'the approved change is not in place'}"
            " (file check only; no harness session was started)")

    def _skills_load(self, plan):
        """A skill enabled for Claude must be readable through its link."""
        for change in plan.changes:
            name = change.path.removeprefix("~/agent-skills/skills/").removesuffix("/SKILL.md")
            if change.path != f"~/agent-skills/skills/{name}/SKILL.md" or "/" in name:
                continue
            enabled = self.home / "agent-skills/config/active-skills/claude.txt"
            link = self.home / ".claude/skills" / name / "SKILL.md"
            if name in enabled.read_text().split() and not link.is_file():
                return False
        return True

    def collect_sessions(self):
        found = session_records.collect_open(self.registry, self.home, now=self.now())
        for trial_id, status in found.items():
            print(f"  trial {trial_id}: {status.observed}/{status.target} comparable, "
                  f"{status.unknown} unknown, {status.state}", flush=True)

    def process_trials(self):
        passive_trial.process(self.registry, home=self.home, run=self.command_run, now=self.now())

    # --- notes on a card ---------------------------------------------------------------------

    def revise_plans(self):
        waiting = {}
        for intent in self.registry.intents(state="pending", kind=approval.REVISION_KIND):
            payload = intent["payload"]
            waiting.setdefault((payload["plan_id"], payload["version"]), []).append(intent)
        for (plan_id, version), intents in waiting.items():
            key = f"revise:{plan_id}:v{version}"
            try:
                outcome = proposal.revise(self.registry, intents, home=self.home, now=self.now())
                self.worked(key)
                print(f"  revision of {plan_id} v{version}: {outcome}", flush=True)
            except Exception as error:
                self.fail(key, error, key,
                          f"Your note on {plan_id} v{version} could not be turned into a revision "
                          f"({type(error).__name__}). It is tried again on the next pass.")

    # --- research ----------------------------------------------------------------------------

    def _selected(self):
        with self.registry.transaction() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT p.*, " + _SUBMITTED + " AS submitted"
                " FROM post p WHERE p.selected = 1 ORDER BY p.id")]

    def _jobs(self):
        """{job id: (Job, post id or None)} for everything that still needs research."""
        jobs = {}
        picks = self.registry.intents(kind="audit_request")
        if any(i["state"] in _OPEN for i in picks):
            jobs["picks"] = (Job("picks", MANUAL), None)
        closed = references.closed(self.registry)
        for post in self._selected():
            evidence = self.registry.current_evidence(post["id"])
            if not evidence or post["id"] in closed:
                continue
            if post["disposition"] and self.registry.get_state(NAMESPACE,
                                                              f"done:{evidence['id']}"):
                continue
            if failures.given_up(self.registry, f"post:{post['id']}", str(evidence["id"])):
                continue
            backlog = _backlog(post, self.backlog_until)
            jobs[f"post:{post['id']}"] = (Job(f"post:{post['id']}", WATCH if backlog else MANUAL),
                                          post["id"])
        return jobs

    def _known(self, text):
        """Installed tools are recognised in a post even when the model misses them."""
        profile = wp.parse_profile(text)
        section = profile.sections.get(wp.TOOLS)
        return {row["Name"]: EntityType.TOOL for row in (section.rows if section else ())
                if row["State"] == "active"}

    def research(self, text, max_posts):
        jobs = self._jobs()
        if not jobs:
            self.worked("quota")
            return
        try:
            usage = self.usage()
        except Exception:
            usage = None
        if isinstance(usage, dict):
            plan = schedule([job for job, _ in jobs.values()], usage, utc_iso(self.now()))
            run, deferred = plan.run, plan.deferred
        else:
            run, deferred = [], []
            for job, post_id in jobs.values():
                if post_id:
                    self.wait(post_id, "quota telemetry is unavailable")
        # Backlog and watch jobs wait for spare quota by design; Dan is waiting for the rest.
        if isinstance(usage, dict):
            held, why = [d.job for d in deferred], "QuotaPulse shows no usable quota"
        else:
            held, why = [job for job, _ in jobs.values()], "QuotaPulse gave no usage data"
        self._held_for_quota(sum(job.kind != WATCH for job in held), why)
        for decision in deferred:
            post_id = jobs[decision.job.id][1]
            if post_id:
                self.wait(post_id, f"quota: {decision.reason.replace('_', ' ')}")
        chosen = [jobs[d.job.id][1] for d in run if jobs[d.job.id][1]]
        chosen, over = self._in_turn(chosen, jobs, max_posts)
        for post_id in over:
            self.wait(post_id, "the pass reached its post limit")
        print(f"  {len(chosen)} post(s) to research, {len(jobs) - len(chosen)} other job(s) "
              "waiting or separate", flush=True)

        ready, progress = [], Progress(2 * len(chosen))
        known, blocked = self._known(text), False
        for post_id in chosen:         # read every post first, so a rebuttal is on file early
            url = self.registry.get_post(post_id)["canonical_url"]
            evidence = self.registry.current_evidence(post_id)
            try:
                if blocked:
                    raise RouteDeferred({})
                with failures.working(self.registry, f"post:{post_id}", what=url,
                                      version=str(evidence["id"])):
                    pointers.register(self.registry, ParsedEntry(**evidence["fields"]),
                                      post_id=post_id, evidence_id=evidence["id"],
                                      complete=self.routes.complete, known=known)
                ready.append((post_id, evidence["id"]))
            except RouteDeferred as deferred:
                if deferred.post_caused:    # this post's own doing: the next one is still read
                    self._tried(post_id)
                    self.wait(post_id, "no usable model answer for this post")
                    self.tell(f"unusable:{self.now():%Y-%m-%d}",
                              "Some posts got no usable answer from the model (too long, or a "
                              "reply in the wrong shape). They are retried on later passes; "
                              "`status` lists them.")
                    progress.step(f"read {url}")
                    continue
                if not blocked:     # only this one was tried; the rest keep their place
                    self._tried(post_id, ended_reads=True)
                blocked = True
                self.wait(post_id, "no model route is available")
                self.tell(f"no_route:{self.now():%Y-%m-%d}",
                          "Research is waiting: no model route is available. It is retried on "
                          "every pass; check the API keys and limits if this repeats.")
            except Exception as error:
                self._post_failed(post_id, evidence["id"], url, error)
            progress.step(f"read {url}")
        for post_id, evidence_id in ready:
            url = self.registry.get_post(post_id)["canonical_url"]
            try:
                with failures.working(self.registry, f"post:{post_id}", what=url,
                                      version=str(evidence_id)):
                    result = audit.audit_post(self.registry, post_id, routes=self.routes,
                                              profile_text=text, now=self.now(), home=self.home)
                if result.failed:       # each is already counted and in the log
                    self._tried(post_id)
                    self.wait(post_id, "a tool in it failed; it is tried again")
                    self.report(f"post:{post_id}", "tool",
                                f"{url}: a tool in it could not be researched because of an "
                                "unexpected error. It is tried again; `status` shows it.")
                elif result.deferred:
                    self._tried(post_id)
                    self.wait(post_id, "search, fetch or model capacity")
                    self.tell(f"capacity:{self.now():%Y-%m-%d}",
                              "Some research is waiting for search or model capacity. It is "
                              "retried on every pass.")
                else:
                    self.registry.set_state(NAMESPACE, f"done:{evidence_id}", True)
                    self.registry.set_state(NAMESPACE, f"tried:{post_id}", None)
                    failures.clear(self.registry, f"post:{post_id}")
                    self.worked(f"post:{post_id}")
            except Exception as error:
                self._post_failed(post_id, evidence_id, url, error)
            progress.step(f"audit {url}")
        if any(d.job.id == "picks" for d in run):
            self._picks(text)

    def judge_again(self, text):
        count = audit.rejudge_setup(self.registry, profile_text=text, now=self.now())
        if count:
            print(f"  {count} audit(s) judged again", flush=True)

    def report_waiting(self):
        """One log line for the posts left waiting; one message a day once that has lasted."""
        for post_id in references.closed(self.registry):    # not researched, so not waiting
            if self.registry.get_state(NAMESPACE, f"waiting:{post_id}"):
                self.registry.set_state(NAMESPACE, f"waiting:{post_id}", None)
        reasons = Counter(
            self.registry.get_state(NAMESPACE, f"waiting:{post_id}") or "the next pass"
            for _, post_id in self._jobs().values() if post_id)
        since = self.registry.get_state(NAMESPACE, "waiting_since")
        if not reasons:
            if since:
                self.registry.set_state(NAMESPACE, "waiting_since", None)
            return
        count = sum(reasons.values())
        why = ", ".join(f"{n} {reason}" for reason, n in reasons.most_common())
        print(f"  waiting: {count} post(s): {why}", flush=True)
        if not since:
            since = self.now().isoformat()
            self.registry.set_state(NAMESPACE, "waiting_since", since)
        if self.now() - datetime.fromisoformat(since) < WAITING_TOLD_AFTER:
            return
        today = f"{self.now():%Y-%m-%d}"
        told = {intent["key"] for intent in self.registry.intents(kind=KIND)}
        if not any(f"tg:{NAMESPACE}:{kind}:{today}" in told for kind in _WAIT_NOTICES):
            self.tell(f"waiting:{today}",
                      f"{count} post(s) are waiting to be researched: {why}. Every pass tries "
                      "again; `status` lists them.")

    def referenced_videos(self, max_posts):
        references.follow(self.registry, routes=self.routes, now=self.now(), max_scans=max_posts,
                          progress=Progress)

    def _held_for_quota(self, count, why):
        """A failed step, as in `report`, but told once a day for as long as it lasts, and not
        again on a day already told when it comes back."""
        if not count:
            self.worked("quota")
            return
        self.failed += 1
        since = self.registry.get_state(NAMESPACE, "failing:quota")
        if not since:
            since = self.now().isoformat()
            self.registry.set_state(NAMESPACE, "failing:quota", since)
        began = datetime.fromisoformat(since).astimezone(_ISRAEL)
        print(f"FAILED research: {count} job(s) held, {why}", flush=True)
        self.tell(f"error:quota:{self.now():%Y-%m-%d}",
                  f"Research is waiting: {why}. {count} item(s) you are waiting for are held "
                  f"(since {began:%Y-%m-%d %H:%M} Israel time). It is retried on every pass; "
                  "`itv_pilot.py check` shows the quota state and `status` the posts.")

    def _in_turn(self, chosen, jobs, limit):
        """(this pass's posts, the rest). Never-tried new posts go first, then Dan's own links
        that failed, then the never-tried backlog, then the other failures, longest untried
        first. His failing links never take the last place from a post never tried. One whose
        retry ended the model reads keeps its place in the pass, but is read with the other
        failures. Without a backlog to pass, all failures take turns."""
        tried = {p: self.registry.get_state(NAMESPACE, f"tried:{p}") or "" for p in chosen}
        submitted = {post["id"] for post in self._selected() if post["submitted"]}
        backlog = {p for p in chosen
                   if not tried[p] and jobs[f"post:{p}"][0].kind == WATCH}

        def turn(post_id):
            if not tried[post_id]:
                return (2 if post_id in backlog else 0), ""
            return (1 if backlog and post_id in submitted else 3), tried[post_id]

        def reading(post_id):
            if tried[post_id] and self.registry.get_state(NAMESPACE, f"ends_reads:{post_id}"):
                return 3, tried[post_id]
            return turn(post_id)

        ordered = sorted(chosen, key=turn)
        run = ordered[:limit]
        never = [p for p in ordered if not tried[p]]
        if run and never and all(tried[p] for p in run):
            run[-1] = never[0]
        return sorted(run, key=reading), [p for p in ordered if p not in run]

    def _tried(self, post_id, ended_reads=False):
        """It did not get through: it goes behind the posts that have waited longer."""
        again = ended_reads and self.registry.get_state(NAMESPACE, f"tried:{post_id}")
        self.registry.set_state(NAMESPACE, f"ends_reads:{post_id}", True if again else None)
        self.registry.set_state(NAMESPACE, f"tried:{post_id}", utc_iso(self.now()))

    def _post_failed(self, post_id, evidence_id, url, error):
        found = failures.record(self.registry, f"post:{post_id}", error, now=self.now(), what=url,
                                version=str(evidence_id))
        self._tried(post_id)
        over = found["tries"] >= failures.MAX_TRIES
        self.wait(post_id, f"it {_failed(found)}; not tried again by itself (see retry)" if over
                  else f"it failed ({type(error).__name__})")
        self.report(f"post:{post_id}", type(error).__name__,
                    f"{url} could not be processed ({type(error).__name__}). It will be tried "
                    "again.")

    def _picks(self, text):
        outcomes = audit.run_requests(self.registry, routes=self.routes, profile_text=text,
                                      now=self.now(), home=self.home)
        if any(o.status == "failed" for o in outcomes):
            self.report("picks", "pick",
                        "One of your picks could not be researched because of an unexpected "
                        "error; the others were not held up. `status` shows it.")
        else:
            self.worked("picks")

    def announce_picks(self):
        """From the stored outcomes, so a crash after the research loses nothing."""
        for intent in self.registry.intents(kind="audit_request"):
            if intent["state"] not in ("done", "failed") or "gave_up" in (intent["result"] or {}):
                continue                # a given-up pick is told by `tell_given_up`
            if "asked" in (intent["result"] or {}):
                continue                # nothing was researched; `ask_used` told him
            entity = self.registry.get_entity((intent["result"] or {}).get("entity_id")
                                              or intent["payload"]["entity_id"])
            found = entity and audit.latest_audit(self.registry, entity["id"])
            if not found:       # merged away; the survivor's own audit has the details
                url = self.registry.get_post(intent["payload"]["post_id"])["canonical_url"]
                disposition = (intent["result"] or {}).get("disposition")
                self.tell(f"picked:{intent['key']}",
                          f"Your pick from {url} is the same as another entry and was merged "
                          "into it. " + (f"Result: {disposition.replace('_', ' ')}." if disposition
                                         else "It was not researched separately."))
                continue
            reasons = found["findings"]["verdict"]["reasons"]
            if intent["payload"].get("revisit") and found["findings"].get("used"):
                self.tell(f"picked:{intent['key']}", _checked_again(entity, found))
                continue
            self.tell(f"picked:{intent['key']}",
                      f"Researched your pick {entity['display_name']}: "
                      f"{found['disposition'].replace('_', ' ')}\n{'; '.join(reasons)}"[:1000])

    # --- asking about a change ---------------------------------------------------------------

    def report_expired(self):
        # The key differs from the button-less message of earlier versions, so a request already
        # reported that way gets the button once.
        for row in _approvals(self.registry):
            if row["decision"] == "pending" and row["expires_at"] <= utc_iso(self.now()):
                buttons = approval.again_buttons(self.registry, row)
                queue_message(
                    self.registry, f"{NAMESPACE}:expired-again:{row['id']}",
                    f"The request for {row['plan_id']} v{row['version']} expired without an "
                    "answer. Nothing was changed."
                    + (" Tap Ask again for a new card to approve." if buttons else ""), buttons)

    def _card_open(self):
        """The oldest request still waiting for his answer, or None."""
        return next((r for r in _approvals(self.registry)
                     if r["decision"] == "pending" and r["expires_at"] > utc_iso(self.now())), None)

    def ask_again(self):
        """Dan's "Ask again" taps, oldest first, one new card at most. The rest stay queued."""
        for intent in self.registry.intents(state="pending", kind=approval.AGAIN_KIND):
            if self._card_open():
                return
            payload = intent["payload"]
            key = f"again:{payload['plan_id']}:v{payload['version']}"
            try:
                outcome = proposal.ask_anew(self.registry, intent, home=self.home, now=self.now())
                self.worked(key)
                print(f"  {payload['plan_id']} v{payload['version']} asked again: {outcome}",
                      flush=True)
            except Exception as error:
                self.fail(key, error, key,
                          f"{payload['plan_id']} v{payload['version']} could not be asked again "
                          f"({type(error).__name__}). It is tried again on the next pass.")

    def propose(self, attempts=PROPOSAL_ATTEMPTS):
        """At most one card waiting for Dan at a time, and one new one per pass. While one waits,
        the others are still looked up: one with no possible card is explained, and one that would
        get a card is told once that it waits."""
        card, after = self._card_open(), None
        if card:
            holder = self.registry.get_entity(card["entity_id"])    # None: merged away
            holder = holder or self.registry.survivor(card["entity_id"]) or {
                "id": card["entity_id"], "display_name": "another tool"}
            after = holder["display_name"]
        queue = []
        for entity, last in _to_propose(self.registry, self.backlog_until):
            item, audit_id = self._proposal(entity["id"])
            if card and (entity["id"] == holder["id"]
                         or proposal.queued(self.registry, entity["id"], int(audit_id))
                         or _backlog_only(self.registry, entity["id"], self.backlog_until)):
                continue                    # nothing to say about it now
            if (proposal.retry_due(self.registry, entity["id"], self.now())
                    and not failures.given_up(self.registry, item, audit_id)):
                failed = bool(failures.get(self.registry, item, audit_id))
                queue.append(((failed, last["at"] if last else ""), entity))
        for _, entity in sorted(queue, key=lambda found: found[0])[:attempts]:
            entity_id, name = entity["id"], entity["display_name"]
            item, audit_id = self._proposal(entity_id)
            try:
                with failures.working(self.registry, item, what=name, version=audit_id):
                    outcome = proposal.propose_change(
                        self.registry, entity_id, routes=self.routes, home=self.home,
                        now=self.now(), after=after,
                        quiet=_backlog_only(self.registry, entity_id, self.backlog_until))
            except Exception as error:          # this one only; the next is still looked up
                failures.record(self.registry, item, error, now=self.now(), what=name,
                                version=audit_id)
                self.report(item, type(error).__name__,
                            f"No install card could be prepared for one tool "
                            f"({type(error).__name__}). `status` shows it.")
                continue
            failures.clear(self.registry, item)
            self.worked(item)
            print(f"  proposal for entity {entity_id}: {outcome.status}", flush=True)
            if outcome.status == "proposed":
                return

    def _proposal(self, entity_id):
        """(the item, the audit it starts from: a new one starts the count again)"""
        return f"proposal:{entity_id}", str(audit.latest_audit(self.registry, entity_id)["id"])

    # --- the whole pass ----------------------------------------------------------------------

    def run(self, max_posts):
        self.begin()
        self.step("read reports", self.read_reports)
        if self.backlog_until is None:       # intake may have been refused or have failed
            try:
                self.backlog_until = drive_intake.load_config(
                    self.data_dir / "drive.json").backlog_until
            except (OSError, ValueError):
                pass                         # reported by the intake step
        profile = []
        self.step("workflow profile", lambda: profile.append(self.profile()))
        self.step("restore retries", self.retry_restores)
        self.step("approved changes", self.apply_approved)
        self.step("session records", self.collect_sessions)
        self.step("trials", self.process_trials)
        self.step("plan revisions", self.revise_plans)
        self.step("expired requests", self.report_expired)
        self.step("asked again", self.ask_again)
        self.step("referenced videos", lambda: self.referenced_videos(max_posts))
        if profile and profile[0] is not None:
            self.step("judged again", lambda: self.judge_again(profile[0]))
            self.step("research", lambda: self.research(profile[0], max_posts))
            self.step("waiting posts", self.report_waiting)
            self.step("announce picks", self.announce_picks)
            self.step("proposals", self.propose)
        self.step("failed items", self.tell_given_up)
        self.registry.set_state(NAMESPACE, "running", None)
        print(f"pass finished: {self.failed} failure(s)", flush=True)
        return 1 if self.failed else 0


def _show(line):
    """Print a line that may hold outside text: no control or direction characters."""
    print("".join(c for c in line if unicodedata.category(c)[0] != "C"
                  and unicodedata.category(c) not in ("Zl", "Zp")))


def status(registry, backlog_until=None):
    with registry.transaction() as conn:
        posts = [dict(row) for row in conn.execute(
            "SELECT * FROM post WHERE selected = 1 ORDER BY id")]
    chosen = decisions.decided(registry)
    closed = references.closed(registry)
    for post in posts:
        if post["id"] in chosen:
            state = f"Dan decided: {chosen[post['id']]}"
        elif post["disposition"]:
            state = post["disposition"].replace("_", " ")
        elif post["id"] in closed:
            state = f"not evaluated: {references.SKIPPED}"
        elif registry.current_evidence(post["id"]):
            reason = registry.get_state(NAMESPACE, f"waiting:{post['id']}") or "the next pass"
            state = f"waiting: {reason}"
        elif post["platform"] == "instagram":
            state = "waiting: not in a report yet"
        else:
            why = references.refusal(registry, post)
            state = f"not evaluated: {why}" if why else "waiting: the video is not read yet"
        if named := references.origins(registry, post):
            state += f"  (named in {', '.join(named[:3])})"
        _show(f"{post['canonical_url']}  {state}")
    _show(f"{len(posts)} selected post(s), "
          f"{sum(bool(p['disposition']) for p in posts)} with a disposition"
          + (f", {len(chosen)} decided by Dan" if chosen else ""))
    _references_status(registry)
    for entity, last in _to_propose(registry, backlog_until):
        if last and last["status"] == "fetch_failed" and "retry_at" in last:
            retry = datetime.fromisoformat(last["retry_at"]).astimezone(_ISRAEL)
            _show(f"{entity['display_name']}: repository could not be fetched ({last['tries']} "
                  f"time(s)), next try after {retry:%Y-%m-%d %H:%M} Israel time")
    for item, found in failures.recorded(registry):
        over = found["tries"] >= failures.MAX_TRIES
        _show(f"{_KIND[item.partition(':')[0]]}{found['what']}: {_failed(found)}; "
              + ("not tried again by itself (`retry` tries it)" if over else "tried again"))
    if since := registry.get_state(NAMESPACE, "unfinished"):
        _show(f"The pass started {_israel(since)} did not finish.")
    if since := registry.get_state(NAMESPACE, "running"):
        _show(f"A pass started {_israel(since)} has not finished: it is running now or was ended.")


def retry(registry):
    """Forget the failure counts, so the next pass tries everything again."""
    found = failures.recorded(registry)
    for item, record in found:
        kind, _, rest = item.partition(":")
        with registry.transaction() as conn:
            if kind == "pick":
                for intent in registry.intents(state="failed", kind="audit_request"):
                    if intent["key"] == rest and "gave_up" in (intent["result"] or {}):
                        registry.settle_intent(rest, "pending")
            elif kind == "entity":      # its posts are audited again
                for row in conn.execute("SELECT post_id FROM entity_save WHERE entity_id = ?",
                                        (int(rest),)).fetchall():
                    evidence = registry.current_evidence(row[0])
                    if evidence:
                        registry.set_state(NAMESPACE, f"done:{evidence['id']}", None)
            failures.clear(registry, item)
    print(f"{len(found)} failed item(s) will be tried on the next pass")


def _references_status(registry):
    found = references.summary(registry)
    if not found["found"]:
        return
    _show("references: " + ", ".join(f"{n} {name}" for name, n in found.items()))
    for record in references.records(registry):
        if record["state"] == "read":
            continue
        label = record.get("url") or " by ".join(
            filter(None, [f'"{record["title"]}"' if record["title"] else "", record["author"]]))
        named = [url for url in (registry.get_post(i)["canonical_url"] for i in record["origins"])
                 if url != label]        # a link Dan sent names itself
        why = f": {record['reason']}" if record["reason"] else ""
        _show(f"  {record['state']}  {label}{why}"
              + (f"  (named in {named[0]})" if named else ""))
    if candidates := references.channels(registry):
        _show("channels to follow (not on any watchlist):")
        for channel in candidates:
            _show(f"  {channel['creator']}  {channel['channel_url']}")


def decide(registry, path, *, now):
    """Load Dan's decisions; 1 and nothing stored if a line cannot be read."""
    try:
        entries = decisions.parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, decisions.BadLine) as error:
        print(f"nothing changed: {error}")
        return 1

    def research_again(post_id):
        with registry.transaction() as conn:
            for row in conn.execute("SELECT id FROM post_evidence WHERE post_id = ?",
                                    (post_id,)).fetchall():
                registry.set_state(NAMESPACE, f"done:{row[0]}", None)
                # With no tool on record, only reading the post again gives it a disposition.
                if not conn.execute("SELECT 1 FROM entity_save WHERE post_id = ?",
                                    (post_id,)).fetchone():
                    registry.set_state("pointers", str(row[0]), None)

    counts, unknown = decisions.record(registry, entries, now=now, reopen=research_again)
    words = ", ".join(f"{counts.get(c, 0)} {c}" for c in decisions.CHOICES)
    cleared = counts.get(decisions.CLEAR, 0)
    print(f"stored: {words}" + (f", {cleared} cleared" if cleared else "")
          + f"; {len(unknown)} not found")
    for url in unknown:
        print(f"  not found: {url}")
    return 0


def check(data_dir, secrets_path, *, usage, now, transport):
    """Print what is still missing before the first pass: names and states, never a value. Reads
    files and asks QuotaPulse and SearXNG; sends no message and writes nothing. 1 if anything is."""
    gaps = []

    def line(name, state, missing=False):
        if missing:
            gaps.append(name)
            state = f"MISSING ({state})"
        print(f"{name}: {state}")

    config = None
    try:
        config = drive_intake.load_config(data_dir / "drive.json")
        unfilled = any(f.startswith("REPLACE_WITH") for f in config.folders.values())
        line("drive.json", "the example's folder ids are still in it" if unfilled else "ok",
             unfilled)
    except FileNotFoundError:
        line("drive.json", "not there", True)
    except (OSError, ValueError) as error:
        line("drive.json", f"cannot be used: {type(error).__name__}", True)
    if config is None:
        line("service account file", "drive.json was not read", True)
    elif (os.path.isfile(config.service_account_file)
          and os.access(config.service_account_file, os.R_OK)):
        line("service account file", "ok")
    else:
        line("service account file", "no readable file at the path in drive.json", True)

    bot_keys = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_CHAT_ID")
    names = (*bot_keys, "TELEGRAM_ALLOWED_USER_ID", "GEMINI_API_KEY", "OPENROUTER_API_KEY",
             "TAVILY_API_KEY")
    try:
        found = {name: bool(load_secret(name, secrets_path)) for name in names}
    except (OSError, UnicodeDecodeError) as error:
        line("secrets file", f"cannot be read: {type(error).__name__}", True)
        found = dict.fromkeys(names, False)
    for name in names:
        if name in bot_keys and not found[name]:
            line(name, "the bot needs it", True)
        else:
            line(name, "set" if found[name] else "not set")
    model = found["GEMINI_API_KEY"] or found["OPENROUTER_API_KEY"]
    line("model key", "ok" if model else "set GEMINI_API_KEY or OPENROUTER_API_KEY", not model)

    if config and config.backlog_until:
        line("backlog_until", "set")
    elif all(found[name] for name in bot_keys):
        line("backlog_until", "set it in drive.json, or no report is read", True)
    else:
        line("backlog_until", "not needed without a bot")

    try:
        data = usage()
        if not isinstance(data, dict):
            line("QuotaPulse usage", "no answer; see ~/.quotapulse/.bridge_token and the bridge",
                 True)
        elif pick_quota(data, utc_iso(now())) is None:
            line("QuotaPulse usage", "it answers, with no usable quota", True)
        else:
            line("QuotaPulse usage", "ok")
    except Exception as error:
        line("QuotaPulse usage", f"cannot be used: {type(error).__name__}", True)

    wrong = _searxng_problem(transport)
    line("SearXNG", wrong or "answers with JSON")
    if not wrong:
        line("search", "ok, SearXNG")
    elif found["TAVILY_API_KEY"]:
        line("search", "ok, Tavily only")
    else:
        line("search", "start SearXNG or set TAVILY_API_KEY", True)

    print(f"{len(gaps)} item(s) missing before the first pass" if gaps else "nothing missing")
    return 1 if gaps else 0


def _searxng_problem(transport):
    """None when SearXNG answers as the pass needs it, else what is wrong. Not through `Routes`,
    which writes its usage ledger."""
    config = Config()
    url = searxng_search_url("test", config)
    try:
        response = transport("GET", url, {}, None, None, config.fetch_timeout_s,
                             config.max_response_bytes)
    except Exception as error:
        return f"no answer ({type(error).__name__})"
    if response.status != 200:
        return f"answers http {response.status}, not JSON"
    try:
        data = json.loads(response.body)
        results = data["results"]
    except (ValueError, KeyError, TypeError):
        results = None
    if not isinstance(results, list):
        return "answers, but not with JSON results"
    if not results and data.get("unresponsive_engines"):
        return "answers, but its search engines do not"
    return None


def observe(registry, files):
    sessions = []
    for name in files:
        data = json.loads(Path(name).read_text(encoding="utf-8"))
        sessions += data if isinstance(data, list) else [data]
    with registry.transaction() as conn:
        trials = [row[0] for row in conn.execute(
            "SELECT id FROM trial WHERE state IN (?, ?, ?) ORDER BY id",
            (passive_trial.OBSERVING, passive_trial.AWAITING, passive_trial.KEEP_REQUESTED))]
    for trial_id in trials:
        for meta in sessions:
            passive_trial.observe_session(registry, trial_id, meta)
        found = passive_trial.status(registry, trial_id)
        print(f"trial {trial_id}: {found.observed}/{found.target} comparable, "
              f"{found.unknown} unknown, {found.state}")
    print(f"{len(sessions)} session(s) into {len(trials)} open trial(s)")


def _parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    common.add_argument("--secrets", default=str(DEFAULT_SECRETS))
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", parents=[common], help="one bounded pass")
    run.add_argument("--max-posts", type=int, default=MAX_POSTS)
    run.add_argument("--time-limit", type=float, default=PASS_MINUTES, metavar="MINUTES",
                     help="the pass ends itself after this long")
    commands.add_parser("retry", parents=[common], help="try again what was given up")
    commands.add_parser("bot", parents=[common], help="the Telegram consumer")
    commands.add_parser("status", parents=[common], help="where every selected post stands")
    commands.add_parser("check", parents=[common], help="what is missing before the first pass")
    commands.add_parser("observe", parents=[common], help="record sessions for open trials"
                        ).add_argument("files", nargs="+")
    commands.add_parser("decide", parents=[common], help="load your decisions on posts"
                        ).add_argument("file")
    commands.add_parser("canary", parents=[common], help="planner read-only check"
                        ).add_argument("harness", choices=planner.HARNESSES)
    return parser


def main(argv=None, *, drive_run=drive_intake.run_rclone, routes=None, now=None,
         usage=fetch_usage, home=None, command_run=None, isolation=None, probe=wp.run_probe,
         host=wp.host_facts, run=None, transport=http_send):
    """The keyword arguments replace the outside world in tests; `run` is the planner's runner."""
    args = _parser().parse_args(argv)
    data_dir = Path(args.data_dir).expanduser().resolve()
    clock = now or (lambda: datetime.now(timezone.utc))
    if args.command == "canary":
        options = {"usage": usage, "now": lambda: clock().isoformat()}
        if run:
            options["run"] = run
        return planner.main(["--canary", args.harness, "--data-dir", str(data_dir)], **options)
    if args.command == "check":            # before anything here creates a file
        return check(data_dir, args.secrets, usage=usage, now=clock, transport=transport)
    database = data_dir / "registry.sqlite"
    if args.command == "bot":
        itv_bot.main(["--db", str(database), "--secrets", args.secrets], callbacks=callbacks())
        return 0

    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / "pilot.lock").open("a") as lock:
        if args.command in ("run", "retry"):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("another pass is still running; nothing done")
                return 0
        with Registry(database) as registry:
            if args.command == "status":
                try:
                    until = drive_intake.load_config(data_dir / "drive.json").backlog_until
                except (OSError, ValueError):
                    until = None
                status(registry, until)
                return 0
            if args.command == "retry":
                retry(registry)
                return 0
            if args.command == "decide":
                return decide(registry, args.file, now=clock())
            if args.command == "observe":
                observe(registry, args.files)
                return 0
            routes = routes or Routes(
                ledger=Ledger(data_dir / "routes.sqlite"),
                load_secret=lambda name: load_secret(name, args.secrets))
            with time_limit(args.time_limit):
                return Pass(registry, data_dir, secrets=args.secrets, drive_run=drive_run,
                            routes=routes, now=clock, usage=usage,
                            home=Path.home() if home is None else Path(home),
                            command_run=command_run, isolation=isolation or
                            workflow_change.Bubblewrap(), probe=probe, host=host
                            ).run(args.max_posts)


def find_user_programs():
    """cron's PATH lacks ~/.local/bin, where the harnesses are that approved commands call."""
    path, extra = os.environ.get("PATH", os.defpath), str(Path.home() / ".local/bin")
    if extra not in path.split(os.pathsep):
        os.environ["PATH"] = f"{path}{os.pathsep}{extra}"


if __name__ == "__main__":
    find_user_programs()
    sys.exit(main())
