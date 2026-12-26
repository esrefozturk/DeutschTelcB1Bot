# DeutschTelcB1Bot

Read README.md for what it does and which file does what.

- One version only: what is on `main` is what runs. No old modes, no switches.
- Merging to `main` deploys (region us-east-1, stack `deutsch-telc-bot-prod`, Lambda `DeutschTelcBot-prod`). Branch and PR, never edit in the AWS console.
- Every fix gets a test. Before a PR: `ruff check . && ruff format --check . && pytest` (local venv `~/.venvs/telc`).
- Before changing a model or the prompt: `tools/hearing_test.py` and `tools/try_coach.py`. Small models silently repair mistakes while listening.
- Gemini listens and corrects; the code decides which mistake comes first, which table is sent and when a mistake returns.
- German for learners: simple standard German with "Sie". Explanations in simple English. Tables contain only what is needed.
- Never store recordings and never write texts to the log. Texts are kept only in `talk#`: the last three exchanges, one day.

## Data (DynamoDB)

- `DeutschBotUsers-prod`: `user_id`, name, `tier` = `unlimited` for approved people (`tools/people.py`).
- `DeutschBotSessions-prod`: `coach#<user_id>` (mistakes and dates), and with expiry `talk#<user_id>`, `update#<id>`, `answer#<user_id>#<day>`, `answers#<day>`.
