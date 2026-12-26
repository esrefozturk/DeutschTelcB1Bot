"""Draws the bot's profile photo (assets/profile.png, 640x640). Telegram crops it to a circle.
A speech bubble with an umlaut: "speak German". ~/.venvs/playwright/bin/python tools/draw_logo.py assets/profile.png"""

import sys

from playwright.sync_api import sync_playwright

BUBBLE = "M160 178 h320 a56 56 0 0 1 56 56 v168 a56 56 0 0 1 -56 56 h-150 l-86 78 v-78 h-84 a56 56 0 0 1 -56 -56 v-168 a56 56 0 0 1 56 -56 z"
U = '<g fill="none" stroke="{c}" stroke-width="40" stroke-linecap="round"><path d="M256 298 v56 a64 64 0 0 0 128 0 v-56"/></g><circle cx="276" cy="238" r="23" fill="{d}"/><circle cx="364" cy="238" r="23" fill="{e}"/>'
SVG = (
    '<rect width="640" height="640" fill="#ffc91f"/><g transform="translate(320 330) scale(1.14) translate(-320 -335)">'
    f'<path d="{BUBBLE}" fill="#16181d"/>' + U.format(c="#ffffff", d="#ff4b55", e="#ff4b55") + "</g>"
)
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 640, "height": 640})
    page.set_content(f'<body style="margin:0"><svg width="640" height="640">{SVG}</svg>')
    page.screenshot(path=sys.argv[1])
    b.close()
