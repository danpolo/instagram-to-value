"""A YouTube video's captions and channel, read by yt-dlp: no login, no cookies, no video download.

    read(video_id) -> {"video_id", "title", "channel", "channel_id", "handle", "channel_url",
                       "description", "text", "reason"}

`text` is empty when there is nothing to read, and `reason` says why; that answer is final. A
failure that may pass (a block, the network, no yt-dlp) raises Failed. Everything read here is
untrusted text for the caller. Only `itv.routes` calls this, so every read is charged first.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from itv.records import PostKey

TIMEOUT_S = 120
_ID = re.compile(r"[A-Za-z0-9_-]{11}")
# English first (a person's captions replace the automatic ones there), then the spoken language.
_LANGUAGES = "en,.*-orig"
_GONE = re.compile(r"private video|video unavailable|has been removed|members[- ]only"
                   r"|confirm your age|account .*terminated|not available in your country", re.I)
_BLOCKED = re.compile(r"not a bot|HTTP Error (?:403|429)|too many requests", re.I)


class Failed(Exception):
    """str() is a short reason code: blocked, timeout, no_ytdlp, bad_id, failed."""


def _binary():
    # cron's PATH may not hold ~/.local/bin
    return shutil.which("yt-dlp") or str(Path.home() / ".local/bin/yt-dlp")


def _spoken(path):
    """The words of one json3 caption file."""
    try:
        events = json.loads(path.read_text("utf-8"))["events"]
        return " ".join("".join(s.get("utf8", "") for s in e.get("segs", ()))
                        for e in events).split()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _encodable(text):
    """JSON can spell half a character, which nothing later could encode."""
    return text.encode("utf-8", "replace").decode()


def read(video_id, *, run=subprocess.run, binary=None, timeout=TIMEOUT_S):
    if not _ID.fullmatch(video_id):
        raise Failed("bad_id")
    with tempfile.TemporaryDirectory(prefix="itv-video-") as folder:
        argv = [binary or _binary(), "--ignore-config", "--skip-download", "--no-playlist",
                "--write-info-json", "--write-subs", "--write-auto-subs", "--sub-langs",
                _LANGUAGES, "--sub-format", "json3", "-o", "%(id)s",
                PostKey("youtube", video_id).canonical_url]
        try:
            done = run(argv, cwd=folder, capture_output=True, text=True, errors="replace",
                       timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Failed("timeout") from None
        except OSError:
            raise Failed("no_ytdlp") from None

        try:
            info = json.loads((Path(folder) / f"{video_id}.info.json").read_text("utf-8"))
        except (OSError, ValueError):
            info = {}
        captions = {p.name.split(".")[-2]: p for p in Path(folder).glob(f"{video_id}.*.json3")}
        order = sorted(captions, key=lambda name: (name != "en", name != "en-orig", name))
        words = next((found for name in order if (found := _spoken(captions[name]))), [])

    reason = ""
    if not words:
        if _GONE.search(done.stderr or ""):
            reason = "unavailable"
        elif done.returncode:
            raise Failed("blocked" if _BLOCKED.search(done.stderr or "") else "failed")
        else:
            reason = "no captions"
    field = lambda name: _encodable(str(info.get(name) or ""))      # noqa: E731
    return {"video_id": video_id, "title": field("title"), "channel": field("channel"),
            "channel_id": field("channel_id"), "handle": field("uploader_id"),
            "channel_url": field("channel_url"), "description": field("description"),
            "text": _encodable(" ".join(words)), "reason": reason}
