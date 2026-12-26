<div align="center">
  <img src="assets/profile.png" alt="DeutschTelcB1Bot" width="120">
  <h1>DeutschTelcB1Bot</h1>
  <p>Speak or write German freely on Telegram, and get your mistakes explained: <a href="https://t.me/DeutschTelcB1Bot">@DeutschTelcB1Bot</a></p>
</div>

## What it does

- Asks an open question about everyday life, or takes anything you send: voice message or text.
- Shows what you said, the corrected version (also as audio to repeat), an explanation of every mistake (the most important one with examples) and the matching grammar table.
- Remembers 12 kinds of mistakes. Each comes back with a new question after 2, 7 and 21 days; three right answers in a row = learned.
- Answers questions about German, also about its last replies ("more examples, please"): it remembers three exchanges for a day.
- No multiple choice, no points, no streaks.

| Command | |
|---|---|
| `/next` | next question |
| `/fehler` | my mistakes |
| `/tabellen` | all grammar tables |
| `/loeschen` | delete my data |

Everybody has one answer a day. The owner (`ADMIN_CHAT_ID`) and approved people (`tools/people.py`) have no limit.
The owner also gets a question at 19:00 (Berlin) if there was no practice that day.

## How it works

Telegram → API Gateway → one Lambda (Python 3.12) → Gemini (listens, corrects, speaks) and DynamoDB (mistakes and dates).

| File | |
|---|---|
| `coach.py` | everything the learner sees; what is asked, shown and repeated when |
| `coach_questions.json` | 25 open questions and four per kind of mistake |
| `lambda_handler.py` | entry point: only Telegram gets in, every update is handled once |
| `database.py` | DynamoDB |
| `assets/tables/` | grammar tables, drawn by `tools/draw_tables.py` |
| `tools/hearing_test.py`, `tools/try_coach.py` | does a model really hear mistakes, and are its corrections good? |

## Develop and deploy

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest
```

Merging to `main` deploys with AWS SAM through GitHub Actions. A fork needs the repository secrets `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `TELEGRAM_TOKEN`, `GEMINI_API_KEY` and `ADMIN_CHAT_ID`, and once after the first deploy
`python set_webhook.py <WebhookUrl from the stack outputs>`.
