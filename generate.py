#!/usr/bin/env python3
"""Generate public iCalendar feeds of SVKI Plzeň league matches from ceskyflorbal.cz.

Usage: python generate.py            # fetch, update data/*.json and site/*.ics
       python generate.py --offline  # re-render the feeds from data/*.json only

Why scrape HTML: ceskyflorbal.cz offers no iCal export or documented API (checked
2026-12-09, see docs/Sources.md). The team "Zápasy" page lists every season match of a
team; each match detail page adds the time and the hall.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = "https://www.ceskyflorbal.cz"
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SITE = ROOT / "site"
MATCH_MINUTES = 90
UA = "FlorbalCalendars/1.0 (+https://github.com/pteasima/FlorbalCalendars)"

# key -> feed settings. team_id is the ceskyflorbal.cz team id of SVKI Plzeň in that competition
# (2026/27: Muži = Karlovarská a Plzeňská liga mužů, Veteráni = Liga veteránů - skupina 2).
FEEDS = {
    "muzi": {"team_id": 44557, "label": "Muži", "calname": "SVKI Plzeň Muži",
             "desc": "Zápasy SVKI Plzeň – Karlovarská a Plzeňská liga mužů 2026/27 (zdroj: ceskyflorbal.cz)"},
    "veterani": {"team_id": 44561, "label": "Veteráni", "calname": "SVKI Plzeň Veteráni",
                 "desc": "Zápasy SVKI Plzeň – Liga veteránů, skupina 2, 2026/27 (zdroj: ceskyflorbal.cz)"},
}

# Official name -> short name, from Notes Preferences/Florbal.md (the owner's convention).
SHORT_NAMES = {
    "SVKI Plzeň": "SVKI",
    "Tatran Střešovice": "Tatran",
    "AMIX Florbal MB": "Mladá Boleslav",
    "ASK Lovosice - LFP": "Lovosice",
    "DDM Stod": "Stod",
    "FBC DDM Kati Legends Kadaň": "Kadaň",
    "FBC Medvědi Severu Česká Lípa": "Česká Lípa",
    "FBC Nýřany B": "Nýřany",
    "FBC ROKYCANY B": "Rokycany",
    "Florbal Sokolov": "Sokolov",
    "Florbal Tachov B": "Tachov",
    "LEV LITOLICA LYSÁ": "Lysá",
    "SC Florbal Cheb B": "Cheb",
    "SK Jiskra Domažlice B": "Domažlice",
    "SPORT CLUB Klatovy": "Klatovy",
    "SPORT CLUB Klatovy B": "Klatovy",
    "T.J. Sokol Sušice": "Sušice",
    "FBŠ SLAVIA Plzeň Nedělní Řezané": "Slavia Plzeň",
    "Dextrsport Gorily Plzeň Forsee C": "Gorily Plzeň",
    "BLACK ANGELS": "Black Angels",
    "SSK Future": "Future",
}

TEXT = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def short_name(official: str) -> str:
    if official not in SHORT_NAMES:
        print(f"::warning::No short name for {official!r}; add it to SHORT_NAMES", file=sys.stderr)
        return official
    return SHORT_NAMES[official]


def fetch(path: str) -> str | None:
    """GET a page; None on 404. One retry on other errors."""
    for attempt in (1, 2):
        try:
            req = urllib.request.Request(BASE + path, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = e
        except Exception as e:  # network trouble
            err = e
        if attempt == 1:
            time.sleep(3)
    raise RuntimeError(f"fetching {path} failed: {err}")


# ---------------------------------------------------------------- parsing

def parse_team_list(page: str) -> list[dict]:
    """Matches of one team from /team/detail/matches/<id>."""
    out = []
    for blk in page.split('<div class="Match">')[1:]:
        mid = re.search(r"/match/detail/default/(\d+)", blk)
        names = re.findall(r'class="Match-teamName">([^<]*)<', blk)
        if not mid or len(names) < 2:
            continue
        center = re.search(r'Match-centerContent">(.*?)</div>\s*<div class="Match-rightContent', blk, re.S)
        center = TEXT(center.group(1)) if center else ""
        played = "odehráno" in blk
        rnd = re.search(r'class="Match-round">([^<]*)<', blk)
        out.append({
            "id": mid.group(1),
            "home_full": html.unescape(names[0]).strip(),
            "away_full": html.unescape(names[1]).strip(),
            "round": rnd.group(1).strip() if rnd else "",
            "result": center if played and re.fullmatch(r"\d+:\d+", center) else "",
        })
    return out


def _table_value(page: str, label: str) -> str:
    m = re.search(r"<td>" + re.escape(label) + r"</td>\s*<td>(.*?)</td>", page, re.S)
    return TEXT(m.group(1)) if m else ""


def parse_match_detail(page: str) -> dict:
    """Date, time, competition and hall from /match/detail/info/<id>."""
    d = re.fullmatch(r"(\d+)\. (\d+)\. (\d{4})", _table_value(page, "Datum:"))
    if not d:
        raise ValueError("match detail without a date")
    day, month, year = map(int, d.groups())
    t = _table_value(page, "Čas:")
    if not re.fullmatch(r"\d{1,2}:\d{2}", t):
        t = "00:00"
    hall = re.search(r'MatchCenter-placeView".*?<h3>(.*?)</h3>', page, re.S)
    addr = re.search(r"<td>Adresa:</td>\s*<td>(.*?)</td>", page, re.S)
    parts = [TEXT(p) for p in re.split(r"<br\s*/?>", addr.group(1))] if addr else []
    return {
        "date": f"{year:04d}-{month:02d}-{day:02d}",
        # 00:00 is how the site shows a match whose time is not published yet
        "time": "" if t in ("0:00", "00:00") else t.zfill(5),
        "competition": _table_value(page, "Soutěž:"),
        "hall": TEXT(hall.group(1)) if hall else "",
        "address": ", ".join(p for p in parts if p),
    }


# ---------------------------------------------------------------- state

def load_state(key: str) -> dict:
    p = DATA / f"{key}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def save_state(key: str, state: dict) -> None:
    DATA.mkdir(exist_ok=True)
    (DATA / f"{key}.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n", "utf-8")


CONTENT_KEYS = ("home_full", "away_full", "round", "result", "date", "time", "competition",
                "hall", "address", "cancelled")


def content_hash(m: dict) -> str:
    return hashlib.sha1(json.dumps([m.get(k, "") for k in CONTENT_KEYS], ensure_ascii=False).encode()).hexdigest()[:12]


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def update_state(key: str, state: dict, fetch_fn=fetch, today: date | None = None) -> dict:
    """Merge the live site data into the stored matches. Matches that disappeared from the
    site (the site deletes cancelled matches, their detail page gives 404) are kept as cancelled."""
    today = today or date.today()
    cfg = FEEDS[key]
    page = fetch_fn(f"/team/detail/matches/{cfg['team_id']}")
    listed = parse_team_list(page) if page else []
    if not listed:
        raise RuntimeError(f"{key}: no matches parsed; refusing to touch the feed")
    seen = set()
    for item in listed:
        mid = item["id"]
        seen.add(mid)
        old = state.get(mid)
        frozen = (old and old.get("result") and old.get("date")
                  and date.fromisoformat(old["date"]) < today - timedelta(days=7))
        m = dict(old or {})
        m.update(item)
        if not frozen:
            detail = fetch_fn(f"/match/detail/info/{mid}")
            if detail is None:
                raise RuntimeError(f"{key}: match {mid} is listed but its page gives 404")
            m.update(parse_match_detail(detail))
            time.sleep(0.3)
        m["cancelled"] = False
        _stamp(state, mid, m)
    for mid, old in list(state.items()):
        if mid not in seen and not old.get("cancelled"):
            m = dict(old)
            m["cancelled"] = True
            _stamp(state, mid, m)
    return state


def _stamp(state: dict, mid: str, m: dict) -> None:
    h = content_hash(m)
    old = state.get(mid)
    if old and old.get("hash") == h:
        return
    m["hash"] = h
    m["updated"] = now_utc()
    m["sequence"] = (old.get("sequence", -1) + 1) if old else 0
    state[mid] = m


# ---------------------------------------------------------------- iCalendar

VTIMEZONE = """BEGIN:VTIMEZONE
TZID:Europe/Prague
X-LIC-LOCATION:Europe/Prague
BEGIN:DAYLIGHT
TZOFFSETFROM:+0100
TZOFFSETTO:+0200
TZNAME:CEST
DTSTART:19700329T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:+0200
TZOFFSETTO:+0100
TZNAME:CET
DTSTART:19701025T030000
RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU
END:STANDARD
END:VTIMEZONE""".split("\n")


def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> list[str]:
    """RFC 5545 line folding at 75 octets, never splitting a UTF-8 character."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode())
        if size + n > (75 if not out else 74):
            out.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    out.append(cur)
    return [out[0]] + [" " + x for x in out[1:]]


