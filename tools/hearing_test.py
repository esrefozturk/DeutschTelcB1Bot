"""Does the model hear a learner's mistakes, or does it silently repair them? Speaks texts with known mistakes and compares.

    ~/.venvs/inherited/bin/python tools/hearing_test.py OUT [model ...]
Two voices: espeak (robotic, but says exactly what is written) and Gemini's voice (natural, may itself repair a mistake).
"""

import concurrent.futures as cf
import json
import os
import pathlib
import re
import subprocess
import sys
import wave

sys.path.insert(0, os.path.expanduser("~/scripts"))
import env_store
from google import genai
from google.genai import types

OUT = pathlib.Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
MODELS = sys.argv[2:] or ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
client = genai.Client(api_key=env_store.get("GEMINI_TEST_API_KEY"))
# text as the learner says it, and the wrong words that must be heard
CLIPS = {
    "dative": (
        "Ich bin mit den Zug nach Hamburg gefahren. Dort habe ich bei meine Schwester gewohnt. Wir haben mit die Kinder gespielt.",
        ["mit den zug", "bei meine schwester", "mit die kinder"],
    ),
    "adjective": (
        "Ich habe ein neue Auto gekauft. Es hat eine großen Tür. Ich trinke gern kalte Wasser.",
        ["ein neue auto", "eine großen tür", "kalte wasser"],
    ),
    "verbs": (
        "Gestern ich habe Fußball gespielt. Danach habe ich nach Hause gegangen. Meine Frau haben gekocht.",
        ["gestern ich habe", "danach habe ich nach hause gegangen", "frau haben gekocht"],
    ),
    "order": (
        "Ich lerne Deutsch, weil ich brauche die Prüfung. Ich denke, dass die Sprache ist schwer. Wenn ich habe Zeit, ich lese ein Buch.",
        ["weil ich brauche die prüfung", "dass die sprache ist schwer", "wenn ich habe zeit"],
    ),
    "gender": (
        "Der Wohnung ist sehr klein. Ich habe die Tisch gekauft. Das Frau neben mir war nett.",
        ["der wohnung", "die tisch", "das frau"],
    ),
    "correct": (
        "Heute habe ich lange gearbeitet. Danach bin ich mit dem Bus nach Hause gefahren. Ich habe einen kleinen Salat gegessen.",
        [],
    ),
}
PROMPT = """The audio is a German learner (B1) speaking freely. Learners make grammar mistakes, and the mistakes are what we need.
1. "heard": write down word for word what was really said. Do NOT repair anything: keep wrong articles, wrong endings, wrong verb forms and wrong word order exactly as spoken.
2. "corrected": the same text in correct, simple standard German. Change only what is wrong.
3. "mistakes": one entry per grammar mistake: {"wrong": words as spoken, "right": corrected words, "kind": one of case, gender, adjective, verb, word order, preposition, other}. An empty list if there is none.
Return JSON with these three keys."""


def speak(name, voice):
    path = OUT / f"{name}_{voice}.wav"
    if path.exists():
        return path
    text = CLIPS[name][0]
    if voice == "espeak":
        subprocess.run(["espeak-ng", "-v", "de", "-s", "135", "-w", str(path), text], check=True)
        return path
    r = client.models.generate_content(
        model="gemini-2.5-flash-preview-tts",
        contents="Read exactly as written, including the grammar mistakes, slowly: " + text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Charon"))
            ),
        ),
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
        w.writeframes(r.candidates[0].content.parts[0].inline_data.data)
    return path


def listen(name, voice, model):
    audio = types.Part.from_bytes(data=speak(name, voice).read_bytes(), mime_type="audio/wav")
    r = client.models.generate_content(
        model=model,
        contents=[audio, PROMPT],
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0),
    )
    return json.loads(r.text)


def plain(t):
    return re.sub(r"[^\wäöüß ]", "", t.lower())


jobs = [(n, v, m) for m in MODELS for v in ("espeak", "gemini") for n in CLIPS]
with cf.ThreadPoolExecutor(6) as pool:
    list(pool.map(lambda nv: speak(*nv), [(n, v) for v in ("espeak", "gemini") for n in CLIPS]))
    results = list(pool.map(lambda j: listen(*j), jobs))
(OUT / "results.json").write_text(json.dumps([[*j, r] for j, r in zip(jobs, results)], ensure_ascii=False, indent=1))
for m in MODELS:
    for v in ("espeak", "gemini"):
        found = wanted = extra = 0
        for (n, vv, mm), r in zip(jobs, results):
            if (vv, mm) != (v, m):
                continue
            missed = [w for w in CLIPS[n][1] if w not in plain(r["heard"])]
            wanted += len(CLIPS[n][1])
            found += len(CLIPS[n][1]) - len(missed)
            extra += len(r["mistakes"]) if n == "correct" else 0
            if missed or (n == "correct" and r["mistakes"]):
                print("   ", m, v, n, "| not heard:", missed, "| heard:", r["heard"][:170])
        print(f"{m} {v}: {found} of {wanted} mistakes heard, {extra} invented in the correct text")
