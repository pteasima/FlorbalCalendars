"""Cheap tests: parsers on trimmed real pages, feed rendering rules, and the committed feeds."""
import json
import sys
from datetime import date
from pathlib import Path

import pytest
from icalendar import Calendar

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import generate as g  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


def test_parse_team_list():
    items = g.parse_team_list((FIX / "TeamMatches.html").read_text("utf-8"))
    assert [i["id"] for i in items] == ["1323694", "1323730", "1323732"]
    assert items[0]["result"] == "13:1" and items[0]["round"] == "2. kolo"
    assert items[1]["result"] == ""  # not played yet: the centre shows a time, not a score
    assert items[0]["home_full"] == "FBC DDM Kati Legends Kadaň"


def test_parse_detail_without_time_is_all_day():
    d = g.parse_match_detail((FIX / "MatchDetailNoTime.html").read_text("utf-8"))
    assert d["date"] == "2027-01-24" and d["time"] == ""
    assert d["hall"] == "SH Kadaň" and d["address"] == "U Stadionu 2028, Kadaň"


MATCH = dict(id="1", home_full="SVKI Plzeň", away_full="Florbal Tachov B", round="3. kolo",
             competition="Liga", date="2027-03-13", time="14:30", hall="Hala", address="Ulice 1, Město",
             result="", cancelled=False, updated="20261209T100000Z", sequence=0)


def test_timed_event_has_90_minutes_title_and_no_alarm():
    ics = "\r\n".join(g.event_lines("Muži", MATCH))
    assert "SUMMARY:Muži: SVKI – Tachov" in ics
    assert "DTSTART;TZID=Europe/Prague:20270313T143000" in ics
    assert "DTEND;TZID=Europe/Prague:20270313T160000" in ics
    assert "VALARM" not in ics


def test_event_without_time_is_all_day_and_cancelled_is_marked():
    ics = "\r\n".join(g.event_lines("Muži", dict(MATCH, time="", cancelled=True)))
    assert "DTSTART;VALUE=DATE:20270313" in ics and "DTEND;VALUE=DATE:20270314" in ics
    assert "STATUS:CANCELLED" in ics and "SUMMARY:ZRUŠENO – Muži: SVKI – Tachov" in ics


def test_fold_never_splits_utf8_and_stays_within_75_octets():
    for line in g.fold("DESCRIPTION:" + "Šíma Plzeň ěščřžýáíé " * 20):
        assert len(line.encode()) <= 75


def test_vanished_match_becomes_cancelled_and_unchanged_data_is_stable():
    listing = (FIX / "TeamMatches.html").read_text("utf-8")
    detail = (FIX / "MatchDetailNoTime.html").read_text("utf-8")
    pages = lambda path: listing if path.startswith("/team/") else detail
    g.time.sleep = lambda *_: None
    state = g.update_state("veterani", {"999": dict(MATCH, id="999", hash="x", sequence=4)}, pages, date(2026, 12, 9))
    assert state["999"]["cancelled"] is True and state["999"]["sequence"] == 5
    again = json.loads(json.dumps(state))
    state = g.update_state("veterani", state, pages, date(2026, 12, 9))
    assert state == again  # no content change -> no new timestamps/sequences -> no commit


def test_refuses_to_cancel_everything_when_the_list_is_empty():
    with pytest.raises(RuntimeError):
        g.update_state("muzi", {"1": MATCH}, lambda p: "<html></html>", date(2026, 12, 9))


@pytest.mark.parametrize("key", list(g.FEEDS))
def test_committed_feed_is_valid_and_matches_state(key):
    raw = (ROOT / "site" / f"{key}.ics").read_bytes()
    assert raw.endswith(b"\r\n") and b"\n" not in raw.replace(b"\r\n", b"")
    cal = Calendar.from_ical(raw)
    assert str(cal["X-WR-CALNAME"]) == g.FEEDS[key]["calname"]
    events = list(cal.walk("VEVENT"))
    uids = [str(e["UID"]) for e in events]
    assert len(uids) == len(set(uids)) == len(json.loads((ROOT / "data" / f"{key}.json").read_text("utf-8")))
    assert not list(cal.walk("VALARM")), "public feeds carry no alarms"
    assert raw.decode() == g.render_ics(key, json.loads((ROOT / "data" / f"{key}.json").read_text("utf-8")))
