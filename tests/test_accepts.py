"""Valid inputs: canonical form, round trip, boundaries, folding, lenient mode."""
import unittest

from strictrule import RRuleError, parse

ACCEPT = [
    # input -> canonical RRULE text (parts reordered, sorted, de-duplicated, defaults dropped)
    ("FREQ=DAILY", "RRULE:FREQ=DAILY"),
    ("RRULE:FREQ=DAILY", "RRULE:FREQ=DAILY"),
    ("rrule:FREQ=DAILY", "RRULE:FREQ=DAILY"),                      # property names are case-insensitive
    ("COUNT=3;FREQ=DAILY", "RRULE:FREQ=DAILY;COUNT=3"),
    ("FREQ=DAILY;INTERVAL=1", "RRULE:FREQ=DAILY"),
    ("FREQ=DAILY;COUNT=000000000000000000000001", "RRULE:FREQ=DAILY;COUNT=1"),   # leading zeros are digits
    ("FREQ=DAILY;COUNT=1000000000", "RRULE:FREQ=DAILY;COUNT=1000000000"),
    ("FREQ=YEARLY;BYMONTH=01,02", "RRULE:FREQ=YEARLY;BYMONTH=1,2"),
    ("FREQ=YEARLY;BYMONTH=12,1,12", "RRULE:FREQ=YEARLY;BYMONTH=1,12"),
    ("FREQ=WEEKLY;BYDAY=MO,MO", "RRULE:FREQ=WEEKLY;BYDAY=MO"),    # duplicates collapse
    ("FREQ=WEEKLY;BYDAY=SU,MO", "RRULE:FREQ=WEEKLY;BYDAY=MO,SU"),
    ("FREQ=MONTHLY;BYDAY=+1MO", "RRULE:FREQ=MONTHLY;BYDAY=1MO"),
    ("FREQ=MONTHLY;BYDAY=-1FR,1MO", "RRULE:FREQ=MONTHLY;BYDAY=1MO,-1FR"),
    ("FREQ=MONTHLY;BYDAY=MO,1MO", "RRULE:FREQ=MONTHLY;BYDAY=MO,1MO"),
    ("FREQ=MONTHLY;BYMONTHDAY=15,-1,1", "RRULE:FREQ=MONTHLY;BYMONTHDAY=-1,1,15"),
    ("FREQ=MONTHLY;BYMONTHDAY=+5", "RRULE:FREQ=MONTHLY;BYMONTHDAY=5"),
    ("FREQ=WEEKLY;WKST=MO", "RRULE:FREQ=WEEKLY"),                  # WKST=MO is the default and is dropped
    ("FREQ=WEEKLY;WKST=SU;BYDAY=TU", "RRULE:FREQ=WEEKLY;BYDAY=TU;WKST=SU"),
    ("FREQ=SECONDLY;BYSECOND=0,59", "RRULE:FREQ=SECONDLY;BYSECOND=0,59"),
    ("FREQ=DAILY;BYHOUR=23;BYMINUTE=59;BYSECOND=59", "RRULE:FREQ=DAILY;BYSECOND=59;BYMINUTE=59;BYHOUR=23"),
    ("FREQ=YEARLY;BYYEARDAY=366,-366", "RRULE:FREQ=YEARLY;BYYEARDAY=-366,366"),
    ("FREQ=YEARLY;BYWEEKNO=53,-53,1", "RRULE:FREQ=YEARLY;BYWEEKNO=-53,1,53"),
    ("FREQ=YEARLY;BYDAY=53MO", "RRULE:FREQ=YEARLY;BYDAY=53MO"),
    ("FREQ=YEARLY;BYDAY=-53MO", "RRULE:FREQ=YEARLY;BYDAY=-53MO"),
    ("FREQ=MONTHLY;BYDAY=5MO", "RRULE:FREQ=MONTHLY;BYDAY=5MO"),
    ("FREQ=MONTHLY;BYDAY=-5MO", "RRULE:FREQ=MONTHLY;BYDAY=-5MO"),
    ("FREQ=MONTHLY;BYDAY=MO;BYSETPOS=-366", "RRULE:FREQ=MONTHLY;BYDAY=MO;BYSETPOS=-366"),
    ("FREQ=MONTHLY;BYDAY=MO;BYSETPOS=366", "RRULE:FREQ=MONTHLY;BYDAY=MO;BYSETPOS=366"),
    ("FREQ=MONTHLY;BYMONTHDAY=31,-31", "RRULE:FREQ=MONTHLY;BYMONTHDAY=-31,31"),
    ("FREQ=DAILY;UNTIL=20261231", "RRULE:FREQ=DAILY;UNTIL=20261231"),
    ("FREQ=DAILY;UNTIL=20261231T235959Z", "RRULE:FREQ=DAILY;UNTIL=20261231T235959Z"),
    ("FREQ=DAILY;UNTIL=20240229", "RRULE:FREQ=DAILY;UNTIL=20240229"),          # real leap day
    ("FREQ=DAILY;UNTIL=00010101", "RRULE:FREQ=DAILY;UNTIL=00010101"),
    ("FREQ=DAILY;UNTIL=99991231T235959Z", "RRULE:FREQ=DAILY;UNTIL=99991231T235959Z"),
    ("FREQ=HOURLY;BYMONTH=6;BYDAY=MO", "RRULE:FREQ=HOURLY;BYDAY=MO;BYMONTH=6"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + ",".join(str(i % 31 + 1) for i in range(1000)),
     "RRULE:FREQ=MONTHLY;BYMONTHDAY=" + ",".join(str(i) for i in range(1, 32))),   # exactly 1000 items is fine
]

