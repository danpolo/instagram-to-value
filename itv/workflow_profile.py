"""The one global workflow profile (PLAN rev 7 § One global workflow profile).

`WORKFLOW-PROFILE.md` lives in ITV's runtime data directory. `refresh_profile` rewrites probed facts
and renders lifecycle from the registry, `check_profile` reports invalid, stale and unknown facts,
and `build_bundle` is the only thing that may leave the host. Probes are the fixed `PROBES` commands
and `CONFIG_FILES`/`SKILL_DIR`; nothing in the profile is ever executed or followed as a path.
No model is called.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from itv.records import Lifecycle, PointerCandidate, normalize_name

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "docs" / "workflow-profile-template.md"
FILENAME = "WORKFLOW-PROFILE.md"
LOCAL_ZONE = ZoneInfo("Asia/Jerusalem")
MAX_AGE_DAYS = 30
PROBE_TIMEOUT = 10

HARNESSES, OS_SERVER, RULES, TOOLS, LIFECYCLE, CONSTRAINTS = SECTIONS = (
    "Harnesses", "OS / server", "Global rules & skills", "Installed tools",
    "Tried / Adopted / Rejected", "Constraints & evidence")
COLUMNS = {
    HARNESSES: ["Name", "Version", "Skill paths", "Permission modes", "Source", "Checked"],
    OS_SERVER: ["Key", "Value", "Source", "Checked"],
    RULES: ["Name", "Kind", "Path", "Harnesses", "State", "Owner", "Version", "Source", "Checked"],
    TOOLS: ["Name", "Aliases", "Version", "State", "Role", "Source", "Checked"],
    LIFECYCLE: ["Name", "Status", "Scope", "Date", "Reason", "Actor"],
    CONSTRAINTS: ["Key", "Value", "Source", "Checked"],
}

# --- fixed local checks ----------------------------------------------------------------------

PROBES = {
    "claude": ("claude", "--version"),
    "agy": ("agy", "--version"),
    "codex": ("codex", "--version"),
    "omniroute": ("omniroute", "--version"),
    "herdr": ("herdr-core", "--version"),
    "rclone": ("rclone", "--version"),
    "docker": ("docker", "--version"),
    "service:docker": ("systemctl", "is-active", "docker"),
}
# name -> (probe, skill path, permission modes)
HARNESS_PROBES = {"Claude Code": ("claude", "~/.claude/skills"), "agy": ("agy", "unknown"),
                  "Codex": ("codex", "unknown")}
# name -> (probe, aliases, role)
TOOL_PROBES = {"OmniRoute": ("omniroute", "-", "model routing"),
               "Herdr": ("herdr", "herdr-core", "agent terminals"),
               "rclone": ("rclone", "-", "Drive transfer"),
               "Docker": ("docker", "-", "containers")}
# name -> (path under home, harness)
CONFIG_FILES = {"CLAUDE.md": (".claude/CLAUDE.md", "Claude Code"),
                "claude-settings": (".claude/settings.json", "Claude Code"),
                "SHARED.md": ("agent-skills/global-rules/SHARED.md", "all"),
                "codex-rules": (".codex/AGENTS.md", "Codex"),
                "gemini-rules": (".gemini/GEMINI.md", "agy")}
SKILL_DIR = ".claude/skills"    # listed one level deep, never walked
SEEDED_TOOLS = ("OmniRoute", "Herdr")
SEED_ACTOR = "workflow-profile:seed"
SEED_REASON = "confirmed local tool (PLAN rev 7, One global workflow profile)"
SEED_CONSTRAINTS = (("privileged_commands", "user-run only"),
                    ("metered_spend", "approval required"),
                    ("external_sends", "approval required"),
                    ("live_changes", "approval required"))

# --- what may leave the host -----------------------------------------------------------------

ALLOWED_HARNESSES = frozenset(HARNESS_PROBES)
ALLOWED_TOOLS = frozenset(TOOL_PROBES)
ALLOWED_SKILLS = frozenset("""
    agent-browser brainstorming context7-cli dispatching-parallel-agents executing-plans find-skills
    finishing-a-development-branch handoff receiving-code-review skill-creator systematic-debugging
    test-driven-development using-git-worktrees verification-before-completion writing-plans
