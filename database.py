"""DynamoDB: who may do what (users) and what each learner should practise (sessions)."""

import json
import os
from datetime import datetime, timezone

import boto3


class Database:
    def __init__(self):
        ddb = boto3.resource("dynamodb")
        self._users = ddb.Table(os.environ.get("USERS_TABLE", "DeutschBotUsers-prod"))
        self._sessions = ddb.Table(os.environ.get("SESSIONS_TABLE", "DeutschBotSessions-prod"))
        self._taken = self._sessions.meta.client.exceptions.ConditionalCheckFailedException

    def seen(self, user_id: int, username: str, first_name: str) -> bool:
        """Notes the visit. True if this person may practise without a limit (tier = unlimited, see tools/people.py)."""
        r = self._users.update_item(
            Key={"user_id": str(user_id)},
            UpdateExpression="SET username = :u, first_name = :f, created_at = if_not_exists(created_at, :now), last_active = :now",
            ExpressionAttributeValues={
                ":u": username,
                ":f": first_name,
                ":now": datetime.now(timezone.utc).isoformat(),
            },
            ReturnValues="ALL_NEW",
        )
        return r["Attributes"].get("tier") == "unlimited"

    def get_coach(self, user_id: int) -> dict:
        item = self._sessions.get_item(Key={"user_id": f"coach#{user_id}"}).get("Item") or {}
        return json.loads(item.get("state", "{}"))

    def set_coach(self, user_id: int, state: dict):
        self._sessions.put_item(Item={"user_id": f"coach#{user_id}", "state": json.dumps(state, ensure_ascii=False)})

    def get_talk(self, user_id: int) -> list:
        """The last messages, at most a day old (AWS deletes expired rows with some delay, so the time is checked here)."""
        item = self._sessions.get_item(Key={"user_id": f"talk#{user_id}"}).get("Item") or {}
        return json.loads(item["talk"]) if item.get("ttl", 0) > datetime.now(timezone.utc).timestamp() else []

    def set_talk(self, user_id: int, talk: list):
        ttl = int(datetime.now(timezone.utc).timestamp()) + 86400
        self._sessions.put_item(
            Item={"user_id": f"talk#{user_id}", "talk": json.dumps(talk, ensure_ascii=False), "ttl": ttl}
        )

    def forget(self, user_id: int):
        """Everything about a person, except an approval (tier), which only the owner gives and takes."""
        for key in (
            f"coach#{user_id}",
            f"talk#{user_id}",
            str(user_id),
        ):  # the second one is from the quiz the bot was until Dec 2026
            self._sessions.delete_item(Key={"user_id": key})
        self._users.update_item(
            Key={"user_id": str(user_id)},
            UpdateExpression="REMOVE username, first_name, created_at, last_active, current_streak, last_streak_date, last_reminder_sent",
        )

    def once(self, name: str, days: int = 1) -> bool:
        """True only the first time for this name (safe even if two messages arrive in the same moment)."""
        try:
            self._sessions.put_item(
                Item={"user_id": name, "ttl": int(datetime.now(timezone.utc).timestamp()) + days * 86400},
                ConditionExpression="attribute_not_exists(user_id)",
            )
            return True
        except self._taken:
            return False

    def undo(self, name: str):
        self._sessions.delete_item(Key={"user_id": name})

    def count(self, name: str) -> int:
        r = self._sessions.update_item(
            Key={"user_id": name},
            UpdateExpression="SET #t = :t ADD n :one",
            ExpressionAttributeNames={"#t": "ttl"},
            ExpressionAttributeValues={":t": int(datetime.now(timezone.utc).timestamp()) + 3 * 86400, ":one": 1},
            ReturnValues="UPDATED_NEW",
        )
        return int(r["Attributes"]["n"])
