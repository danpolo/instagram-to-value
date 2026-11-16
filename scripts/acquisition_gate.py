#!/usr/bin/env python3
"""Live DATA-003 acquisition gate (ADR 0003): run the candidate chain on every corpus Reel.

    python3 scripts/acquisition_gate.py

Runs the installed yt-dlp, then gallery-dl, on every Reel in docs/acquisition-corpus.json with no
Instagram account, cookie, login or payment: neither tool is given a credential option, each runs
with a scrubbed environment and an empty HOME (so no saved session, config file, netrc or proxy
setting is picked up), and requests are --spacing seconds apart. Every argv goes through
itv.acquisition_gate.credential_use before it runs. Nothing else is tried: a Reel that both tools
fail on stays failed.

Writes results.json and results.md to --out (default out/acquisition-gate/<UTC time>/, with each
tool's raw output and downloaded media beside them). Exit 0 only if itv.acquisition_gate accepts
every Reel; 1 if it rejects the chain; 2 if the run could not start (corpus unreadable, empty or
duplicated; tool not installed), in which case nothing was requested.

This makes real requests to Instagram from this machine's IP. Run it deliberately.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
from itv.acquisition_gate import (  # noqa: E402
    CorpusError, credential_use, evaluate_corpus, load_corpus, missing_artifacts)

DEFAULT_CORPUS = REPO_ROOT / "docs" / "acquisition-corpus.json"
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def _iso(epoch):
    if isinstance(epoch, (int, float)):
        return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def parse_ytdlp_info(info):
    """Artifacts from yt-dlp's <id>.info.json. `channel` is the handle; uploader_id is often
    the numeric account id (see worker.resolve_creator_username)."""
    return {"reel_id": info.get("id"),
            "creator_id": info.get("channel") or info.get("uploader_id") or info.get("uploader"),
            "caption": info.get("description"),
            "published_at": _iso(info.get("timestamp")),
            "duration_s": info.get("duration")}


def parse_gallerydl_meta(meta):
    """Artifacts from the sidecar JSON gallery-dl writes with --write-metadata."""
    published = meta.get("post_date") or meta.get("date")
    return {"reel_id": meta.get("post_shortcode") or meta.get("shortcode"),
            "creator_id": meta.get("username") or meta.get("owner_id"),
            "caption": meta.get("description"),
            "published_at": str(published) if published else None,
            "duration_s": meta.get("video_duration")}


def _ytdlp_argv(exe, url, out_dir):
    return [exe, "--ignore-config", "--no-playlist", "--no-progress", "--write-info-json",
            "-o", f"{out_dir}/%(id)s.%(ext)s", url]


def _gallerydl_argv(exe, url, out_dir):
    return [exe, "--config-ignore", "--write-metadata", "-D", str(out_dir), url]


def build_tools(ytdlp_exe, gallerydl_exe):
    """The candidate chain, in the order it is tried."""
    return [{"name": "yt-dlp", "exe": ytdlp_exe, "argv": _ytdlp_argv,
             "meta_glob": "*.info.json", "parse": parse_ytdlp_info},
            {"name": "gallery-dl", "exe": gallerydl_exe, "argv": _gallerydl_argv,
             "meta_glob": "*.json", "parse": parse_gallerydl_meta}]


def scrubbed_env(home):
    """All a tool sees: PATH to find ffmpeg, and an empty HOME with its config and cache dirs."""
    return {"PATH": os.environ.get("PATH", os.defpath), "LANG": "C.UTF-8", "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"), "XDG_CACHE_HOME": str(home / ".cache"),
            "TMPDIR": str(home)}


def _tail(output):
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return " | ".join(lines[-2:])[-300:]


def probe_duration(ffprobe, media, env):
    if not ffprobe:
        return None
    try:
        done = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(media)],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        return float(done.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def collect_artifacts(tool, attempt_dir, out, ffprobe, env):
    """What the tool actually left in attempt_dir, in the evaluator's shape (None = not reported)."""
    meta = {}
    for path in sorted(attempt_dir.glob(tool["meta_glob"])):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            meta = tool["parse"](data)
            break
    videos = [p for p in attempt_dir.iterdir()
              if p.suffix.lower() in VIDEO_SUFFIXES and p.stat().st_size > 0]
    video = max(videos, key=lambda p: p.stat().st_size, default=None)
    media = None
    if video:
        media = {"path": str(video.relative_to(out)), "bytes": video.stat().st_size,
                 "duration_s": meta.get("duration_s") or probe_duration(ffprobe, video, env)}
    return {"reel_id": meta.get("reel_id"), "creator_id": meta.get("creator_id"),
            "caption": meta.get("caption"), "published_at": meta.get("published_at"),
            "media": media}


