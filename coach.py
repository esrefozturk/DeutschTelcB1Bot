"""
Free speaking (or typing) in German with correction.

The bot asks an open question, or the learner sends anything. The reply shows what was said, the corrected version
(also as audio), the ONE most important mistake and the matching grammar table (assets/tables).
Every kind of mistake comes back with a new question after 2, 7 and 21 days; three right answers in a row = learned.

Everybody gets one answer a day; the owner and approved people (tools/people.py) have no limit.
Gemini only listens, corrects and names the kind of mistake. Which mistake is shown, which table is sent and when a
mistake returns is decided here.
"""

import asyncio
import base64
import datetime
import difflib
import html
import json
import logging
import os
import random
import re

from google import genai
from google.genai import types
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

logger = logging.getLogger(__name__)

HERE = os.path.dirname(os.path.abspath(__file__))
# flash-lite silently repairs mistakes while listening (tools/hearing_test.py), so it is not a fallback
CHECK_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash")
VOICE_MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")
GAPS = (2, 7, 21)  # days until a mistake is asked again
PER_DAY = 4  # answers until "done for today"
CHECKS_PER_DAY = 3  # old mistakes per day, so a long break never ends in a pile
MAX_VOICE_SECONDS = 120
FREE_ANSWERS_PER_DAY = 200  # of all people without approval together: the most a day can cost
MAX_TEXT = 1500

# kind: (name shown, what it is, tables that may explain it; the first is the default). Most important first.
KINDS = {
    "verb_position": (
        "Verb auf Position 2",
        "main clause: 'Gestern ich bin gegangen' -> 'Gestern bin ich gegangen'; only about the place of the verb",
        ["verb_position"],
    ),
    "clause_order": (
        "Verb am Ende",
        "after weil, dass, wenn, ob ...: 'weil ich habe Zeit' -> 'weil ich Zeit habe'",
        ["clause_order"],
    ),
    "verb_form": (
        "Verbform",
        "wrong person, missing 'sein' or missing subject: 'meine Kinder geht', 'ich müde'",
        ["verb_form"],
    ),
    "perfekt": ("Perfekt", "haben/sein or participle: 'ich habe gefahren' -> 'ich bin gefahren'", ["perfekt"]),
    "case": (
        "Akkusativ und Dativ",
        "wrong case of an article or possessive, also after a preposition: 'mit den Zug' -> 'mit dem Zug'",
        ["case_der", "case_ein", "preposition_case"],
    ),
    "place_preposition": (
        "Wo? Wohin?",
        "place or direction: 'ich gehe zu Hause' -> 'nach Hause'",
        ["place_preposition"],
    ),
    "verb_preposition": ("Verb + Präposition", "'ich warte den Bus' -> 'ich warte auf den Bus'", ["verb_preposition"]),
    "pronoun": ("Pronomen", "er/sie, sein/ihr, mich/mir, sich", ["pronoun"]),
    "article_gender": (
        "Artikel und Plural",
        "article missing, wrong gender or wrong plural: 'der Wohnung', 'drei Kind'",
        ["article_gender"],
    ),
    "connector": (
        "Verbindungswort",
        "wrong linking word: 'für Arbeit finden' -> 'um Arbeit zu finden'",
        ["clause_order"],
    ),
    "adjective_ending": (
        "Adjektivendung",
        "'ein neue Auto' -> 'ein neues Auto'",
        ["adjective_ein", "adjective_der", "adjective_none"],
    ),
    "word_choice": (
        "Wortwahl",
        "wrong word, not German, not polite ('ich will einen Termin' -> 'ich hätte gern'), or other words in the wrong place ('nicht seit gestern')",
        ["", "polite"],
    ),
}
TABLES = {
    "case_der": "der / die / das",
    "case_ein": "ein / kein",
    "adjective_der": "Adjektiv nach der",
    "adjective_ein": "Adjektiv nach ein",
    "adjective_none": "Adjektiv ohne Artikel",
    "verb_position": "Verb auf Position 2",
    "clause_order": "weil, dass, deshalb",
    "verb_form": "Verbformen",
    "perfekt": "Perfekt",
    "preposition_case": "Präposition und Fall",
    "place_preposition": "Wo? Wohin? Woher?",
    "verb_preposition": "Verb + Präposition",
    "article_gender": "der, die oder das?",
    "pronoun": "Pronomen",
    "polite": "Höflich, würde",
}
with open(os.path.join(HERE, "coach_questions.json"), encoding="utf-8") as _f:
    QUESTIONS = json.load(_f)

