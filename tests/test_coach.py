"""Coach mode: what is asked when, which mistake is shown, and what the owner sees. No network."""

import asyncio
import datetime
import json
import os
import re
from types import SimpleNamespace as NS

import pytest

import coach
import grammar_tables

D = datetime.date(2026, 12, 26)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def later(n):
    return D + datetime.timedelta(days=n)


def mistake(kind, wrong="mit den Zug", right="mit dem Zug", sure=True, table=""):
    return {
        "kind": kind,
        "wrong": wrong,
        "right": right,
        "why": f"rule of {kind}",
        "examples": [f"Beispiel {kind} {n}" for n in (1, 2, 3)],
        "table": table,
        "sure": sure,
    }


def result(*mistakes, used=(), heard="", corrected="Ich fahre mit dem Zug", answer=""):
    heard = heard or ("Ich fahre mit den Zug" if mistakes else corrected)
    return {
        "heard": heard,
        "corrected": corrected,
        "mistakes": list(mistakes),
        "used": list(used),
        "answer": answer,
        "reaction": "",
        "natural": "",
    }


def test_every_kind_has_questions_and_every_table_a_text():
    assert set(coach.QUESTIONS) == set(coach.KINDS) | {"open"}
    for _, _, tables in coach.KINDS.values():
        assert all(t in coach.TABLES for t in tables if t)
    assert set(coach.TABLES) == set(grammar_tables.TABLES)
    for name in coach.TABLES:
        assert grammar_tables.table_text(name).startswith("📋 <b>")


def test_a_mistake_comes_back_after_2_7_and_21_days_and_is_then_learned():
    state = {}
    coach.remember(result(mistake("case")), state, D)
    assert coach.pick_question(state, later(1))["kind"] == "open"
    day = 2
    for gap in (7, 21):
        assert coach.pick_question(state, later(day))["kind"] == "case"
        assert coach.remember(result(used=["case"]), state, later(day)) == []
        day += gap
        assert state["mistakes"]["case"]["due"] == str(later(day))
        state["question"] = None
    coach.pick_question(state, later(day))
    assert coach.remember(result(used=["case"]), state, later(day)) == ["case"]
    assert coach.pick_question(state, later(day + 90))["kind"] == "open"


def test_wrong_again_starts_from_the_beginning_and_not_used_changes_nothing():
    state = {"mistakes": {"case": {"seen": 1, "step": 2, "due": str(D), "examples": [["a", "b"]]}}}
    coach.pick_question(state, D)
    coach.remember(result(), state, D)
    assert state["mistakes"]["case"]["step"] == 2 and state["mistakes"]["case"]["due"] == str(D)
    coach.remember(result(mistake("case")), state, D)
    assert state["mistakes"]["case"]["step"] == 0 and state["mistakes"]["case"]["due"] == str(later(2))


def test_seen_by_chance_only_comes_earlier_and_a_learned_one_comes_back():
    state = {
        "mistakes": {
            "case": {"seen": 1, "step": 2, "due": str(later(20)), "examples": []},
            "perfekt": {"seen": 3, "step": 3, "due": None, "examples": []},
        }
    }
    coach.remember(result(mistake("case"), mistake("perfekt")), state, D)
    assert (state["mistakes"]["case"]["step"], state["mistakes"]["case"]["due"]) == (2, str(later(2)))
    assert (state["mistakes"]["perfekt"]["step"], state["mistakes"]["perfekt"]["due"]) == (0, str(later(2)))


def test_unsure_mistakes_are_neither_shown_nor_saved():
    state, r = {}, result(mistake("case", sure=False))
    assert coach.pick_mistake(r, state) is None
    coach.remember(r, state, D)
    assert state["mistakes"] == {}


def test_the_checked_mistake_is_explained_first_then_a_known_one_then_the_most_important():
    r = result(mistake("adjective_ending"), mistake("case"), mistake("verb_position"))
    assert coach.pick_mistake(r, {})["kind"] == "verb_position"
    known = {"mistakes": {"case": {"seen": 1, "step": 0, "due": str(D), "examples": []}}}
    assert coach.pick_mistake(r, known)["kind"] == "case"
    known["question"] = {"text": "?", "kind": "adjective_ending"}
    assert coach.pick_mistake(r, known)["kind"] == "adjective_ending"


def test_after_a_long_break_at_most_three_old_mistakes_a_day():
    state = {"mistakes": {k: {"seen": 1, "step": 0, "due": str(D), "examples": []} for k in list(coach.KINDS)[:6]}}
    kinds = [coach.pick_question(state, later(60))["kind"] for _ in range(6)]
    assert len(set(kinds[:3])) == 3 and "open" not in kinds[:3] and kinds[3:] == ["open"] * 3


