"""The grammar tables the bot sends, as plain text (owner 01.01.2027: no pictures, text only).
In a cell, *word* is bold."""

import html
import re

CASES = ["*Nominativ*\nwer? was?", "*Akkusativ*\nwen? was?", "*Dativ*\nwem?", "*Genitiv*\nwessen?"]
DER = ["der die das die", "den die das die", "dem der dem den", "des der des der"]
EIN = ["ein eine ein keine", "einen eine ein keine", "einem einer einem keinen", "eines einer eines keiner"]
GENDERS = ["", "m", "f", "n", "Plural"]


def grid(rows):
    return [[c, *r.split()] for c, r in zip(CASES, rows)]


# name: (title, header, rows, note)
TABLES = {
    "case_der": (
        "der / die / das",
        GENDERS,
        grid(DER),
        "Dativ Plural: Nomen meistens + -n: mit den Kinder*n*",
    ),
    "case_ein": ("ein / kein", GENDERS, grid(EIN), "Auch: mein, dein, sein, ihr, unser, Ihr"),
    "adjective_der": (
        "Adjektiv nach der / die / das",
        GENDERS,
        grid(["-e -e -e -en", "-en -e -e -en", "-en -en -en -en", "-en -en -en -en"]),
        "der gut*e* Wein · mit dem gut*en* Wein",
    ),
    "adjective_ein": (
        "Adjektiv nach ein / kein / mein",
        GENDERS,
        grid(["-er -e -es -en", "-en -e -es -en", "-en -en -en -en", "-en -en -en -en"]),
        "ein gut*er* Wein · ein gut*es* Brot",
    ),
    "adjective_none": (
        "Adjektiv ohne Artikel",
        GENDERS,
        grid(["-er -e -es -e", "-en -e -es -e", "-em -er -em -en", "-en -er -en -er"]),
        "gut*er* Wein · mit kalt*em* Wasser",
    ),
    "verb_position": (
        "Verb auf Position 2",
        ["1", "Verb", "Mitte", "Ende"],
        [
            ["Ich", "*bin*", "gestern zu Hause", "*geblieben*"],
            ["Gestern", "*bin*", "ich zu Hause", "*geblieben*"],
            ["Heute", "*muss*", "ich lange", "*arbeiten*"],
            ["Am Montag", "*rufe*", "ich den Arzt", "*an*"],
        ],
        "",
    ),
    "clause_order": (
        "Wo steht das Verb?",
        ["Wort", "Verb", "Beispiel"],
        [
            ["*und, aber, denn, oder*", "Position 2", "…, aber ich *habe* keine Zeit."],
            ["*weil, dass, wenn, als, obwohl*", "am Ende", "…, weil ich keine Zeit *habe*."],
            ["*deshalb, trotzdem, dann*", "direkt danach", "Deshalb *bleibe* ich hier."],
            ["*um … zu*", "Infinitiv am Ende", "…, um Deutsch zu *lernen*."],
        ],
        "",
    ),
    "verb_form": (
        "Verbformen",
        ["", "sein", "haben", "müssen", "wohnen"],
        [
            ["*ich*", "bin", "habe", "muss", "wohn*e*"],
            ["*du*", "bist", "hast", "musst", "wohn*st*"],
            ["*er, sie, es*", "ist", "hat", "muss", "wohn*t*"],
            ["*wir, sie, Sie*", "sind", "haben", "müssen", "wohn*en*"],
            ["*ihr*", "seid", "habt", "müsst", "wohn*t*"],
        ],
        "",
    ),
    "perfekt": (
        "Perfekt",
        ["", "Beispiel"],
        [
            ["*ge…t*", "ich habe *ge*mach*t*"],
            ["*ge…en*", "ich habe *ge*seh*en*"],
            ["*trennbar: -ge-*", "ich habe ein*ge*kauft"],
            ["*be-, ver-, er-, -ieren:* kein ge-", "ich habe besucht, ich habe telefoniert"],
            ["*sein:* Bewegung, Veränderung, bleiben", "ich *bin* gefahren, ich *bin* aufgewacht, ich *bin* geblieben"],
        ],
        "",
    ),
    "preposition_case": (
        "Präposition und Fall",
        ["", "Präpositionen"],
        [
            ["*immer Akkusativ*", "für, ohne, durch, gegen, um"],
            ["*immer Dativ*", "mit, nach, bei, seit, von, zu, aus"],
            ["*Wohin?* Akkusativ", "in, an, auf, neben: Ich stelle die Lampe neben *den* Tisch."],
            ["*Wo?* Dativ", "in, an, auf, neben: Die Lampe steht neben *dem* Tisch."],
        ],
        "Verben mit Dativ: helfen, danken, gefallen, gehören, antworten",
    ),
    "place_preposition": (
        "Wo? Wohin? Woher?",
        ["", "Wo?", "Wohin?", "Woher?"],
        [
            ["*Zuhause*", "zu Hause", "nach Hause", "von zu Hause"],
            ["*Stadt*", "in Berlin", "nach Berlin", "aus Berlin"],
            ["*Land mit Artikel*", "in der Türkei", "in die Türkei", "aus der Türkei"],
            ["*Arbeit*", "bei der Arbeit", "zur Arbeit", "von der Arbeit"],
            ["*Person*", "beim Arzt", "zum Arzt", "vom Arzt"],
            ["*Gebäude*", "im Supermarkt", "in den Supermarkt", "aus dem Supermarkt"],
        ],
        "",
    ),
    "verb_preposition": (
        "Verb + Präposition",
        ["", "Beispiel"],
        [
            ["*warten auf* + Akk.", "Ich warte *auf den* Bus."],
            ["*sich freuen auf* + Akk.", "Ich freue mich *auf den* Urlaub."],
            ["*sich interessieren für* + Akk.", "Ich interessiere mich *für* Musik."],
            ["*denken an* + Akk.", "Ich denke *an* meine Familie."],
            ["*Angst haben vor* + Dat.", "Ich habe Angst *vor der* Prüfung."],
        ],
        "",
    ),
    "article_gender": (
        "der, die oder das? (meistens)",
        ["", "Endung", "Beispiel"],
        [
            ["*der*", "Tage, Monate, Männer, oft \u2011er", "der Montag, der Lehrer"],
            [
                "*die*",
                "\u2011ung, \u2011heit, \u2011keit, \u2011schaft, \u2011tion, oft \u2011e",
                "die Wohnung, die Lampe",
            ],
            ["*das*", "\u2011chen, \u2011um, Verb als Nomen", "das Mädchen, das Essen"],
        ],
        "Das letzte Wort entscheidet: die Karte → die Fahr*karte*",
    ),
    "pronoun": (
        "Pronomen",
        ["Nom.", "Akk.", "Dativ", "Possessiv"],
        [
            ["*ich*", "mich", "mir", "mein"],
            ["*du*", "dich", "dir", "dein"],
            ["*er*", "ihn", "ihm", "sein"],
            ["*sie* (eine Frau)", "sie", "ihr", "ihr"],
            ["*wir*", "uns", "uns", "unser"],
            ["*Sie*", "Sie", "Ihnen", "Ihr"],
        ],
        "er, sie, Sie → *sich*: Er freut *sich*.",
    ),
    "polite": (
        "Höflich und „würde“",
        ["", "Beispiel"],
        [
            ["*Bitte*", "*Könnten* Sie mir bitte helfen?"],
            ["*Wunsch*", "Ich *hätte* gern einen Termin."],
            ["*Vorschlag*", "Wir *könnten* ins Kino gehen."],
            ["*Meinung*", "Ich *würde* lieber zu Hause bleiben."],
            ["*nicht real*", "Wenn ich Zeit *hätte*, *würde* ich kommen."],
        ],
        "",
    ),
}


def rich(text: str) -> str:
    return re.sub(r"\*(.+?)\*", r"<b>\1</b>", html.escape(text))


def table_text(name: str) -> str:
    """One line per row, readable on a phone: '<b>Akkusativ</b> (wen? was?): den · die · das · die'."""
    title, head, rows, note = TABLES[name]
    lines = [f"📋 <b>{rich(title)}</b>"]
    if len(head) > 2:
        lines.append("<i>" + " · ".join(html.escape(h) for h in head[1:]) + "</i>")
    for first, *rest in rows:
        label, _, extra = first.partition("\n")
        label = rich(label) + (f" ({html.escape(extra)})" if extra else "")
        lines.append(f"• {label}: " + " · ".join(rich(c) for c in rest))
    if note:
        lines.append(f"\n<i>{rich(note)}</i>")
    return "\n".join(lines)