def acquire(tool, entry, out, env, timeout, ffprobe=None):
    """One anonymous run of `tool` on one Reel -> an attempt record for the evaluator."""
    attempt_dir = out / entry["id"] / tool["name"]
    attempt_dir.mkdir(parents=True, exist_ok=True)
    argv = tool["argv"](tool["exe"], entry["url"], attempt_dir)
    attempt = {"tool": tool["name"], "argv": argv, "auth": "none", "cost": "free",
               "ok": False, "error": None, "seconds": 0.0, "artifacts": None}
    reason = credential_use(attempt)
    if reason:  # unreachable with the argv built above; stops a later edit reaching Instagram with it
        raise RuntimeError(f"refusing a credentialed attempt: {reason}")
    output, started = "", time.monotonic()
    try:
        done = subprocess.run(argv, env=env, cwd=attempt_dir, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, errors="replace", timeout=timeout)
        output = done.stdout + done.stderr
        attempt["exit_code"] = done.returncode
        attempt["ok"] = done.returncode == 0
        if not attempt["ok"]:
            attempt["error"] = _tail(output) or f"exit code {done.returncode}"
    except subprocess.TimeoutExpired:
        attempt["error"] = f"timed out after {timeout:g}s"
    except OSError as err:
        attempt["error"] = f"could not run {argv[0]}: {err}"
    attempt["seconds"] = round(time.monotonic() - started, 1)
    (out / entry["id"] / f"{tool['name']}.log").write_text(output, encoding="utf-8")
    if attempt["ok"]:
        artifacts = collect_artifacts(tool, attempt_dir, out, ffprobe, env)
        if artifacts["reel_id"] and artifacts["reel_id"] != entry["id"]:
            attempt["error"] = f"tool returned Reel {artifacts['reel_id']!r}, not {entry['id']!r}"
            artifacts["reel_id"] = None
        elif not artifacts["media"]:
            attempt["error"] = "exit 0 but no video file was written"
        attempt["artifacts"] = artifacts
    return attempt


def run_gate(corpus, tools, out, env, *, spacing, timeout, ffprobe=None,
             sleep=time.sleep, save=lambda results: None):
    """Every tool on every Reel, `spacing` seconds between requests -> {id: result}."""
    results, first = {}, True
    for entry in corpus:
        attempts = []
        for tool in tools:
            if not first:
                sleep(spacing)
            first = False
            print(f"[gate] {entry['id']} {tool['name']}", file=sys.stderr, flush=True)
            attempts.append(acquire(tool, entry, out, env, timeout, ffprobe))
        results[entry["id"]] = {"item": entry["id"], "url": entry["url"], "note": entry["note"],
                                "attempts": attempts}
        save(results)
    return results


def build_record(meta, results, report):
    gate = None
    if report is not None:
        gate = {"passed": report.passed, "reasons": report.reasons, "unexpected": report.unexpected,
                "verdicts": [{"item": v.item, "accepted": v.accepted, "problems": list(v.problems)}
                             for v in report.verdicts]}
    return {**meta, "results": results, "gate": gate}


def _md(text):
    return " ".join(str(text).split()).replace("|", "/")[:200]


def _cell(attempt):
    if attempt is None:
        return "not run"
    if not attempt["ok"]:
        return _md(f"FAIL {attempt['seconds']:g}s: {attempt['error']}")
    artifacts = attempt["artifacts"] or {}
    media = artifacts.get("media") or {}
    detail = f"creator {artifacts.get('creator_id') or '-'}"
    if media:
        detail += f", {media['bytes'] / 1e6:.1f} MB, {media.get('duration_s') or 0:.0f}s"
    cell = f"ok {attempt['seconds']:g}s ({detail})"
    gaps = missing_artifacts(artifacts)
    if gaps:
        cell += " MISSING " + ", ".join(gaps)
    if attempt["error"]:
        cell += f" [{attempt['error']}]"
    return _md(cell)


