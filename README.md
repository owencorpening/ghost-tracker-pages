# ghost-tracker-pages

Public pages for Ghost Tracker, served by GitHub Pages from `main`:

- `index.html`: the sign-up page (what it does, how it works, pricing, privacy)
- `success.html`, `cancel.html`: where Stripe Checkout returns

## Changing the sign-up page

`index.html` is generated. Edit `src/index.template.html` for wording or layout, and `site.json` for price, plan limits, install link, contact address and domain. Then:

```bash
python3 build.py          # writes index.html and lists what's still undecided
python3 build.py --check  # fails if index.html is out of step
```

`null` in `site.json` means not decided: the page leaves that part out. `draft: true` shows a "not final" bar at the top. Keep the plan numbers in step with the web app's Script Properties (`FREE_EMAILS_PER_MONTH`, `FAIR_USE_EMAILS_PER_MONTH`, the Stripe Price).

The page has no JavaScript, no analytics and no external fonts or images.
