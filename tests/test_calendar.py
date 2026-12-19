"""Layer 3: calendar maths and the date-level edge cases (hand-computed expectations)."""
import time
import unittest
from datetime import date, datetime, timedelta

from strictrule import calmath, expand, is_empty, parse


def run(text, limit=None, **kw):
    return [d.replace(tzinfo=None) if isinstance(d, datetime) else d for d in expand(parse(text), limit=limit, **kw)]


def days(text, limit=None):
    return [d.date() if isinstance(d, datetime) else d for d in run(text, limit)]


class LeapYears(unittest.TestCase):
    def test_leap_rule(self):
        for year, leap in [(1900, False), (2000, True), (2024, True), (2100, False), (2400, True), (2026, False),
                           (1600, True), (1700, False), (4, True), (2023, False)]:
            with self.subTest(year=year):
                self.assertEqual(calmath.is_leap(year), leap)
                self.assertEqual(calmath.days_in_month(year, 2), 29 if leap else 28)

    def test_feb_29_yearly_only_in_leap_years(self):
        got = days("DTSTART:20240229T090000\nRRULE:FREQ=YEARLY;COUNT=5")
        self.assertEqual([d.year for d in got], [2024, 2028, 2032, 2036, 2040])
        self.assertTrue(all((d.month, d.day) == (2, 29) for d in got))

    def test_feb_29_skips_century_non_leap(self):
        got = days("DTSTART:20960229T090000\nRRULE:FREQ=YEARLY;COUNT=3")
        self.assertEqual([d.year for d in got], [2096, 2104, 2108])       # 2100 is not a leap year

    def test_monthday_31_skips_short_months(self):
        got = days("DTSTART:20260131T090000\nRRULE:FREQ=MONTHLY;COUNT=7")
        self.assertEqual([(d.month, d.day) for d in got], [(1, 31), (3, 31), (5, 31), (7, 31), (8, 31), (10, 31), (12, 31)])

    def test_skipped_invalid_dates_do_not_count(self):
        """COUNT=3 must still give 3 results although February is skipped."""
        got = days("DTSTART:20260130T090000\nRRULE:FREQ=MONTHLY;COUNT=3")
        self.assertEqual([(d.month, d.day) for d in got], [(1, 30), (3, 30), (4, 30)])

    def test_last_day_of_month(self):
        got = days("DTSTART:20270131T090000\nRRULE:FREQ=MONTHLY;BYMONTHDAY=-1;COUNT=4")
        self.assertEqual([(d.month, d.day) for d in got], [(1, 31), (2, 28), (3, 31), (4, 30)])
        got = days("DTSTART:20280131T090000\nRRULE:FREQ=MONTHLY;BYMONTHDAY=-1;COUNT=2")
        self.assertEqual([(d.month, d.day) for d in got], [(1, 31), (2, 29)])        # 2028 is a leap year

    def test_year_day_366_only_in_leap_years(self):
        got = days("DTSTART:20241231T090000\nRRULE:FREQ=YEARLY;BYYEARDAY=366;COUNT=3")
        self.assertEqual([d.year for d in got], [2024, 2028, 2032])

    def test_year_day_minus_366_is_jan_1_of_leap_years(self):
        got = days("DTSTART:20240101T090000\nRRULE:FREQ=YEARLY;BYYEARDAY=-366;COUNT=3")
        self.assertEqual(got, [date(2024, 1, 1), date(2028, 1, 1), date(2032, 1, 1)])

    def test_year_day_60_moves_with_leap_day(self):
        got = days("DTSTART:20260301T090000\nRRULE:FREQ=YEARLY;BYYEARDAY=60;COUNT=3")      # 2026: Mar 1; 2027: Mar 1; 2028: Feb 29
        self.assertEqual(got, [date(2026, 3, 1), date(2027, 3, 1), date(2028, 2, 29)])


