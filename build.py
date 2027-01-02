#!/usr/bin/env python3
"""Builds index.html, privacy.html, terms.html and support.html from
src/*.template.html and site.json.

    python3 build.py          write the four pages
    python3 build.py --check  write nothing; exit 1 if a page is out of step

Either way it lists what is still to fill in, and it exits 2, and writes
nothing, if a setting or a template is wrong, or "draft" is false too early.

No dependencies beyond the Python standard library. The pages themselves have
no JavaScript: every choice in site.json is settled here, at build time.
Tests: python3 tests/test_build.py
"""
import argparse
import datetime
import difflib
import html
import json
import math
import os
import re
import sys
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent
# What must be filled in before "draft" can be false: the pages show a
# highlighted placeholder without it. Each with what to write.
NEEDED = {
    "operator_name": 'who runs Ghost Tracker, such as "Kim Example"',
    "contact_email": 'the support address, such as "help@example.com"',
    "privacy_effective_date": 'the day the privacy policy takes effect, such as "January 5, 2027"',
    "terms_effective_date": 'the day the terms take effect, such as "January 5, 2027"',
    "governing_law": 'what comes after "the laws of", such as "the State of Texas, USA"',
    "refund_note": "one or two whole sentences on refunds",
}
# These may be null on the finished pages too, which read right without them.
CAN_WAIT = ("yearly_price_usd", "free_emails_per_month", "fair_use_emails_per_month", "install_url", "site_url")
UNDECIDED = (*NEEDED, *CAN_WAIT)


class BuildError(Exception):
    """Something to put right before the pages can be built. The message is for the person building."""


def is_price(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            and v > 0 and round(v, 2) == v)


def is_count(v):
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def is_line(v):
    return isinstance(v, str) and v != "" and v == v.strip() and "\n" not in v and "\r" not in v


def is_address(v):
    return is_line(v) and v.startswith("https://") and len(v) > 8 and not any(c.isspace() for c in v)


def is_email(v):
    if not is_line(v) or any(c.isspace() for c in v) or v.count("@") != 1 or v.lower().startswith("mailto:"):
        return False
    name, domain = v.split("@")
    parts = domain.split(".")
    return name != "" and len(parts) > 1 and all(part.replace("-", "").isalnum() for part in parts)


def day(v):
    """The day a date such as "January 5, 2027" stands for, or None if it isn't written like that."""
    try:
        found = datetime.datetime.strptime(v, "%B %d, %Y").date()
    except (TypeError, ValueError):
        return None
    return found if f"{found:%B} {found.day}, {found.year}" == v else None


def is_law(v):
    """The page says "governed by the laws of", this, and a full stop."""
    return is_line(v) and not v.endswith(".") and not re.match(r"(the )?laws? of\b", v, re.I)


def is_sentences(v):
    return is_line(v) and re.search(r"""[.!?]["'”’)]*$""", v) is not None


def is_decided(v):
    """Not a note to oneself, which would end up on the page."""
    return not (isinstance(v, str) and re.fullmatch(r"\W*(tbd|tbc|todo|null|none|n/?a|not (set|decided)( yet)?|undecided)\W*", v, re.I))


PRICE = (is_price, "a number of dollars above 0, such as 3 or 3.5, with at most two decimals")
COUNT = (is_count, "a whole number above 0")
COUNT_OR_NONE = (lambda v: is_count(v) or (v == 0 and type(v) is int), "a whole number, 0 or more")
LINE = (is_line, "one line of text in quotes, with no space at either end")
DATE = (lambda v: day(v) is not None, "a real date written like January 5, 2027")
ADDRESS = (is_address, "an address that starts with https://")
# Features that aren't out yet. Each turns on its own text on the privacy and help pages.
SWITCHES = ("notifications", "outlook_addin", "gmail_extension")
SWITCH = (lambda v: isinstance(v, bool), "true or false")
SETTINGS = {
    **dict.fromkeys(SWITCHES, SWITCH),
    "draft": (lambda v: isinstance(v, bool), "true or false"),
    "monthly_price_usd": PRICE,
    "yearly_price_usd": PRICE,
    "free_emails_per_month": COUNT_OR_NONE,
    "fair_use_emails_per_month": COUNT,
    "loads_per_hour": COUNT,
    "alerts_per_hour": COUNT,
    "install_url": ADDRESS,
    "contact_email": (is_email, "one email address, such as help@example.com"),
    "site_url": ADDRESS,
    "operator_name": LINE,
    "privacy_effective_date": DATE,
    "terms_effective_date": DATE,
    "governing_law": (is_law, 'what comes after "the laws of" on the page, with no full stop, such as the State of Texas, USA'),
    "refund_note": (is_sentences, "one line of whole sentences, ending with a full stop"),
}


