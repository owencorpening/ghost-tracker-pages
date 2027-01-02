#!/usr/bin/env python3
"""Tests for build.py and the pages it makes.

    python3 tests/test_build.py

Python's standard library only. Every build runs on a temporary copy, so the
pages in the repo are never written.
"""
import datetime
import html
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
BUILT = ["index.html", "privacy.html", "terms.html", "support.html"]
BY_HAND = ["success.html", "cancel.html"]
NEEDED, CAN_WAIT = True, False

# For each setting that may be null: a value, whether it must be filled in
# before draft is false, the text it puts on each page, and the placeholder shown there instead.
SETTINGS = {
    "yearly_price_usd": (30, CAN_WAIT, {"index.html": "Or $30 a year."}, None),
    "free_emails_per_month": (7, CAN_WAIT, {"index.html": "7 tracked emails a month, with"}, None),
    "fair_use_emails_per_month": (450, CAN_WAIT, {"index.html": "Up to 450 tracked emails a month"}, None),
    "install_url": ("https://example.com/install", CAN_WAIT, {"index.html": "Install the Gmail add-on"}, None),
    "contact_email": ("help@example.com", NEEDED, dict.fromkeys(BUILT, "help@example.com"), "[contact address not set]"),
    "site_url": ("https://ghost.example/", CAN_WAIT, {}, None),
    "operator_name": ("Kim Example", NEEDED, dict.fromkeys(["privacy.html", "terms.html"], "run by Kim Example"), "[operator name not set]"),
    "privacy_effective_date": ("May 1, 2031", NEEDED, {"privacy.html": "Effective May 1, 2031."}, "[effective date not set]"),
    "terms_effective_date": ("June 2, 2032", NEEDED, {"terms.html": "Effective June 2, 2032."}, "[effective date not set]"),
    "governing_law": ("the State of Example", NEEDED, {"terms.html": "the laws of the State of Example."}, "[governing law not set]"),
    "refund_note": ("We refund whole months.", NEEDED, {"terms.html": "We refund whole months."}, "[refund policy not set]"),
}
# Settings the pages need that aren't in the list above keep their value from site.json.
COMMITTED = {k: v for k, v in json.loads((ROOT / "site.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}
# For each feature that may not be out yet: the sections its switch adds, and
# text that only it puts on a page.
SWITCHES = {
    "notifications": {"privacy.html": ("notifications", "two keys that your browser makes"), "support.html": ("notifications", "Switch to notifications")},
    "outlook_addin": {"privacy.html": ("outlook", "ReadWriteItem"), "support.html": ("outlook", "start a new email in Outlook")},
    "gmail_extension": {"privacy.html": ("extension", "at most 3,000 conversations"), "support.html": ("extension", "✓✓ green")},
}
OFF, ON = dict.fromkeys(SWITCHES, False), dict.fromkeys(SWITCHES, True)
NULLS = {**COMMITTED, **dict.fromkeys(SETTINGS), **OFF, "draft": True, "monthly_price_usd": 3}
FILLED = {**NULLS, "draft": False, **{key: s[0] for key, s in SETTINGS.items()}}
MUST = [key for key, s in SETTINGS.items() if s[1]]
CANONICAL = {"index.html": "https://ghost.example/", **{p: f"https://ghost.example/{p}" for p in BUILT[1:]}}


class Page(HTMLParser):
    """A page as a browser reads it: its text, its tags and their attributes."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.source, self.tags, self.parts, self.css, self.todos = source, [], [], [], []
        self.inside = []
        self.feed(source)
        self.close()
        self.text = re.sub(r"\s+", " ", "".join(self.parts))
        self.ids = {a["id"] for _, a in self.tags if a.get("id")}
        self.links = [a["href"] for t, a in self.tags if t == "a" and "href" in a]

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag in ("style", "title", "span"):
            self.inside.append("todo" if dict(attrs).get("class") == "todo" else tag)

    def handle_endtag(self, tag):
        if tag in ("style", "title", "span") and self.inside:
            self.inside.pop()

    def handle_data(self, data):
        where = self.inside[-1] if self.inside else ""
        if where == "style":
            self.css.append(data)
        elif where != "title":
            self.parts.append(data)
            if where == "todo":
                self.todos.append(data)

    def has_class(self, name):
        return any(name in (a.get("class") or "").split() for _, a in self.tags)

    def canonical(self):
        return [a["href"] for t, a in self.tags if t == "link" and a.get("rel") == "canonical"]


LEGAL = ("privacy", "terms")


def wording(name):
    """Everything a template's body says, one line of the template a line."""
    source = (ROOT / "src" / f"{name}.template.html").read_text(encoding="utf-8")
    lines = "".join(Page(source[source.index("<body>"):]).parts).splitlines()
    return "".join(" ".join(line.split()) + "\n" for line in lines if line.strip())


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ghost-pages-")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        shutil.copy(ROOT / "build.py", self.dir)
        shutil.copy(ROOT / "site.json", self.dir)
        shutil.copytree(ROOT / "src", self.dir / "src")
        for name in BUILT + BY_HAND:
            shutil.copy(ROOT / name, self.dir)

    def run_build(self, *args):
        return subprocess.run([sys.executable, "-B", "build.py", *args], cwd=self.dir, capture_output=True, text=True, encoding="utf-8", timeout=60)

    def settings(self, cfg):
        (self.dir / "site.json").write_text(cfg if isinstance(cfg, str) else json.dumps(cfg), encoding="utf-8")

    def files(self):
        """Every file there is, hidden ones too, with its bytes."""
        return {str(p.relative_to(self.dir)): p.read_bytes() for p in self.dir.rglob("*") if p.is_file()}

    def build(self, cfg):
        """Builds the pages and returns them read, with the list of what's undecided."""
        self.settings(cfg)
        r = self.run_build()
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        self.said = r.stdout
        pages = {name: Page((self.dir / name).read_text(encoding="utf-8")) for name in BUILT}
        return pages, self.listed(r.stdout)

    def listed(self, said):
        """The settings the list names: those to fill in, then those that can wait."""
        waiting = re.search(r"^Can stay null for now: (.*)$", said, re.M)
        return re.findall(r"^  (\w+): ", said, re.M) + (waiting[1].split(", ") if waiting else [])


class Settings(Case):
    def assertUndecided(self, pages, listed, open_keys):
        self.assertEqual(sorted(listed), sorted(open_keys))
        self.assertEqual("Still to fill in" in self.said, bool(set(MUST) & open_keys))
        for name, page in pages.items():
            expected = {SETTINGS[k][3] for k in open_keys if name in SETTINGS[k][2] and SETTINGS[k][3] and name != "index.html"}
            self.assertEqual(set(page.todos), expected, name)
        for key, (_, _, shown, _) in SETTINGS.items():
            for name, text in shown.items():
                self.assertEqual(text in pages[name].text, key not in open_keys, f"{key} on {name}")
        for name, page in pages.items():
            self.assertEqual(page.canonical(), [] if "site_url" in open_keys else [CANONICAL[name]])

    def test_every_setting_null(self):
        pages, listed = self.build(NULLS)
        self.assertUndecided(pages, listed, set(SETTINGS))
        index = pages["index.html"].text
        self.assertIn("Not open to the public yet", index)
        self.assertIn("No monthly limit on tracked emails", index)
        for word in ("Questions:", "$0", "a year", "not set"):
            self.assertNotIn(word, index)

    def test_every_setting_filled(self):
        pages, listed = self.build(FILLED)
        self.assertUndecided(pages, listed, set())
        self.assertNotIn("Not open to the public yet", pages["index.html"].text)
        self.assertNotIn("No monthly limit", pages["index.html"].text)

    def test_each_setting_alone(self):
        for key in SETTINGS:
            with self.subTest(key):
                pages, listed = self.build({**NULLS, key: FILLED[key]})
                self.assertUndecided(pages, listed, set(SETTINGS) - {key})

    def test_each_setting_the_only_one_missing(self):
        for key in SETTINGS:
            with self.subTest(key):
                pages, listed = self.build({**FILLED, key: None, "draft": key in MUST})
                self.assertUndecided(pages, listed, {key})

    def test_the_install_button_goes_where_it_should(self):
        self.assertIn("https://example.com/install", self.build(FILLED)[0]["index.html"].links)

    def test_prices(self):
        for value, shown in ((3, "$3"), (3.0, "$3"), (3.5, "$3.50"), (4.99, "$4.99"), (1234.5, "$1234.50")):
            with self.subTest(value):
                index = self.build({**NULLS, "monthly_price_usd": value, "yearly_price_usd": value})[0]["index.html"].text
                self.assertIn(f"Monthly {shown} a month", index)
                self.assertIn(f"Or {shown} a year.", index)

    def test_draft(self):
        for draft in (True, False):
            pages, _ = self.build({**FILLED, "draft": draft})
            self.assertEqual('set "draft" to false' in self.said, draft)
            for name, page in pages.items():
                self.assertEqual(page.has_class("draft"), draft, name)
                self.assertEqual("Draft: " in page.text, draft, name)

    def test_values_come_out_as_text(self):
        odd = """<b>"Zoë" & 'Søn'</b> $5 $price $$ ${x} &amp; ñ!"""
        plain = self.build(FILLED)[0]
        keys = ["operator_name", "governing_law", "refund_note"]
        pages = self.build({**FILLED, **dict.fromkeys(keys, odd)})[0]
        self.assertIn(f"run by {odd}", pages["privacy.html"].text)
        for start in ("run by ", "the laws of "):
            self.assertIn(start + odd, pages["terms.html"].text)
        self.assertEqual(pages["terms.html"].text.count(odd), 3)
        for name in BUILT:
            # No value added a tag or an attribute.
            self.assertEqual(pages[name].tags, plain[name].tags, name)

    def test_values_stay_inside_their_attributes(self):
        url = """https://example.com/?a="1"&b=<2>&c='$price'&d=é"""
        email = """"o'b&<$x>"@exämple.com"""
        pages = self.build({**FILLED, "install_url": url, "site_url": url, "contact_email": email})[0]
        self.assertIn(url, pages["index.html"].links)
        self.assertEqual(pages["index.html"].canonical(), [url])
        self.assertEqual(pages["terms.html"].canonical(), [url + "/terms.html"])
        plain = self.build(FILLED)[0]
        for name in BUILT:
            self.assertIn(f"mailto:{email}", pages[name].links)
            self.assertIn(email, pages[name].text)
            self.assertEqual([(t, sorted(a)) for t, a in pages[name].tags], [(t, sorted(a)) for t, a in plain[name].tags], name)


class Rehearsal(Case):
    """The day the last settings are filled in. Everybody in here is made up."""

    VALUES = {
        "operator_name": "Kim Example",
        "contact_email": "help@ghost.example",
        "privacy_effective_date": "May 1, 2031",
        "terms_effective_date": "May 1, 2031",
        "governing_law": "the State of Example, USA",
        "refund_note": "We don't refund part months. Write to us if something went wrong.",
    }
    LEFT_OVER = r"(?i)not set\]|not decided|not final|\bdraft:|\bnull\b|\bTBD\b|\bTODO\b|[$]\{?[a-z]|[.][.]"

    def fill_in(self, **changes):
        """Changes the real site.json where a person would, and leaves its notes and the rest as they are."""
        text = (ROOT / "site.json").read_text(encoding="utf-8")
        for key, value in {**self.VALUES, "draft": False, **changes}.items():
            written = json.dumps(value, ensure_ascii=False)
            text, count = re.subn(rf'^(  "{key}": ).*?(,?)$', lambda m: m[1] + written + m[2], text, flags=re.M)
            self.assertEqual(count, 1, key)
        self.settings(text)
        return text

    def finished(self, **changes):
        pages, listed = self.build(self.fill_in(**changes))
        self.assertEqual(set(listed) & set(MUST), set())
        for name, page in pages.items():
            self.assertEqual(page.todos, [], name)
            self.assertFalse(page.has_class("draft") or page.has_class("todo"), name)
            self.assertNotRegex(page.text, self.LEFT_OVER, name)
        return pages

    def refused(self, *args):
        """Runs a build that must stop, and returns the settings it names as still null."""
        before = self.files()
        r = self.run_build(*args)
        self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)
        self.assertEqual(self.files(), before)
        return re.findall(r"^    (\w+): ", r.stderr, re.M)

    def test_these_are_the_settings_that_need_filling_in(self):
        self.assertEqual(sorted(self.VALUES), sorted(MUST))

    def test_all_filled_in(self):
        pages = self.finished()
        for words in ("Still to fill in", "Look again"):
            self.assertNotIn(words, self.said)
        self.assertIn("Effective May 1, 2031. Back to", pages["privacy.html"].text)
        self.assertIn("Ghost Tracker is run by Kim Example, one person", pages["privacy.html"].text)
        self.assertIn('run by Kim Example ("we").', pages["terms.html"].text)
        self.assertIn("the laws of the State of Example, USA. If they change", pages["terms.html"].text)
        self.assertIn("you've paid for. We don't refund part months. Write to us if something went wrong.", pages["terms.html"].text)
        for name, page in pages.items():
            self.assertIn("mailto:help@ghost.example", page.links, name)
        r = self.run_build("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Still to fill in", r.stdout)

    def test_one_missing_stops_the_build_and_is_named(self):
        for key in MUST:
            self.fill_in(**{key: None})
            for args in ((), ("--check",)):
                with self.subTest(key, args=args):
                    self.assertEqual(self.refused(*args), [key])

    def test_draft_set_to_false_first_names_them_all(self):
        self.fill_in(**dict.fromkeys(MUST))
        self.assertEqual(sorted(self.refused()), sorted(MUST))

    def test_a_past_date_is_pointed_out_until_it_is_on_the_page(self):
        def written(days):
            d = datetime.date.today() + datetime.timedelta(days=days)
            return f"{d:%B} {d.day}, {d.year}"

        dates = {"privacy_effective_date": written(-2), "terms_effective_date": written(2)}
        said = f'Look again: "privacy_effective_date" is {written(-2)}, which is already past.'
        self.fill_in(**dates)
        r = self.run_build("--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn(said, r.stdout)
        pages = self.finished(**dates)
        self.assertIn(said, self.said)
        self.assertEqual(self.said.count("Look again"), 1)
        self.assertIn(f"Effective {written(-2)}.", pages["privacy.html"].text)
        self.finished(**dates)
        self.assertNotIn("Look again", self.said)

    def test_long_names_quotes_and_accents(self):
        refund = """Say "refund" to Zoë, and we'll look at it."""
        for name in ("Bartholomew Maximilian Featherstonehaugh-Cholmondeley van der Example the Third, " * 3 + "Esq.",
                     'Zoë "Ghost" O’Example-Núñez', "Example & Søns <Testing>, Inc."):
            with self.subTest(name):
                pages = self.finished(operator_name=name, refund_note=refund)
                self.assertIn(f"is run by {name}, one person", pages["privacy.html"].text)
                self.assertIn(f'is run by {name} ("we").', pages["terms.html"].text)
                self.assertIn(refund, pages["terms.html"].text)

    def test_an_address_that_is_not_one(self):
        for address in ("help at ghost.example", "help@ghost", "ghost.example", "mailto:help@ghost.example"):
            with self.subTest(address):
                self.fill_in(contact_email=address)
                self.assertEqual(self.refused(), [])
                self.assertIn('"contact_email" must be one email address', self.run_build().stderr)

    def test_the_check_lists_what_is_missing_and_still_passes_while_draft_is_true(self):
        self.build({**FILLED, "draft": True, "refund_note": None, "operator_name": None})
        r = self.run_build("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.listed(r.stdout)), ["operator_name", "refund_note"])


class Switches(Case):
    def assertShown(self, pages, on):
        for key, places in SWITCHES.items():
            for name, (section, text) in places.items():
                with self.subTest(key, page=name, on=sorted(on)):
                    self.assertEqual(section in pages[name].ids, key in on)
                    self.assertEqual(text in pages[name].text, key in on)
        for name, page in pages.items():
            self.assertNotRegex(page.source, r"<!--\s*(if|end)\b", name)

    def test_each_alone_all_and_none(self):
        for on in [(), *((key,) for key in SWITCHES), tuple(SWITCHES)]:
            self.assertShown(self.build({**FILLED, **OFF, **dict.fromkeys(on, True)})[0], on)

    def test_all_off_is_the_page_without_any_of_the_new_text(self):
        """Merging publishes the site, so a switch that is off may not change a byte."""
        self.build({**COMMITTED, **OFF})
        off = {name: (self.dir / name).read_bytes() for name in BUILT}
        for name in BUILT:
            file = self.dir / f"src/{name.replace('.html', '.template.html')}"
            text = file.read_bytes().decode("utf-8")
            text = re.sub(r"<!-- if \w+ -->\n.*?<!-- end -->\n", "", text, flags=re.S)
            file.write_bytes(re.sub(r"<!-- (if not \w+|end) -->\n", "", text).encode("utf-8"))
        self.build({**COMMITTED, **ON})  # nothing is left for a switch to add
        self.assertEqual({name: (self.dir / name).read_bytes() for name in BUILT}, off)

    def test_only_the_privacy_and_help_pages_change(self):
        off, on = self.build(NULLS)[0], self.build({**NULLS, **ON})[0]
        self.assertEqual([name for name in BUILT if off[name].source != on[name].source], ["privacy.html", "support.html"])

    def test_the_new_text_has_no_placeholder_and_no_repeated_id(self):
        for cfg in (ON, *({key: True} for key in SWITCHES)):
            pages, listed = self.build({**FILLED, **cfg})
            self.assertEqual(listed, [])
            for name, page in pages.items():
                self.assertEqual(page.todos, [], name)
                self.assertNotRegex(page.text, r"(?i)not set\]|\bTODO\b|\bTBD\b|\{\{|lorem", name)
                ids = [a["id"] for _, a in page.tags if a.get("id")]
                self.assertEqual(len(ids), len(set(ids)), name)

    def test_tags_are_closed_in_every_mix(self):
        """A part that starts inside one element and ends in another would only show when switched."""
        for number in range(2 ** len(SWITCHES)):
            cfg = {key: bool(number >> i & 1) for i, key in enumerate(SWITCHES)}
            for name, page in self.build({**FILLED, **cfg})[0].items():
                for tag in ("section", "ul", "ol", "li", "table", "tr", "th", "td", "p", "h2", "strong", "a", "code"):
                    opened = sum(t == tag for t, _ in page.tags)
                    self.assertEqual(opened, page.source.count(f"</{tag}>"), f"{tag} in {name}, {cfg}")

    def test_the_alert_settings_link_has_one_name(self):
        for on, name in ((False, "Instant alerts or one daily summary"), (True, "Instant alerts, notifications or one daily summary")):
            text = self.build({**NULLS, "notifications": on})[0]["support.html"].text
            self.assertIn(f'use the "{name}" link', text)
            self.assertEqual("Instant alerts or one daily summary" in text, not on)


class Refusals(Case):
    def assertRefused(self, *said, args=()):
        before = self.files()
        r = self.run_build(*args)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        for text in said:
            self.assertIn(text, r.stderr)
        self.assertEqual(self.files(), before)

    def test_unknown_and_misspelt(self):
        self.settings({**NULLS, "colour": "red", "refund_notes": "None."})
        for args in ((), ("--check",)):
            self.assertRefused('"colour" isn\'t a setting', '"refund_notes" isn\'t a setting', args=args)
        self.settings({("refund_notes" if k == "refund_note" else k): v for k, v in NULLS.items()})
        self.assertRefused('"refund_note" is missing. Is it the one spelt "refund_notes"?')

    def test_missing(self):
        for key in NULLS:
            with self.subTest(key):
                self.settings({k: v for k, v in NULLS.items() if k != key})
                self.assertRefused(f'"{key}" is missing')

    def test_wrong_type(self):
        wrong = {
            "draft": [None, "false", 0],
            **{key: [None, "true", 1, "2027-01-05"] for key in SWITCHES},
            "monthly_price_usd": [None, "3", "$3", True, 0, -3, 2.999, float("nan"), float("inf")],
            "yearly_price_usd": ["30", False, 0],
            "free_emails_per_month": ["7", 0.5, 0.0, False, True, -1],
            "fair_use_emails_per_month": ["450", 1e3],
            "install_url": ["", "example.com", "http://example.com", "javascript:alert(1)", "https://", "https://a b"],
            "contact_email": ["", "help", "a@b@c", "@example.com", "Kim <kim@example.com>", ["a@b"],
                              "help@example", "help@example.com.", "help@example.com,", "help@example..com", "mailto:help@example.com"],
            "site_url": ["ghost.example", 5],
            "operator_name": ["", " Kim", "Kim\nExample", 5, {}, "TBD", "not decided"],
            "privacy_effective_date": [20310501, "", "2031-05-01", "5/1/2031", "May 1 2031", "May 1, 2031.", "may 1, 2031", "May 01, 2031", "1 May 2031"],
            "terms_effective_date": [False, "February 30, 2031", "Jan 5, 2031"],
            "governing_law": ["  ", "the State of Example.", "the laws of Example", "Laws of Example"],
            "refund_note": [True, "Two\nlines.", "We refund whole months", "TBD."],
        }
        self.assertEqual(set(wrong), {"draft", "monthly_price_usd", *SETTINGS, *SWITCHES})
        for key, values in wrong.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.settings({**NULLS, key: value})
                    self.assertRefused(f'"{key}" must be ')

    def test_no_free_tier_is_a_decision(self):
        pages, undecided = self.build({**NULLS, "free_emails_per_month": 0})
        self.assertNotIn("free_emails_per_month", undecided)
        self.assertNotIn("$0", pages["index.html"].text)

    def test_broken_json(self):
        self.settings('{"draft": true,\n "monthly_price_usd": }')
        self.assertRefused("isn't valid JSON: line 2")
        self.settings('{"monthly_price_usd": 3, "monthly_price_usd": 5}')
        self.assertRefused('has "monthly_price_usd" twice')
        self.settings("[]")
        self.assertRefused("must be a list of settings")

    def test_missing_files(self):
        for name in ["site.json", *(f"src/{p.replace('.html', '.template.html')}" for p in BUILT)]:
            with self.subTest(name):
                file = self.dir / name
                kept = file.read_bytes()
                file.unlink()
                self.assertRefused(f"{name} is missing")
                file.write_bytes(kept)

    def test_broken_template(self):
        file = self.dir / "src/support.template.html"
        kept = file.read_text(encoding="utf-8")
        file.write_text(kept + "$prize", encoding="utf-8")
        self.assertRefused("src/support.template.html uses $prize")
        file.write_text(kept + "costs $5", encoding="utf-8")
        self.assertRefused("src/support.template.html: Invalid placeholder", "as $$")

    def test_broken_parts(self):
        file = self.dir / "src/privacy.template.html"
        kept = file.read_text(encoding="utf-8")
        for added, said in (
            ("<!-- if notification -->\nx\n<!-- end -->\n", '"notification" isn\'t one of notifications'),
            ("<!-- if notifications -->\nx\n", "has no end"),
            ("<!-- if notifications -->\n<!-- if outlook_addin -->\n<!-- end -->\n", "has no end"),
            ("<!-- end -->\n", "has no if before it"),
            ("x <!-- if notifications -->\n", "must be alone on its line"),
            ("<!-- if notifications and outlook_addin -->\n", "must be alone on its line"),
        ):
            with self.subTest(added):
                file.write_text(kept + added, encoding="utf-8")
                self.assertRefused("src/privacy.template.html", said)

    def test_a_page_that_cannot_be_written_leaves_the_others_as_they_were(self):
        self.settings(FILLED)
        # The third page to be written.
        (self.dir / ".terms.html.new").mkdir()
        before = self.files()
        self.assertRefused("The pages can't be written")
        self.assertEqual(self.files(), before)

    def test_a_misspelt_option_builds_nothing(self):
        self.settings(FILLED)
        self.assertRefused("--chek", args=("--chek",))


class Check(Case):
    def test_the_committed_pages_are_up_to_date(self):
        before = self.files()
        r = self.run_build("--check")
        self.assertEqual((r.returncode, r.stdout.splitlines()[0]), (0, "pages are up to date"), r.stderr)
        self.assertEqual(self.files(), before)

    def test_a_build_gives_the_committed_pages_byte_for_byte(self):
        before = self.files()
        self.assertEqual(self.run_build().returncode, 0)
        self.assertEqual(self.files(), before)

    def test_any_page_out_of_step_fails_and_stays(self):
        changes = {"changed": lambda b: b.replace(b"Ghost", b"Goast", 1), "Windows line ends": lambda b: b.replace(b"\n", b"\r\n"), "gone": None}
        for name in BUILT:
            for what, change in changes.items():
                with self.subTest(name, change=what):
                    file = self.dir / name
                    kept = file.read_bytes()
                    file.write_bytes(change(kept)) if change else file.unlink()
                    before = self.files()
                    r = self.run_build("--check")
                    self.assertEqual(r.returncode, 1)
                    self.assertTrue(r.stdout.startswith(f"{name} out of step"), r.stdout)
                    self.assertEqual(self.files(), before)
                    file.write_bytes(kept)

    def test_a_changed_price_is_out_of_step(self):
        cfg = json.loads((self.dir / "site.json").read_text(encoding="utf-8"))
        self.settings({**cfg, "monthly_price_usd": 4})
        r = self.run_build("--check")
        self.assertEqual((r.returncode, r.stdout.split(" out of")[0]), (1, "index.html"))


class Pages(Case):
    def check_each(self, check):
        """Runs check(name, page, pages) on all six: as committed, and with everything null and filled."""
        by_hand = {name: Page((ROOT / name).read_text(encoding="utf-8")) for name in BY_HAND}
        sets = {
            "committed": {n: Page((ROOT / n).read_text(encoding="utf-8")) for n in BUILT},
            "null": self.build(NULLS)[0],
            "filled": self.build(FILLED)[0],
            "every feature on": self.build({**FILLED, **ON})[0],
            **{f"{key} on": self.build({**FILLED, key: True})[0] for key in SWITCHES},
        }
        for which, built in sets.items():
            pages = {**built, **by_hand}
            for name, page in pages.items():
                with self.subTest(name, settings=which):
                    check(name, page, pages)

    def test_no_javascript(self):
        def check(_name, page, _pages):
            for tag, attrs in page.tags:
                self.assertNotEqual(tag, "script")
                self.assertEqual([a for a in attrs if a.startswith("on")], [], tag)
                self.assertFalse([v for v in attrs.values() if v and v.strip().lower().startswith("javascript:")], tag)

        self.check_each(check)

    def test_nothing_is_loaded_from_another_address(self):
        def check(_name, page, _pages):
            css = " ".join([*page.css, *(a["style"] for _, a in page.tags if a.get("style"))])
            loads = [a or b for a, b in re.findall(r"""url\(\s*['"]?([^'")]+)|@import\s+['"]([^'"]+)""", css)]
            for tag, attrs in page.tags:
                self.assertNotIn(tag, ("iframe", "object", "embed", "base", "form"))
                self.assertNotEqual((attrs.get("http-equiv") or "").lower(), "refresh")
                loads += [attrs[a] for a in ("src", "srcset", "poster", "background") if attrs.get(a)]
                if tag == "link" and attrs.get("rel") != "canonical":
                    loads.append(attrs["href"])
            for address in loads:
                self.assertTrue(address.startswith("data:"), address)

        self.check_each(check)

    def test_every_link_between_the_pages_opens(self):
        def check(name, page, pages):
            self.assertTrue(page.links, "no links at all")
            for link in page.links:
                if re.match(r"https://|mailto:", link):
                    continue
                self.assertNotRegex(link, r"^[a-z]+:|^/")
                target, _, anchor = link.partition("#")
                target = {"": name, "./": "index.html"}.get(target, unquote(target))
                self.assertIn(target, pages, link)
                if anchor:
                    self.assertIn(anchor, pages[target].ids, link)

        self.check_each(check)

    def test_each_page_has_its_own_title_description_and_share_picture(self):
        seen = {"title": [], "description": [], "picture": []}

        def check(name, page, _pages):
            meta = {a.get("property") or a.get("name"): a.get("content") for t, a in page.tags if t == "meta"}
            title = re.search(r"<title>(.+?)</title>", page.source)[1]
            self.assertEqual(html.unescape(title), meta["og:title"])
            self.assertEqual(meta["description"], meta["og:description"])
            site, _, picture = meta["og:image"].partition("/assets/")
            self.assertTrue(site.startswith("https://"), site)
            self.assertEqual(meta["og:url"], f"{site}/{'' if name == 'index.html' else name}")
            size = struct.unpack(">II", (ROOT / "assets" / picture).read_bytes()[16:24])
            self.assertEqual(size, (1200, 630), picture)
            if page.source == (ROOT / name).read_text(encoding="utf-8"):
                for kind, value in (("title", title), ("description", meta["description"]), ("picture", picture)):
                    seen[kind].append((name, value))

        self.check_each(check)
        for kind, found in seen.items():
            own = {name: value for name, value in found if kind != "picture" or name in BUILT}
            self.assertGreaterEqual(len(own), len(BUILT), kind)
            self.assertEqual(len(set(own.values())), len(own), f"two pages share a {kind}")

    def test_what_a_screen_reader_and_the_keyboard_need(self):
        def check(_name, page, _pages):
            tags = [t for t, _ in page.tags]
            self.assertEqual(dict(page.tags[0][1]), {"lang": "en"})
            self.assertEqual((tags.count("main"), tags.count("h1")), (1, 1))
            levels = [int(t[1]) for t in tags if re.fullmatch("h[1-6]", t)]
            self.assertEqual(levels[0], 1)
            for above, below in zip(levels, levels[1:]):
                self.assertLessEqual(below, above + 1, "a heading level is skipped")
            self.assertFalse([a for t, a in page.tags if t == "th" and a.get("scope") != "row"])
            css = " ".join(page.css)
            self.assertIn(":focus-visible { outline: 3px", css)
            self.assertNotIn("nowrap", css)
            # Text in px ignores the reader's text size.
            self.assertEqual(re.findall(r"font(?:-size)?:[^;}]*\dpx[^;}]*", css), [])

        self.check_each(check)


class Wording(unittest.TestCase):
    """The privacy policy and the terms, word for word. tests/wording/ holds
    what they say, with every switch's text in it, so a change to the layout
    can't change them by accident. If you mean to change what they say, change
    the effective date too, and run: python3 tests/test_build.py --save-wording"""

    def test_the_policy_and_the_terms_say_what_they_said(self):
        for name in LEGAL:
            saved = (ROOT / "tests" / "wording" / f"{name}.txt").read_text(encoding="utf-8")
            self.assertEqual(wording(name).split("\n"), saved.split("\n"), Wording.__doc__)


if __name__ == "__main__":
    if sys.argv[1:] == ["--save-wording"]:
        for legal in LEGAL:
            (ROOT / "tests" / "wording" / f"{legal}.txt").write_text(wording(legal), encoding="utf-8")
    else:
        unittest.main()
