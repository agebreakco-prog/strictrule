"""Regressions from the independent review (2026-12-19): hostile size, far windows, DTSTART note."""
import json
import os
import random
import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone

from strictrule import RRuleError, expand, is_empty, parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cli(*args, timeout=30):
    p = subprocess.run([sys.executable, "-m", "strictrule", *args], cwd=ROOT,
                       capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode(), p.stderr.decode()


def _rng(a, b):
    return ",".join(str(i) for i in range(a, b + 1))


class MemoryBomb(unittest.TestCase):
    HUGE = ("DTSTART:20260101T000000Z\nRRULE:FREQ=YEARLY;BYYEARDAY=%s;BYHOUR=%s;BYMINUTE=%s;BYSECOND=%s;BYSETPOS=-1"
            % (_rng(1, 366), _rng(0, 23), _rng(0, 59), _rng(0, 59)))

    def test_huge_cross_product_is_refused_fast(self):
        start = time.time()
        code, out, err = cli("expand", "--limit", "3", self.HUGE)
        self.assertEqual(code, 4)
        self.assertEqual(out, "")
        self.assertIn("RULE_TOO_LARGE", err)
        self.assertLess(time.time() - start, 5)

    def test_library_raises_rule_too_large(self):
        with self.assertRaises(RRuleError) as cm:
            list(expand(parse(self.HUGE)))
        self.assertEqual(cm.exception.code, "RULE_TOO_LARGE")

    def test_every_second_of_a_day_is_still_fine(self):
        # 86,400 candidates in one period: far below the cap, BYSETPOS indexes correctly
        r = parse("DTSTART:20260101T000000Z\nRRULE:FREQ=DAILY;BYHOUR=%s;BYMINUTE=%s;BYSECOND=%s;BYSETPOS=-1;COUNT=2"
                  % (_rng(0, 23), _rng(0, 59), _rng(0, 59)))
        got = [o.isoformat() for o in expand(r)]
        # DTSTART itself, then the LAST of the 86,400 times of that same day (BYSETPOS=-1)
        self.assertEqual(got, ["2026-01-01T00:00:00+00:00", "2026-01-01T23:59:59+00:00"])

    def test_check_does_not_hang_on_huge_rule(self):
        code, out, err = cli("check", self.HUGE)
        self.assertEqual(code, 0)


class SubDailyWindow(unittest.TestCase):
    def test_secondly_four_years_ahead_is_instant(self):
        start = time.time()
        code, out, _ = cli("expand", "--limit", "3", "--between", "2030-01-01", "2031-01-01",
                           "DTSTART:20260101T000000Z\nRRULE:FREQ=SECONDLY")
        self.assertEqual(code, 0)
        self.assertEqual(out.split(), ["2030-01-01T00:00:00Z", "2030-01-01T00:00:01Z", "2030-01-01T00:00:02Z"])
        self.assertLess(time.time() - start, 5)

    def test_minutely_interval_grid_is_kept_in_year_9000(self):
        code, out, _ = cli("expand", "--limit", "2", "--between", "9000-01-01", "9001-01-01",
                           "DTSTART:20260101T000000Z\nRRULE:FREQ=MINUTELY;INTERVAL=7")
        self.assertEqual(code, 0)
        # hand check: 2026-01-01 -> 9000-01-01 is 2,547,... days; first tick on the 7-minute grid
        # at or after the window start is 00:05 (computed with integer arithmetic below)
        first = datetime(2026, 1, 1)
        target = datetime(9000, 1, 1)
        n = -(-int((target - first).total_seconds()) // 420)
        want = first + timedelta(minutes=7 * n)
        self.assertEqual(out.split()[0], want.isoformat() + "Z")

    def test_jump_matches_brute_force(self):
        rng = random.Random(1219)
        rules = ["FREQ=HOURLY;INTERVAL=5", "FREQ=HOURLY;BYMINUTE=0,45", "FREQ=HOURLY;BYMINUTE=5,50;BYSECOND=1,30;BYSETPOS=-1",
                 "FREQ=MINUTELY;INTERVAL=13", "FREQ=MINUTELY;BYSECOND=0,30;BYHOUR=3,4,5", "FREQ=HOURLY;INTERVAL=7;BYDAY=MO,SA",
                 "FREQ=SECONDLY;INTERVAL=3607", "FREQ=SECONDLY;INTERVAL=61;BYMINUTE=0,10"]
        zones = ["DTSTART:20260105T013007Z\nRRULE:", "DTSTART;TZID=Europe/Berlin:20260328T013007\nRRULE:",
                 "DTSTART:20260105T013007\nRRULE:"]
        for body in rules:
            for pre in zones:
                rule = parse(pre + body)
                kind = rule.dtstart.kind
                for _ in range(2):
                    base = datetime(2026, 1, 5) + timedelta(days=rng.randint(3, 6), seconds=rng.randint(0, 86399))
                    if kind == "utc":
                        lo = base.replace(tzinfo=timezone.utc)
                    elif kind == "floating":
                        lo = base
                    else:
                        from strictrule.tz import load_zone
                        lo = base.replace(tzinfo=load_zone("Europe/Berlin"))
                    hi = lo + timedelta(hours=rng.randint(1, 30))
                    fast = list(expand(rule, between=(lo, hi)))
                    # brute force: no window bound, scan from DTSTART, filter by hand
                    slow = []
                    for o in expand(rule):
                        if o > hi:
                            break
                        if o >= lo:
                            slow.append(o)
                    with self.subTest(rule=body, start=pre.split(":")[0], lo=str(lo)):
                        self.assertEqual(fast, slow)

    def test_count_rules_are_not_skipped(self):
        # COUNT needs the matches before the window: result must be empty (count exhausted early)
        r = parse("DTSTART:20260101T000000Z\nRRULE:FREQ=HOURLY;COUNT=5")
        lo = datetime(2026, 1, 3, tzinfo=timezone.utc)
        self.assertEqual(list(expand(r, between=(lo, lo + timedelta(days=1)))), [])


class SubDailyProvablyEmpty(unittest.TestCase):
    """Sub-daily rules that can never match end cleanly (no LIMIT_REACHED)."""

    EMPTY = [
        ("DTSTART:20260101T000030\nRRULE:FREQ=SECONDLY;INTERVAL=60;BYSECOND=0,1;BYMINUTE=1"),   # seconds stay :30
        ("DTSTART:20260101T000030\nRRULE:FREQ=HOURLY;BYSETPOS=2;BYMINUTE=18"),                  # one candidate per hour
        ("DTSTART:20260101T010000\nRRULE:FREQ=HOURLY;INTERVAL=4;BYHOUR=0,2,6"),                 # hours stay 1,5,9,..
        ("DTSTART:20260101T000700\nRRULE:FREQ=MINUTELY;INTERVAL=10;BYMINUTE=0,5,10"),            # minutes stay :x7
        ("DTSTART:20260101T000000\nRRULE:FREQ=SECONDLY;BYSETPOS=2;BYMINUTE=1"),
        ("DTSTART:20231224T215102\nRRULE:FREQ=DAILY;BYMONTH=2;BYSETPOS=2"),                    # a day has one candidate
    ]

    def test_ends_cleanly_with_no_output(self):
        for text in self.EMPTY:
            with self.subTest(rule=text):
                self.assertEqual(list(expand(parse(text), include_dtstart=False)), [])
                self.assertTrue(is_empty(parse(text)))

    def test_proof_is_sound_against_brute_force(self):
        # a rule the proof does NOT call empty must still produce output; sample neighbours of each EMPTY rule
        ok = [
            "DTSTART:20260101T000030\nRRULE:FREQ=SECONDLY;INTERVAL=60;BYSECOND=0,30",
            "DTSTART:20260101T000030\nRRULE:FREQ=HOURLY;BYSETPOS=2;BYMINUTE=18,19",
            "DTSTART:20260101T010000\nRRULE:FREQ=HOURLY;INTERVAL=4;BYHOUR=1,2",
            "DTSTART:20260101T000700\nRRULE:FREQ=MINUTELY;INTERVAL=10;BYMINUTE=7",
        ]
        for text in ok:
            with self.subTest(rule=text):
                self.assertEqual(len(list(expand(parse(text), limit=3, include_dtstart=False))), 3)


class DtstartNote(unittest.TestCase):
    RULE = "DTSTART;TZID=Europe/Paris:20261218T090000\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=3"

    def test_expand_warns_on_stderr(self):
        code, out, err = cli("expand", self.RULE)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[0], "2026-12-18T09:00:00+01:00")
        self.assertIn("note: DTSTART_NOT_IN_RULE", err)

    def test_expand_json_has_warnings(self):
        code, out, _ = cli("expand", "--json", self.RULE)
        self.assertEqual(json.loads(out)["warnings"][0]["code"], "DTSTART_NOT_IN_RULE")

    def test_no_warning_when_dtstart_matches_or_dropped(self):
        _, _, err = cli("expand", "DTSTART:20261225T090000Z\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=3")
        self.assertNotIn("DTSTART_NOT_IN_RULE", err)
        _, _, err = cli("expand", "--no-dtstart", self.RULE)
        self.assertNotIn("DTSTART_NOT_IN_RULE", err)


if __name__ == "__main__":
    unittest.main()
