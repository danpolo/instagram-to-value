"""QuotaPulse adapter with protected-reserve scheduling (I8).

Provider choice is QuotaPulse's canonical selection, consumed as-is through
scripts/quota_router.pick_quota: the largest weekly `pace_delta`, where
positive means headroom (DATA-001 in AGENT-DATA-REQUEST.md). Nothing here
re-derives or re-signs a pace; the reserve thresholds below only compare it.

Approved plans and manual Reels outrank watches: they are never deferred for
reserve or stale telemetry and are ordered before every watch job. Optional
background work (watches, and every read-only planner launch) runs only when
telemetry is fresh and the chosen quota keeps a protected reserve for other
projects.
"""
from dataclasses import dataclass, field
from datetime import datetime

from quota_router import _already_reset, pick_quota, windows

APPROVED = "approved"
MANUAL = "manual"
WATCH = "watch"
_PRIORITY = (APPROVED, MANUAL)

# Which top-level key of the /usage payload carries each quota's staleness.
_PROVIDER = {"claude": "claude", "codex": "codex",
             "agy-gemini": "antigravity", "agy-3p": "antigravity"}


@dataclass(frozen=True)
class ReserveConfig:
    """Defaults are implementation choices (docs/ROADMAP.md 04), tunable per call."""
    # Payload older than this (seconds, by `fetched_at`) counts as stale. The
    # bridge caches 60 s and serves last-good up to 600 s; 300 s sits between.
    max_telemetry_age_s: float = 300.0
    # Background work needs at least this many weekly points unused on the chosen quota.
    min_weekly_headroom_pct: float = 25.0
    # ...and a weekly pace_delta at or above this (QuotaPulse sign: >0 = headroom).
    min_pace_delta: float = 0.0
    # ...and a 5-hour window no more spent than this.
    max_five_hour_pct: float = 70.0


@dataclass(frozen=True)
class Job:
    id: str
    kind: str  # APPROVED, MANUAL or WATCH


@dataclass(frozen=True)
class Decision:
    job: Job
    quota: str | None   # None when deferred
    reason: str         # "ok" or why it waits


@dataclass
class Plan:
    run: list = field(default_factory=list)       # Decisions, in run order
    deferred: list = field(default_factory=list)  # Decisions, in run order


def _parse(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def telemetry_state(usage, now, quota, config=ReserveConfig()):
    """'unavailable' (no payload / quota missing), 'stale', or 'fresh' for `quota`."""
    if not isinstance(usage, dict):
        return "unavailable"
    window = windows(usage).get(quota)
    if not isinstance(window, dict):
        return "unavailable"
    provider = _PROVIDER[quota]
    if provider in (usage.get("stale") or {}) or window.get("stale"):
        return "stale"
    if (usage.get(provider) or {}).get("stale"):
        return "stale"
    fetched, current = _parse(usage.get("fetched_at")), _parse(now)
    if fetched is None or current is None:
        return "stale"
    if (current - fetched).total_seconds() > config.max_telemetry_age_s:
        return "stale"
    return "fresh"


def background_verdict(usage, now, quota, config=ReserveConfig()):
    """'ok' or the reason optional background work must wait on `quota`."""
    state = telemetry_state(usage, now, quota, config)
    if state != "fresh":
        return f"telemetry_{state}"
    window = windows(usage)[quota]
    weekly, five = window.get("weekly") or {}, window.get("five_hour") or {}
    if 100 - (weekly.get("pct") or 0) < config.min_weekly_headroom_pct:
        return "protected_reserve"
    if weekly["pace_delta"] < config.min_pace_delta:
        return "behind_pace"
    # A window past its reset is empty, as pick_quota already treats it.
    if (five.get("pct") or 0) > config.max_five_hour_pct and not _already_reset(five.get("resets_at"), now):
        return "five_hour_reserve"
    return "ok"


def _only(usage, quotas):
    """The payload with every other quota removed, so pick_quota cannot choose it."""
    found = windows(usage)
    keep = {name: found.get(name) if name in quotas else None for name in _PROVIDER}
    return {"claude": keep["claude"], "codex": keep["codex"],
            "antigravity": {"model_pools": {"gemini": keep["agy-gemini"], "3p": keep["agy-3p"]}}}


def pick_background(usage, now, quotas, config=ReserveConfig()):
    """Pure: which of `quotas` may pay for optional work: (quota, "ok") or (None, reason)."""
    if not isinstance(usage, dict):
        return None, "telemetry_unavailable"
    canonical = pick_quota(_only(usage, quotas), now)
    if canonical is None:
        return None, "no_quota"
    eligible = {q for q in quotas if pick_quota(_only(usage, {q}), now) == q
                and background_verdict(usage, now, q, config) == "ok"}
    if not eligible:
        return None, background_verdict(usage, now, canonical, config)
    return pick_quota(_only(usage, eligible), now), "ok"


def schedule(jobs, usage, now, config=ReserveConfig()):
    """Pure: order `jobs` (approved and manual before watch, otherwise stable) and decide each.

    Every job needs the canonical pick; with no qualifying quota all wait
    ("no_quota"). Beyond that only watch jobs can be deferred."""
    ordered = sorted(jobs, key=lambda j: j.kind not in _PRIORITY)
    quota = pick_quota(usage, now)
    verdict = None if quota is None else background_verdict(usage, now, quota, config)
    plan = Plan()
    for job in ordered:
        if quota is None:
            plan.deferred.append(Decision(job, None, "no_quota"))
        elif job.kind in _PRIORITY or verdict == "ok":
            plan.run.append(Decision(job, quota, "ok"))
        else:
            plan.deferred.append(Decision(job, None, verdict))
    return plan
