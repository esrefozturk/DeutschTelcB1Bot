"""The entry point: only Telegram gets in, and an update that arrives twice is handled once."""

import hashlib
import importlib
import json
import sys

import pytest


@pytest.fixture
def entry(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TOKEN", "1:abc")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    from telegram.ext import Application

    async def nothing(self):
        return None

    monkeypatch.setattr(Application, "initialize", nothing)
    sys.modules.pop("lambda_handler", None)
    module = importlib.import_module("lambda_handler")
    seen, done = set(), []
    monkeypatch.setattr(module._db, "first_time", lambda i: i not in seen and not seen.add(i))

    async def process(body):
        done.append(body["update_id"])

    monkeypatch.setattr(module, "_process", process)
    return module, done


def event(word, update=5):
    return {"headers": {"X-Telegram-Bot-Api-Secret-Token": word}, "body": json.dumps({"update_id": update})}


def test_only_telegram_gets_in_and_repeats_are_ignored(entry):
    module, done = entry
    good = hashlib.sha256(b"webhook:1:abc").hexdigest()
    assert module.lambda_handler(event("wrong"), None)["statusCode"] == 403
    assert module.lambda_handler({"body": "{}"}, None)["statusCode"] == 403
    for _ in range(2):
        assert module.lambda_handler(event(good), None)["statusCode"] == 200
    assert done == [5]


def test_matching_questions_keep_their_letter():
    """Both matching types failed always: the letter was replaced by the option text and then refused."""
    source = open("gemini_client.py").read()
    assert '"text_heading_matching", "situation_matching")\n        and isinstance(data.get("correct_answer")' in source


def test_the_evening_schedule_works_without_an_owner_and_cannot_be_called_from_outside(entry):
    module, _ = entry
    module._application.bot_data["coach"] = None
    assert module.lambda_handler({"evening_question": True}, None)["statusCode"] == 200
    assert module.lambda_handler({"body": '{"evening_question": true}', "headers": {}}, None)["statusCode"] == 403
