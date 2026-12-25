"""Typed records shared by every ITV lane, and the exact identity rules behind them.

Nothing here knows the Drive text format: `itv.drive_parser` turns a report into
`ParsedEntry` objects, and everything downstream starts from those. Pure functions, no I/O.
"""
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit


class Stream(StrEnum):
    SAVED = "saved"
    BACKFILL = "backfill"
    WATCHLIST = "watchlist"


class EntityType(StrEnum):
    TOOL = "tool"
    TECHNIQUE = "technique"
    PROMPT_RULE = "prompt_rule"


class Stance(StrEnum):
    SUPPORTS = "supports"
    COUNTERS = "counters"
    CONTEXT = "context"


class Lifecycle(StrEnum):
    """Actual use or an explicit decision; advisory dispositions are a separate thing."""
    UNTRIED = "Untried"
    TRIED = "Tried"
    ADOPTED = "Adopted"
    REJECTED = "Rejected"


def utc_iso(value=None):
    """`value` (aware datetime or ISO-8601 with offset; default now) as 'YYYY-MM-DDTHH:MM:SSZ'.

    One fixed format, so stored timestamps compare correctly as text. Naive times are refused.
    """
    if value is None:
        value = datetime.now(timezone.utc)
    elif isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError(f"timestamp without a timezone: {value}")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- post identity ---------------------------------------------------------------------------

_INSTAGRAM_HOSTS = frozenset({"instagram.com", "www.instagram.com"})
_INSTAGRAM_PATH = re.compile(
    r"^/(?:(?!p/|reel/|reels/|tv/)[A-Za-z0-9._]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)/?$"
)
_YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com"})
_YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_PLATFORMS = ("instagram", "youtube")


@dataclass(frozen=True)
class PostKey:
    """`(platform, external_id)`. The id is case-sensitive and kept exactly as received."""
    platform: str
    external_id: str

    def __post_init__(self):
        if self.platform not in _PLATFORMS or not self.external_id:
            raise ValueError(f"not a post key: {self.platform!r}, {self.external_id!r}")

    @property
    def canonical_url(self):
        if self.platform == "youtube":
            return f"https://www.youtube.com/watch?v={self.external_id}"
        return f"https://www.instagram.com/p/{self.external_id}/"


def _split_web_url(url):
    """urlsplit result for an http(s) URL (the scheme may be omitted), else None."""
    url = (url or "").strip()
    if not url or any(c.isspace() for c in url):
        return None
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or "@" in parts.netloc or "." not in (parts.hostname or ""):
        return None
    return parts


def parse_post_url(url):
    """The PostKey of an Instagram post/reel/tv or YouTube video URL, else None."""
    parts = _split_web_url(url)
    if parts is None:
        return None
    host = parts.hostname
    if host in _INSTAGRAM_HOSTS:
        match = _INSTAGRAM_PATH.match(parts.path)
        return PostKey("instagram", match[1]) if match else None
    video = ""
    if host == "youtu.be":
        video = parts.path.strip("/")
    elif host in _YOUTUBE_HOSTS:
        if parts.path == "/watch":
            video = parse_qs(parts.query).get("v", [""])[0]
        elif parts.path.startswith(("/shorts/", "/live/")):
            video = parts.path.split("/", 2)[2].strip("/")
    return PostKey("youtube", video) if _YOUTUBE_ID.fullmatch(video) else None


# --- entity identity -------------------------------------------------------------------------

_CODE_HOSTS = frozenset({"github.com", "gitlab.com", "codeberg.org", "bitbucket.org"})
_SOCIAL_HOSTS = frozenset({"instagram.com", "youtube.com", "m.youtube.com", "youtu.be"})
# First path segments on a code host that are site pages, not an owner.
_RESERVED_OWNERS = frozenset({"apps", "collections", "features", "marketplace", "orgs", "sponsors",
                              "topics", "trending"})
_TRACKING_PARAMS = frozenset({"ref", "fbclid", "gclid", "igsh", "igshid", "si"})


def is_code_host(url):
    parts = _split_web_url(url)
    return parts is not None and parts.hostname.removeprefix("www.") in _CODE_HOSTS


