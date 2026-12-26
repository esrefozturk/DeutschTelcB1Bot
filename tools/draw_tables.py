"""Draws the fixed grammar tables the bot sends (assets/tables/*.png), readable on a phone.

    ~/.venvs/playwright/bin/python tools/draw_tables.py
Colours follow the ending everywhere: der blue, die red, das green, den purple, dem orange, des yellow, no ending grey.
In a cell, *word* is bold."""

import html
import pathlib
import re

from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).parents[1] / "assets/tables"
COLOR = {
    "r": ("#8db8ec", "#123a6b"),
    "e": ("#f29ca6", "#6e1622"),
    "s": ("#93d3a2", "#164a26"),
    "n": ("#c2a3ec", "#3a1d70"),
    "m": ("#f7b26a", "#6b3a06"),
    "g": ("#f4e07a", "#5c4a05"),
    "0": ("#d9dde2", "#3e4c59"),
}
ARTICLE = {"der": "r", "die": "e", "das": "s", "den": "n", "dem": "m", "des": "g"}
ENDING = {"-er": "r", "-e": "e", "-es": "s", "-en": "n", "-em": "m"}
CASES = ["*Nominativ*\nwer? was?", "*Akkusativ*\nwen? was?", "*Dativ*\nwem?", "*Genitiv*\nwessen?"]
DER = ["der die das die", "den die das die", "dem der dem den", "des der des der"]
EIN = ["ein eine ein keine", "einen eine ein keine", "einem einer einem keinen", "eines einer eines keiner"]
GENDERS = ["", "m", "f", "n", "Plural"]


def grid(rows, colors=None):
    return [[c, *r.split()] for c, r in zip(CASES, rows)], colors or [r.split() for r in rows]


def adjective(rows):
    cells, _ = grid(rows)
    return cells, [[ENDING[e] for e in r.split()] for r in rows]


der_colors = [[ARTICLE[a] for a in r.split()] for r in DER]
ein_colors = [["0" if w == "ein" else c for w, c in zip(r.split(), cs)] for r, cs in zip(EIN, der_colors)]
# name: (title, header, rows, colours of the cells after the first column or None, note)
TABLES = {
    "case_der": (
        "der / die / das",
        GENDERS,
        *grid(DER, der_colors),
        "Dativ Plural: Nomen meistens + -n: mit den Kinder*n*",
    ),
    "case_ein": ("ein / kein", GENDERS, *grid(EIN, ein_colors), "Auch: mein, dein, sein, ihr, unser, Ihr"),
    "adjective_der": (
        "Adjektiv nach der / die / das",
        GENDERS,
        *adjective(["-e -e -e -en", "-en -e -e -en", "-en -en -en -en", "-en -en -en -en"]),
        "der gut*e* Wein · mit dem gut*en* Wein",
    ),
    "adjective_ein": (
        "Adjektiv nach ein / kein / mein",
        GENDERS,
        *adjective(["-er -e -es -en", "-en -e -es -en", "-en -en -en -en", "-en -en -en -en"]),
        "ein gut*er* Wein · ein gut*es* Brot",
    ),
    "adjective_none": (
        "Adjektiv ohne Artikel",
        GENDERS,
        *adjective(["-er -e -es -e", "-en -e -es -e", "-em -er -em -en", "-en -er -en -er"]),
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
        None,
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
        None,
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
        None,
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
        None,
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
        None,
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
        None,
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
        None,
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
        "first",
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
        None,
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
        None,
        "",
    ),
}
CSS = """body{margin:0;background:#fff;font-family:'Noto Sans','DejaVu Sans',sans-serif;color:#3e4c59} main{width:760px;padding:22px;box-sizing:border-box}
h1{font-size:32px;margin:0 0 14px;text-align:center} table{width:100%;border-collapse:separate;border-spacing:4px;font-size:25px;line-height:1.3}
th{background:#e4e7eb;padding:10px 8px;font-size:22px} th:empty{background:none} td{background:#f3f5f7;padding:13px 10px}
.grid td{text-align:center;font-weight:bold;font-size:31px;padding:15px 4px} .grid td:first-child{background:#e4e7eb;font-weight:normal;font-size:19px}
p{font-size:23px;margin:14px 0 0;text-align:center}"""


def rich(text):
    return re.sub(r"\*(.+?)\*", r"<b>\1</b>", html.escape(text)).replace("\n", "<br>")


def page_html(title, head, rows, colors, note):
    def style(i, j):
        key = (
            colors[i][j - 1]
            if isinstance(colors, list) and j
            else rows[i][0].strip("*")
            if colors == "first" and not j
            else None
        )
        key = ARTICLE.get(key, key)
        return f' style="background:{COLOR[key][0]};color:{COLOR[key][1]}"' if key else ""

    body = "".join(
        "<tr>" + "".join(f"<td{style(i, j)}>{rich(c)}</td>" for j, c in enumerate(r)) + "</tr>"
        for i, r in enumerate(rows)
    )
    kind = "grid" if isinstance(colors, list) else ""
    return (
        f'<html lang="de"><style>{CSS}</style><main><h1>{rich(title)}</h1><table class="{kind}"><tr>{"".join(f"<th>{h}</th>" for h in head)}</tr>{body}</table>'
        + (f"<p>{rich(note)}</p>" if note else "")
        + "</main></html>"
    )


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 760, "height": 400}, device_scale_factor=1.5)
        for name, table in TABLES.items():
            page.set_content(page_html(*table))
            page.locator("main").screenshot(path=OUT / f"{name}.png")
        browser.close()
    print(len(TABLES), "tables")
