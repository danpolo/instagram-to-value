"""Turn a shortlist audit into one approval card (PLAN rev 7 § release gate 2).

    propose_change(registry, entity_id, routes=routes)   -> Outcome (`quiet`: no message;
                                                     `after`: another card is open, ask nothing)
    build_plan(registry, entity_id, routes=routes)       -> ChangePlan (asks Dan nothing)
    revise(registry, intents)                            -> "revised" | "refused" | "replaced"
    ask_anew(registry, intent)                           -> "proposed" | "refused" | "replaced"

The audit holds only a README digest, so the installable files are pinned here, once: the commit
from the public GitHub API, then each file's sha256 at that commit. Later builds use the same
commit and refuse bytes that differ. Only the direct route is accepted: a re-rendered copy is not
the file. No model is called and nothing is run; the registry is the only thing written.

Outcome.status is one of
    proposed           an approval is pending and its card is queued
    already_proposed   this entity has an approval request; nothing is fetched or added
    no_recipe          no skill or plugin marketplace that can be installed exactly
    queued             a card could be asked but `after`'s is open; told once per audit
    fetch_failed       try again later (`retry_due`); what was pinned stays pinned
    refused            not a shortlist, changed since the pin, or unsafe to show

`revise` acts on Dan's "change the plan" note (`plan_revision` intents). The note is read by the
fixed forms in `read_note`, with no model, and only ever narrows the stored plan: which harnesses
load the skill, or the trial length. Anything else in it refuses the whole note. The result is a
new version that needs its own approval; nothing is fetched and nothing outside the registry is
written.

`ask_anew` acts on "Ask again" for an expired request (`approval_again` intents): the stored plan
against today's files, as a new version that needs its own approval. It too is offline.
"""
import json
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

from itv import approval, change_plan
from itv.audit import (MATCHED_BY_NAME, checked_again, is_sentence, latest_audit,
                       links_repository)
from itv.change_plan import PlanError, Source, Trial, Verified
from itv.passive_trial import default_sessions
from itv.records import Lifecycle, digest, identity_key, squash_name, utc_iso
from itv.routes import RouteDeferred, UnsafeURL
from itv.telegram_workflow import queue_message
from itv.workflow_change import _plugin_traces

NAMESPACE = "proposal"
MAX_FILES, MAX_BYTES = 20, 60_000       # more than a card can show (approval.MAX_PARTS)
MAX_RETRY_HOURS = 24                    # a failed fetch waits 2, 4, 8, 16, then 24 h
MARKETPLACE = ".claude-plugin/marketplace.json"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
_PATH_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
_SKILL = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_HOUSEKEEPING = re.compile(r"(README|LICEN[CS]E|CHANGELOG|CONTRIBUTING|SECURITY|CODE_OF_CONDUCT)"
                           r"(\..*)?", re.I)

# --- the forms a note can take ---
HARNESSES = {"claude": "Claude Code", "codex": "Codex", "agy": "agy"}
_SHARED = "agents"                      # the ~/.agents root, which Codex and agy read
_NAME = r"(?:claude(?:[ -]code)?|codex|agy|antigravity)"


def _list(joiner):
    return rf"{_NAME}(?:{joiner}{_NAME})*"


_WANTED = _list(r"(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*)")
_UNWANTED = _list(r"(?:\s*,\s*(?:(?:and|or|nor)\s+)?|\s+(?:and|or|nor)\s+|\s*&\s*)")
_DO = r"(?:(?:keep|make|install|enable|activate|use)\s+(?:(?:it|this)\s+)?)?"
_AT = r"(?:(?:for|in|on|with)\s+)?"
_FORMS = tuple((kind, re.compile(pattern + r"(?![\w-])", re.I)) for kind, pattern in (
    ("only", rf"{_DO}(?:only|just)\s+{_DO}{_AT}(?P<names>{_WANTED})(?:[ -]only)?"),
    ("only", rf"{_DO}{_AT}(?P<names>{_WANTED})[ -]only"),
    ("others", r"not\s+(?:(?:for|in|on)\s+)?(?:(?:every|all|the\s+other)(?:\s+of\s+the)?\s+"
               r"(?:harness(?:es)?|agents?)|the\s+(?:others?|rest))"),
    ("not", rf"(?:(?:do not|don't)\s+{_DO}{_AT}|not\s+{_AT}|(?:skip|exclude|without)\s+)"
            rf"(?P<names>{_UNWANTED})"),
    ("sessions", r"(?:(?:make\s+(?:the\s+)?trial\s+(?:(?:be|run|for|of)\s+)?"
                 r"|trial(?:\s+(?:of|for))?\s+|try\s+(?:it\s+)?(?:for|over)\s+))?"
                 r"(?P<count>\d{1,4})\s+(?:real\s+)?sessions?(?:\s+trial)?"),
    ("again", r"(?:send|ask)\s+(?:(?:it|me|the plan)\s+)?(?:again(?:\s+unchanged)?|unchanged)"
              r"|(?:keep\s+(?:(?:it|the plan)\s+)?)?(?:as\s+is|unchanged)"),
))
_BETWEEN = re.compile(r"(?:\s|,|&|\b(?:and|but|please)\b)*", re.I)
_CANNOT_READ = ('A note can limit the harnesses ("only Claude Code", "not for agy"), set the trial'
                ' length ("trial 8 sessions") or ask for the same plan ("send it again").')


