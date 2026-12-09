# Data source and design decisions

## Where the fixtures come from

ceskyflorbal.cz is the source of truth for fixtures, times and halls. Checked 2026-12-09: the site has no
iCal export and no documented public API (`/api/` answers `{"error":"Endpoint not found"}`; `?do=ical`
and similar guesses give 404; the Android/iOS app is the only first-party client). `robots.txt` only
disallows `/admin`. So `generate.py` reads the public HTML pages, politely (≈40 requests every 6 hours,
0.3 s apart, a User-Agent that names this repo):

1. `/team/detail/matches/<teamId>`: every match of the team in the season, with the match id, both
   official team names, the round and the result of played matches.
2. `/match/detail/info/<matchId>`: date, time, competition and the hall (name + street + town).
   The pages of matches played more than 7 days ago are not fetched again.

The match id is stable, so it is the event UID (`match-<id>@florbalcalendars.pteasima.github.io`). A
rescheduled match keeps its UID and gets a higher `SEQUENCE`, so calendar apps update the event instead of
duplicating it.

If the site's HTML changes, the parser fails loudly (an empty match list aborts the run and nothing is
committed) instead of publishing a half-empty feed.

## Teams, 2026/27 season (found 2026-12-09)

| Feed | ceskyflorbal.cz team id | Competition | Matches |
| --- | --- | --- | --- |
| `muzi.ics` | 44557 | Karlovarská a Plzeňská liga mužů (13 teams, 24 matches) | 24 |
| `veterani.ics` | 44561 | Liga veteránů – skupina 2 (tournament rounds, 2 matches per round) | 13 |

The team ids change every season (each season has new team objects); a new season means new ids in `FEEDS`
(and a check of the competition names).

## Event format

Owner's convention (Petr, written in his Notes, 2026-12-09):

- Title `<Team>: <home> – <away>` with short club names (`SHORT_NAMES`), e.g. `Veteráni: SVKI – Tatran`.
- Location is the hall's address (`hall, street, town`).
- A match lasts 90 minutes. The site shows `00:00` for a match without a published time; such a match is an
  all-day event until the time is out.
- No `VALARM` in the public feeds: each subscriber sets their own reminders. (The owner's private calendar has
  reminders one week and one day before; that is not part of the public feeds.)

## Cancelled matches

The site removes a cancelled match: its detail page gives 404 and it vanishes from the team list. The
generator therefore keeps every match in `data/<feed>.json`; a match that disappears from the list is kept
with `STATUS:CANCELLED` and the title prefix `ZRUŠENO –`, so people who already have it see it crossed out.
Matches that were cancelled before this repo existed (three Veteráni matches in 2026/27: Česká Lípa on
2026-10-11, Future and Lovosice on 2026-11-15) are not listed at all, since nobody subscribed then.

## Why not a scheduled Action (blocked source)

The first design was a 6-hourly GitHub Action. On 2026-12-09 both runs (a scheduled-style dispatch and one retry)
failed with `HTTP 403 Forbidden` from ceskyflorbal.cz on the first request, while the same script works from
the owner's box. So ceskyflorbal.cz refuses GitHub runner IPs. The refresh therefore runs on the owner's box
(`publish.sh`, scheduled every 6 hours by the assistant that owns the repo); its push to `main` triggers
`Deploy.yml`, which publishes `site/` to Pages with a read-only token.

`Update.yml` remains as a manual option for the day the block is lifted. It needs `contents: write` to commit the
regenerated `data/` and `site/`; it is dispatch-only and never runs on pull requests. `Ci.yml` and `Deploy.yml`
are read-only (Deploy has only the Pages permissions).

## Feed hints

`REFRESH-INTERVAL;VALUE=DURATION:PT6H` and `X-PUBLISHED-TTL:PT6H` match the 6-hour schedule. Apple
Calendar honours the interval; Google Calendar ignores it and refreshes about every 8–24 hours.
