# ghost-tracker-pages

Public pages for Ghost Tracker, served by GitHub Pages from `main`:

- `index.html`: the sign-up page (what it does, how it works, pricing, privacy)
- `privacy.html`: the full privacy policy (the URL for the Marketplace listing and the OAuth consent screen)
- `terms.html`: terms of service (the Marketplace listing's terms link)
- `support.html`: help and contact (the Marketplace listing's support link)
- `success.html`, `cancel.html`: where Stripe Checkout returns
- `assets/share-*.png`: the picture shown with a link to each page in a chat or on a social site, drawn by `assets/make_share_pictures.py`
- `assets/`: the add-on's icon (`icon-128.png`, also its `logoUrl`) and the Marketplace listing graphics (`icon-32/48/96/128.png`, `marketplace-banner-220x140.png`), exported from the Ghost Tracker brand kit

## Changing the pages

`index.html`, `privacy.html`, `terms.html` and `support.html` are generated. Edit the `src/*.template.html` files for wording or layout, and `site.json` for price, plan limits, install link, contact address, domain, operator name, the two effective dates, governing law and refund wording. Then:

```bash
python3 build.py            # writes the four pages and lists what's still to fill in
python3 build.py --check    # the same list, writes nothing; fails if any of the four is out of step
python3 tests/test_build.py # tests the builder on a temporary copy
```

A setting that is missing, misspelt or of the wrong kind stops the build before any page is written. Each pull request runs the tests and `--check`.

The privacy policy and the terms are also kept as plain text in `tests/wording/`, so a layout change can't alter what they say. If you change their wording on purpose, run `python3 tests/test_build.py --save-wording` and commit the result.

`notifications`, `outlook_addin` and `gmail_extension` in `site.json` are `false` until each is published. Change one to `true` and build: its text appears on the privacy and help pages. The text is already in the templates, between `<!-- if NAME -->` (or `<!-- if not NAME -->`) and `<!-- end -->`. A store that asks for the privacy policy needs the switch on before you submit. Change `privacy_effective_date` at the same time.

## Before Google's reviewers look

1. `python3 build.py --check` lists the settings still to fill in, with an example of each. There are six: operator name, contact address, the two effective dates, governing law and refund wording.
2. Fill them in in `site.json`, in quotes, and set `draft` to `false`.
3. `python3 build.py`. While one of the six is `null` and `draft` is `false`, it stops, names it and writes nothing. It also stops at a date not written like `January 5, 2027`, an address that isn't one, a full stop after the governing law (the page adds it) or a refund note without one. A date already past is only pointed out.
4. Look at `privacy.html` and `terms.html`, then commit `site.json` and the four pages.

The privacy policy goes on "one person, not a company with staff" after the operator name, so it fits a person's name. For a business name, change that sentence too.

## What the settings mean

`null` in `site.json` means not decided: the sign-up page leaves that part out, and the privacy, terms and support pages show a highlighted placeholder. `0` for `free_emails_per_month` means decided: no free tier. `draft: true` shows a "not final" bar at the top. Keep the plan numbers in step with the web app's Script Properties (`FREE_EMAILS_PER_MONTH`, `FAIR_USE_EMAILS_PER_MONTH`, the Stripe Price).

Each page's share title, description and picture come from its own `<title>` and description. `success.html` and `cancel.html` have theirs written in, with this site's GitHub Pages address: change it there if `site_url` is ever set.

Sizes are in rem, so the pages follow the reader's text size. Below 40em wide, tables show each heading above its text.

The page has no JavaScript, no analytics and no external fonts or images.

The privacy policy describes what the Ghost Tracker code actually does. When the code changes what it collects, keeps or shares, change `src/privacy.template.html` and `privacy_effective_date` in the same round.