@dataclass(frozen=True)
class Outcome:
    entity_id: int
    status: str
    reason: str = ""


class NoRecipe(Exception):
    pass


class FetchFailed(Exception):
    pass


class NotShortlisted(PlanError):
    pass


def _clean(text, limit=300):
    """Quoted evidence for display only, on one line. Installed content is never altered."""
    text = " ".join(str(text).split())
    text = "".join(c for c in text if unicodedata.category(c)[0] != "C"
                   and unicodedata.category(c) not in ("Zl", "Zp"))
    return text[:limit].strip()


def pinned(registry, entity_id):
    """The stored pin {repo, commit, pinned_on, files: {path: sha256}, recipe}, or None."""
    return registry.get_state(NAMESPACE, f"pin:{entity_id}")


def last_outcome(registry, entity_id):
    return registry.get_state(NAMESPACE, f"outcome:{entity_id}")


def queued(registry, entity_id, audit_id):
    """True once he was told that the card for this audit waits behind another tool's."""
    return registry.get_state(NAMESPACE, f"queued:{entity_id}") == audit_id


def _posts_naming(registry, entity_id):
    with registry.transaction() as conn:
        return conn.execute("SELECT count(DISTINCT post_id) FROM entity_save WHERE entity_id = ?",
                            (entity_id,)).fetchone()[0]


def retry_due(registry, entity_id, now):
    """False while a failed fetch is waiting. A post that newly names the entity ends the wait."""
    last = last_outcome(registry, entity_id)
    if not last or last["status"] != "fetch_failed" or "retry_at" not in last:
        return True
    return utc_iso(now) >= last["retry_at"] or _posts_naming(registry, entity_id) > last["posts"]


# --- reading the pinned repository ------------------------------------------------------------

def _fetch(routes, url):
    try:
        page = routes.fetch(url, exact=True)
    except RouteDeferred as error:
        reason = error.reasons.get("direct")
        if reason in ("not_text", "too_large"):     # will not change at a pinned commit
            what = "not a text file" if reason == "not_text" else "too large to read"
            raise NoRecipe(f"{what}: {url}") from None
        raise FetchFailed(f"{url}: {error}") from None
    except UnsafeURL as error:
        raise FetchFailed(f"{url}: {error}") from None
    if page["route"] != "direct":
        raise FetchFailed(f"{url}: only a re-rendered copy was available, which is not exact")
    return page["text"]


def _api(routes, url, read):
    try:
        return read(json.loads(_fetch(routes, url)))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        raise FetchFailed(f"{url}: unreadable reply") from None


class _Repo:
    """One repository at one commit, every file held to the digest first recorded for it."""

    def __init__(self, registry, entity_id, repo, routes, now):
        self.registry, self.key, self.routes = registry, f"pin:{entity_id}", routes
        pin = registry.get_state(NAMESPACE, self.key)
        if not pin or pin["repo"] != repo:
            commit = _api(routes, f"https://api.github.com/repos/{repo}/commits?per_page=1",
                          lambda data: data[0]["sha"])
            if not _COMMIT.fullmatch(str(commit)):
                raise FetchFailed(f"{repo}: not a commit id")
            pin = {"repo": repo, "commit": commit, "pinned_on": now.date().isoformat(),
                   "files": {}, "recipe": None}
            registry.set_state(NAMESPACE, self.key, pin)
        self.pin = pin
        self.repo, self.commit = repo, pin["commit"]

    def url(self, path):
        return f"https://raw.githubusercontent.com/{self.repo}/{self.commit}/{path}"

    def read(self, path):
        text = _fetch(self.routes, self.url(path))
        if "\ufffd" in text:
            raise NoRecipe(f"{path!r} is not UTF-8 text")
        found = digest(text)
        if self.pin["files"].setdefault(path, found) != found:
            raise PlanError(f"{path} at commit {self.commit[:12]} differs from the pinned bytes")
        self.registry.set_state(NAMESPACE, self.key, self.pin)
        return Verified(text, found, self.url(path), self.pin["pinned_on"])

    def recipe(self, name):
        if not self.pin["recipe"]:
            url = (f"https://api.github.com/repos/{self.repo}/git/trees/{self.commit}"
                   "?recursive=1")
            tree, truncated = _api(self.routes, url, lambda data: (
                {e["path"]: (e["type"], e["mode"], e.get("size", 0)) for e in data["tree"]},
                data["truncated"]))
            if truncated:
                raise NoRecipe("the repository is too large to list in full")
            self.pin["recipe"] = _choose(tree, name)
            self.registry.set_state(NAMESPACE, self.key, self.pin)
        return self.pin["recipe"]