""".split())
OS_VALUES = {
    "os_family": {"linux", "darwin", "windows"},
    "arch": {"x86_64", "aarch64", "arm64"},
    "cpu_class": {"1-2 cores", "3-4 cores", "5-8 cores", "9+ cores"},
    "memory_class": {"<8 GiB", "8-16 GiB", "16-32 GiB", ">=32 GiB"},
    "shell": {"bash", "zsh", "fish"},
    "docker_service": {"active", "inactive"},
    "disk": {"hdd", "ssd"},
}
CONSTRAINT_VALUES = {"privileged_commands": {"user-run only"},
                     "metered_spend": {"approval required", "none"},
                     "external_sends": {"approval required"},
                     "live_changes": {"approval required"}}
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+-]{0,39}")
_VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){1,2}")       # two or three parts, so never an IPv4
_SECRETISH = re.compile(r"(?i)sk-[a-z0-9]{8}|gh[opsu]_|github_pat_|xox[abp]-|akia[0-9a-z]{12}"
                        r"|(?=[a-z_-]*\d)[a-z0-9_-]{20}")


class ProfileError(ValueError):
    """The profile cannot be read reliably, so it is neither rewritten nor exported."""


@dataclass(frozen=True)
class Probe:
    status: str             # ok | missing | timeout | failed | unexpected
    version: str = ""       # parsed version or service state; raw output is never kept


@dataclass(frozen=True)
class Issue:
    state: str              # invalid | stale | unknown
    section: str
    key: str
    reason: str


@dataclass
class Section:
    reviewed_on: str = ""
    header: list = field(default_factory=list)
    rows: list = field(default_factory=list)


@dataclass
class Profile:
    owner: str = ""
    sections: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)


def run_probe(name, *, run=subprocess.run, which=shutil.which):
    argv = PROBES[name]
    # cron's PATH may not hold ~/.local/bin
    binary = which(argv[0]) or which(str(Path.home() / ".local/bin" / argv[0]))
    if not binary:
        return Probe("missing")
    try:
        done = run([binary, *argv[1:]], capture_output=True, text=True, timeout=PROBE_TIMEOUT,
                   stdin=subprocess.DEVNULL, cwd="/")
    except subprocess.TimeoutExpired:
        return Probe("timeout")
    except (OSError, UnicodeError):
        return Probe("failed")
    if name.startswith("service:"):     # is-active exits non-zero for a stopped service
        state = done.stdout.strip()
        return Probe("ok", state) if state in ("active", "inactive") else Probe("unexpected")
    if done.returncode:
        return Probe("failed")
    found = re.search(r"\d+\.\d+(\.\d+)?", done.stdout[:500])
    return Probe("ok", found.group()) if found else Probe("unexpected")


def host_facts():
    """Coarse labels only: no hostname, kernel build or exact sizes."""
    cpus = os.cpu_count() or 0
    facts = {"os_family": platform.system().lower(), "arch": platform.machine().lower(),
             "cpu_class": ("unknown: unreadable" if not cpus else "1-2 cores" if cpus <= 2 else
                           "3-4 cores" if cpus <= 4 else "5-8 cores" if cpus <= 8 else "9+ cores"),
             "shell": Path(os.environ.get("SHELL", "")).name or "unknown: unset"}
    try:
        gib = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
        facts["memory_class"] = ("<8 GiB" if gib < 7.5 else "8-16 GiB" if gib < 17 else
                                 "16-32 GiB" if gib < 31 else ">=32 GiB")
    except (ValueError, OSError):
        facts["memory_class"] = "unknown: unreadable"
    return facts


def profile_path(data_dir=None, *, drive_root=None, env=None):
    """The profile inside the configured runtime data directory (argument or `ITV_DATA_DIR`)."""
    data_dir = data_dir or (os.environ if env is None else env).get("ITV_DATA_DIR")
    if not data_dir:
        raise ValueError("no runtime data directory configured (ITV_DATA_DIR)")
    target = Path(data_dir).expanduser().resolve()
    for root in (REPO_ROOT, drive_root):
        if root and target.is_relative_to(Path(root).expanduser().resolve()):
            raise ValueError("the workflow profile must stay outside the repo and Drive")
    return target / FILENAME


# --- the Markdown form -----------------------------------------------------------------------

def _cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]


def _line(values):
    clean = (" ".join(str(v).split()).replace("\\", "/").replace("|", "\\|") for v in values)
    return "| " + " | ".join(clean) + " |"


def parse_profile(text):
    """Read the fixed format. Anything else is recorded in `issues`, never guessed at."""
    profile, name, section, owners = Profile(), "", None, 0

    def bad(reason, key=""):
        profile.issues.append(Issue("invalid", name, key, reason))

    for line in text.splitlines():
        line = line.strip()
        if not line or line == "# Workflow profile":
            continue
        if line.startswith("## "):
            name = line[3:].strip()
            if name not in SECTIONS:
                bad("unknown heading")
            if name in profile.sections:
                bad("duplicate heading")
            section = Section()
            if name in SECTIONS:
                profile.sections.setdefault(name, section)
        elif section is None and line.startswith("Owner:"):
            owners += 1
            profile.owner = line[6:].strip()
        elif section is not None and line.startswith("Reviewed on:"):
            if section.reviewed_on:
                bad("duplicate Reviewed on")
            section.reviewed_on = line[12:].strip()
        elif section is not None and line.startswith("|") and line.endswith("|"):
            if name not in SECTIONS:
                continue
            cells = _cells(line)
            if not section.header:
                section.header = cells
                if cells != COLUMNS[name]:
                    bad("wrong columns")
            elif all(cell and not cell.strip("-:") for cell in cells) and not section.rows:
                continue
            elif len(cells) != len(COLUMNS[name]):
                bad("wrong number of cells")
            else:
                section.rows.append(dict(zip(COLUMNS[name], cells)))
        else:
            bad("unexpected line")
    name = ""
    if owners > 1:
        bad("duplicate owner")
    if not profile.owner:
        bad("missing owner")
    for name in SECTIONS:
        if name not in profile.sections:
            bad("missing heading")
    return profile


def _render(profile):
    out = ["# Workflow profile", f"Owner: {profile.owner}", ""]
    for name in SECTIONS:
        section, columns = profile.sections[name], COLUMNS[name]
        out += [f"## {name}", f"Reviewed on: {section.reviewed_on}", "", _line(columns),
                "|" + "---|" * len(columns)]
        out += [_line(row[c] for c in columns) for row in section.rows]
        out.append("")
    return "\n".join(out)


def _day(text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _today(now):
    if now.tzinfo is None:
        raise ValueError("`now` needs a timezone")
    return now.astimezone(LOCAL_ZONE).date()


def _validate(profile, today):
    issues = list(profile.issues)

    def bad(name, key, reason):
        issues.append(Issue("invalid", name, key, reason))

    for name, section in profile.sections.items():
        reviewed = _day(section.reviewed_on)
        if not section.reviewed_on:
            bad(name, "", "missing Reviewed on")
        elif not reviewed or reviewed > today:
            bad(name, "", "bad Reviewed on")
        if not section.header:
            bad(name, "", "missing table header")
        if name == LIFECYCLE:       # rendered from the registry; same-named entities are legal
            continue
        seen = set()
        for row in section.rows:
            key = row[COLUMNS[name][0]]
            names = {normalize_name(key)}
            if name == TOOLS:
                names |= {normalize_name(a) for a in row["Aliases"].split(",")} - {"", "-"}
            if not normalize_name(key):
                bad(name, key, "empty key")
            elif names & seen:
                bad(name, key, "duplicate key")
            seen |= names
            checked = _day(row["Checked"])
            if not checked or checked > today:
                bad(name, key, "bad Checked")
    return issues


def _old(text, today):
    return (today - date.fromisoformat(text)).days > MAX_AGE_DAYS


def _load(text, today):
    profile = parse_profile(text)
    issues = _validate(profile, today)
    if issues:
        raise ProfileError("; ".join(f"{i.section or 'profile'}: {i.reason}" for i in issues[:5]))
    return profile


# --- live facts ------------------------------------------------------------------------------

def _digest(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    except OSError:
        return "unknown: unreadable"


def _installed_rules(home):
    """{name: row cells} for the approved config files and the global skill names."""
    found = {}
    for name, (relative, harness) in CONFIG_FILES.items():
        path = home / relative
        if path.is_file():
            found[name] = {"Name": name, "Kind": "rules", "Path": f"~/{relative}",
                           "Harnesses": harness, "Version": _digest(path)}
    skills = home / SKILL_DIR
    for path in sorted(skills.iterdir()) if skills.is_dir() else ():
        if (path / "SKILL.md").is_file():
            found[path.name] = {"Name": path.name, "Kind": "skill",
                                "Path": f"~/{SKILL_DIR}/{path.name}", "Harnesses": "Claude Code",
                                "Version": "-"}
    return found


def _probed(probe):
    """(section, key column, name, value column, Probe) for every probed row."""
    for name, (probe_name, _) in HARNESS_PROBES.items():
        yield HARNESSES, "Name", name, "Version", probe(probe_name)
    for name, (probe_name, _, _) in TOOL_PROBES.items():
        yield TOOLS, "Name", name, "Version", probe(probe_name)
    yield OS_SERVER, "Key", "docker_service", "Value", probe("service:docker")


def _value(result):
    return result.version if result.status == "ok" else f"unknown: {result.status}"


def _aliases(text):
    return {normalize_name(a) for a in text.split(",")} - {"", "-"}


def _row_keys(row, column):
    keys = {normalize_name(row[column])}
    if "Aliases" in row:
        keys |= _aliases(row["Aliases"])
    return keys


def _row(section, column, key, aliases=""):
    target = normalize_name(key)
    exact = next((r for r in section.rows if normalize_name(r[column]) == target), None)
    if exact is not None:
        return exact
    wanted = {target} | _aliases(aliases)
    return next((r for r in section.rows if _row_keys(r, column) & wanted), None)


def _upsert(section, name, column, key, new, update):
    """Add `new` (completed with `update`) or apply `update`, leaving hand-written cells alone."""
    aliases = new.get("Aliases", "") if name == TOOLS else ""
    row = _row(section, column, key, aliases=aliases)
    if row is None:
        row = dict.fromkeys(COLUMNS[name], "-") | {column: key} | new
        section.rows.append(row)
    else:
        row[column] = key
    row.update(update)


def seed_adopted(registry, *, now):
    """Record the confirmed local tools as Adopted, once. Any earlier decision stands."""
    with registry.transaction() as conn:
        for name in SEEDED_TOOLS:
            entity_id = registry.upsert_entity(PointerCandidate(name=name), source=SEED_ACTOR).id
            if not conn.execute("SELECT 1 FROM entity_event WHERE entity_id = ?",
                                (entity_id,)).fetchone():
                registry.set_lifecycle(entity_id, Lifecycle.ADOPTED, actor=SEED_ACTOR,
                                       reason=SEED_REASON, at=now)


def _redact(text):
    return " ".join("[redacted]" if _SECRETISH.search(word) else word for word in text.split())


def _lifecycle_rows(registry):
    rows = []
    for event in registry.lifecycle_view():
        local = _today(datetime.fromisoformat(event["at"].replace("Z", "+00:00")))
        rows.append({"Name": _redact(event["display_name"]), "Status": event["lifecycle"],
                     "Scope": event["scope"], "Date": local.isoformat(),
                     "Reason": _redact(event["reason"])[:120], "Actor": event["actor"]})
    # Compare and write the same form that reading back the file gives.
    return [dict(zip(COLUMNS[LIFECYCLE], _cells(_line(r.values())))) for r in rows]


def refresh_profile(path, registry, *, now, probe=run_probe, home=None, host=host_facts):
    """Rewrite probed facts and the lifecycle view, creating the profile from the template.

    Hand-written rows, cells and `Reviewed on` dates are kept. An invalid profile raises and is
    left untouched.
    """
    path, home, today = Path(path), Path.home() if home is None else Path(home), _today(now)
    stamp = today.isoformat()
    created = not path.exists()
    if created:
        text = TEMPLATE.read_text().replace("YYYY-MM-DD", stamp)
    else:
        text = path.read_text()
    profile = _load(text, today)
    sections = profile.sections

    for name, column, key, value_column, result in _probed(probe):
        update = {value_column: _value(result), "Checked": stamp}
        new = {"Source": "probe"}
        if name == HARNESSES:
            new |= {"Skill paths": HARNESS_PROBES[key][1], "Permission modes": "unknown"}
        elif name == TOOLS:
            new |= {"Aliases": TOOL_PROBES[key][1], "Role": TOOL_PROBES[key][2]}
            update["State"] = "active" if result.status == "ok" else "unknown"
        _upsert(sections[name], name, column, key, new, update)

    for key, value in host().items():
        _upsert(sections[OS_SERVER], OS_SERVER, "Key", key, {"Source": "host"},
                {"Value": value, "Checked": stamp})

    installed = _installed_rules(home)
    installed_norm = {normalize_name(k) for k in installed}
    rules = sections[RULES]
    rules.rows = [r for r in rules.rows
                  if r["Source"] != "config" or normalize_name(r["Name"]) in installed_norm]
    for key, cells in installed.items():
        _upsert(rules, RULES, "Name", key, {"State": "enabled", "Owner": profile.owner,
                                           "Source": "config"}, cells | {"Checked": stamp})

    if created:
        for key, value in SEED_CONSTRAINTS:
            _upsert(sections[CONSTRAINTS], CONSTRAINTS, "Key", key,
                    {"Source": "PLAN rev 7 and global rules"}, {"Value": value, "Checked": stamp})

    seed_adopted(registry, now=now)
    sections[LIFECYCLE].rows = _lifecycle_rows(registry)
    sections[LIFECYCLE].reviewed_on = stamp

    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".profile-")    # mode 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(_render(profile))
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def check_profile(text, *, now, probe=None, home=None, registry=None, host=host_facts):
    """Every invalid, stale or unknown fact. Without `probe` only the file itself is judged; with
    it the fixed checks and approved config paths are compared too; `registry` checks the view."""
    today = _today(now)
    profile = parse_profile(text)
    issues = _validate(profile, today)
    if issues:
        return issues

    def add(state, section, key, reason):
        issue = Issue(state, section, key, reason)
        if issue not in issues:
            issues.append(issue)

    live_by_row = {}
    if probe:
        for name, column, key, _, result in _probed(probe):
            aliases = TOOL_PROBES[key][1] if name == TOOLS else ""
            row = _row(profile.sections[name], column, key, aliases=aliases)
            if row is None:
                add("unknown", name, key, "not recorded")
            else:
                live_by_row[id(row)] = result
    for name, section in profile.sections.items():
        if _old(section.reviewed_on, today):
            add("stale", name, "", "reviewed more than 30 days ago")
        if name == LIFECYCLE:
            continue
        for row in section.rows:
            key = row[COLUMNS[name][0]]
            if _old(row["Checked"], today):
                add("stale", name, key, "older than 30 days")
            recorded = row["Value" if "Value" in row else "Version"]
            result = live_by_row.get(id(row))
            if result and result.status != "ok":
                add("unknown", name, key, result.status)
            elif result and recorded != result.version:
                add("stale", name, key,
                    f"version drift: recorded {recorded}, found {result.version}")
            elif not result and recorded.startswith("unknown"):
                add("unknown", name, key, recorded.partition(": ")[2] or "not recorded")

    if probe:
        for key, value in host().items():
            row = _row(profile.sections[OS_SERVER], "Key", key)
            if not row or row["Value"] != value:
                add("stale", OS_SERVER, key, "config drift" if row else "not recorded")
        installed = _installed_rules(Path.home() if home is None else Path(home))
        all_rules = {normalize_name(r["Name"]): r for r in profile.sections[RULES].rows}
        installed_norm = {normalize_name(k) for k in installed}
        for key, item in installed.items():
            row = all_rules.get(normalize_name(key))
            if row is None:
                add("stale", RULES, key, "installed but not recorded")
            elif row["Version"] != item["Version"]:
                add("stale", RULES, key, "config drift")
        for row in profile.sections[RULES].rows:
            if row["Source"] == "config" and normalize_name(row["Name"]) not in installed_norm:
                add("stale", RULES, row["Name"], "recorded but not installed")
    if registry and profile.sections[LIFECYCLE].rows != _lifecycle_rows(registry):
        add("stale", LIFECYCLE, "", "differs from registry")
    return issues


# --- outbound bundle -------------------------------------------------------------------------

def _shareable(text, allowed, forbidden):
    return bool(text in allowed and _NAME.fullmatch(text) and not _SECRETISH.search(text)
                and not any(f.lower() in text.lower() for f in forbidden if len(f) >= 3))


def build_bundle(text, *, now, harnesses=ALLOWED_HARNESSES, tools=ALLOWED_TOOLS,
                 skills=ALLOWED_SKILLS, forbidden=None):
    """The outbound workflow bundle as JSON bytes, assembled field by field from allowlists.

    Only allowlisted names, two- or three-part versions and enumerated values can appear; paths,
    sources, owners, roles, lifecycle and reasons never do. `forbidden` (default: this hostname and
    home path) blocks a name even if allowlisted. Stale OS and constraint facts and skills are left
    out; stale or unreadable harness and tool versions are marked `verified: false`.
    """
    today = _today(now)
    sections = _load(text, today).sections
    if forbidden is None:
        forbidden = (socket.gethostname(), str(Path.home()))

    def software(section, allowed):
        out = []
        for row in sections[section].rows:
            if (row.get("State", "active") not in ("active", "unknown")
                    or row["Version"] == "unknown: missing"
                    or not _shareable(row["Name"], allowed, forbidden)):
                continue
            entry = {"name": row["Name"], "verified": False}
            if _VERSION.fullmatch(row["Version"]):
                entry |= {"version": row["Version"], "verified": not _old(row["Checked"], today)}
            out.append(entry)
        return out

    def facts(section, values):
        return {r["Key"]: r["Value"] for r in sections[section].rows
                if r["Value"] in values.get(r["Key"], ()) and not _old(r["Checked"], today)}

    bundle = {
        "schema": 1,
        "harnesses": software(HARNESSES, harnesses),
        "os": facts(OS_SERVER, OS_VALUES),
        "tools": software(TOOLS, tools),
        "skills": sorted(r["Name"] for r in sections[RULES].rows
                         if r["Kind"] == "skill" and r["State"] == "enabled"
                         and not _old(r["Checked"], today)
                         and _shareable(r["Name"], skills, forbidden)),
        "constraints": facts(CONSTRAINTS, CONSTRAINT_VALUES),
    }
    return json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode()