PROMPT = """You help an adult learner of German (level A2-B1). {source}
{context}
Return JSON:
- "heard": {heard}
- "corrected": the same message in correct, simple standard German. Change as little as possible: keep the ideas, the words and the order, do not make it more elegant. Accept every variant a native speaker would accept (Perfekt or Präteritum, gern or gerne). Words in another language become German. If nothing is wrong, repeat "heard".
- "mistakes": every real grammar or word mistake, most serious first:
  - "wrong": the wrong words as said, with the few words around them needed to understand (at most 6 words)
  - "right": the same words corrected
    "right" must stand in "corrected" exactly like this. If a kind occurs twice, list first the example where only this one thing is wrong, if possible one that the table shows.
  - "kind": one of the kinds below
  - "why": the rule in simple English, at most 15 words
  - "table": the table that shows exactly this rule, or "" if none does
  - "sure": false if you could not hear clearly whether the learner really said it wrong (for example den or dem)
  {ignore}
- "used": the kinds of which the message contains at least one clearly CORRECT example.
- "answer": usually "". Only if the message is a question to you as the teacher (for example "what is the difference between als and wenn?"), answer it in at most 60 words of simple English with a German example, and leave "mistakes" empty.

Kinds:
{kinds}
Tables: {tables}"""
SAID = "The audio is a voice message of the learner. Learners make mistakes, and the mistakes are what we need."
HEARD = (
    "word for word what was really said. Do NOT repair anything: keep wrong articles, wrong endings, wrong verb forms, "
    'wrong word order and missing words exactly as spoken. Leave out only "äh" and restarts. Empty if there is no speech.'
)
SCHEMA = {
    "type": "object",
    "properties": {
        "heard": {"type": "string"},
        "corrected": {"type": "string"},
        "mistakes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "wrong": {"type": "string"},
                    "right": {"type": "string"},
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "why": {"type": "string"},
                    "table": {"type": "string"},
                    "sure": {"type": "boolean"},
                },
                "required": ["wrong", "right", "kind", "why", "table", "sure"],
            },
        },
        "used": {"type": "array", "items": {"type": "string", "enum": list(KINDS)}},
        "answer": {"type": "string"},
    },
    "required": ["heard", "corrected", "mistakes", "used", "answer"],
}


# ── What to ask and when (no I/O) ─────────────────────────────────────────────


def today() -> datetime.date:
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).date()  # near enough to Berlin


def _in(day: datetime.date, days: int) -> str:
    return str(day + datetime.timedelta(days=days))


def new_day(state: dict, day: datetime.date) -> None:
    if state.get("day") != str(day):
        state.update(day=str(day), answers=0, checked=[])


def pick_question(state: dict, day: datetime.date) -> dict:
    """An old mistake that is due (each kind once a day), otherwise an open question that was not asked lately."""
    new_day(state, day)
    mistakes = state.setdefault("mistakes", {})
    due = [
        k for k, m in mistakes.items() if k in KINDS and m["due"] and m["due"] <= str(day) and k not in state["checked"]
    ]
    due.sort(key=lambda k: (-mistakes[k]["seen"], mistakes[k]["due"]))
    kind = due[0] if due and len(state["checked"]) < CHECKS_PER_DAY else "open"
    asked = state.setdefault("asked", [])
    texts = QUESTIONS[kind]
    fresh = [q for q in texts if q not in asked] or [min(texts, key=lambda q: len(asked) - 1 - asked[::-1].index(q))]
    text = random.choice(fresh)
    state["asked"] = (asked + [text])[-60:]
    if kind != "open":
        state["checked"].append(kind)
    state["question"] = {"text": text, "kind": kind}
    return state["question"]