def _choose(tree, name):
    """What to install from a listing: the plugin marketplace, else one skill folder."""
    if tree.get(MARKETPLACE, ("",))[0] == "blob":       # a folder of that name is not the file
        return {"kind": "plugin"}
    folders = [path.removesuffix("SKILL.md") for path, (kind, *_) in tree.items()
               if kind == "blob" and (path == "SKILL.md" or path.endswith("/SKILL.md"))]
    if not folders:
        raise NoRecipe("I found no installable skill or plugin in it: no SKILL.md or plugin"
                       " marketplace in the repository")
    if "" in folders:
        folders = [""]
    elif len(folders) > 1:
        folders = [f for f in folders
                   if squash_name(PurePosixPath(f).name) == squash_name(name)]
    if len(folders) != 1:
        raise NoRecipe("several skills and none is clearly this one")
    root = folders[0]
    paths, omitted, executable, size = [], [], [], 0
    for path, (kind, mode, length) in sorted(tree.items()):
        if not path.startswith(root) or kind == "tree":
            continue
        relative = path[len(root):]
        parts = relative.split("/")
        if any(p.startswith(".") for p in parts) or (
                not root and len(parts) == 1 and _HOUSEKEEPING.fullmatch(relative)):
            omitted.append(path)
            continue
        if kind != "blob" or mode == "120000":
            raise NoRecipe(f"{path!r} is a link or submodule, which cannot be copied exactly")
        if not all(map(_PATH_PART.fullmatch, parts)):
            raise NoRecipe(f"{path!r} is not a file name that can be installed")
        paths.append(path)
        size += length
        if mode == "100755":
            executable.append(path)
    if len(paths) > MAX_FILES or size > MAX_BYTES:
        raise NoRecipe(f"the skill is too large to review in a chat ({len(paths)} files,"
                       f" {size} bytes)")
    return {"kind": "skill", "root": root, "paths": paths, "omitted": omitted,
            "executable": executable}


# --- the plan ---------------------------------------------------------------------------------

def _declared_name(front):
    """The `name:` of a front matter block, or None. Read by stripping, line by line: a pattern
    for the same can take hours on a line a stranger wrote."""
    for line in front.split("\n"):
        if not line.startswith("name:"):
            continue
        value = line[len("name:"):].lstrip(" \t").rstrip(" \t\r")
        value = value[1:] if value[:1] in ('"', "'") else value
        value = value[:-1] if value[-1:] in ('"', "'") else value
        if value and not any(c in value for c in "\"'\r"):
            return value
    return None


def _skill_name(text, root, repo):
    front = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    declared = front and _declared_name(front.group(1))
    name = declared or PurePosixPath(root).name or repo.split("/")[1].lower()
    if not _SKILL.fullmatch(name):
        raise NoRecipe(f"{name!r} is not a usable skill name")
    return name


def _listed(title, paths):
    shown = ", ".join(_clean(p, 80) for p in paths[:8])
    return f"{title}: {shown}" + (f" and {len(paths) - 8} more" if len(paths) > 8 else "")


def _readable(text):
    """True if most of its letters are Latin or Hebrew: the alphabets the card's reader knows."""
    letters = [c for c in text if c.isalpha()]
    known = sum(unicodedata.name(c, "").startswith(("LATIN", "HEBREW")) for c in letters)
    return known * 2 > len(letters)