class Weeks(unittest.TestCase):
    def test_weeks_in_year(self):
        # years that start on a Thursday, or leap years that start on a Wednesday, have 53 ISO weeks
        for year, n in [(2020, 53), (2026, 53), (2015, 53), (2004, 53), (2021, 52), (2027, 52), (2025, 52), (2024, 52)]:
            with self.subTest(year=year):
                self.assertEqual(calmath.weeks_in_year(year, 0), n)

    def test_week_belongs_to_neighbour_year(self):
        self.assertEqual(calmath.week_of(date(2021, 1, 1), 0), (2020, 53, 53))     # Friday: week 53 of 2020
        self.assertEqual(calmath.week_of(date(2024, 12, 30), 0), (2025, 1, 52))    # Monday: already week 1 of 2025
        self.assertEqual(calmath.week_of(date(2026, 12, 31), 0), (2026, 53, 53))

    def test_wkst_changes_week_numbering(self):
        # With weeks starting Sunday, Thu 2026-01-01 sits in a week with only 3 days of 2026 -> week-year 2025
        self.assertEqual(calmath.week_of(date(2026, 1, 1), 6)[0], 2025)
        self.assertEqual(date.fromordinal(calmath.week1_start(2026, 6)), date(2026, 1, 4))
        self.assertEqual(date.fromordinal(calmath.week1_start(2026, 0)), date(2025, 12, 29))

    def test_byweekno_53_only_in_53_week_years(self):
        got = days("DTSTART:20201228T090000\nRRULE:FREQ=YEARLY;BYWEEKNO=53;BYDAY=MO;COUNT=4")
        self.assertEqual(got, [date(2020, 12, 28), date(2026, 12, 28), date(2032, 12, 27), date(2037, 12, 28)])

    def test_byweekno_1_can_start_in_previous_december(self):
        got = days("DTSTART:20251229T090000\nRRULE:FREQ=YEARLY;BYWEEKNO=1;BYDAY=MO;COUNT=3")
        self.assertEqual(got, [date(2025, 12, 29), date(2027, 1, 4), date(2028, 1, 3)])

    def test_byweekno_minus_1_is_last_week(self):
        got = days("DTSTART:20261228T090000\nRRULE:FREQ=YEARLY;BYWEEKNO=-1;BYDAY=MO;COUNT=3")
        self.assertEqual(got, [date(2026, 12, 28), date(2027, 12, 27), date(2028, 12, 25)])

    def test_wkst_matters_for_biweekly(self):
        mo = days("DTSTART:19970805T090000\nRRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=MO")
        su = days("DTSTART:19970805T090000\nRRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=SU")
        self.assertNotEqual(mo, su)
        self.assertEqual([d.day for d in mo], [5, 10, 19, 24])
        self.assertEqual([d.day for d in su], [5, 17, 19, 31])

    def test_wkst_edge_years_never_raise(self):
        for wk in ("MO", "TU", "WE", "TH", "FR", "SA", "SU"):
            with self.subTest(wkst=wk):
                first = days("DTSTART:00010101T090000\nRRULE:FREQ=YEARLY;BYWEEKNO=1,52;BYDAY=MO;WKST=%s;COUNT=3" % wk)
                self.assertGreaterEqual(len(first), 1)
                last = days("DTSTART:99980101T090000\nRRULE:FREQ=YEARLY;BYWEEKNO=-1;BYDAY=FR;WKST=%s" % wk)
                self.assertTrue(all(d.year <= 9999 for d in last))


class Ordinals(unittest.TestCase):
    def test_fifth_monday_only_in_some_months(self):
        got = days("DTSTART:20261130T090000\nRRULE:FREQ=MONTHLY;BYDAY=5MO;COUNT=3")
        self.assertEqual(got, [date(2026, 11, 30), date(2027, 3, 29), date(2027, 5, 31)])

    def test_last_friday_of_month(self):
        got = days("DTSTART:20261225T090000\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=3")
        self.assertEqual(got, [date(2026, 12, 25), date(2027, 1, 29), date(2027, 2, 26)])

    def test_20th_monday_of_year(self):
        got = days("DTSTART:20260518T090000\nRRULE:FREQ=YEARLY;BYDAY=20MO;COUNT=2")
        self.assertEqual(got, [date(2026, 5, 18), date(2027, 5, 17)])