def event_lines(label: str, m: dict) -> list[str]:
    home, away = short_name(m["home_full"]), short_name(m["away_full"])
    title = f"{label}: {home} – {away}"
    if m.get("cancelled"):
        title = "ZRUŠENO – " + title
    desc = [m.get("competition", "") + (f", {m['round']}" if m.get("round") else ""),
            f"{m['home_full']} vs {m['away_full']}"]
    if m.get("cancelled"):
        desc.insert(0, "Zápas byl z rozpisu odstraněn (zrušen).")
    if m.get("result"):
        desc.append(f"Výsledek: {m['result']}")
    if not m.get("time"):
        desc.append("Čas zápasu zatím není zveřejněn.")
    desc.append(f"{BASE}/match/detail/info/{m['id']}")
    d = date.fromisoformat(m["date"])
    ln = ["BEGIN:VEVENT", f"UID:match-{m['id']}@florbalcalendars.pteasima.github.io",
          f"DTSTAMP:{m['updated']}", f"LAST-MODIFIED:{m['updated']}", f"SEQUENCE:{m['sequence']}"]
    if m.get("time"):
        start = datetime.combine(d, datetime.strptime(m["time"], "%H:%M").time())
        end = start + timedelta(minutes=MATCH_MINUTES)
        ln += [f"DTSTART;TZID=Europe/Prague:{start:%Y%m%dT%H%M%S}",
               f"DTEND;TZID=Europe/Prague:{end:%Y%m%dT%H%M%S}"]
    else:
        ln += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
    loc = ", ".join(p for p in (m.get("hall"), m.get("address")) if p)
    ln += [f"SUMMARY:{esc(title)}"]
    if loc:
        ln += [f"LOCATION:{esc(loc)}"]
    ln += [f"DESCRIPTION:{esc(chr(10).join(x for x in desc if x))}",
           f"URL:{BASE}/match/detail/info/{m['id']}",
           f"STATUS:{'CANCELLED' if m.get('cancelled') else 'CONFIRMED'}",
           "TRANSP:OPAQUE", "END:VEVENT"]
    return ln


def render_ics(key: str, state: dict) -> str:
    cfg = FEEDS[key]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//pteasima//FlorbalCalendars//CS", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{esc(cfg['calname'])}", f"X-WR-CALDESC:{esc(cfg['desc'])}",
             "X-WR-TIMEZONE:Europe/Prague", "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
             "X-PUBLISHED-TTL:PT6H"] + VTIMEZONE
    for m in sorted(state.values(), key=lambda m: (m["date"], m.get("time") or "", m["id"])):
        lines += event_lines(cfg["label"], m)
    lines.append("END:VCALENDAR")
    return "\r\n".join(x for l in lines for x in fold(l)) + "\r\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="only re-render feeds from data/*.json")
    args = ap.parse_args()
    SITE.mkdir(exist_ok=True)
    for key in FEEDS:
        state = load_state(key)
        if not args.offline:
            state = update_state(key, state)
            save_state(key, state)
        (SITE / f"{key}.ics").write_bytes(render_ics(key, state).encode("utf-8"))
        active = [m for m in state.values() if not m.get("cancelled")]
        print(f"{key}: {len(active)} matches, {len(state) - len(active)} cancelled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