def _front_description(text):
    """The `description:` of a skill's front matter, or "". Read line by line, as the name is."""
    front = re.match(r"---\r?\n(.*?)\r?\n---", text, re.S)
    lines = iter(front.group(1).split("\n") if front else ())
    for line in lines:
        if line.startswith("description:"):
            found = [line[len("description:"):].strip()]
            if found[0] in (">", ">-", ">+", "|", "|-", "|+"):
                found = []
            for more in lines:
                if more.strip() and not more.startswith((" ", "\t")):
                    break
                found.append(more.strip())
            value = " ".join(filter(None, found))
            quoted = len(value) > 1 and value[0] == value[-1] and value[0] in "\"'"
            return value[1:-1] if quoted else value
    return ""


def _benefit(said, own):
    """The card's benefit line: a sentence the audit quoted, else what upstream calls the thing
    itself. Nothing Dan cannot read, and nothing translated."""
    if not said:
        own = _clean(own) if isinstance(own, str) else ""
        said = own if _readable(own) else ""
    return (f"Upstream says: {said}" if said else
            "No benefit is stated; the check found it fits your current setup")


def _describe(audit):
    """Plan wording from the audit. Quotes and claims are upstream's words, not ours."""
    findings = audit["findings"]
    quotes = [_clean(c["quote"]) for c in findings["verdict"].get("citations", ())]
    claims = findings.get("claims", [])
    alternatives = [_clean(a["name"], 80) for a in audit["alternatives"]
                    if a["name"] != "current setup"]
    sources = []
    for found in findings["identity"].get("sources", ()):
        if found["url"].endswith("/README.md"):
            sources.append(Source(found["url"], found["sha256"], found["fetched_at"][:10]))
    quantitative = any(re.search(r"\d", f"{c['text']} {c['metric']}") for c in claims)
    said = next((q for q in quotes if is_sentence(q) and _readable(q)), None)
    return {
        "said": said,
        "benefit": _benefit(said, ""),          # build_plan has upstream's description to add
        "alternatives": (*filter(None, alternatives), "Keep the current setup"),
        "sources": tuple(sources),
        "trial": Trial(default_sessions(quantitative=quantitative), (
            "It does the job you want it for in real sessions",
            *[f"Claim to check ({c['verification']}): {_clean(c['text'], 200)}"
              for c in claims if _readable(_clean(c['text'], 200))][:3])),
    }


def _name_warning(registry, entity_id, url):
    """The card's first risk when the repository was found by its name alone."""
    with registry.transaction() as conn:
        by_name = conn.execute(
            "SELECT 1 FROM audit WHERE entity_id = ? AND instr(uncertainty, ?)",
            (entity_id, MATCHED_BY_NAME)).fetchone()
    if not by_name or links_repository(registry, entity_id, url):
        return ()
    return ("Found by searching for the name; no saved post links this repository:"
            f" {url}. Check it is the one you meant",)


def build_plan(registry, entity_id, *, routes, home=None, now=None):
    """The exact change for a shortlisted entity, from its pinned repository."""
    now = now or datetime.now(timezone.utc)
    home = Path.home() if home is None else Path(home)
    entity, audit = registry.get_entity(entity_id), latest_audit(registry, entity_id)
    if not entity or not audit or audit["disposition"] != "shortlist":
        raise NotShortlisted(f"entity {entity_id} has no shortlist as its latest audit")
    url = (audit["findings"].get("identity") or {}).get("repo_url") or ""
    key = identity_key(url) or ""
    repo = url.rstrip("/").removesuffix(".git").partition("github.com/")[2]
    if not key.startswith("github.com/") or not _REPO.fullmatch(repo):
        raise NoRecipe("the audited source is not a GitHub repository")

    source = _Repo(registry, entity_id, repo, routes, now)
    recipe = source.recipe(entity["display_name"])
    meta = dict(plan_id=f"{NAMESPACE}:{entity_id}", entity_id=entity_id, home=home,
                **_describe(audit))
    said = meta.pop("said")
    warnings = _name_warning(registry, entity_id, url)
    if recipe["kind"] == "plugin":
        return _plugin_plan(source, entity["display_name"], said, meta, warnings)

    files = {path[len(recipe["root"]):]: source.read(path) for path in recipe["paths"]}
    name = _skill_name(files["SKILL.md"].text, recipe["root"], repo)
    meta["benefit"] = _benefit(said, _front_description(files["SKILL.md"].text))
    installed = home / "agent-skills/skills" / name
    if installed.exists() or installed.is_symlink():
        raise NoRecipe(f"a skill named {name} already exists; replacing it needs a hand review")
    risks = [*warnings, "The audit read only the README. These files were pinned afterwards and were not"
             " audited: read the diff"]
    if recipe["omitted"]:
        risks.append(_listed("Not installed from the repository", recipe["omitted"]))
    if recipe["executable"]:
        risks.append(_listed("Upstream marks these executable; that mode is not carried over",
                             recipe["executable"]))
    return change_plan.skill_change(name=name, files=files, risks=tuple(risks),
                                    title=f"Install the {name} skill", **meta)


