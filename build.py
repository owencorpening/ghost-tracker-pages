#!/usr/bin/env python3
"""Builds index.html, privacy.html, terms.html and support.html from
src/*.template.html and site.json.

    python3 build.py          write index.html
    python3 build.py --check  exit 1 if either page is out of step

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
    "operator_name": "operator name (privacy policy)",
    "privacy_effective_date": "privacy policy effective date",
    "terms_effective_date": "terms effective date",
    "governing_law": "governing law (terms)",
    "refund_note": "refund policy (terms)",
}


def todo(label):
    """A visible marker for a decision site.json leaves open (privacy page)."""
    return f'<span class="todo">[{html.escape(label)} not set]</span>'


def render_privacy(cfg):
    e = html.escape
    contact = cfg.get("contact_email")
    contact_html = (f'<a href="mailto:{e(contact, quote=True)}">{e(contact)}</a>'
                    if contact else todo("contact address"))
    operator = cfg.get("operator_name")
    date = cfg.get("privacy_effective_date")
    site = cfg.get("site_url")
    canonical = (f'\n  <link rel="canonical" href="{e(site.rstrip("/") + "/privacy.html", quote=True)}">'
                 if site else "")
    draft_bar = ('\n  <div class="draft">Draft: this policy is not final.</div>'
                 if cfg.get("draft") else "")
    tpl = Template((ROOT / "src" / "privacy.template.html").read_text())
    return tpl.substitute(
        contact=contact_html,
        operator=e(operator) if operator else todo("operator name"),
        effective_date=e(date) if date else todo("effective date"),
        canonical=canonical, draft_bar=draft_bar,
    )


def page_common(cfg, filename, draft_text):
    e = html.escape
    contact = cfg.get("contact_email")
    site = cfg.get("site_url")
    return {
        "contact": (f'<a href="mailto:{e(contact, quote=True)}">{e(contact)}</a>'
                    if contact else todo("contact address")),
        "canonical": (f'\n  <link rel="canonical" href="{e(site.rstrip("/") + "/" + filename, quote=True)}">'
                      if site else ""),
        "draft_bar": (f'\n  <div class="draft">{e(draft_text)}</div>' if cfg.get("draft") else ""),
    }


def render_terms(cfg):
    e = html.escape
    operator = cfg.get("operator_name")
    date = cfg.get("terms_effective_date")
    law = cfg.get("governing_law")
    refunds = cfg.get("refund_note")
    tpl = Template((ROOT / "src" / "terms.template.html").read_text())
    return tpl.substitute(
        page_common(cfg, "terms.html", "Draft: these terms are not final."),
        operator=e(operator) if operator else todo("operator name"),
        effective_date=e(date) if date else todo("effective date"),
        governing_law=e(law) if law else todo("governing law"),
        refunds=e(refunds) if refunds else todo("refund policy"),
    )


def render_support(cfg):
    tpl = Template((ROOT / "src" / "support.template.html").read_text())
    return tpl.substitute(page_common(cfg, "support.html", "Draft: Ghost Tracker is not open to the public yet."),
                          loads_per_hour=int(cfg["loads_per_hour"]))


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
        f"Up to {int(cfg['loads_per_hour'])} loads an hour recorded and alerted per account",
        "Alerts for later opens too, each labeled by who loaded it",
        "Instant alerts, or one daily summary",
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
    pages = {"index.html": render(cfg), "privacy.html": render_privacy(cfg),
             "terms.html": render_terms(cfg), "support.html": render_support(cfg)}
    if "--check" in sys.argv:
        stale = [name for name, out in pages.items()
                 if not (ROOT / name).exists() or (ROOT / name).read_text() != out]
        if stale:
            print(", ".join(stale) + " out of step with site.json: run python3 build.py")
            return 1
        print("pages are up to date")
        return 0
    for name, out in pages.items():
        (ROOT / name).write_text(out)
        print(f"wrote {name}")
    open_items = [label for key, label in UNDECIDED.items() if not cfg.get(key)]
    if cfg.get("draft"):
        open_items.insert(0, "draft bar is on (price not final)")
    if open_items:
        print("not decided yet (left off index.html, highlighted on the other pages): " + "; ".join(open_items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
