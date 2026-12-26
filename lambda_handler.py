"""
AWS Lambda entry point. API Gateway POST /webhook delivers every Telegram update; a daily schedule asks the evening question.

One event loop and one Application are created at cold start and reused by all warm invocations.
Telegram always gets a 200, even after an error, or it would send the same update again and again.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os

import httpx
from telegram import Update
from telegram.ext import Application
from telegram.request import HTTPXRequest

import coach
from database import Database

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
_db = Database()


def _request() -> HTTPXRequest:
    # no keep-alive: AWS silently drops idle connections, and a warm invocation would wait for a dead one
    # retries: only for connections that could not be opened, so nothing is sent twice
    limits = httpx.Limits(max_connections=5, max_keepalive_connections=0)
    return HTTPXRequest(httpx_kwargs={"transport": httpx.AsyncHTTPTransport(limits=limits, retries=2)})


async def _build() -> tuple:
    app = Application.builder().token(TELEGRAM_TOKEN).request(_request()).build()
    teacher = coach.Teacher(os.environ["GEMINI_API_KEY"])
    the_coach = coach.register(app, _db, teacher, os.environ.get("ADMIN_CHAT_ID", ""))
    await app.initialize()
    return app, the_coach


_loop = asyncio.new_event_loop()
asyncio.set_event_loop(_loop)
_application, _coach = _loop.run_until_complete(_build())


def _from_telegram(headers) -> bool:
    """Telegram sends the word we gave it with the webhook (set_webhook.py); nobody else knows it."""
    sent = {k.lower(): v for k, v in (headers or {}).items()}.get("x-telegram-bot-api-secret-token") or ""
    return hmac.compare_digest(sent, hashlib.sha256(f"webhook:{TELEGRAM_TOKEN}".encode()).hexdigest())


def lambda_handler(event: dict, context) -> dict:
    if event.get(
        "evening_question"
    ):  # the schedule in template.yaml; a call from outside can only fill headers and body
        if _coach.owner:
            _loop.run_until_complete(_coach.evening(_application.bot))
        return _ok("evening")
    if not _from_telegram(event.get("headers")):
        return {"statusCode": 403, "body": ""}
    try:
        body = json.loads(event.get("body") or "")
    except json.JSONDecodeError:
        return _ok("no update")
    # an update comes again if the first try took longer than the gateway waits (29 s)
    if not _db.once(f"update#{body.get('update_id')}"):
        return _ok("seen before")
    _loop.run_until_complete(_process(body))
    return _ok("ok")


async def _process(body: dict) -> None:
    try:
        await _application.process_update(Update.de_json(body, _application.bot))
    except Exception:
        logger.exception("Unhandled error processing update %s", body.get("update_id"))  # no texts of users in the log


def _ok(msg: str = "OK") -> dict:
    return {"statusCode": 200, "body": msg}