def _plugin_plan(source, entity_name, said, meta, warnings=()):
    marketplace = source.read(MARKETPLACE)
    try:
        plugins = json.loads(marketplace.text)["plugins"]
        names = [p["name"] for p in plugins]
        if not all(isinstance(n, str) for n in names):
            raise TypeError("a plugin name is not text")
        wanted = {squash_name(entity_name), squash_name(source.repo.split("/")[1])}
        chosen = names if len(names) == 1 else [n for n in names if squash_name(n) in wanted]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise NoRecipe("the plugin marketplace file is unreadable") from None
    if len(chosen) != 1:
        raise NoRecipe("the marketplace lists several plugins and none is clearly this one")
    own = plugins[names.index(chosen[0])].get("description")
    meta = {**meta, "benefit": _benefit(said, own)}
    try:
        return change_plan.plugin_install(
            plugin=chosen[0], repo=source.repo, commit=source.commit, marketplace=marketplace,
            title=f"Install the {chosen[0]} plugin",
            risks=(*warnings, "The audit read only the README. The plugin's files at this commit"
                   " were not audited and are not shown here"), **meta)
    except PlanError as error:
        if "hidden character" in str(error):
            raise
        raise NoRecipe(str(error)) from None


# --- asking -----------------------------------------------------------------------------------

def _since_check(registry, entity, created_at):
    """True if a tool he has used may still be asked about: he asked for a new check of it, has
    decided nothing since, and the card dates from that check."""
    audit = latest_audit(registry, entity["id"])
    return checked_again(registry, entity, audit) and created_at >= audit["at"]


def _asked_before(registry, entity_id, plan_id):
    """(already asked, the plan needs marking as new). A card from before a new check of a used
    tool does not answer for it."""
    with registry.transaction() as conn:
        last = conn.execute("SELECT max(created_at) FROM approval WHERE plan_id = ?",
                            (plan_id,)).fetchone()[0]
    entity, audit = registry.get_entity(entity_id), latest_audit(registry, entity_id)
    if not checked_again(registry, entity, audit):
        return last is not None, False
    return last is not None and last >= audit["at"], True

_SAYS = {"no_recipe": "I have no install card for it",
         "fetch_failed": "its repository could not be fetched, so there is no install card yet",
         "refused": "I will not offer to install it"}
_NEXT = {"no_recipe": "You can open the link and install it by hand, or ignore this.",
         "fetch_failed": "I will try again by myself; you do not need to do anything.",
         "refused": "Open the link if you want to look at it yourself, or ignore this."}


def _report(registry, entity_id, status, reason, now, quiet):
    """Make a non-proposal visible: stored, and told to Dan once per audit and status. A `quiet`
    one is stored only."""
    reason = _clean(reason)
    with registry.transaction():
        outcome = {"status": status, "reason": reason, "at": utc_iso(now)}
        if quiet:
            outcome["quiet"] = True
        if status == "fetch_failed":
            last = last_outcome(registry, entity_id) or {}
            tries = last.get("tries", 0) + 1 if last.get("status") == status else 1
            wait = timedelta(hours=min(2 ** min(tries, 5), MAX_RETRY_HOURS))
            outcome |= {"tries": tries, "retry_at": utc_iso(now + wait),
                        "posts": _posts_naming(registry, entity_id)}
        registry.set_state(NAMESPACE, f"outcome:{entity_id}", outcome)
        if not quiet:
            audit = latest_audit(registry, entity_id)
            entity = registry.get_entity(entity_id)
            link = ((audit["findings"].get("identity") or {}).get("repo_url")
                    or entity["repo_url"] or entity["homepage_url"] or "")
            queue_message(
                registry, f"{NAMESPACE}:{entity_id}:{audit['id']}:{status}",
                "\n".join(filter(None, [
                    f"{_clean(entity['display_name'], 80)} looked worth trying, but "
                    f"{_SAYS[status]} ({reason}).", _clean(link),
                    f"{_NEXT[status]} Nothing was changed."])))
    return Outcome(entity_id, status, reason)