def evening_question(state: dict, day: datetime.date):
    """The question for the evening message, or None: practised today, or quiet for more than a week (one more try after two)."""
    quiet = (day - datetime.date.fromisoformat(state.setdefault("last", str(day - datetime.timedelta(days=1))))).days
    if quiet < 1 or (quiet > 7 and quiet != 14):
        return None
    waiting = state.get("question") if state.get("day") == str(day) else None
    return waiting or pick_question(state, day)


def pick_mistake(result: dict, state: dict):
    """The one mistake to explain: the one being checked, then a known one, then the most important kind."""
    asked = (state.get("question") or {}).get("kind")
    known = {k for k, m in state.get("mistakes", {}).items() if m["due"]}
    order = list(KINDS)
    sure = [m for m in result["mistakes"] if m["sure"]]
    return min(sure, key=lambda m: (m["kind"] != asked, m["kind"] not in known, order.index(m["kind"])), default=None)


def remember(result: dict, state: dict, day: datetime.date) -> list:
    """Updates the dates of all kinds of mistakes. Returns the kinds learned just now."""
    mistakes, learned = state.setdefault("mistakes", {}), []
    asked = (state.get("question") or {}).get("kind")
    wrong = {}
    for m in result["mistakes"]:
        # a single wrong word is corrected but has no pattern to ask again; politeness has one
        if m["sure"] and (m["kind"] != "word_choice" or m["table"] == "polite"):
            wrong.setdefault(m["kind"], []).append([m["wrong"], m["right"]])
    for kind, examples in wrong.items():
        old = mistakes.get(kind) or {"seen": 0, "examples": [], "due": None, "step": 0}
        due = _in(day, GAPS[0])
        # seen by chance while it is waiting: it only comes earlier. Asked for, new or already learned: from the start
        waiting = old["due"] and kind != asked
        mistakes[kind] = {
            "seen": old["seen"] + 1,
            "step": old["step"] if waiting else 0,
            "due": min(old["due"], due) if waiting else due,
            "examples": (old["examples"] + examples)[-3:],
        }
    if asked in mistakes and asked not in {m["kind"] for m in result["mistakes"]} and asked in result["used"]:
        m = mistakes[asked]
        m["step"] += 1
        m["due"] = _in(day, GAPS[m["step"]]) if m["step"] < len(GAPS) else None
        if not m["due"]:
            learned.append(asked)
    return learned


def table_for(mistake: dict) -> str:
    allowed = KINDS[mistake["kind"]][2]
    return mistake["table"] if mistake["table"] in allowed else allowed[0]


# ── What it looks like ────────────────────────────────────────────────────────


def _plain(word: str) -> str:
    return re.sub(r"[^\w]", "", word).lower()


def bold_changes(heard: str, corrected: str) -> str:
    """The corrected text with the changed words in bold."""
    a, b = heard.split(), corrected.split()
    out = []
    for what, _, _, start, end in difflib.SequenceMatcher(
        None, [_plain(w) for w in a], [_plain(w) for w in b], False
    ).get_opcodes():
        words = html.escape(" ".join(b[start:end]))
        if words:
            out.append(words if what == "equal" else f"<b>{words}</b>")
    return " ".join(out)


def is_corrected(result: dict) -> bool:
    return bool(result["mistakes"]) or _plain(result["heard"]) != _plain(result["corrected"])


def reply_text(result: dict, mistake, learned: list, voice: bool, end: str = "") -> str:
    lines = []
    if result["answer"]:
        return html.escape(result["answer"])
    if voice:
        lines += [f"🎤 {html.escape(result['heard'])}", ""]
    if not is_corrected(result):
        lines.append("✅ Alles richtig.")
    else:
        lines.append(f"✅ {bold_changes(result['heard'], result['corrected'])}")
    if mistake:
        lines += [
            "",
            f"<b>{KINDS[mistake['kind']][0]}</b>",
            f"✗ {html.escape(mistake['wrong'])}",
            f"✓ {html.escape(mistake['right'])}",
            f"<i>{html.escape(mistake['why'])}</i>",
        ]
    lines += [f"\n🎉 Gelernt: {KINDS[k][0]}" for k in learned]
    if end:
        lines.append(f"\n{end}")
    return "\n".join(lines)