class Settings(dict):
    """site.json, remembering which settings the pages asked for."""

    def __init__(self, *args):
        super().__init__(*args)
        self.used = set()

    def get(self, key, default=None):
        self.used.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.used.add(key)
        return super().__getitem__(key)

    def __missing__(self, key):
        raise BuildError(f'site.json needs a change:\n  "{key}" is missing.')

    def unused(self):
        """Settings no page asks for: misspelt ones, mostly. A name that starts with _ is a note for people."""
        return [key for key in self if key not in self.used and key not in SETTINGS and not key.startswith("_")]


def refuse(problems):
    if problems:
        raise BuildError("site.json needs a change:\n" + "\n".join(p if p.startswith("  ") else "  " + p for p in problems))


def check_settings(cfg):
    """Every setting must be there and of the right kind; a wrong one would otherwise go unseen."""
    problems = []
    for key, (fits, what) in SETTINGS.items():
        if key not in cfg:
            near = difflib.get_close_matches(key, [k for k in cfg if k not in SETTINGS and not k.startswith("_")], 1)
            problems.append(f'"{key}" is missing.' + (f' Is it the one spelt "{near[0]}"?' if near else "")
                            + (" Use null if it isn't decided." if key in UNDECIDED else ""))
        elif not (fits(cfg[key]) and is_decided(cfg[key]) or (cfg[key] is None and key in UNDECIDED)):
            problems.append(f'"{key}" must be {what}' + (", or null if it isn't decided" if key in UNDECIDED else "")
                            + f", not {json.dumps(cfg[key], ensure_ascii=False)}.")
    refuse(problems)
    missing = [f"    {key}: {what}" for key, what in NEEDED.items() if cfg[key] is None]
    if missing and not cfg["draft"]:
        refuse(['"draft" can\'t be false until these are filled in:', *missing])


def no_repeats(pairs):
    """JSON quietly keeps the last of two settings with one name."""
    names = [k for k, _ in pairs]
    for name in names:
        if names.count(name) > 1:
            raise BuildError(f'site.json has "{name}" twice.')
    return dict(pairs)


def load_settings():
    try:
        cfg = json.loads((ROOT / "site.json").read_text(encoding="utf-8"), object_pairs_hook=no_repeats)
    except json.JSONDecodeError as e:
        raise BuildError(f"site.json isn't valid JSON: line {e.lineno}, column {e.colno}: {e.msg}.") from None
    if not isinstance(cfg, dict):
        raise BuildError("site.json must be a list of settings in { }.")
    check_settings(cfg)
    return Settings(cfg)


def todo(label):
    """A visible marker for a decision site.json leaves open (privacy page)."""
    return f'<span class="todo">[{html.escape(label)} not set]</span>'


def template(name, cfg):
    """A page's template, with only the text for the features that are switched on.

    A part starts with a line <!-- if NAME --> or <!-- if not NAME -->, and ends
    with a line <!-- end -->. Those lines never reach the page.
    """
    file = f"src/{name}.template.html"
    kept, part = [], None
    with open(ROOT / file, encoding="utf-8", newline="") as f:
        lines = f.read().splitlines(keepends=True)
    for number, line in enumerate(lines, 1):
        mark = re.fullmatch(r"\s*<!-- (?:(end)|if (not )?(\w+)) -->\s*", line)
        where = f"{file}, line {number}"
        if not mark:
            if re.search(r"<!--\s*(if|end)\b", line):
                raise BuildError(f"{where}: an if or end must be alone on its line, as <!-- if NAME --> or <!-- end -->.")
            if part is None or part[0]:
                kept.append(line)
        elif mark[1]:
            if part is None:
                raise BuildError(f"{where}: this end has no if before it.")
            part = None
        elif part is not None:
            raise BuildError(f"{where}: the if on line {part[1]} has no end.")
        elif mark[3] not in SWITCHES:
            raise BuildError(f'{where}: "{mark[3]}" isn\'t one of {", ".join(SWITCHES)}.')
        else:
            part = (cfg[mark[3]] != bool(mark[2]), number)
    if part is not None:
        raise BuildError(f"{file}: the if on line {part[1]} has no end.")
    return Template("".join(kept))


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
    draft_bar = ('\n  <aside class="draft" aria-label="Draft">Draft: this policy is not final.</aside>'
                 if cfg.get("draft") else "")
    tpl = template("privacy", cfg)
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
        "draft_bar": (f'\n  <aside class="draft" aria-label="Draft">{e(draft_text)}</aside>' if cfg.get("draft") else ""),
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
    tpl = template("support", cfg)
    return tpl.substitute(page_common(cfg, "support.html", "Draft: Ghost Tracker is not open to the public yet."),
                          loads_per_hour=int(cfg["loads_per_hour"]),
                          alerts_per_hour=int(cfg["alerts_per_hour"]))


