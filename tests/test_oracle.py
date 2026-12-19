"""Layer 6: differential test against the brute-force oracle (tests/oracle.py).

Random valid rules, 3-year (daily and coarser) or short (sub-daily) windows;
expander and oracle must return exactly the same list.  Failures print the
seed and the rule.
"""
import random
import unittest
from datetime import datetime, timedelta

from strictrule import RRuleError, expand, parse
from tests import oracle
from tests.gen import random_rule_text

HORIZON = {"YEARLY": timedelta(days=365 * 4), "MONTHLY": timedelta(days=365 * 3), "WEEKLY": timedelta(days=700),
           "DAILY": timedelta(days=500), "HOURLY": timedelta(days=21), "MINUTELY": timedelta(hours=30),
           "SECONDLY": timedelta(minutes=40)}


def compare(rule):
    dt = rule.dtstart.value
    horizon = dt + HORIZON[rule.freq]
    got = []
    try:
        for occ in expand(rule):
            if occ > horizon:
                break
            got.append(occ)
    except RRuleError as err:
        # a sub-daily time filter that can never match is reported, not looped on; the oracle
        # must then also see nothing more inside the window
        if err.code != "LIMIT_REACHED":
            raise
    return got, oracle.occurrences(rule, horizon)


class DifferentialOracle(unittest.TestCase):
    def _run(self, seed, n, freqs=None):
        rng = random.Random(seed)
        for i in range(n):
            freq = rng.choice(freqs) if freqs else None
            start, body = random_rule_text(rng, freq)
            text = "DTSTART:%s\nRRULE:%s" % (start, body)
            with self.subTest(seed=seed, i=i, rule=text):
                rule = parse(text)
                got, want = compare(rule)
                self.assertEqual(got, want, "seed=%s i=%s\n%s" % (seed, i, text))

    def test_yearly_monthly(self):
        self._run(101, 100, ["YEARLY", "MONTHLY"])

    def test_weekly_daily(self):
        self._run(202, 100, ["WEEKLY", "DAILY"])

    def test_subdaily(self):
        self._run(303, 50, ["HOURLY", "MINUTELY", "SECONDLY"])

    def test_all_freqs_mixed_seed(self):
        self._run(404, 80)

    def test_oracle_agrees_with_rfc_on_a_known_case(self):
        """Sanity check of the oracle itself against a hand-typed RFC result (3rd of Tue/Wed/Thu)."""
        rule = parse("DTSTART:19970904T090000\nRRULE:FREQ=MONTHLY;COUNT=3;BYDAY=TU,WE,TH;BYSETPOS=3")
        want = [datetime(1997, 9, 4, 9), datetime(1997, 10, 7, 9), datetime(1997, 11, 6, 9)]
        self.assertEqual(oracle.occurrences(rule, datetime(1998, 1, 1)), want)

    def test_oracle_week_numbers_match_isocalendar(self):
        """For WKST=MO the counting week logic must equal the stdlib ISO calendar."""
        from datetime import date
        d = date(2019, 12, 1)
        while d < date(2029, 1, 1):
            iso = d.isocalendar()
            self.assertEqual(oracle.iso_like_week(d, 0)[:2], (iso[0], iso[1]), d)
            d += timedelta(days=3)


if __name__ == "__main__":
    unittest.main()
