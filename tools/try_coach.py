"""Real answers through the real model, to judge the corrections. Writes OUT/report.md (uses GEMINI_TEST_API_KEY).

~/.venvs/telc/bin/python tools/try_coach.py OUT"""

import asyncio
import datetime
import os
import pathlib
import subprocess
import sys
import time

sys.path[:0] = [str(pathlib.Path(__file__).parents[1]), os.path.expanduser("~/scripts")]
import env_store

import coach

OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
# (kind being checked, question, answer, spoken?)
SAMPLES = [
    (
        "open",
        "Was haben Sie am letzten Wochenende gemacht?",
        "Am Wochenende ich habe mit meine Frau spazieren gegangen. Danach wir haben Kaffee getrunken in ein kleine Café.",
        True,
    ),
    (
        "open",
        "Arbeiten Sie lieber zu Hause oder im Büro? Warum?",
        "Ich arbeite lieber zu Hause, weil ich habe dort mehr Ruhe. Aber im Büro ich kann mit die Kollegen sprechen.",
        True,
    ),
    (
        "open",
        "Wie wohnen Sie, und was gefällt Ihnen an Ihrer Wohnung?",
        "Ich wohne in einer kleinen Wohnung in Berlin. Mir gefällt der große Balkon, weil ich dort im Sommer frühstücken kann.",
        True,
    ),
    (
        "case",
        "Wem haben Sie zuletzt geholfen, und wie?",
        "Ich habe meinen Bruder geholfen. Er hat ein neue Wohnung gekauft und ich habe mit die Möbel geholfen.",
        True,
    ),
    (
        "perfekt",
        "Wohin sind Sie zuletzt gereist, und was haben Sie dort gemacht?",
        "Ich bin nach Ankara geflogen. Dort habe ich meine Mutter besucht und wir haben viel gegessen.",
        True,
    ),
    (
        "place_preposition",
        "Wohin gehen Sie heute oder morgen, und wo waren Sie gestern?",
        "Heute gehe ich zu Hause und morgen gehe ich in Supermarkt. Gestern war ich in die Arbeit.",
        True,
    ),
    (
        "open",
        "Ihre Heizung ist kaputt. Was sagen Sie Ihrem Vermieter?",
        "Hallo, meine Heizung funktioniert nicht seit zwei Tage. Ich will dass Sie kommen und reparieren.",
        False,
    ),
    (
        "connector",
        "Wozu lernen Sie Deutsch? Antworten Sie mit „um … zu“.",
        "Ich lerne Deutsch für die Prüfung bestehen und für in Deutschland besser leben.",
        False,
    ),
    (
        "open",
        "",
        "Gestern habe ich ein interessantes Buch gelesen. Es handelt um eine Familie, die nach Amerika umziehen.",
        False,
    ),
    ("open", "", "what is the difference between als and wenn?", False),
    ("open", "", "Meine Tochter heißt Ela und sein Hobby ist malen. Sie malt jeden Tag eine Bild.", False),
    (
        "adjective_ending",
        "Welche Kleidung tragen Sie heute? Nennen Sie auch die Farben.",
        "Ich trage eine blaue Hose, ein weißes Hemd und schwarzen Schuhe.",
        True,
    ),
]


def spoken(i, text):
    wav, ogg = OUT / f"{i}.wav", OUT / f"{i}.ogg"
    subprocess.run(["espeak-ng", "-v", "de", "-s", "140", "-w", str(wav), text], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-c:a", "libopus", str(ogg)], check=True)
    return ogg.read_bytes()


async def main():
    teacher, day = coach.Teacher(env_store.get("GEMINI_TEST_API_KEY")), datetime.date(2026, 12, 26)

    async def one(i, kind, question, answer, voice):
        start = time.time()
        r = await teacher.check(
            text="" if voice else answer, audio=spoken(i, answer) if voice else b"", question=question
        )
        checked = time.time()
        state = {
            "question": {"text": question, "kind": kind},
            "mistakes": {kind: {"seen": 1, "step": 0, "due": str(day), "examples": []}} if kind != "open" else {},
        }
        m = coach.pick_mistake(r, state)
        learned = coach.remember(r, state, day)
        size = len(await teacher.speak(r["corrected"])) if r["mistakes"] else 0
        steps = {k: (v["step"], v["due"]) for k, v in state["mistakes"].items()}
        return [
            f"## {i + 1}. {'voice' if voice else 'text'} | checked: {kind} | {question}",
            f"SAID: {answer}",
            "",
            coach.reply_text(r, voice),
            "",
            coach.explanation_text(r, m, learned),
            "",
            f"TABLE: {coach.table_for(m) if m else '-'}",
            f"ALL: {[(x['kind'], x['wrong'], x['right'], x['sure']) for x in r['mistakes']]}",
            f"USED: {r['used']} | NEXT: {steps} | check {checked - start:.1f} s, voice {time.time() - checked:.1f} s, {size // 1000} KB",
            "",
        ]

    parts = await asyncio.gather(*(one(i, *sample) for i, sample in enumerate(SAMPLES)))
    lines = [line for part in parts for line in part]
    (OUT / "report.md").write_text("\n".join(lines))


asyncio.run(main())
