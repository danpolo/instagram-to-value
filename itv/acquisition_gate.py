"""Acquisition corpus gate (I1/I2, ADR 0003, DATA-003).

Pure judgement of recorded per-Reel acquisition results; it runs no tool and makes no
request. A chain passes only if every Reel of a non-empty corpus was acquired with every
required artifact AND no attempt on any Reel used an Instagram account, cookie, login or paid
method. One failure rejects the chain: there is no partial pass and no authenticated fallback.

A result is {"item": id, "attempts": [attempt, ...]}; an attempt is
{"tool", "argv", "auth", "cost", "ok", "error", "seconds", "artifacts"}. "auth" must be
"none" and "cost" "free"; a missing or other value counts as credentialed, so a runner that
forgets to declare them fails closed. `artifacts` is what the tool actually delivered:
reel_id, creator_id, caption, media {path, bytes, duration_s} and, optionally, published_at.
"""
from dataclasses import dataclass, field

# Minimum artifact contract, a candidate pending evidence (AGENT-DATA-REQUEST.md DATA-003 §5):
# canonical Reel id, creator, caption and retrievable media with a duration to transcribe.
# published_at is recorded when a tool reports it but is not required.
REQUIRED_ARTIFACTS = ("reel_id", "creator_id", "caption", "media")

# Option names (leading dashes and any =value stripped) that carry an account, cookie,
# session or login. Short forms are the -u/-p/-l shared by yt-dlp, gallery-dl, instaloader.
_CREDENTIAL_OPTIONS = frozenset({
    "cookies", "cookies-from-browser", "cookie", "username", "password", "twofactor",
    "netrc", "netrc-location", "netrc-cmd", "video-password", "login", "sessionfile",
    "session", "sessionid", "u", "p", "l",
})


@dataclass(frozen=True)
class ItemVerdict:
    item: str
    accepted: bool
    problems: tuple = ()


@dataclass
class GateReport:
    passed: bool
    verdicts: list = field(default_factory=list)   # ItemVerdict per corpus item, corpus order
    reasons: list = field(default_factory=list)    # gate-level problems (empty corpus, duplicates)
    unexpected: list = field(default_factory=list)  # result ids that are not in the corpus


def credential_use(attempt):
    """Why `attempt` is not credentialless and free, or None if it is."""
    if attempt.get("auth") != "none":
        return f"auth={attempt.get('auth')!r}"
    if attempt.get("cost") != "free":
        return f"cost={attempt.get('cost')!r}"
    for token in map(str, attempt.get("argv") or []):
        option = token.split("=", 1)[0]
        if token.startswith("-") and option.lstrip("-").lower() in _CREDENTIAL_OPTIONS:
            return f"option {option}"
    return None


def _present(name, value):
    if name == "caption":  # a Reel may have no caption: "" is a reported caption, None is not
        return isinstance(value, str)
    if name == "media":
        return (isinstance(value, dict) and bool(value.get("path"))
                and (value.get("bytes") or 0) > 0 and (value.get("duration_s") or 0) > 0)
    return bool(value)


def _missing(artifacts):
    artifacts = artifacts or {}
    return [name for name in REQUIRED_ARTIFACTS if not _present(name, artifacts.get(name))]


def _verdict(item, result):
    attempts = (result or {}).get("attempts") or []
    if not attempts:
        return ItemVerdict(item, False, ("no_result",))
    problems = []
    for attempt in attempts:
        reason = credential_use(attempt)
        if reason:
            problems.append(f"credentialed:{attempt.get('tool')}:{reason}")
    gaps = None
    for attempt in attempts:
        if attempt.get("ok"):
            gaps = _missing(attempt.get("artifacts"))
            if not gaps:
                break
    if gaps is None:
        problems.append("no_successful_attempt")
    elif gaps:
        problems += [f"missing:{name}" for name in gaps]
    return ItemVerdict(item, not problems, tuple(problems))


def evaluate_corpus(corpus, results):
    """Gate `results` (item id -> result) against `corpus` (list of {"id", ...})."""
    ids = [entry["id"] for entry in corpus]
    reasons = [] if ids else ["empty_corpus"]
    reasons += [f"duplicate_corpus_id:{i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    verdicts = [_verdict(i, results.get(i)) for i in ids]
    passed = not reasons and all(v.accepted for v in verdicts)
    return GateReport(passed, verdicts, reasons, sorted(set(results) - set(ids)))