def identity_key(url):
    """The exact canonical form of a repo or homepage URL, or None if it cannot identify a thing.

    Code hosts give `host/owner/repo` in lower case (GitLab keeps its subgroups); other URLs give
    `host/path` plus any non-tracking query. A bare code host, an owner page or a social post
    names no particular tool.
    """
    parts = _split_web_url(url)
    if parts is None:
        return None
    host = parts.hostname.removeprefix("www.")
    if host in _SOCIAL_HOSTS:
        return None
    path = parts.path.rstrip("/")
    if host in _CODE_HOSTS:
        segments = [s for s in path.lower().split("/") if s]
        if host == "gitlab.com":
            segments = segments[:segments.index("-")] if "-" in segments else segments
        else:
            segments = segments[:2]
        if len(segments) < 2 or segments[0] in _RESERVED_OWNERS:
            return None
        segments[-1] = segments[-1].removesuffix(".git")
        return "/".join([host, *segments])
    query = sorted((k, v) for k, v in parse_qsl(parts.query)
                   if not k.startswith("utm_") and k not in _TRACKING_PARAMS)
    return host + path + ("?" + urlencode(query) if query else "")


def normalize_name(name):
    """Exact-match form of a name: Unicode, case, spacing and surrounding punctuation only."""
    text = " ".join(unicodedata.normalize("NFKC", name or "").casefold().split())
    return text.lstrip(" \"'`“”‘’([{*,:;!?").rstrip(" \"'`“”‘’)]}*,:;!?.")


def squash_name(name):
    """Looser form used only to ask Dan about a possible duplicate, never to merge."""
    return re.sub(r"[\s\-_.]+", "", normalize_name(name))


# --- records ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class ExportDocument:
    """One completely exported report. A failed or partial read never becomes one of these."""
    stream: Stream
    doc_id: str
    modified_time: str
    observed_at: str
    text: str = ""
    content_digest: str = ""   # computed from `text` when empty
    path: str = ""

    def __post_init__(self):
        object.__setattr__(self, "stream", Stream(self.stream))
        object.__setattr__(self, "modified_time", utc_iso(self.modified_time))
        object.__setattr__(self, "observed_at", utc_iso(self.observed_at))
        if not self.content_digest:
            object.__setattr__(self, "content_digest", digest(self.text))
        if not self.doc_id:
            raise ValueError("doc_id is required")


@dataclass(frozen=True)
class ParsedEntry:
    """One numbered report entry. Blank and truncated text is kept as received."""
    url: str
    title: str = ""
    creator: str = ""
    media_type: str = ""
    category: str = ""
    scope: str = ""
    summary: str = ""
    details: str = ""          # "On-Screen Details"
    tab: str = ""              # tab and ordinal are provenance, not content
    ordinal: int = 0
    caption: str = ""          # the full post caption, on one line
    posted_at: str = ""        # producer's clock without a timezone: display only
    relevance: str = ""        # backfill only

    @property
    def key(self):
        """PostKey, or None when the link is not a post (the parser should report a Gap)."""
        return parse_post_url(self.url)

    @property
    def locator(self):
        return f"{self.tab}#{self.ordinal}"

    def payload(self):
        """The content fields; its hash decides whether a sighting is a new evidence revision."""
        key = self.key
        fields = {"url": key.canonical_url if key else self.url, "title": self.title,
                  "creator": self.creator, "media_type": self.media_type, "category": self.category,
                  "scope": self.scope, "summary": self.summary, "details": self.details}
        later = {"caption": self.caption, "posted_at": self.posted_at,
                 "relevance": self.relevance}
        return fields | {name: value for name, value in later.items() if value}


@dataclass(frozen=True)
class PointerCandidate:
    """A named tool, technique or prompt/rule found in a post, before registry matching."""
    name: str
    type: EntityType = EntityType.TOOL
    repo_url: str = ""         # only a verified or explicitly written repo/homepage URL
    homepage_url: str = ""
    snippet: str = ""          # the mention, verbatim
    resolved: bool = True      # False: generic or unverified identity

    def __post_init__(self):
        object.__setattr__(self, "type", EntityType(self.type))
        if not normalize_name(self.name):
            raise ValueError("a pointer needs a name")


@dataclass(frozen=True)
class Claim:
    """A claim as evidence to verify. Which entity and post it hangs on is the caller's choice."""
    text: str
    stance: Stance = Stance.CONTEXT
    metric: str = ""
    conditions: str = ""
    source_url: str = ""       # dated public link; empty when the post snippet is the source
    source_date: str = ""
    verification: str = "unverified"

    def __post_init__(self):
        object.__setattr__(self, "stance", Stance(self.stance))


@dataclass(frozen=True)
class Gap:
    """Something that could not be read or resolved, kept visible."""
    reason: str
    locator: str = ""
    detail: str = ""
