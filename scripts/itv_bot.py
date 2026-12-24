#!/usr/bin/env python3
"""The one ITV Telegram update consumer. Logic lives in itv/telegram_workflow.py; this is the
Bot API adapter, the startup checks and the long-poll loop.

    python3 scripts/itv_bot.py [--db PATH] [--secrets PATH]

DO NOT run it together with the legacy scripts/telegram_bot.py: both use TELEGRAM_BOT_TOKEN and
Telegram hands each update to only one poller. Stop the legacy bot first. Secrets:
TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_ID and, only if the chat is not Dan's private chat,
TELEGRAM_ALLOWED_USER_ID.

Other lanes add their buttons without editing this file:
    itv_bot.main(callbacks={"apr": on_tap, "trial": (on_tap, on_text)})
"""
import argparse
import asyncio
import fcntl
import logging
import sys
from datetime import timedelta
from pathlib import Path

import httpx
from telegram import Bot, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, error

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent), str(_HERE)]
from itv import drive_intake
from itv.registry import Registry
from itv.telegram_workflow import NotSent, build_consumer, queue_message
from secrets_lib import DEFAULT_SECRETS, load_secret

DEFAULT_DB = Path.home() / ".local" / "share" / "instagram-to-value" / "registry.sqlite"
# httpx errors raised before any request byte is written.
_NEVER_LEFT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)

logger = logging.getLogger("itv_bot")


class TelegramApi:
    def __init__(self, bot, chat_id):
        self.bot, self.chat_id = bot, chat_id

    async def get_updates(self, offset, timeout):
        updates = await self.bot.get_updates(offset=offset, timeout=timeout,
                                             allowed_updates=["message", "callback_query"])
        return [update.to_dict() for update in updates]

    async def send(self, text, buttons=(), force_reply=False):
        markup = ForceReply(selective=True) if force_reply else None
        if buttons:
            markup = InlineKeyboardMarkup(
                [[InlineKeyboardButton(label, callback_data=data) for label, data in row]
                 for row in buttons])
        try:
            message = await self.bot.send_message(chat_id=self.chat_id, text=text,
                                                  reply_markup=markup)
        except error.RetryAfter as exc:
            wait = exc.retry_after
            if isinstance(wait, timedelta):
                wait = wait.total_seconds()
            raise NotSent("rate limited", retry_after=wait) from exc
        except (error.BadRequest, error.Forbidden, error.InvalidToken) as exc:
            raise NotSent(type(exc).__name__, retryable=False) from exc
        except error.NetworkError as exc:
            if isinstance(exc.__cause__, _NEVER_LEFT):
                raise NotSent("no connection") from exc
            raise                                   # it may have been delivered
        return message.message_id

    async def answer(self, callback_id, text):
        await self.bot.answer_callback_query(callback_id, text=text[:200])


def acquire_lock(db_path):
    """Held for the life of the process: a second consumer would split Dan's updates."""
    path = Path(f"{db_path}.bot.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise SystemExit(f"[itv_bot] FATAL: another itv_bot holds {path}")
    return handle


async def serve(consumer, bot, chat_id):
    api = TelegramApi(bot, chat_id)
    async with bot:
        consumer.recover()
        while True:
            try:
                await consumer.poll_once(api)
            except error.Conflict:
                raise SystemExit("[itv_bot] FATAL: another process is polling this bot token "
                                 "(is scripts/telegram_bot.py running?)")
            except (error.NetworkError, error.RetryAfter) as exc:
                logger.warning("poll failed, retrying: %s", type(exc).__name__)
                await asyncio.sleep(5)


def _settings(path):
    config = drive_intake.load_config(path)
    return {"manual_link_gap_hours": config.manual_link_gap_hours,
            "backlog_until": config.backlog_until}


def follow_config(consumer, path, *, seen):
    """Read `drive.json` again before each round of replies. A broken, half-written or removed
    file keeps the last good settings and is told to Dan once, until it reads well again."""
    refresh, broken = consumer.refresh, False

    def reread():
        nonlocal seen, broken
        try:
            if seen or path.exists():       # never there at all: the defaults stand
                settings = _settings(path)
                consumer.gap_hours = settings["manual_link_gap_hours"]
                consumer.backlog_until = settings["backlog_until"]
                seen, broken = True, False
        except (OSError, ValueError) as exc:
            if not broken:
                logger.warning("drive.json not read, keeping the last settings: %s",
                               type(exc).__name__)
                queue_message(consumer.registry, f"drive_config:{consumer.clock().isoformat()}",
                              "drive.json could not be read, so the bot keeps its last good "
                              "settings. Check the file; no restart is needed.")
                broken = True
        refresh()

    consumer.refresh = reread


def main(argv=None, *, callbacks=None, youtube_acquire=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--secrets", default=str(DEFAULT_SECRETS))
    args = parser.parse_args(argv)
    logging.basicConfig(format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)     # its INFO lines carry the token

    secrets = {}
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_CHAT_ID"):
        secrets[name] = load_secret(name, args.secrets)
        if not secrets[name]:
            raise SystemExit(f"[itv_bot] FATAL: {name} not set in {args.secrets}")
    chat_id = secrets["TELEGRAM_ALLOWED_CHAT_ID"]

    config_path = Path(args.db).parent / "drive.json"
    found = config_path.exists()
    settings = _settings(config_path) if found else {}      # a broken file stops the start

    lock = acquire_lock(args.db)
    try:
        with Registry(args.db) as registry:
            consumer = build_consumer(
                registry, chat_id=chat_id,
                user_id=load_secret("TELEGRAM_ALLOWED_USER_ID", args.secrets),
                callbacks=callbacks, youtube_acquire=youtube_acquire, **settings)
            follow_config(consumer, config_path, seen=found)
            logger.info("itv_bot polling, db=%s", args.db)
            asyncio.run(serve(consumer, Bot(secrets["TELEGRAM_BOT_TOKEN"]), chat_id))
    except KeyboardInterrupt:
        pass
    finally:
        lock.close()


if __name__ == "__main__":
    main()
