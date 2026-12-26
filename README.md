<div align="center">
  <img src="logo.png" alt="DeutschTelcB1Bot" width="120">
  <h1>DeutschTelcB1Bot</h1>
  <p>Adaptive TELC B1 German exam preparation Telegram bot powered by Google Gemini AI.</p>
  <img src="demo.gif" alt="DeutschTelcB1Bot demo" width="600">
</div>

## Features

- **Adaptive questions** across all TELC B1 exam areas — difficulty adjusts to your level
- **Spaced repetition (SRS)** — topics due for review surface more often; intervals double on correct answers
- **Question deduplication** — the last 25 questions are remembered so repeats are avoided automatically
- **Daily streaks** — practice every day, earn milestone badges at 3/7/14/30/50/100 days
- **Hints** — tap 🔍 Get Hint for an instant nudge without seeing the answer (1 per question, pre-generated)
- **Voice answers** 🎤 — send a voice message instead of typing; Gemini transcribes and evaluates it in one call
- **Explain More** — after any answer, get a deep AI explanation of the grammar rule
- **Progress stats** — `/stats` shows accuracy, avg score, streak, and your top weak areas

### Coach mode (owner only, `coach.py`)

Free speaking or writing instead of quiz questions: the bot asks an open question, or you send any voice message or text.
It shows what you said, the corrected version (also as audio), the one most important mistake and the matching grammar table.
Each kind of mistake comes back with a new question after 2, 7 and 21 days. Commands: `/next`, `/fehler`, `/tabellen`.
At 19:00 (Berlin) it asks one question if there was no practice that day.

### Topics covered

| Area | Subtopics |
|---|---|
| Grammar | Cases, verb conjugation, modal verbs, prepositions, relative clauses, Konjunktiv II, passive, adjective endings, conjunctions |
| Vocabulary | Daily life, work, travel, health, family, education, shopping, housing, food, culture, environment |
| Reading | Main idea, finding information, text types, inference |
| Writing | Formal letters, informal messages, opinion texts, describing events |

### Bot commands

| Command | Action |
|---|---|
| `/start` | Welcome message + first question |
| `/next` | Get a new practice question immediately |
| `/stats` | Performance summary, streak, and weak areas |
| `/topic [name]` | Browse topics or focus on a specific one |
| `/pause` | Stop daily reminders (type `/next` to re-enable) |
| `/help` | Command reference |

---

## Architecture

```
Telegram  ──POST──►  API Gateway  ──►  AWS Lambda (Python 3.12)
                                            │
                               ┌────────────┼────────────┐
                          DynamoDB      Gemini API
                        (3 tables)    (questions +
                                       evaluation)
```

| Component | Service |
|---|---|
| Bot runtime | AWS Lambda |
| HTTP trigger | API Gateway (webhook) |
| User state + streaks | DynamoDB — Users table |
| Session / pending question | DynamoDB — Sessions table |
| Performance tracking (SRS) | DynamoDB — Performance table |
| Question generation + evaluation | Google Gemini (3.8 Flash, with 3.5 as fallback) |

---

## Local development (polling mode)

```bash
# 1. Clone
git clone https://github.com/esrefozturk/DeutschTelcB1Bot.git
cd DeutschTelcB1Bot

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure
cp .env.example .env
# fill in TELEGRAM_TOKEN and GEMINI_API_KEY

# 4. Run (uses SQLite locally — no AWS needed)
python bot.py
```

---

## Deployment (AWS Lambda + SAM)

### Prerequisites

- [AWS CLI](https://aws.amazon.com/cli/) configured (`aws configure`)
- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A Google Gemini API key from [AI Studio](https://aistudio.google.com/apikey)

### Deploy

Merging to `main` tests, builds and deploys through GitHub Actions (`.github/workflows/deploy.yml`, region us-east-1).
A fork needs these repository secrets: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `TELEGRAM_TOKEN`, `GEMINI_API_KEY`, `ADMIN_CHAT_ID`.
After the first deploy, register the address once: `python set_webhook.py <WebhookUrl from the stack outputs>`.
It also gives Telegram the secret word that `lambda_handler.py` checks on every call.

### View live logs

```bash
aws logs tail /aws/lambda/DeutschTelcBot-prod --follow
```

---

## Project structure

```
.
├── bot.py              # Telegram handlers + local polling entry point
├── lambda_handler.py   # AWS Lambda entry point (webhook)
├── gemini_client.py    # Gemini API — question generation, evaluation, voice, hints
├── adaptive.py         # Adaptive learning engine — topic selection, SRS, difficulty
├── database.py         # SQLite backend (local dev)
├── database_dynamo.py  # DynamoDB backend (production)
├── template.yaml       # AWS SAM infrastructure definition
├── coach.py            # Coach mode: free speaking or writing with correction (owner only)
├── coach_questions.json # Its questions: open ones, and four per kind of mistake
├── assets/tables/      # Grammar tables it sends (drawn by tools/draw_tables.py)
├── set_webhook.py      # Telegram webhook utility
├── requirements.txt    # Python dependencies
├── ruff.toml           # Linter configuration
├── .github/
│   ├── workflows/
│   │   ├── ci.yml      # PR checks: ruff lint + import sanity check
│   │   └── deploy.yml  # Auto-deploy to Lambda on push to main
│   ├── dependabot.yml  # Automated dependency updates
│   └── ISSUE_TEMPLATE/ # Bug report + feature request forms
└── .env.example        # Environment variable template
```

## Environment variables

| Variable | Description |
|---|---|
| `TELEGRAM_TOKEN` | Bot token from [@BotFather](https://t.me/BotFather) |
| `GEMINI_API_KEY` | Google Gemini API key from [AI Studio](https://aistudio.google.com/apikey) |
| `DATABASE_PATH` | SQLite file path (local only, default: `deutsch_bot.db`) |
| `USERS_TABLE` | DynamoDB users table name (Lambda only, set by SAM) |
| `SESSIONS_TABLE` | DynamoDB sessions table name (Lambda only, set by SAM) |
| `PERFORMANCE_TABLE` | DynamoDB performance table name (Lambda only, set by SAM) |
