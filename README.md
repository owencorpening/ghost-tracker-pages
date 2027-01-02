# ghost-tracker-pages

Public pages for Ghost Tracker, served by GitHub Pages from `main`:

- `index.html`: the sign-up page (what it does, how it works, pricing, privacy)
- `privacy.html`: the full privacy policy (the URL for the Marketplace listing and the OAuth consent screen)
- `terms.html`: terms of service (the Marketplace listing's terms link)
- `support.html`: help and contact (the Marketplace listing's support link)
- `success.html`, `cancel.html`: where Stripe Checkout returns
- `assets/`: the add-on's icon (`icon-128.png`, also its `logoUrl`) and the Marketplace listing graphics (`icon-32/48/96/128.png`, `marketplace-banner-220x140.png`), exported from the Ghost Tracker brand kit

## Changing the pages

`index.html`, `privacy.html`, `terms.html` and `support.html` are generated. Edit the `src/*.template.html` files for wording or layout, and `site.json` for price, plan limits, install link, contact address, domain, operator name, the two effective dates, governing law and refund wording. Then:

```bash
python3 build.py            # writes the four pages and lists what's still undecided
python3 build.py --check    # writes nothing; fails if any of the four is out of step
python3 tests/test_build.py # tests the builder on a temporary copy
```

A setting that is missing, misspelt or of the wrong kind stops the build before any page is written. Each pull request runs the tests and `--check`.

`notifications`, `outlook_addin` and `gmail_extension` in `site.json` are `false` until each is published. Change one to `true` and build: its text appears on the privacy and help pages. The text is already in the templates, between `<!-- if NAME -->` (or `<!-- if not NAME -->`) and `<!-- end -->`. A store that asks for the privacy policy needs the switch on before you submit. Change `privacy_effective_date` at the same time.

`null` in `site.json` means not decided: the sign-up page leaves that part out, and the privacy, terms and support pages show a highlighted placeholder. `0` for `free_emails_per_month` means decided: no free tier. `draft: true` shows a "not final" bar at the top. Keep the plan numbers in step with the web app's Script Properties (`FREE_EMAILS_PER_MONTH`, `FAIR_USE_EMAILS_PER_MONTH`, the Stripe Price).

The page has no JavaScript, no analytics and no external fonts or images.

The privacy policy describes what the Ghost Tracker code actually does. When the code changes what it collects, keeps or shares, change `src/privacy.template.html` and `privacy_effective_date` in the same round.