def test_questions_repeat_only_when_all_were_asked():
    state = {}
    asked = [coach.pick_question(state, D)["text"] for _ in range(26)]
    assert len(set(asked[:25])) == 25 and asked[25] == asked[0]


def test_the_table_fits_the_kind_whatever_the_model_says():
    assert coach.table_for(mistake("case", table="preposition_case")) == "preposition_case"
    assert coach.table_for(mistake("case", table="perfekt")) == "case_der"
    assert coach.table_for(mistake("word_choice", table="nonsense")) == ""


def test_changed_words_are_bold_and_text_is_escaped():
    assert coach.bold_changes("ich fahre mit den Zug", "Ich fahre mit dem Zug.") == "Ich fahre mit <b>dem</b> Zug."
    r = result(mistake("case", wrong="<b>"), heard="a < b") | {"reaction": "Kaffee & Kuchen!"}
    text = coach.reply_text(r, True, coach.DONE)
    assert text.startswith("Kaffee &amp; Kuchen!") and "a &lt; b" in text and "Fertig" in text
    assert "✗ &lt;b&gt;" in coach.explanation_text(r, r["mistakes"][0], [])
    assert coach.reply_text(result(), False) == "✅ Alles richtig."


def test_all_mistakes_are_explained_by_rule_with_the_main_one_first_and_only_there_examples():
    a, b, c = mistake("verb_form", wrong="er geh"), mistake("case"), mistake("case", wrong="mit den Bus")
    c["why"] = ""
    text = coach.explanation_text(result(a, b, c), b, ["perfekt"])
    blocks = text.split("\n\n")
    assert "mit den Zug" in blocks[0] and "mit den Bus" in blocks[0] and blocks[0].count("rule of case") == 1
    assert "Beispiel case 2" in blocks[0] and "Beispiel case 3" not in text
    assert "rule of verb_form" in blocks[1] and "Beispiel verb_form" not in text and "Gelernt" in blocks[2]


def test_a_mistake_that_was_not_heard_clearly_is_only_mentioned():
    text = coach.explanation_text(result(mistake("case", sure=False)), None, [])
    assert "Not sure" in text and "rule of" not in text
    assert coach.explanation_text(result(), None, []) == ""


def test_even_the_longest_reply_fits_into_telegram_messages():
    long = [mistake(k, wrong="w" * 60, right="r" * 60) for k in coach.KINDS]
    for m in long:
        m.update(why="y" * 900, examples=["e" * 400] * 3)
    r = coach._clean(
        result(*long, heard="ä " * 750, corrected="ö " * 750) | {"reaction": "x" * 900, "natural": "n" * 900}
    )
    import re

    plain = [
        re.sub("<[^>]+>", "", p)
        for p in (coach.reply_text(r, True, coach.DONE), coach.explanation_text(r, r["mistakes"][0], []))
    ]
    assert all(len(p) < 4096 for p in plain)


def test_the_models_answer_is_cleaned():
    r = coach._clean(
        {
            "heard": " Hallo ",
            "mistakes": [mistake("case", "Zug", "Zug."), mistake("nonsense"), mistake("case")],
            "used": ["x", "case"],
        }
    )
    assert (r["heard"], r["corrected"], len(r["mistakes"]), r["used"]) == ("Hallo", "Hallo", 1, ["case"])


def test_samples_and_wav_become_mp3():
    samples = b"\0\1" * 24000
    header = b"RIFF" + b"\0" * 32 + b"data" + len(samples).to_bytes(4, "little")
    signature = b"C2PA" + b"\x9c\x35" * 3000  # was heard as noise at the end of every message
    assert coach.to_mp3(samples)[0] == 0xFF
    assert coach.to_mp3(header + samples + signature) == coach.to_mp3(samples)


USER = NS(id=1, username="", first_name="")


class Bot:
    def __init__(self):
        self.sent = []

    def __getattr__(self, name):
        async def call(*a, **k):
            if name == "get_file":
                return NS(download_as_bytearray=lambda: asyncio.sleep(0, bytearray(b"ogg")))
            if name != "send_chat_action":
                self.sent.append((name, a[1], k))
            return NS(message_id=7)

        return call


class Db:
    def __init__(self, state=None, approved=True):
        self.state, self.approved, self.names, self.answers, self.talk = state or {}, approved, set(), 0, []

    def get_coach(self, _):
        return json.loads(json.dumps(self.state))

    def set_coach(self, _, state):
        self.state = state

    def seen(self, *_):
        return self.approved

    def once(self, name, days=1):
        return name not in self.names and not self.names.add(name)

    def get_talk(self, _):
        return self.talk

    def set_talk(self, _, talk):
        self.talk = talk

    def undo(self, name):
        self.names.discard(name)

    def count(self, name):
        self.answers += 1
        return self.answers


