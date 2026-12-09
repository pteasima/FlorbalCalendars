# Agent notes

Public iCalendar feeds of SVKI Plzeň league matches (Muži, Veteráni), generated from ceskyflorbal.cz and
served on GitHub Pages. The audience (subscribers) is Czech, so `README.md` is in Czech; everything else in
the repo is English. All process for this repo lives in this file. Humans are agents too. Do not add a
`CONTRIBUTING.md`.

Where the data comes from, the event format and why the code is shaped as it is: [docs/Sources.md](docs/Sources.md).
Read it before changing the generator, and keep it true when you change behaviour.

## Layout

- `generate.py`: fetches the fixtures, updates `data/<feed>.json`, renders `site/<feed>.ics`.
  `python generate.py --offline` only re-renders from the stored data.
- `data/`: stored matches per feed. It is the state the generator needs to detect cancelled matches. Never edit by hand.
- `publish.sh`: the scheduled refresh (clone, generate, commit if changed, push).
- `site/`: what GitHub Pages serves (`muzi.ics`, `veterani.ics`, `index.html`). The `.ics` files are generated; never edit them by hand.
- `tests/`: `pip install -r requirements-dev.txt && python -m pytest -q`. Fixtures are trimmed real pages.

## Rules

- The public feeds are generated from ceskyflorbal.cz only, never from anyone's private calendar, and contain
  no private data (no departure times, no phone numbers, no alarms).
- Event format follows the owner's convention in [docs/Sources.md](docs/Sources.md) ("Event format"). Add new clubs to `SHORT_NAMES`
  (the run prints a `::warning::` for an unknown club and falls back to the official name).
- Keep UIDs stable: `match-<ceskyflorbal match id>@florbalcalendars.pteasima.github.io`.
- A new season means new team ids in `FEEDS`; check that the feed URLs stay the same, since people subscribed to them.

## Pull requests

Open every pull request as a draft. Draft means agents are still working; Ready for review means it is the
owner's turn. Mark it ready only when CI is green and you have reviewed the diff yourself. If another agent
launched you, leave it a draft and report back to that agent instead. Pull requests merge by squash; rebase a
feature branch onto `main` instead of merging `main` into it. Agents launched by a bot end every commit message
and the PR description with a `Requested-by: <BotName>` trailer.

## Repo settings

Defaults per the owner's Dev baseline (auto-delete head branches, squash merges only, a `main` ruleset that
blocks force-push and deletion with owner bypass, CI token read-only), with these deviations:

- **`Update.yml` has `contents: write`** (to commit regenerated `data/` and `site/`). It is manual-dispatch only,
  because ceskyflorbal.cz answers 403 to GitHub runners (docs/Sources.md, "Why not a scheduled Action"). The real
  scheduler is `publish.sh` on the owner's box, every 6 hours; its push triggers `Deploy.yml`. `Ci.yml` and `Deploy.yml` keep read-only tokens.
- **Bootstrap commits went straight to `main`** because the repo was new (2026-12-09).
- **Pages is deployed by `Deploy.yml` (workflow build type)** on every push that changes `site/`, not from a branch.
- The ruleset does not require pull requests: the box's `publish.sh` pushes to `main` directly (as the owner).
