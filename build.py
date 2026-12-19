#!/usr/bin/env python3
"""Builds index.html from src/index.template.html and site.json.

    python3 build.py          write index.html
    python3 build.py --check  exit 1 if index.html is out of step

No dependencies beyond the Python standard library. The page itself has
no JavaScript: every choice in site.json is settled here, at build time.
"""
import html
import json
import sys
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent
UNDECIDED = {
    "yearly_price_usd": "yearly price",
    "free_emails_per_month": "free emails a month",
    "fair_use_emails_per_month": "fair-use cap",
    "install_url": "Marketplace listing (install link)",
    "contact_email": "contact address",
    "site_url": "product domain",
}


def money(n):
    return f"${n:g}" if float(n) != int(n) else f"${int(n)}"


def render(cfg):
    e = html.escape
    price = money(cfg["monthly_price_usd"])

    plan_lines = []
    cap = cfg.get("fair_use_emails_per_month")
    if cap:
        plan_lines.append(f"Up to {int(cap)} tracked emails a month")
    else:
        plan_lines.append("No monthly limit on tracked emails")
    plan_lines += [
        "Alerts for later opens too, each labeled by who loaded it",
        "Cancel any time from the link in your alert emails",
    ]
    plan_list = "\n".join(f"          <li>{e(x)}</li>" for x in plan_lines)

    yearly = cfg.get("yearly_price_usd")
    yearly_line = (f'\n        <p class="small">Or {e(money(yearly))} a year.</p>'
                   if yearly else "")

    free = cfg.get("free_emails_per_month")
    if free:
        free_block = (
            '\n      <div class="plan">\n'
            '        <h3>Free</h3>\n'
            '        <p class="price">$0</p>\n'
            f'        <p>{int(free)} tracked emails a month, with the same honest alerts. '
            'When they run out, you get one note saying so, not silence.</p>\n'
            '      </div>')
    else:
        free_block = ""

    install = cfg.get("install_url")
    if install:
        cta = (f'<a class="button" href="{e(install, quote=True)}">'
               'Install the Gmail add-on</a>')
        cta_note = "Free to install. You choose the plan inside Gmail."
    else:
        cta = '<span class="button disabled" aria-disabled="true">Not open to the public yet</span>'
        cta_note = ("Ghost Tracker is in private testing. The Gmail add-on goes on "
                    "Google's Workspace Marketplace once testing is done.")

    contact = cfg.get("contact_email")
    contact_line = (f'\n    <p>Questions: <a href="mailto:{e(contact, quote=True)}">{e(contact)}</a></p>'
                    if contact else "")

    site = cfg.get("site_url")
    canonical = (f'\n  <link rel="canonical" href="{e(site, quote=True)}">' if site else "")

    draft_bar = ('\n  <div class="draft">Draft: the price and plan on this page are not final.</div>'
                 if cfg.get("draft") else "")

    tpl = Template((ROOT / "src" / "index.template.html").read_text())
    return tpl.substitute(
        price=e(price), plan_list=plan_list, yearly_line=yearly_line,
        free_block=free_block, cta=cta, cta_note=e(cta_note),
        contact_line=contact_line, canonical=canonical, draft_bar=draft_bar,
    )


def main():
    cfg = json.loads((ROOT / "site.json").read_text())
    out = render(cfg)
    target = ROOT / "index.html"
    if "--check" in sys.argv:
        if not target.exists() or target.read_text() != out:
            print("index.html is out of step with site.json: run python3 build.py")
            return 1
        print("index.html is up to date")
        return 0
    target.write_text(out)
    print(f"wrote {target.name}")
    open_items = [label for key, label in UNDECIDED.items() if not cfg.get(key)]
    if cfg.get("draft"):
        open_items.insert(0, "draft bar is on (price not final)")
    if open_items:
        print("not decided yet, left off the page: " + "; ".join(open_items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
