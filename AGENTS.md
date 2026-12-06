# AGENTS.md: Halsion website

Last updated: 2026-11-28

> Map for AI tools and engineers. Claude Code reads it through `CLAUDE.md`. No secrets or personal data here.

## What it is
Static GitHub Pages site for the Halsion apps (repo `Halsion-App/Halsion-App.github.io`): home, privacy policy, terms,
support and `app-ads.txt`. Pushing to `main` deploys https://halsion-app.github.io within a minute or two.

## Files
| File | What | Linked from |
|---|---|---|
| `index.html` | Home page | Store listings (developer website) |
| `privacy.html` | Privacy policy | Both apps (About), App Store and Play listings, the AdMob consent message |
| `terms.html` | Terms of use | Both apps (About) |
| `support.html` | Help and contact | App Store support URL, Play listing |
| `app-ads.txt` | AdMob publisher line (`pub-7294239534559100`) | AdMob checks `https://halsion-app.github.io/app-ads.txt` |
| `style.css`, `favicon.svg`, icons | Shared look | |

Plain HTML and CSS: no build step and no JavaScript framework. Preview locally with `python3 -m http.server` and open
http://localhost:8000.

Tests: `python3 -m unittest discover -s tests` (standard library only; `tests/test_site.py`). `.githooks/pre-commit`
runs them before every commit (the workspace `./setup.sh` turns the hook on). They check well-formed pages, local links,
the stable URLs, the AdMob line, no scripts, embeds or outside resources, no emails or phone numbers, one `<main>` per page, 24 px header and footer links, the home page's Open Graph preview, and that the
privacy and terms pages have every section of both apps' policies (and the iOS wording) and the home page names every app language (read
from the apps' `origin/main` next to this repo; skipped when they aren't there).

## Ground rules
1. **`privacy.html` and `terms.html` must match the in-app text** (the `privacy_*` and `terms_*` strings of iOS
   `Localizable.xcstrings` and Android `strings.xml`, shown in each app language; the site is the English version
   that applies). Backups, App Lock, purchases and changes are worded for both phones here; every other section is
   word for word. Change all three together and say so in the commit. Reason: store reviews and the consent message
   point here.
2. **Don't change `app-ads.txt` unless asked.** A wrong line stops ads from being paid.
3. **Keep URLs stable** (`privacy.html`, `terms.html`, `support.html`): the apps, store listings and AdMob link them.
4. **No scripts, tracking, cookies or third-party embeds** (the site has none today); adding any means updating
   `privacy.html` first. Prefer vector images (`favicon.svg`).
5. **At launch, add the App Store and Google Play links** to `index.html` (replacing the "DM us to join" beta pill).
6. Pushing to `main` publishes; this repo pushes to `main` directly (no PR flow), so check the page locally first.

Workspace (parent folder): `LINKS.md` has every URL. Personal notes: `CLAUDE.local.md` (gitignored).
