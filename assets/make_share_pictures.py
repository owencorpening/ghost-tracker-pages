#!/usr/bin/env python3
"""Draws the pictures a chat or a social site shows for a link to each page.

    python3 assets/make_share_pictures.py

Writes assets/share-*.png, 1200 by 630. Needs Google Chrome. Run it after a
change to the words below, and look at the pictures before you commit them.
"""
import html
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PICTURES = {
    "index": ("Know when your email is opened, and when it only looks that way.", "A Gmail add-on"),
    "privacy": ("Privacy policy", "What Ghost Tracker collects, and how to have it deleted"),
    "terms": ("Terms of service", "The terms for using Ghost Tracker"),
    "support": ("Help", "Setting up, what the alerts mean, and what to do when one doesn't arrive"),
}
PAGE = """<!DOCTYPE html><meta charset="utf-8"><style>
body { margin: 0; width: 1200px; height: 630px; box-sizing: border-box; padding: 80px 90px; background: #FAF9F6;
       color: #1E2226; font-family: system-ui, "Segoe UI", Roboto, sans-serif; border-bottom: 18px solid #4B3F72; }
.mark { display: flex; align-items: center; gap: 22px; font-size: 40px; font-weight: 700; color: #4B3F72; }
.mark i { position: relative; width: 56px; height: 56px; border-radius: 12px; background: #4B3F72; }
.mark i::after { content: ""; position: absolute; right: 8px; top: 8px; width: 16px; height: 16px;
                 border-radius: 3px; background: #D9A93A; }
h1 { font-size: 72px; line-height: 1.15; margin: 70px 0 26px; }
p { font-size: 36px; line-height: 1.35; margin: 0; color: #5A5F66; }
</style><div class="mark"><i></i>Ghost Tracker</div><h1>%s</h1><p>%s</p>"""

with tempfile.TemporaryDirectory() as tmp:
    for name, words in PICTURES.items():
        source = Path(tmp, f"{name}.html")
        source.write_text(PAGE % tuple(html.escape(w) for w in words), encoding="utf-8")
        subprocess.run(["google-chrome", "--headless=new", "--hide-scrollbars", f"--user-data-dir={tmp}/profile",
                        "--window-size=1200,630", f"--screenshot={HERE / f'share-{name}.png'}", source.as_uri()],
                       check=True, stderr=subprocess.DEVNULL)
        print(f"wrote assets/share-{name}.png")
