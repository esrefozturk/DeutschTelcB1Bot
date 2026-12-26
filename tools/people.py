"""Who may practise without a limit.

~/.venvs/telc/bin/python tools/people.py list
~/.venvs/telc/bin/python tools/people.py approve @username|user_id     # the person must have opened the bot once
~/.venvs/telc/bin/python tools/people.py remove  @username|user_id
"""

import os
import sys

sys.path.insert(0, os.path.expanduser("~/scripts"))
import boto3
import env_store

table = boto3.resource(
    "dynamodb",
    region_name="us-east-1",
    aws_access_key_id=env_store.get("AWS_ACCESS_KEY"),
    aws_secret_access_key=env_store.get("AWS_SECRET_KEY"),
).Table("DeutschBotUsers-prod")


def find(who: str, people: list) -> dict:
    found = [
        p
        for p in people
        if who == p["user_id"] or who.startswith("@") and who[1:].lower() == p.get("username", "").lower()
    ]
    if len(found) != 1:
        sys.exit(f"{len(found)} people found for {who}")
    return found[0]


if __name__ == "__main__":
    people = table.scan()["Items"]
    if len(sys.argv) < 3:
        for p in people:
            if p.get("tier") == "unlimited":
                print(p["user_id"], p.get("first_name", ""), "@" + p["username"] if p.get("username") else "")
        sys.exit()
    person = find(sys.argv[2], people)
    change = {"approve": "SET tier = :t", "remove": "REMOVE tier"}[sys.argv[1]]
    values = {"ExpressionAttributeValues": {":t": "unlimited"}} if sys.argv[1] == "approve" else {}
    table.update_item(Key={"user_id": person["user_id"]}, UpdateExpression=change, **values)
    print(sys.argv[1], person.get("first_name", ""), person["user_id"])