LENIENT = [
    ("freq=daily;count=2;", "RRULE:FREQ=DAILY;COUNT=2"),
    ("FREQ=daily", "RRULE:FREQ=DAILY"),
    ("FREQ=WEEKLY;byday=mo,tu", "RRULE:FREQ=WEEKLY;BYDAY=MO,TU"),
    ("FREQ=DAILY;", "RRULE:FREQ=DAILY"),
    ("FREQ=WEEKLY;WKST=su", "RRULE:FREQ=WEEKLY;WKST=SU"),
]

BLOCKS = [
    ("DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY;COUNT=2",
     "DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY;COUNT=2"),
    ("DTSTART;TZID=Europe/Paris:20261218T090000\r\nRRULE:FREQ=DAILY;COUNT=2\r\n",
     "DTSTART;TZID=Europe/Paris:20261218T090000\nRRULE:FREQ=DAILY;COUNT=2"),
    ("DTSTART:20261218T090000\nRRULE:FREQ=DAILY;COUNT=2", "DTSTART:20261218T090000\nRRULE:FREQ=DAILY;COUNT=2"),
    ("DTSTART;VALUE=DATE:20261218\nRRULE:FREQ=DAILY;COUNT=2", "DTSTART;VALUE=DATE:20261218\nRRULE:FREQ=DAILY;COUNT=2"),
    ("dtstart;tzid=Asia/Kolkata:20261218T090000\nrrule:FREQ=DAILY", "DTSTART;TZID=Asia/Kolkata:20261218T090000\nRRULE:FREQ=DAILY"),
    ("RRULE:FREQ=DAILY;COUNT=2\nDTSTART:20261218T090000Z", "DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY;COUNT=2"),
    ("DTSTART;VALUE=DATE-TIME:20261218T090000Z\nRRULE:FREQ=DAILY", "DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY"),
    # RFC 5545 3.1 line folding: CRLF + one space (or tab) is removed
    ("FREQ=DAI\r\n LY;COUNT=2", "RRULE:FREQ=DAILY;COUNT=2"),
    ("FREQ=DAILY;\r\n\tCOUNT=2", "RRULE:FREQ=DAILY;COUNT=2"),
    ("FREQ=DAILY;\n COUNT=2", "RRULE:FREQ=DAILY;COUNT=2"),
    ("DTSTART:20261218T\r\n 090000Z\r\nRRULE:FREQ=DAILY;COUNT=\r\n 2", "DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY;COUNT=2"),
]


class Accepts(unittest.TestCase):
    def test_strict_inputs_have_canonical_form(self):
        for text, canonical in ACCEPT:
            with self.subTest(text=text[:50]):
                self.assertEqual(str(parse(text)), canonical)

    def test_round_trip(self):
        for text, _ in ACCEPT + BLOCKS:
            with self.subTest(text=text[:50]):
                rule = parse(text)
                self.assertEqual(parse(str(rule)), rule)
                self.assertEqual(str(parse(str(rule))), str(rule))

    def test_lenient_mode(self):
        for text, canonical in LENIENT:
            with self.subTest(text=text):
                self.assertEqual(str(parse(text, lenient=True)), canonical)
                with self.assertRaises(RRuleError):          # and strict mode still refuses it
                    parse(text)

    def test_blocks_and_folding(self):
        for text, canonical in BLOCKS:
            with self.subTest(text=text[:50]):
                self.assertEqual(str(parse(text)), canonical)

    def test_dtstart_argument(self):
        for given, canonical in [
            ("20261218T090000Z", "DTSTART:20261218T090000Z"),
            ("TZID=Europe/Paris:20261218T090000", "DTSTART;TZID=Europe/Paris:20261218T090000"),
            ("DTSTART:20261218T090000", "DTSTART:20261218T090000"),
            ("VALUE=DATE:20261218", "DTSTART;VALUE=DATE:20261218"),
        ]:
            with self.subTest(given=given):
                self.assertEqual(str(parse("FREQ=DAILY", dtstart=given)).split("\n")[0], canonical)

    def test_dtstart_given_twice_is_an_error(self):
        with self.assertRaises(RRuleError) as cm:
            parse("DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY", dtstart="20261219T090000Z")
        self.assertEqual(cm.exception.code, "DUPLICATE_PROPERTY")

    def test_bytes_input(self):
        self.assertEqual(str(parse(b"FREQ=DAILY;COUNT=2")), "RRULE:FREQ=DAILY;COUNT=2")

    def test_wrong_type_is_a_type_error_not_a_crash_inside(self):
        for bad in (None, 5, ["FREQ=DAILY"]):
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError):
                    parse(bad)

    def test_rule_is_immutable_and_hashable(self):
        rule = parse("FREQ=DAILY;COUNT=2")
        with self.assertRaises(Exception):
            rule.count = 5
        self.assertEqual(len({rule, parse("COUNT=2;FREQ=DAILY")}), 1)

    def test_until_before_dtstart_is_valid(self):
        rule = parse("DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY;UNTIL=20200101T000000Z")
        self.assertEqual(rule.until.kind, "utc")


if __name__ == "__main__":
    unittest.main()
