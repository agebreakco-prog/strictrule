"""Layer 1: RFC 5545 3.8.5.3 golden vectors (expected values typed from the RFC)."""
import unittest
from datetime import datetime

from strictrule import expand, parse
from tests.data.rfc5545_examples import EXAMPLES


def _wall(d):
    return d.replace(tzinfo=None)


class RfcExamples(unittest.TestCase):
    def test_every_example(self):
        self.assertGreaterEqual(len(EXAMPLES), 40)
        for name, start, rrule, dates, infinite in EXAMPLES:
            with self.subTest(example=name):
                rule = parse(start + "\n" + rrule)
                expected = [datetime(*(t if len(t) == 5 else t + (9, 0))) for t in dates]
                got = [_wall(d) for d in expand(rule, limit=len(expected) + (0 if infinite else 1))]
                self.assertEqual(got, expected, name)

    def test_dst_offsets_in_rfc_daily_example(self):
        """1997 US DST ended on Oct 26: 09:00 stays 09:00 local, the offset changes."""
        rule = parse("DTSTART;TZID=America/New_York:19970902T090000\nRRULE:FREQ=DAILY;UNTIL=19971224T000000Z")
        offsets = {d.date().isoformat(): d.utcoffset().total_seconds() / 3600 for d in expand(rule)}
        self.assertEqual(offsets["1997-10-25"], -4)
        self.assertEqual(offsets["1997-10-26"], -5)
        self.assertEqual(offsets["1997-12-23"], -5)

    def test_until_is_inclusive_in_utc(self):
        """UNTIL=19971224T000000Z is 19:00 EST on Dec 23, so Dec 23 09:00 is in, Dec 24 is out."""
        rule = parse("DTSTART;TZID=America/New_York:19970902T090000\nRRULE:FREQ=DAILY;UNTIL=19971224T000000Z")
        days = [d.day for d in expand(rule) if d.month == 12]
        self.assertEqual(days[-1], 23)

    def test_until_equal_to_an_occurrence_is_included(self):
        rule = parse("DTSTART:20261201T090000Z\nRRULE:FREQ=DAILY;UNTIL=20261203T090000Z")
        self.assertEqual([d.day for d in expand(rule)], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