def mistakes_text(state: dict) -> str:
    rows = state.get("mistakes", {})
    waiting = sorted((m["due"], k) for k, m in rows.items() if m["due"] and k in KINDS)
    if not rows:
        return "Noch keine Fehler gespeichert. /next"
    lines = ["<b>Ihre Fehler</b>"]
    for due, kind in waiting:
        wrong, right = rows[kind]["examples"][-1]
        lines += [
            "",
            f"<b>{KINDS[kind][0]}</b> · wieder am {due[8:]}.{due[5:7]}.",
            f"✗ {html.escape(wrong)}",
            f"✓ {html.escape(right)}",
        ]
    learned = [KINDS[k][0] for k, m in rows.items() if not m["due"] and k in KINDS]
    if learned:
        lines += ["", "🎉 Gelernt: " + ", ".join(learned)]
    return "\n".join(lines)


DONE = "🏁 Fertig für heute. Sie können gern weitermachen."
TOMORROW = "🏁 Das war Ihre Antwort für heute. Morgen geht es weiter: /next"
USED_UP = "Sie haben heute schon geantwortet. Morgen geht es weiter. 🙂\n<i>One answer per day is free. Come back tomorrow.</i>"
FULL = "Heute haben schon sehr viele Menschen geübt. Bitte versuchen Sie es morgen noch einmal."
HELLO = """Hallo! Sprechen oder schreiben Sie einfach auf Deutsch. Ich korrigiere Ihren wichtigsten Fehler und zeige Ihnen die passende Tabelle.

<i>Answer my question by voice or text, or send me anything in German. Your mistakes come back a few days later with a new question.{limit}

Google Gemini checks your messages. I save only your mistakes, your name and your progress, no recordings. /loeschen deletes everything.</i>"""
NEXT = InlineKeyboardMarkup([[InlineKeyboardButton("➡️ Nächste Frage", callback_data="coach:next")]])


# ── Gemini ────────────────────────────────────────────────────────────────────


def _clean(data: dict) -> dict:
    """The model's answer, reduced to what the code can rely on."""
    mistakes = [
        m for m in data.get("mistakes") or [] if m.get("kind") in KINDS and _plain(m["wrong"]) != _plain(m["right"])
    ]
    heard = (data.get("heard") or "").strip()
    return {
        "heard": heard,
        "corrected": (data.get("corrected") or heard).strip(),
        "mistakes": mistakes,
        "used": [k for k in data.get("used") or [] if k in KINDS],
        "answer": (data.get("answer") or "").strip(),
    }


class Teacher:
    def __init__(self, key: str):
        self._client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta", timeout=25_000))

    async def _first(self, models, ask):
        for i, model in enumerate(models):
            try:
                return await ask(model)
            except Exception as exc:
                logger.warning("coach: %s failed: %s", model, type(exc).__name__)
                if i == len(models) - 1:
                    raise

    async def check(self, text: str = "", audio: bytes = b"", question: str = "") -> dict:
        prompt = PROMPT.format(
            source=SAID if audio else "The learner wrote a message.",
            context=f"It is probably the answer to: {question}" if question else "",
            heard=HEARD if audio else "the message exactly as written, with all mistakes",
            ignore="Do not report pronunciation, spelling or commas."
            if audio
            else "Do not report commas, capital letters or ae/oe/ue/ss.",
            kinds="\n".join(f"- {k}: {about}" for k, (_, about, _) in KINDS.items()),
            tables=", ".join(TABLES),
        )
        part = types.Part.from_bytes(data=audio, mime_type="audio/ogg") if audio else f"<message>\n{text}\n</message>"
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SCHEMA,
            temperature=0,
            thinking_config=types.ThinkingConfig(thinking_level="low"),
        )
        ask = self._client.aio.models.generate_content
        r = await self._first(CHECK_MODELS, lambda m: ask(model=m, contents=[part, prompt], config=config))
        result = _clean(json.loads(r.text))
        if text:
            result["heard"] = text
        return result

    async def speak(self, text: str) -> bytes:
        """The text as MP3, read slowly."""
        style = [{"type": "speech_metadata", "style": "speaking slowly and clearly, standard German, friendly teacher"}]
        r = await self._first(
            VOICE_MODELS,
            lambda m: self._client.aio.interactions.create(
                model=m,
                input=[{"type": "user_input", "content": [{"type": "text", "text": text, "annotations": style}]}],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": "Charon"}]},
                store=False,  # Google must not keep the learner's texts
            ),
        )
        return to_mp3(base64.b64decode(r.output_audio.data))