class Teacher:
    def __init__(self, r, mp3=b"mp3"):
        self.r, self.mp3, self.calls = r, mp3, []

    async def check(self, **k):
        self.calls.append(k)
        if isinstance(self.r, Exception):
            raise self.r
        return self.r

    async def speak(self, text):
        if not self.mp3:
            raise RuntimeError("no voice")
        return self.mp3


def send(teacher, db=None, text=None, seconds=0):
    bot, db = Bot(), db or Db()
    voice = NS(duration=seconds, file_id="f") if seconds else None
    update = NS(
        effective_chat=NS(id=1), effective_user=USER, effective_message=NS(text=text, voice=voice), callback_query=None
    )
    asyncio.run(coach.Coach(db, teacher).answer(update, NS(bot=bot)))
    return bot.sent, db


def test_a_voice_message_gets_text_table_and_audio_with_the_next_button():
    sent, db = send(Teacher(result(mistake("case", table="preposition_case"))), seconds=5)
    assert [s[0] for s in sent] == ["send_message", "send_message", "send_message", "send_voice"]
    assert (
        "🎤 Ich fahre mit den Zug" in sent[0][1]
        and "rule of case" in sent[1][1]
        and "Präposition und Fall" in sent[2][1]
        and sent[3][2]["reply_markup"] is coach.NEXT
    )
    assert "case" in db.state["mistakes"]


def test_without_audio_the_correction_still_arrives_with_the_button():
    sent, _ = send(Teacher(result(mistake("case")), mp3=b""), text="Ich fahre mit den Zug")
    assert [s[0] for s in sent] == ["send_message", "send_message", "send_message", "edit_message_reply_markup"]


def test_all_right_is_short():
    sent, _ = send(Teacher(result()), text="Ich fahre mit dem Zug")
    assert len(sent) == 1 and sent[0][1] == "✅ Alles richtig." and sent[0][2]["reply_markup"] is coach.NEXT


def test_the_teacher_is_told_the_question_but_not_the_mistake_being_checked():
    t = Teacher(result())
    send(t, Db({"question": {"text": "Wem haben Sie geholfen?", "kind": "case"}, "mistakes": {}}), seconds=3)
    assert t.calls == [{"text": "", "audio": b"ogg", "question": "Wem haben Sie geholfen?", "talk": []}]


def test_a_failure_keeps_the_question_and_long_messages_are_refused():
    db = Db({"question": {"text": "?", "kind": "open"}})
    sent, db = send(Teacher(RuntimeError()), db, text="Hallo")
    assert "noch einmal" in sent[0][1] and db.state["question"]
    t = Teacher(result())
    sent, _ = send(t, seconds=500)
    assert "zu lang" in sent[0][1] and not t.calls


def ask(db, owner=0):
    bot = Bot()
    update = NS(effective_chat=NS(id=1), effective_user=USER, callback_query=None)
    asyncio.run(coach.Coach(db, None, owner).ask(update, NS(bot=bot)))
    return [s[1] for s in bot.sent]


def test_without_approval_there_is_one_answer_a_day():
    db, teacher = Db(approved=False), Teacher(result(mistake("case")))
    assert "one answer per day" in ask(db)[0]
    sent, _ = send(teacher, db, text="Ich fahre mit den Zug")
    assert coach.TOMORROW in sent[0][1] and all(not s[2].get("reply_markup") for s in sent)
    sent, _ = send(teacher, db, text="Noch einmal")
    assert sent[0][1] == coach.USED_UP and len(teacher.calls) == 1
    assert ask(db) == [coach.USED_UP]


def test_a_failed_answer_does_not_use_up_the_day():
    db = Db(approved=False)
    send(Teacher(RuntimeError()), db, text="Hallo")
    sent, _ = send(Teacher(result()), db, text="Hallo")
    assert "Alles richtig" in sent[0][1]


def test_all_free_answers_together_have_a_limit_but_approved_people_do_not():
    db, teacher = Db(approved=False), Teacher(result())
    db.answers = coach.FREE_ANSWERS_PER_DAY
    assert send(teacher, db, text="Hallo")[0][0][1] == coach.FULL and not teacher.calls
    db.approved = True
    for _ in range(3):
        assert "Alles richtig" in send(teacher, db, text="Hallo")[0][0][1]


def test_the_owner_has_no_limit_and_hears_nothing_about_one():
    assert "one answer per day" not in ask(Db(approved=False), owner=1)[0]


def test_deleting_needs_a_yes():
    gone, bot = [], Bot()
    c = coach.Coach(NS(forget=gone.append), None)
    update = NS(effective_chat=NS(id=1), effective_user=USER)
    asyncio.run(c.forget(update, NS(bot=bot, args=[])))
    assert not gone
    asyncio.run(c.forget(update, NS(bot=bot, args=["ja"])))
    assert gone == [1]


