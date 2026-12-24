"""Parse one exported report (PLAN rev 7 § Drive intake steps 4-5; AC-19, AC-20).

    report = parse(doc_name, text)    # pure: no I/O, never raises on report content

The text is untrusted. It is split on "\\n" only, so no other separator inside a one-line field can
forge a line. A block that cannot be read becomes a Gap and its siblings still parse.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from itv.records import Gap, ParsedEntry, utc_iso

_ZONE = ZoneInfo("Asia/Jerusalem")
_NAME = re.compile(r"ITV (?:saved|watchlist|backfill) ([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2})"
                   r"(?:\.(?:txt|md))?")
_NUMBERED = re.compile(r"([0-9]{1,4})\. (.*)")
_KEY = re.compile(r"([A-Z][A-Za-z0-9 _-]{0,30}):(?: (.*))?")
_EMPTY_RUN = re.compile(r"No new (?:(?:saved|creator|watchlist) )?posts\b")
_FIELDS = {"Link": "url", "Creator": "creator", "Media Type": "media_type", "Category": "category",
           "Scope": "scope", "Summary": "summary", "On-Screen Details": "details",
           "Posted At": "posted_at", "Caption": "caption", "Relevance": "relevance"}
# Free text that may run over several lines. The others are one line each.
_MULTILINE = frozenset({"category", "scope", "summary", "details"})
_PROSE = frozenset({"summary", "details"})


@dataclass(frozen=True)
class Report:
    entries: tuple = ()          # ParsedEntry, in document order
    gaps: tuple = ()             # Gap; locator "header" is one the producer wrote itself
    observed_at: str | None = None    # UTC, from the Doc name; None if the name holds no time
    empty_run: bool = False      # a heartbeat: the producer says it found nothing new
    extras: tuple = ()           # (ordinal, key, value) of unknown `Key:` lines


@dataclass
class _Block:
    ordinal: int | None
    locator: str
    title: str = ""
    values: dict = field(default_factory=dict)     # attribute -> its pieces, joined at the end
    extras: list = field(default_factory=list)
    open: str = ""               # the multiline value that further lines continue
    blanks: int = 0
    stray: str = ""              # first line that belongs to no field


def _observed_at(name):
    match = _NAME.fullmatch(name.strip())
    if not match:
        return None
    try:
        local = datetime.strptime(match[1], "%Y-%m-%d %H:%M")
        # The repeated autumn hour reads as its first occurrence (fold=0).
        return utc_iso(local.replace(tzinfo=_ZONE))
    except (ValueError, OverflowError):
        return None


def _starts_entry(lines, index, ordinal, block):
    """Is the numbered line a new entry, rather than a list inside a multiline field?"""
    if block is None:
        return True
    following = next((lines[i] for i in range(index + 1, len(lines)) if lines[i].strip()), "")
    key = _KEY.fullmatch(following)
    if key and key[1] in _FIELDS:
        return True
    return (block.ordinal is not None and ordinal == block.ordinal + 1
            and not lines[index - 1].strip())


def parse(name, text):
    """Read the report called `name`; see the module docstring."""
    lines = [line.removesuffix("\r") for line in text.lstrip("\ufeff").split("\n")]
    observed_at = _observed_at(name)
    gaps = [] if observed_at else [Gap("the Doc name holds no time", "name", name[:200])]
    blocks, block, heartbeat, last = [], None, False, 0     # last: the newest entry number

    def headless():
        blocks.append(_Block(None, f"after #{last}"))
        return blocks[-1]

    for index, line in enumerate(lines):
        numbered = _NUMBERED.fullmatch(line)
        if numbered and _starts_entry(lines, index, int(numbered[1]), block):
            block = _Block(int(numbered[1]), f"#{int(numbered[1])}", numbered[2].strip(" \t"))
            blocks.append(block)
            last = block.ordinal
            continue
        key = _KEY.fullmatch(line)
        if key and key[1] == "Gap":
            gaps.append(Gap((key[2] or "").strip(" \t") or "unexplained gap", "header"))
            continue
        if block is None:
            if key and key[1] == "Link":       # an entry whose title line is unreadable
                block = headless()
            else:
                heartbeat = heartbeat or bool(_EMPTY_RUN.match(line))
                continue
        if key:
            attr = _FIELDS.get(key[1])
            value = (key[2] or "").strip(" \t")
            if attr is None:
                block.extras.append((key[1], value))
                if block.open in _PROSE:       # perhaps "Tool: what it does" in a list: keep both
                    block.values[block.open].append("\n" * (block.blanks + 1) + line)
                    block.blanks = 0
                continue
            if attr == "url" and attr in block.values:    # the next entry lost its title line
                block = headless()
            if attr in block.values:
                block.stray = block.stray or line
                block.open = ""
                continue
            block.values[attr] = [value]
            block.open, block.blanks = attr if attr in _MULTILINE else "", 0
        elif not line.strip():
            block.blanks += 1
        elif block.open:
            block.values[block.open].append("\n" * (block.blanks + 1) + line)
            block.blanks = 0
        else:
            block.stray = block.stray or line

    entries, extras = [], []
    for block in blocks:
        entry = ParsedEntry(title=block.title, ordinal=block.ordinal or 0,
                            **{"url": "", **{k: "".join(v) for k, v in block.values.items()}})
        post = entry.key
        if block.ordinal is None or post is None or post.platform != "instagram":
            reason = ("an entry without a numbered title" if block.ordinal is None
                      else "no readable post link")
            gaps.append(Gap(reason, block.locator, (block.title or entry.url)[:200]))
            continue
        entries.append(entry)
        extras += [(entry.ordinal, key, value) for key, value in block.extras]
        if block.stray:
            gaps.append(Gap("a line of the entry was not read", block.locator, block.stray[:200]))

    empty_run = not blocks and heartbeat
    if not blocks and not heartbeat:
        gaps.append(Gap("no entries and no empty-run note", "doc"))
    return Report(tuple(entries), tuple(gaps), observed_at, empty_run, tuple(extras))
