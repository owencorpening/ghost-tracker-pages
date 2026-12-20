# ghost-tracker-pages

Public pages for Ghost Tracker, served by GitHub Pages from `main`:

- `index.html`: the sign-up page (what it does, how it works, pricing, privacy)
- `privacy.html`: the full privacy policy (the URL for the Marketplace listing and the OAuth consent screen)
- `success.html`, `cancel.html`: where Stripe Checkout returns

## Changing the pages

`index.html` and `privacy.html` are generated. Edit `src/index.template.html` or `src/privacy.template.html` for wording or layout, and `site.json` for price, plan limits, install link, contact address, domain, and the policy's operator name and effective date. Then:

```bash
python3 build.py          # writes index.html and lists what's still undecided
python3 build.py --check  # fails if index.html is out of step
```

`null` in `site.json` means not decided: the sign-up page leaves that part out, and the privacy page shows a highlighted placeholder. `draft: true` shows a "not final" bar at the top. Keep the plan numbers in step with the web app's Script Properties (`FREE_EMAILS_PER_MONTH`, `FAIR_USE_EMAILS_PER_MONTH`, the Stripe Price).

The page has no JavaScript, no analytics and no external fonts or images.

The privacy policy describes what the Ghost Tracker code actually does. When the code changes what it collects, keeps or shares, change `src/privacy.template.html` and `privacy_effective_date` in the same round.