class Termination(unittest.TestCase):
    def test_weekday_pattern_repeats_every_400_years(self):
        d = date(2026, 1, 1)
        while d < date(2027, 1, 1):
            self.assertEqual(d.weekday(), date(d.year + 400, d.month, d.day).weekday())
            d += timedelta(days=1)
        self.assertEqual(calmath.CYCLE_DAYS, 146097)
        self.assertEqual(calmath.CYCLE_DAYS % 7, 0)

    def test_empty_rules_are_detected_fast(self):
        for body in ["FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", "FREQ=YEARLY;BYMONTH=4;BYMONTHDAY=31",
                     "FREQ=MONTHLY;BYMONTH=2;BYMONTHDAY=31", "FREQ=YEARLY;BYWEEKNO=53;BYMONTH=6",
                     "FREQ=YEARLY;BYYEARDAY=366;BYMONTH=1", "FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30"]:
            with self.subTest(body=body):
                start = time.time()
                rule = parse("DTSTART:20261218T090000Z\nRRULE:" + body)
                self.assertTrue(is_empty(rule))
                self.assertEqual(len(list(expand(rule))), 1)        # only DTSTART itself
                self.assertLess(time.time() - start, 5)

    def test_non_empty_rules_are_not_flagged(self):
        for body in ["FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=29", "FREQ=YEARLY;BYWEEKNO=53;BYDAY=MO",
                     "FREQ=MONTHLY;BYMONTHDAY=31", "FREQ=YEARLY;BYYEARDAY=366"]:
            with self.subTest(body=body):
                self.assertFalse(is_empty(parse("DTSTART:20261218T090000Z\nRRULE:" + body)))

    def test_empty_rule_with_count_terminates(self):
        got = days("DTSTART:20261218T090000\nRRULE:FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30;COUNT=5")
        self.assertEqual(got, [date(2026, 12, 18)])

    def test_year_9999_ends_cleanly(self):
        self.assertEqual([d.year for d in days("DTSTART:99980601T090000\nRRULE:FREQ=YEARLY")], [9998, 9999])
        self.assertEqual([d.day for d in days("DTSTART:99991229T090000\nRRULE:FREQ=DAILY")], [29, 30, 31])
        self.assertEqual(len(days("DTSTART:99991231T230000\nRRULE:FREQ=HOURLY")), 1)
        self.assertEqual(len(days("DTSTART:99991230T090000\nRRULE:FREQ=WEEKLY")), 1 + 0)
        self.assertEqual([d.day for d in days("DTSTART:99991201T090000\nRRULE:FREQ=MONTHLY;BYMONTHDAY=31")], [1, 31])

    def test_year_1_works(self):
        got = days("DTSTART:00010101T000000\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, [date(1, 1, 1), date(1, 1, 2), date(1, 1, 3)])
        self.assertEqual(date(1, 1, 1).weekday(), 0)        # proleptic Gregorian: 0001-01-01 is a Monday

    def test_bysetpos_beyond_the_set_gives_nothing(self):
        got = days("DTSTART:20261201T090000\nRRULE:FREQ=MONTHLY;BYDAY=MO;BYSETPOS=6;COUNT=3")
        self.assertEqual(got, [date(2026, 12, 1)])

    def test_dtstart_not_matching_rule_is_still_first(self):
        got = days("DTSTART:20261218T090000\nRRULE:FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13;COUNT=2")
        self.assertEqual(got, [date(2026, 12, 18), date(2027, 8, 13)])

    def test_no_dtstart_mode(self):
        got = [d.date() for d in expand(parse("DTSTART:20261218T090000\nRRULE:FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13;COUNT=2"),
                                                  include_dtstart=False)]
        self.assertEqual(got, [date(2027, 8, 13), date(2028, 10, 13)])

    def test_until_before_dtstart_is_empty(self):
        self.assertEqual(run("DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY;UNTIL=20200101T000000Z"), [])

    def test_date_dtstart_yields_dates(self):
        got = run("DTSTART;VALUE=DATE:20261230\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(got, [date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1)])
        self.assertTrue(all(type(d) is date for d in got))

    def test_between_and_limit(self):
        rule = parse("DTSTART:20261201T090000\nRRULE:FREQ=DAILY;COUNT=10")
        got = list(expand(rule, between=(datetime(2026, 12, 4, 9), datetime(2026, 12, 6, 9))))
        self.assertEqual([d.day for d in got], [4, 5, 6])
        self.assertEqual(len(list(expand(rule, limit=2))), 2)
        self.assertEqual(list(expand(rule, limit=0)), [])
        # COUNT counts occurrences before the window too
        late = list(expand(rule, between=(datetime(2026, 12, 9, 9), datetime(2027, 1, 1))))
        self.assertEqual([d.day for d in late], [9, 10])

    def test_expand_without_dtstart_is_an_error(self):
        from strictrule import RRuleError
        with self.assertRaises(RRuleError) as cm:
            list(expand(parse("FREQ=DAILY;COUNT=2")))
        self.assertEqual(cm.exception.code, "MISSING_DTSTART")

    def test_hopeless_subdaily_filter_reports_limit_not_hang(self):
        from strictrule import RRuleError
        rule = parse("DTSTART:20261218T090000\nRRULE:FREQ=MINUTELY;INTERVAL=120;BYHOUR=10")   # only odd hours are ever visited; not proven, idle cap stops it
        start = time.time()
        with self.assertRaises(RRuleError) as cm:
            list(expand(rule))
        self.assertEqual(cm.exception.code, "LIMIT_REACHED")
        self.assertLess(time.time() - start, 20)

    def test_provably_empty_subdaily_ends_cleanly(self):
        # minute stays :00 for ever (60-minute steps), BYMINUTE=30 can never match: proven by modular arithmetic
        rule = parse("DTSTART:20261218T090000\nRRULE:FREQ=MINUTELY;INTERVAL=60;BYMINUTE=30")
        self.assertEqual(list(expand(rule, include_dtstart=False)), [])


if __name__ == "__main__":
    unittest.main()