def money(n):
    return f"${n:.2f}" if float(n) != int(n) else f"${int(n)}"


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
        f"Up to {int(cfg['loads_per_hour'])} loads and clicks an hour recorded per account",
        f"Up to {int(cfg['alerts_per_hour'])} alerts an hour one by one; the rest come together in one email",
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

    draft_bar = ('\n  <aside class="draft" aria-label="Draft">Draft: the price and plan on this page are not final.</aside>'
                 if cfg.get("draft") else "")

    tpl = Template((ROOT / "src" / "index.template.html").read_text())
    return tpl.substitute(
        price=e(price), plan_list=plan_list, yearly_line=yearly_line,
        free_block=free_block, cta=cta, cta_note=e(cta_note),
        contact_line=contact_line, canonical=canonical, draft_bar=draft_bar,
    )


# Where the site is until site_url is set. Share tags need whole addresses.
PAGES_URL = "https://owencorpening.github.io/ghost-tracker-pages"


def add_share_tags(name, page, cfg):
    """What a chat or a social site shows for a link to this page, from the page's own title and description."""
    title = re.search(r"<title>(.*?)</title>", page)
    about = re.search(r'<meta name="description" content="(.*?)">', page)
    if not title or not about:
        raise BuildError(f"src/{name}.template.html needs a title and a description.")
    site = html.escape((cfg.get("site_url") or PAGES_URL).rstrip("/"), quote=True)
    name_of_page = "" if name == "index" else f"{name}.html"
    tags = [("property", "og:type", "website"), ("property", "og:site_name", "Ghost Tracker"),
            ("property", "og:title", title[1]), ("property", "og:description", about[1]),
            ("property", "og:url", f"{site}/{name_of_page}"),
            ("property", "og:image", f"{site}/assets/share-{name}.png"),
            ("property", "og:image:width", "1200"), ("property", "og:image:height", "630"),
            ("property", "og:image:alt", title[1]), ("name", "twitter:card", "summary_large_image")]
    lines = "".join(f'\n  <meta {kind}="{key}" content="{value}">' for kind, key, value in tags)
    return page[:about.end()] + lines + page[about.end():]


def write_all(pages):
    """Puts the new pages in place only once every one of them is on disk."""
    new = {}
    try:
        for name, out in pages.items():
            path = ROOT / f".{name}.new"
            with open(path, "wb") as f:
                new[name] = path
                f.write(out.encode("utf-8"))
        for name, path in new.items():
            os.replace(path, ROOT / name)
    except OSError as e:
        raise BuildError(f"The pages can't be written: {e}") from None
    finally:
        for path in new.values():
            path.unlink(missing_ok=True)


def in_step(name, out):
    path = ROOT / name
    return path.is_file() and path.read_bytes() == out.encode("utf-8")


def still_open(cfg):
    """The list for the person filling in site.json."""
    missing = [key for key in NEEDED if cfg[key] is None]
    if missing:
        print('\nStill to fill in, in site.json:')
        for key in missing:
            print(f"  {key}: {NEEDED[key]}")
        print('Then set "draft" to false.')
    elif cfg["draft"]:
        print('\nEverything needed is filled in. To take the draft bar off, set "draft" to false.')
    waiting = [key for key in CAN_WAIT if cfg[key] is None]
    if waiting:
        print("Can stay null for now: " + ", ".join(waiting))


def new_past_dates(cfg):
    """A date already past that the page on disk doesn't have yet: a slip, perhaps. Later it's just how time goes."""
    for name in ("privacy", "terms"):
        date = cfg[f"{name}_effective_date"]
        path = ROOT / f"{name}.html"
        if date and day(date) < datetime.date.today() and not (path.is_file() and f"Effective {date}." in path.read_text(encoding="utf-8")):
            print(f'Look again: "{name}_effective_date" is {date}, which is already past.')


def build(check):
    cfg = load_settings()
    pages = {}
    for name, make in (("index", render), ("privacy", render_privacy), ("terms", render_terms), ("support", render_support)):
        try:
            pages[f"{name}.html"] = add_share_tags(name, make(cfg), cfg)
        except KeyError as e:
            raise BuildError(f"src/{name}.template.html uses ${e.args[0]}, which build.py doesn't fill in.") from None
        except ValueError as e:
            raise BuildError(f"src/{name}.template.html: {e}. Write a plain dollar sign as $$.") from None
    refuse([f'"{key}" isn\'t a setting any page uses. Is it misspelt?' for key in cfg.unused()])
    if check:
        stale = [name for name, out in pages.items() if not in_step(name, out)]
        if stale:
            print(", ".join(stale) + " out of step with site.json or src/: run python3 build.py")
            new_past_dates(cfg)
        else:
            print("pages are up to date")
        still_open(cfg)
        return 1 if stale else 0
    new_past_dates(cfg)
    write_all(pages)
    for name in pages:
        print(f"wrote {name}")
    still_open(cfg)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Builds the four pages from src/ and site.json.", allow_abbrev=False)
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if any of the four pages is out of step")
    args = parser.parse_args()
    try:
        return build(args.check)
    except FileNotFoundError as e:
        print(f"{Path(e.filename).relative_to(ROOT).as_posix()} is missing.", file=sys.stderr)
        return 2
    except BuildError as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
