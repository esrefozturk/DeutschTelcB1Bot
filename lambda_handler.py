"""
AWS Lambda entry point for the TELC B1 Telegram bot.

API Gateway POST /webhook delivers every Telegram update.

Key design decisions:
  • A single asyncio event loop and Application instance are created at cold-start
    and reused across all warm invocations (no re-initialization overhead).
  • DynamoDB replaces SQLite for persistent state.
  • polling is NOT used — Telegram pushes updates via webhook.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os

from dotenv import load_dotenv

load_dotenv()  # no-op in Lambda (env vars come from the runtime), safe locally

import httpx
from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest

import coach
import gemini_client
from database_dynamo import DynamoDatabase

# Import stateless handler functions from bot.py.
# bot.py imports `from database import Database` at the top — that is fine:
# it just imports the *class*, no SQLite file is opened until Database() is
# instantiated.  We never call bot.main() here, so no SQLite DB is created.
from bot import (
    cmd_help,
    cmd_next,
    cmd_pause,
    cmd_request_more_quota,
    cmd_start,
    cmd_stats,
    cmd_topic,
    on_callback,
    on_message,
    on_voice,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

# ── One-time cold-start initialization ───────────────────────────────────────

gemini_client.init_gemini(GEMINI_API_KEY)
_db = DynamoDatabase()


async def _build_application() -> Application:
    # Disable connection keep-alive so warm Lambda invocations never reuse a
    # TCP connection that AWS NAT has already silently dropped (→ ConnectTimeout).
    _request = HTTPXRequest(httpx_kwargs={"limits": httpx.Limits(max_connections=5, max_keepalive_connections=0)})
    app = Application.builder().token(TELEGRAM_TOKEN).request(_request).build()
    app.bot_data["db"] = _db

    app.bot_data["coach"] = coach.register(
        app, _db, GEMINI_API_KEY, os.environ.get("ADMIN_CHAT_ID", "")
    )  # first: the first match wins
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("next", cmd_next))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("topic", cmd_topic))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("pause", cmd_pause))
    app.add_handler(CommandHandler("request_more_quota", cmd_request_more_quota))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.VOICE, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))

    # initialize() sets up the bot client (fetches bot info, etc.)
    # We do NOT call start() — that would spin up the polling scheduler.
    await app.initialize()
    return app


# Create a persistent event loop so that the Application (and its underlying
# httpx client) are always used from the same loop across warm invocations.
_loop = asyncio.new_event_loop()
asyncio.set_event_loop(_loop)
_application: Application = _loop.run_until_complete(_build_application())

logger.info("Application initialized (cold start complete).")

# ── Lambda handler ────────────────────────────────────────────────────────────


def _from_telegram(headers) -> bool:
    """Telegram sends the word we gave it with the webhook (set_webhook.py); nobody else knows it."""
    sent = {k.lower(): v for k, v in (headers or {}).items()}.get("x-telegram-bot-api-secret-token") or ""
    return hmac.compare_digest(sent, hashlib.sha256(f"webhook:{TELEGRAM_TOKEN}".encode()).hexdigest())


def lambda_handler(event: dict, context) -> dict:
    if event.get(
        "evening_question"
    ):  # the daily schedule in template.yaml; a call from outside can only fill headers and body
        me = _application.bot_data["coach"]
        if me:
            _loop.run_until_complete(me.evening(_application.bot, int(os.environ["ADMIN_CHAT_ID"])))
        return _ok("evening")
    if not _from_telegram(event.get("headers")):
        return {"statusCode": 403, "body": ""}
    body_raw = event.get("body") or ""
    if not body_raw:
        return _ok("no body")

    try:
        body = json.loads(body_raw)
    except json.JSONDecodeError:
        logger.error("Malformed JSON body")
        return _ok("bad json")

    if not _db.first_time(body.get("update_id")):
        return _ok("seen before")
    _loop.run_until_complete(_process(body))
    return _ok("ok")


async def _process(body: dict) -> None:
    try:
        update = Update.de_json(body, _application.bot)
        await _application.process_update(update)
    except Exception:
        logger.exception("Unhandled error processing update %s", body.get("update_id"))  # no texts of users in the log


def _ok(msg: str = "OK") -> dict:
    return {"statusCode": 200, "body": msg}