def _queue_behind(registry, plan, after, now):
    """Ask nothing: say, once per audit, that this card comes after `after`'s. A plan too large
    to show raises here, so it is explained now and not promised a card."""
    for scope in plan.scopes:
        approval.render_card(plan, 1, scope, utc_iso(now + approval.APPROVAL_TTL))
    audit_id = latest_audit(registry, plan.entity_id)["id"]
    name = _clean(registry.get_entity(plan.entity_id)["display_name"], 80)
    with registry.transaction():
        registry.set_state(NAMESPACE, f"queued:{plan.entity_id}", audit_id)
        queue_message(registry, f"{NAMESPACE}:{plan.entity_id}:{audit_id}:queued",
                      f"{name} looked worth trying. Its install card comes after the one for "
                      f"{_clean(after, 80)} is answered or expires. Nothing was changed.")
    return Outcome(plan.entity_id, "queued")


def propose_change(registry, entity_id, *, routes, home=None, now=None, quiet=False,
                   after=None):
    """Ask Dan once about installing a shortlisted entity, or say why there is nothing to ask.
    `quiet` keeps that reason from him; a card is asked either way. `after` names the tool whose
    card is open: then no card is asked, and he is told that this one waits."""
    now = now or datetime.now(timezone.utc)
    asked, again = _asked_before(registry, entity_id, f"{NAMESPACE}:{entity_id}")
    if asked:
        return Outcome(entity_id, "already_proposed")
    try:
        plan = build_plan(registry, entity_id, routes=routes, home=home, now=now)
        if again:
            plan = _after_new_check(registry, plan, home)
        if after is not None:
            return _queue_behind(registry, plan, after, now)
        with registry.transaction():
            approval.propose(registry, plan, now=now)
            registry.set_state(NAMESPACE, f"outcome:{entity_id}",
                               {"status": "proposed", "reason": "", "at": utc_iso(now)})
    except NotShortlisted as error:
        return Outcome(entity_id, "refused", str(error))
    except NoRecipe as error:
        return _report(registry, entity_id, "no_recipe", str(error), now, quiet)
    except FetchFailed as error:
        return _report(registry, entity_id, "fetch_failed", str(error), now, quiet)
    except PlanError as error:
        return _report(registry, entity_id, "refused", str(error), now, quiet)
    return Outcome(entity_id, "proposed")


def _after_new_check(registry, plan, home):
    """`plan` marked as asked after a new check, so it is a new version that says what he had
    done. A plugin that is already there is not offered again."""
    if _plugin_traces(Path.home() if home is None else Path(home), plan):
        raise NoRecipe("it is already installed")
    entity, audit = registry.get_entity(plan.entity_id), latest_audit(registry, plan.entity_id)
    checked = datetime.fromisoformat(audit["at"].replace("Z", "+00:00"))
    return replace(plan, title=f"{plan.title} · you had {entity['lifecycle'].lower()} it; checked"
                               f" again {checked.astimezone(approval.LOCAL_ZONE):%d %b %Y %H:%M}")


# --- acting on Dan's note ----------------------------------------------------------------------

class Refused(Exception):
    """Why a note cannot be acted on, in words for Dan."""


@dataclass(frozen=True)
class Note:
    only: set | None            # harnesses to keep, if the note names them
    excluded: frozenset
    sessions: int | None


def _named(text):
    found = (name.lower() for name in re.findall(_NAME, text, re.I))
    return {"claude" if n.startswith("claude") else "agy" if n == "antigravity" else n
            for n in found}


def read_note(note):
    """The whole note as a Note, or Refused. No part of it is ever skipped."""
    if len(note) >= approval.NOTE_LIMIT:       # the bot cuts there, so the end may be missing
        raise Refused("The note is too long to be sure all of it arrived.")
    only, excluded, sessions, others, understood = [], set(), set(), False, False
    for sentence in re.split(r"[!;\n]+|[.?]+(?=\s|$)", note.replace("\u2019", "'")):
        at = _BETWEEN.match(sentence).end()
        while at < len(sentence):
            for kind, form in _FORMS:
                found = form.match(sentence, at)
                if found:
                    break
            else:
                raise Refused(f'I cannot act on "{_clean(sentence[at:], 160)}". {_CANNOT_READ}')
            understood = True
            if kind == "only":
                only.append(_named(found["names"]))
            elif kind == "not":
                excluded |= _named(found["names"])
            elif kind == "sessions":
                sessions.add(int(found["count"]))
            others |= kind == "others"
            at = _BETWEEN.match(sentence, found.end()).end()
    if not understood:
        raise Refused(f"The note asks for nothing I can do. {_CANNOT_READ}")
    if len(sessions) > 1:
        raise Refused("The note asks for two trial lengths.")
    if only and (any(o != only[0] for o in only) or only[0] & excluded):
        raise Refused("The note contradicts itself about the harnesses.")
    if others and not only:
        raise Refused(f'"Not every harness" does not say which to keep. {_CANNOT_READ}')
    return Note(only[0] if only else None, frozenset(excluded), next(iter(sessions), None))