def test_every_message_finds_its_handler_and_groups_find_none():
    handlers = []
    coach.register(NS(add_handler=handlers.append), None, None, "42")
    from telegram import Chat, Message, MessageEntity, Update, User

    def handler(text, kind="private"):
        entities = [MessageEntity("bot_command", 0, len(text))] if text[0] == "/" else []
        message = Message(
            1, datetime.datetime.now(), Chat(5, kind), from_user=User(5, "x", False), text=text, entities=entities
        )
        message.set_bot(NS(username="bot"))
        found = [h for h in handlers if h.check_update(Update(1, message=message)) not in (None, False)]
        return found[0].callback.__name__ if found else None

    texts = ["/start", "/next", "/exam", "/fehler", "/tabellen", "/loeschen", "Hallo"]
    assert [handler(t) for t in texts] == ["ask", "ask", "ask", "mistakes", "tables", "forget", "answer"]
    assert handler("Hallo", "group") is None


def test_the_prompt_has_no_open_placeholders():
    text = coach.PROMPT.format(source="", context="", talk="", heard="", ignore="", kinds="", tables="")
    assert not re.search(r"\{\w+\}", text)


def test_a_changed_text_is_never_called_right():
    r = result(heard="Ich gehe Hause", corrected="Ich gehe nach Hause")
    assert "Alles richtig" not in coach.reply_text(r, False)


def test_a_wrong_word_is_not_scheduled_but_politeness_is():
    state = {}
    coach.remember(result(mistake("word_choice")), state, D)
    assert state["mistakes"] == {}
    coach.remember(result(mistake("word_choice", table="polite")), state, D)
    assert "word_choice" in state["mistakes"]


def test_an_unclear_mistake_never_counts_as_passed():
    state = {
        "mistakes": {"case": {"seen": 1, "step": 1, "due": str(D), "examples": []}},
        "question": {"text": "?", "kind": "case"},
    }
    coach.remember(result(mistake("case", sure=False), used=["case"]), state, D)
    assert state["mistakes"]["case"]["step"] == 1


def test_the_evening_question_comes_only_without_practice_and_stops_after_a_week():
    state = {"last": str(D)}
    asked = [n for n in range(40) if coach.evening_question(state, later(n))]
    assert asked == [1, 2, 3, 4, 5, 6, 7, 14]


def test_the_evening_repeats_a_question_that_is_still_open_today():
    state = {"last": str(later(-1))}
    question = coach.pick_question(state, D)
    assert coach.evening_question(state, D) == question


def test_answering_counts_as_practice():
    _, db = send(Teacher(result()), text="Ich fahre mit dem Zug")
    assert coach.evening_question(db.state, coach.today()) is None


def test_a_model_that_hangs_is_replaced_by_the_next_one(monkeypatch):
    monkeypatch.setattr(coach, "SLOW", 0.01)

    async def ask(model):
        await asyncio.sleep(5 if model == "hangs" else 0)
        return model

    assert asyncio.run(coach.Teacher("key")._first(("hangs", "works"), ask)) == "works"


def test_the_last_three_exchanges_are_remembered_with_their_corrections():
    db, teacher = Db(), Teacher(result(mistake("case")))
    for _ in range(4):
        send(teacher, db, text="Ich fahre mit den Zug")
    assert [len(c["talk"]) for c in teacher.calls] == [0, 1, 2, 3] and len(db.talk) == 3
    assert db.talk[0][0] == "Ich fahre mit den Zug" and "mit den Zug -> mit dem Zug: rule of case" in db.talk[0][1]
    send(Teacher(result(answer="Because mit takes the dative.")), db, text="why?")
    assert db.talk[-1][1] == "Because mit takes the dative."


def test_mistakes_in_a_german_question_are_saved_and_the_bots_own_question_stays_open():
    pending = {"text": "Wem haben Sie geholfen?", "kind": "case"}
    db = Db(
        {"question": pending, "mistakes": {"case": {"seen": 1, "step": 1, "due": str(coach.today()), "examples": []}}}
    )
    r = result(
        mistake("verb_position", wrong="Warum das ist", right="Warum ist das"), used=["case"], answer="Because ..."
    )
    sent, _ = send(Teacher(r), db, text="Warum das ist mit dem Zug?")
    assert [s[0] for s in sent] == ["send_message", "send_message"]
    assert sent[0][1] == "Because ..." and "Warum das ist" in sent[1][1]
    assert db.state["question"] == pending and "verb_position" in db.state["mistakes"]
    assert db.state["mistakes"]["case"]["step"] == 1  # a question is not the answer to the bot's question


def test_a_question_without_german_mistakes_gets_only_the_answer():
    sent, db = send(Teacher(result(answer="Because ...")), text="why?")
    assert len(sent) == 1 and not db.state["mistakes"]