def render_markdown(record):
    gate, names = record["gate"], list(record["tools"])
    accepted = sum(v["accepted"] for v in gate["verdicts"])
    lines = ["# DATA-003 live acquisition results", "",
             f"**Gate: {'PASS' if gate['passed'] else 'FAIL'}**: "
             f"{accepted} of {len(gate['verdicts'])} Reels accepted.", ""]
    lines += [f"- Gate-level problem: {reason}" for reason in gate["reasons"]]
    lines += [f"- Result for an item outside the corpus: {item}" for item in gate["unexpected"]]
    lines += [f"- Started {record['started']}, finished {record['finished']}; repo commit "
              f"{record['commit']}; {record['spacing_s']:g} s between requests; chain "
              + ", ".join(f"{name} {version}" for name, version in record["tools"].items()),
              f"- Command: `{record['command']}`", "",
              "| Reel | Note | " + " | ".join(names) + " | Verdict |",
              "|---|---|" + "---|" * len(names) + "---|"]
    for verdict in gate["verdicts"]:
        result = record["results"].get(verdict["item"], {})
        by_tool = {a["tool"]: a for a in result.get("attempts", [])}
        verdict_cell = "accepted" if verdict["accepted"] else "**REJECTED** " + ", ".join(verdict["problems"])
        lines.append(f"| [{verdict['item']}]({result.get('url', '')}) | {_md(result.get('note', ''))} | "
                     + " | ".join(_cell(by_tool.get(name)) for name in names)
                     + f" | {_md(verdict_cell)} |")
    return "\n".join(lines) + "\n"


def write_outputs(out, record):
    (out / "results.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if record["gate"] is not None:
        (out / "results.md").write_text(render_markdown(record), encoding="utf-8")


def _version(exe, env):
    try:
        done = subprocess.run([exe, "--version"], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=30)
        return (done.stdout.strip().splitlines() or ["unknown"])[0]
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _commit():
    try:
        done = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=10)
        return done.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv=None, *, sleep=time.sleep):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--out", type=Path, help="run directory, must not exist "
                        "(default out/acquisition-gate/<UTC time>)")
    parser.add_argument("--spacing", type=float, default=30.0, help="seconds between requests")
    parser.add_argument("--timeout", type=float, default=240.0, help="seconds allowed per tool run")
    parser.add_argument("--yt-dlp", dest="ytdlp", default="yt-dlp", help="name or path")
    parser.add_argument("--gallery-dl", dest="gallerydl", default="gallery-dl", help="name or path")
    args = parser.parse_args(argv)

    try:
        corpus = load_corpus(args.corpus)
    except CorpusError as err:
        print("[gate] corpus refused, nothing requested:\n  " + "\n  ".join(err.problems), file=sys.stderr)
        return 2
    exes = {"yt-dlp": shutil.which(args.ytdlp), "gallery-dl": shutil.which(args.gallerydl)}
    absent = [name for name, exe in exes.items() if not exe]
    if absent:
        print(f"[gate] not installed or not executable: {', '.join(absent)}; nothing requested "
              "(pass --yt-dlp / --gallery-dl with a path)", file=sys.stderr)
        return 2
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = (args.out or REPO_ROOT / "out" / "acquisition-gate" / stamp).resolve()
    if out.exists():
        print(f"[gate] {out} already exists; nothing requested", file=sys.stderr)
        return 2
    home = out / "home"
    home.mkdir(parents=True)
    env = scrubbed_env(home)
    tools = build_tools(exes["yt-dlp"], exes["gallery-dl"])
    meta = {"started": _now(), "commit": _commit(), "corpus": str(args.corpus),
            "command": " ".join(["python3", "scripts/acquisition_gate.py",
                                 *(sys.argv[1:] if argv is None else argv)]),
            "spacing_s": args.spacing, "timeout_s": args.timeout,
            "tools": {tool["name"]: _version(tool["exe"], env) for tool in tools}, "finished": None}

    results = run_gate(corpus, tools, out, env, spacing=args.spacing, timeout=args.timeout,
                       ffprobe=shutil.which("ffprobe"), sleep=sleep,
                       save=lambda partial: write_outputs(out, build_record(meta, partial, None)))
    meta["finished"] = _now()
    report = evaluate_corpus(corpus, results)
    write_outputs(out, build_record(meta, results, report))
    rejected = [v.item for v in report.verdicts if not v.accepted]
    print(f"[gate] {'PASS' if report.passed else 'FAIL'}: "
          f"{len(report.verdicts) - len(rejected)} of {len(report.verdicts)} Reels accepted"
          + (f"; rejected: {', '.join(rejected)}" if rejected else "")
          + (f"; {', '.join(report.reasons)}" if report.reasons else "")
          + f"\n[gate] results: {out / 'results.md'}", file=sys.stderr)
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