def _labels(names):
    return " and ".join(label for name, label in HARNESSES.items() if name in names)


def _manifest_of(path):
    """"claude" for ".../active-skills/claude.txt", else None."""
    _, found, name = path.partition("/config/active-skills/")
    return name.removesuffix(".txt") if found else None


def _wanted(note, current):
    """The harnesses left after the note, never more than `current`."""
    added = (note.only or set()) - current
    if added:
        raise Refused(f"A note cannot add {_labels(added)}: the plan being revised does not load"
                      " it there.")
    wanted = (current if note.only is None else note.only) - note.excluded
    if not wanted:
        raise Refused("That would leave it installed nowhere. If you do not want it, leave it.")
    return wanted


def _narrow_skill(plan, note, home):
    """The skill recipe again, from the stored files and today's manifests, minus what the note
    excludes. Returns (changes, write_scope, harnesses left)."""
    home = Path.home() if home is None else Path(home)
    stored = [c for c in plan.changes if not _manifest_of(c.path)]
    name = stored[0].path.removeprefix("~/agent-skills/skills/").split("/")[0]
    folder = home / "agent-skills/skills" / name
    if folder.exists() or folder.is_symlink():
        raise Refused(f"A skill named {name} already exists; replacing it needs a hand review.")
    pinned_at = {source.sha256: source for source in plan.sources}
    files = {}
    for change in stored:
        source = pinned_at[digest(change.after)]
        relative = change.path.removeprefix(f"~/agent-skills/skills/{name}/")
        files[relative] = Verified(change.after, source.sha256, source.url, source.retrieved_on)
    fresh = change_plan.skill_change(
        name=name, files=files, home=home, plan_id=plan.plan_id, entity_id=plan.entity_id,
        title=plan.title, benefit=plan.benefit, alternatives=plan.alternatives, trial=plan.trial)

    planned = {_manifest_of(c.path) for c in plan.changes} - {None}
    listed = set(change_plan.MANIFESTS) - {_manifest_of(c.path) for c in fresh.changes}
    wanted = _wanted(note, (planned | listed) & set(HARNESSES))
    kept = wanted | ({_SHARED} if {"codex", "agy"} <= wanted else set())
    held = sorted((listed & {*HARNESSES, _SHARED}) - kept)
    if held:
        raise Refused(f"{', '.join(f'{m}.txt' for m in held)} already lists {name}, so this plan"
                      " cannot keep it from loading there.")
    changes = tuple(c for c in fresh.changes
                    if _manifest_of(c.path) is None or _manifest_of(c.path) in planned & kept)
    return changes, (*(c.path for c in changes), fresh.write_scope[-1]), wanted


def revise_plan(plan, note, version, *, home=None):
    """`plan`, as asked about at `version`, changed the way `note` says."""
    asked = read_note(note)
    changed, updates = [], {}
    if asked.sessions is not None:
        if not 0 < asked.sessions <= change_plan.MAX_SESSIONS:
            raise Refused(f"A trial is 1 to {change_plan.MAX_SESSIONS} real sessions.")
        if asked.sessions != plan.trial.sessions:
            updates["trial"] = replace(plan.trial, sessions=asked.sessions)
            changed.append(f"trial of {asked.sessions} sessions")
    if plan.kind == "skill":
        changes, scope, wanted = _narrow_skill(plan, asked, home)
        planned = {_manifest_of(c.path) for c in plan.changes}
        if planned - {_manifest_of(c.path) for c in changes}:
            changed.insert(0, f"only {_labels(wanted)}")
        updates |= {"changes": changes, "write_scope": scope}
    elif asked.only is not None or asked.excluded:
        if plan.kind != "plugin":
            raise Refused("This change has no choice of harness.")
        _wanted(asked, {"claude"})          # a plugin already reaches only Claude Code
    title = plan.title.split(" · ")[0]
    summary = ", ".join(changed) or "nothing changed"
    return replace(plan, title=f"{title} · revised from v{version}: {summary}", **updates)


