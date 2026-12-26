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
    monkeypatch.delenv("ADMIN_CHAT_ID", raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    from telegram.ext import Application

    async def nothing(self):
        return None

    monkeypatch.setattr(Application, "initialize", nothing)
    sys.modules.pop("lambda_handler", None)
    module = importlib.import_module("lambda_handler")
    seen, done = set(), []
    monkeypatch.setattr(module._db, "once", lambda i: i not in seen and not seen.add(i))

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


def test_the_evening_schedule_works_without_an_owner_and_cannot_be_called_from_outside(entry):
    module, _ = entry
    assert module._coach.owner == 0
    assert module.lambda_handler({"evening_question": True}, None)["statusCode"] == 200
    assert module.lambda_handler({"body": '{"evening_question": true}', "headers": {}}, None)["statusCode"] == 403


def test_a_connection_that_cannot_be_opened_is_tried_again(entry):
    import httpcore

    module, _ = entry
    tries = []

    class Network(httpcore.AsyncNetworkBackend):
        async def connect_tcp(self, *args, **kwargs):
            tries.append(1)
            raise httpcore.ConnectTimeout()

        async def sleep(self, seconds):
            pass

    async def send():
        request = module._request()
        request._client._transport._pool._network_backend = Network()
        await request.do_request("https://example.org", "POST")

    with pytest.raises(Exception, match="Timed out"):
        module._loop.run_until_complete(send())
    assert len(tries) == 3
