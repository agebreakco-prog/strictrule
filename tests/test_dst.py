"""Layer 4: time zones, DST gaps and overlaps (policy: RFC 5545 3.3.5).

Offsets below come from the published transition rules of each zone
(EU: last Sunday of March/October at 01:00 UTC; US: second Sunday of March /
first Sunday of November at 02:00 local), not from running our code.
"""
import unittest
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    ZoneInfo("Europe/Berlin")
    HAVE_TZ = True
except Exception:       # no tz database (some Windows Pythons): README says pip install tzdata
    HAVE_TZ = False

from strictrule import expand, parse


def out(text, limit=None):
    return [d.isoformat() for d in expand(parse(text), limit=limit)]


@unittest.skipUnless(HAVE_TZ, "no IANA tz database installed (pip install tzdata)")
class Dst(unittest.TestCase):
    def test_berlin_spring_gap_moves_forward(self):
        got = out("DTSTART;TZID=Europe/Berlin:20260328T023000\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, ["2026-03-28T02:30:00+01:00", "2026-03-29T03:30:00+02:00", "2026-03-30T02:30:00+02:00"])

    def test_berlin_fall_overlap_first_occurrence_once(self):
        got = out("DTSTART;TZID=Europe/Berlin:20261024T023000\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, ["2026-10-24T02:30:00+02:00", "2026-10-25T02:30:00+02:00", "2026-10-26T02:30:00+01:00"])

    def test_new_york_gap_and_overlap(self):
        got = out("DTSTART;TZID=America/New_York:20260307T023000\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, ["2026-03-07T02:30:00-05:00", "2026-03-08T03:30:00-04:00", "2026-03-09T02:30:00-04:00"])
        got = out("DTSTART;TZID=America/New_York:20261031T013000\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, ["2026-10-31T01:30:00-04:00", "2026-11-01T01:30:00-04:00", "2026-11-02T01:30:00-05:00"])

    def test_lord_howe_half_hour_shift(self):
        got = out("DTSTART;TZID=Australia/Lord_Howe:20261003T021500\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, ["2026-10-03T02:15:00+10:30", "2026-10-04T02:45:00+11:00", "2026-10-05T02:15:00+11:00"])
        got = out("DTSTART;TZID=Australia/Lord_Howe:20260404T014500\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, ["2026-04-04T01:45:00+11:00", "2026-04-05T01:45:00+11:00", "2026-04-06T01:45:00+10:30"])

    def test_fixed_odd_offsets(self):
        self.assertEqual(out("DTSTART;TZID=Asia/Kolkata:20261218T090000\nRRULE:FREQ=DAILY;COUNT=2")[1],
                         "2026-12-19T09:00:00+05:30")
        self.assertEqual(out("DTSTART;TZID=Asia/Kathmandu:20261218T090000\nRRULE:FREQ=DAILY;COUNT=2")[1],
                         "2026-12-19T09:00:00+05:45")

    def test_samoa_skipped_a_whole_day(self):
        """Pacific/Apia jumped from 2011-12-29 to 2011-12-31 (moved across the date line)."""
        got = out("DTSTART;TZID=Pacific/Apia:20111228T090000\nRRULE:FREQ=DAILY;COUNT=4")
        self.assertEqual(got, ["2011-12-28T09:00:00-10:00", "2011-12-29T09:00:00-10:00",
                               "2011-12-31T09:00:00+14:00", "2012-01-01T09:00:00+14:00"])

    def test_hourly_across_gap_has_no_duplicates(self):
        got = out("DTSTART;TZID=Europe/Berlin:20260329T000000\nRRULE:FREQ=HOURLY;COUNT=5")
        self.assertEqual(got, ["2026-03-29T00:00:00+01:00", "2026-03-29T01:00:00+01:00", "2026-03-29T03:00:00+02:00",
                               "2026-03-29T04:00:00+02:00", "2026-03-29T05:00:00+02:00"])
        instants = [datetime.fromisoformat(s).astimezone(timezone.utc) for s in got]
        self.assertEqual(instants, sorted(set(instants)))

    def test_minutely_across_overlap_follows_wall_clock(self):
        """Wall-clock stepping: the second pass through 02:00-03:00 is not emitted (documented policy)."""
        got = out("DTSTART;TZID=Europe/Berlin:20261025T025800\nRRULE:FREQ=MINUTELY;COUNT=4")
        self.assertEqual(got, ["2026-10-25T02:58:00+02:00", "2026-10-25T02:59:00+02:00",
                               "2026-10-25T03:00:00+01:00", "2026-10-25T03:01:00+01:00"])

    def test_utc_and_floating_ignore_dst(self):
        self.assertEqual(out("DTSTART:20260328T023000Z\nRRULE:FREQ=DAILY;COUNT=3"),
                         ["2026-03-28T02:30:00+00:00",
                          "2026-03-29T02:30:00+00:00", "2026-03-30T02:30:00+00:00"])
        self.assertEqual(out("DTSTART:20260328T023000\nRRULE:FREQ=DAILY;COUNT=3"),
                         ["2026-03-28T02:30:00", "2026-03-29T02:30:00", "2026-03-30T02:30:00"])

    def test_until_is_compared_as_a_real_instant(self):
        # 2026-03-29T00:30Z == 02:30 Berlin (+02:00 after the gap is 03:30 which is 01:30Z, so excluded)
        got = out("DTSTART;TZID=Europe/Berlin:20260328T023000\nRRULE:FREQ=DAILY;UNTIL=20260329T003000Z")
        self.assertEqual(got, ["2026-03-28T02:30:00+01:00"])
        got = out("DTSTART;TZID=Europe/Berlin:20260328T023000\nRRULE:FREQ=DAILY;UNTIL=20260329T013000Z")
        self.assertEqual(len(got), 2)       # 03:30+02:00 is exactly 01:30Z, UNTIL is inclusive

    def test_monthly_rule_in_zone_keeps_wall_clock(self):
        got = out("DTSTART;TZID=Europe/Berlin:20260301T090000\nRRULE:FREQ=MONTHLY;COUNT=3")
        self.assertEqual(got, ["2026-03-01T09:00:00+01:00", "2026-04-01T09:00:00+02:00", "2026-05-01T09:00:00+02:00"])


if __name__ == "__main__":
    unittest.main()