def revise(registry, intents, *, home=None, now=None):
    """Act once on Dan's waiting note(s) on one plan version: a new version that needs its own
    approval, or one message saying why there is none. All of it commits together."""
    now = now or datetime.now(timezone.utc)
    plan_id, version = (intents[0]["payload"][k] for k in ("plan_id", "version"))
    note = "\n".join(dict.fromkeys(i["payload"]["note"] for i in intents))
    key = f"{NAMESPACE}:revision:{intents[-1]['key']}"
    with registry.transaction():
        rows = approval.latest(registry, plan_id)
        newest = rows[0]["version"]
        if newest != version:
            outcome = "replaced"
            queue_message(registry, key,
                          f"Your note on {plan_id} v{version} was not applied: Version {newest}"
                          f" already replaced it. Note v{newest} instead. Nothing was changed.")
        else:
            row = next(r for r in rows if r["scope"] == intents[-1]["payload"]["scope"])
            try:
                plan = change_plan.ChangePlan.from_json(row["plan_json"])
                entity = registry.get_entity(plan.entity_id)
                if not entity or (entity["lifecycle"] != Lifecycle.UNTRIED
                                  and not _since_check(registry, entity, row["created_at"])):
                    raise Refused("That entry was merged, tried or decided since.")
                approval.propose(registry, revise_plan(plan, note, version, home=home), now=now)
                outcome = "revised"
            except (Refused, PlanError, NoRecipe) as error:
                outcome = "refused"
                approval.ask_again(
                    registry, row, key,
                    f"No new version of {plan_id} v{version}. {error}\nNothing was changed, and"
                    f" v{version} can no longer be approved. Reply to this message with another"
                    " note, or leave it.")
        for intent in intents:
            registry.claim_intent(intent["key"])
            registry.settle_intent(intent["key"], "done", {"outcome": outcome})
    return outcome


# --- asking again about an expired request -----------------------------------------------------

_ASKED_AGAIN = " · asked again"


def _as_of_today(registry, plan, version, home):
    """The stored plan as it can be applied now, narrowed exactly as before, or Refused."""
    renewed = revise_plan(plan, "send it again", version, home=home)
    repo = (pinned(registry, plan.entity_id) or {}).get("repo")
    audit = latest_audit(registry, plan.entity_id)
    url = ((audit or {}).get("findings", {}).get("identity") or {}).get("repo_url") or ""
    if repo and identity_key(url) != identity_key(f"https://github.com/{repo}"):
        raise Refused("The latest audit names a different repository than this plan installs.")
    if plan.kind == "plugin":
        root = Path.home() if home is None else Path(home)
        marketplace = plan.rollback_commands[-1][-1]
        configured = root / ".claude/plugins/known_marketplaces.json"
        try:
            known = json.loads(configured.read_text("utf-8"))
        except FileNotFoundError:
            known = {}
        except (OSError, ValueError):
            raise Refused("The configured marketplaces cannot be read.") from None
        if marketplace in known:
            raise Refused(f"Marketplace {marketplace} is already configured.")
    moved = change_plan.drifted(renewed, home=home)
    if moved:
        raise Refused(f"{', '.join(moved)} changed since it was asked about.")
    title = plan.title.split(_ASKED_AGAIN)[0]
    return replace(renewed, title=f"{title}{_ASKED_AGAIN} after v{version} expired")


def ask_anew(registry, intent, *, home=None, now=None):
    """Act once on one "Ask again": a new version that needs its own approval, or one message
    saying why there is none. All of it commits together."""
    now = now or datetime.now(timezone.utc)
    plan_id, version = (intent["payload"][k] for k in ("plan_id", "version"))
    key = f"{NAMESPACE}:again:{intent['key']}"
    with registry.transaction():
        rows = approval.latest(registry, plan_id)
        newest = rows[0]["version"]
        if newest != version:
            outcome = "replaced"
            queue_message(registry, key,
                          f"{plan_id} v{version} was not asked again: Version {newest} already"
                          " replaced it. Nothing was changed.")
        else:
            try:
                plan = change_plan.ChangePlan.from_json(rows[0]["plan_json"])
                entity = registry.get_entity(plan.entity_id)
                if not entity or (entity["lifecycle"] != Lifecycle.UNTRIED
                                  and not _since_check(registry, entity, rows[0]["created_at"])):
                    raise Refused("That entry was merged, tried or decided since.")
                approval.propose(registry, _as_of_today(registry, plan, version, home), now=now)
                outcome = "proposed"
            except (Refused, PlanError, NoRecipe) as error:
                outcome = "refused"
                queue_message(registry, key,
                              f"Not asked again: {plan_id} v{version}. {error}\nNothing was"
                              " changed.")
        registry.claim_intent(intent["key"])
        registry.settle_intent(intent["key"], "done", {"outcome": outcome})
    return outcome