def to_mp3(sound: bytes) -> bytes:
    """24 kHz mono samples (with or without a WAV header) as MP3, which Telegram plays as a voice message."""
    import lameenc

    if sound[:4] == b"RIFF":  # only the audio itself: Google puts a signature behind it, which would be heard as noise
        start = sound.index(b"data") + 8
        sound = sound[start : start + int.from_bytes(sound[start - 4 : start], "little")]
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(64)
    encoder.set_in_sample_rate(24000)
    encoder.set_channels(1)
    encoder.set_quality(5)
    encoder.silence()
    return bytes(encoder.encode(sound[: len(sound) // 2 * 2]) + encoder.flush())


# ── Telegram ──────────────────────────────────────────────────────────────────


class Coach:
    def __init__(self, db, teacher, owner: int = 0):
        self.db, self.teacher, self.owner = db, teacher, owner

    def _free(self, update) -> bool:
        """Notes the visit and says whether this person has no limit."""
        user = update.effective_user
        return self.db.seen(user.id, user.username or "", user.first_name or "") or user.id == self.owner

    async def ask(self, update, context):
        """/start, /next, the button and any other command: the next question."""
        chat = update.effective_chat.id
        if update.callback_query:
            try:
                await update.callback_query.answer()
                await update.callback_query.edit_message_reply_markup(None)
            except Exception:
                pass  # an old button: the question still comes
        free = self._free(update)
        state = self.db.get_coach(chat)
        if not state:
            limit = "" if free else " You have one answer per day."
            await context.bot.send_message(chat, HELLO.format(limit=limit), parse_mode="HTML")
        elif not free and state.get("last") == str(today()):
            await context.bot.send_message(chat, USED_UP, parse_mode="HTML")
            return
        question = pick_question(state, today())
        self.db.set_coach(chat, state)
        await context.bot.send_message(chat, ("🔁 " if question["kind"] != "open" else "💬 ") + question["text"])

    async def answer(self, update, context):
        """Any voice message or text."""
        chat, message = update.effective_chat.id, update.effective_message
        voice = message.voice
        if voice and voice.duration > MAX_VOICE_SECONDS or len(message.text or "") > MAX_TEXT:
            await context.bot.send_message(
                chat, "Das ist zu lang. Bitte höchstens 2 Minuten sprechen oder 1500 Zeichen schreiben."
            )
            return
        free, ticket = self._free(update), f"answer#{chat}#{today()}"
        if not free:
            if not self.db.once(ticket, days=3):
                await context.bot.send_message(chat, USED_UP, parse_mode="HTML")
                return
            if self.db.count(f"answers#{today()}") > FREE_ANSWERS_PER_DAY:
                self.db.undo(ticket)
                await context.bot.send_message(chat, FULL)
                return
        await context.bot.send_chat_action(chat, "typing")
        state = self.db.get_coach(chat)
        question = (state.get("question") or {}).get("text", "")
        try:
            audio = bytes(await (await context.bot.get_file(voice.file_id)).download_as_bytearray()) if voice else b""
            result = await self.teacher.check(text=message.text or "", audio=audio, question=question)
        except Exception as exc:
            logger.error("coach: check failed: %s", type(exc).__name__)
            result = None
        if not result or not result["heard"]:
            if not free:
                self.db.undo(ticket)  # it did not count
            sorry = "Ich habe Sie leider nicht verstanden." if result else "Das hat leider nicht geklappt."
            await context.bot.send_message(chat, sorry + " Bitte schicken Sie es noch einmal.")
            return

        new_day(state, today())
        state["last"] = str(today())
        if result["answer"]:  # a question to the teacher; the bot's own question stays open
            self.db.set_coach(chat, state)
            await context.bot.send_message(chat, reply_text(result, None, [], False), parse_mode="HTML")
            return
        mistake = pick_mistake(result, state)
        learned = remember(result, state, today())
        if question:
            state["answers"] += 1
        end = "" if free else TOMORROW
        if free and question and state["answers"] == PER_DAY:
            end = DONE
        state["question"] = None
        table = table_for(mistake) if mistake else ""
        shown, state["table"] = state.get("table"), table
        self.db.set_coach(chat, state)

        button = NEXT if free else None
        sound = asyncio.ensure_future(self._sound(result)) if is_corrected(result) else None
        text = reply_text(result, mistake, learned, bool(voice), end)
        sent = await context.bot.send_message(chat, text, parse_mode="HTML", reply_markup=None if sound else button)
        if table and table != shown:
            with open(os.path.join(HERE, "assets", "tables", f"{table}.png"), "rb") as f:
                sent = await context.bot.send_photo(chat, f.read())
        if sound:
            mp3 = await sound
            if mp3:
                await context.bot.send_voice(chat, mp3, caption="Zum Nachsprechen", reply_markup=button)
            elif button:  # the text is already there, only the button is missing
                await context.bot.edit_message_reply_markup(chat, sent.message_id, reply_markup=button)

    async def evening(self, bot):
        """19:00: a question for the owner, only if there was no practice that day."""
        state = self.db.get_coach(self.owner)
        question = evening_question(state, today())
        self.db.set_coach(self.owner, state)
        if question:
            await bot.send_message(self.owner, "Guten Abend! Zeit für ein bisschen Deutsch.\n\n💬 " + question["text"])

    async def forget(self, update, context):
        """/loeschen, and again with "ja": deletes what is stored about this person."""
        chat = update.effective_chat.id
        if (context.args or [""])[0].lower() != "ja":
            text = "Möchten Sie alle Ihre Daten löschen? Dann schreiben Sie bitte: /loeschen ja\n<i>This deletes your mistakes and your progress.</i>"
            await context.bot.send_message(chat, text, parse_mode="HTML")
            return
        self.db.forget(update.effective_user.id)
        await context.bot.send_message(chat, "Ihre Daten sind gelöscht. Neu anfangen: /start")

    async def _sound(self, result):
        try:
            return await self.teacher.speak(result["corrected"])
        except Exception as exc:
            logger.warning("coach: no audio: %s", type(exc).__name__)
            return b""

    async def mistakes(self, update, context):
        chat = update.effective_chat.id
        await context.bot.send_message(chat, mistakes_text(self.db.get_coach(chat)), parse_mode="HTML")

    async def tables(self, update, context):
        chat, query = update.effective_chat.id, update.callback_query
        if query:
            await query.answer()
            name = query.data.split(":")[-1]
            if name in TABLES:
                with open(os.path.join(HERE, "assets", "tables", f"{name}.png"), "rb") as f:
                    await context.bot.send_photo(chat, f.read())
            return
        buttons = [InlineKeyboardButton(title, callback_data=f"coach:table:{name}") for name, title in TABLES.items()]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        await context.bot.send_message(chat, "Welche Tabelle?", reply_markup=InlineKeyboardMarkup(rows))


def register(app, db, teacher, owner: str):
    me = int(owner) if re.fullmatch(r"\d+", owner or "") else 0
    coach, private = Coach(db, teacher, me), filters.ChatType.PRIVATE
    app.add_handler(CommandHandler("fehler", coach.mistakes, private))
    app.add_handler(CommandHandler("tabellen", coach.tables, private))
    app.add_handler(CommandHandler("loeschen", coach.forget, private))
    app.add_handler(MessageHandler(private & filters.COMMAND, coach.ask))  # /start, /next
    app.add_handler(MessageHandler(private & (filters.VOICE | filters.TEXT), coach.answer))
    app.add_handler(CallbackQueryHandler(coach.tables, "^coach:table:"))
    app.add_handler(CallbackQueryHandler(coach.ask))
    return coach
