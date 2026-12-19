"""English rendering: 24 hand-written expected sentences."""
import unittest

from strictrule import explain, parse

NY = "DTSTART;TZID=America/New_York:19970902T090000\nRRULE:"
CASES = [
    ("FREQ=DAILY", "Every day."),
    ("FREQ=DAILY;COUNT=5", "Every day, 5 times."),
    ("FREQ=DAILY;COUNT=1", "Every day, 1 time."),
    ("FREQ=DAILY;INTERVAL=10;COUNT=5", "Every 10 days, 5 times."),
    ("FREQ=WEEKLY;BYDAY=MO,WE,FR", "Every week on Monday, Wednesday and Friday."),
    ("FREQ=WEEKLY;INTERVAL=2;BYDAY=TU,TH;WKST=SU",
     "Every 2 weeks on Tuesday and Thursday with weeks starting on Sunday."),
    ("FREQ=MONTHLY;BYDAY=-1FR;COUNT=6", "Every month on the last Friday, 6 times."),
    ("FREQ=MONTHLY;BYDAY=1SU,-1SU", "Every month on the first Sunday and the last Sunday."),
    ("FREQ=MONTHLY;BYDAY=-2MO", "Every month on the second-to-last Monday."),
    ("FREQ=MONTHLY;BYMONTHDAY=-3", "Every month on the 3rd-to-last day of the month."),
    ("FREQ=MONTHLY;BYMONTHDAY=1,-1", "Every month on day 1 and the last day of the month."),
    ("FREQ=MONTHLY;BYMONTHDAY=2,15", "Every month on day 2 and day 15 of the month."),
    ("FREQ=YEARLY;BYMONTH=6,7", "Every year in June and July."),
    ("FREQ=YEARLY;BYDAY=20MO", "Every year on the 20th Monday of the year."),
    ("FREQ=YEARLY;BYWEEKNO=20;BYDAY=MO", "Every year in week 20 on Monday."),
    ("FREQ=YEARLY;BYWEEKNO=-1;BYDAY=FR", "Every year in the last week on Friday."),
    ("FREQ=YEARLY;BYMONTH=3;BYDAY=TH", "Every year in March on Thursday."),
    ("FREQ=YEARLY;BYYEARDAY=1,100,200", "Every year on day 1, day 100 and day 200 of the year."),
    ("FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13", "Every month on day 13 of the month but only when it is a Friday."),
    ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1",
     "Every month on Monday, Tuesday, Wednesday, Thursday and Friday, keeping only the last of those in each month."),
    (NY + "FREQ=HOURLY;INTERVAL=3;UNTIL=19970902T210000Z",
     "Every 3 hours, until 1997-09-02 21:00 UTC, starting 1997-09-02 09:00 America/New_York."),
    ("FREQ=MINUTELY;INTERVAL=20;BYHOUR=9,10", "Every 20 minutes at hours 9 and 10."),
    ("FREQ=SECONDLY;BYSECOND=0,30", "Every second at seconds 0 and 30."),
    ("DTSTART;VALUE=DATE:20261218\nRRULE:FREQ=YEARLY;COUNT=3", "Every year, 3 times, starting 2026-12-18."),
    ("DTSTART:20261218T093000\nRRULE:FREQ=DAILY", "Every day, starting 2026-12-18 09:30."),
]


class Explain(unittest.TestCase):
    def test_sentences(self):
        self.assertGreaterEqual(len(CASES), 20)
        for text, sentence in CASES:
            with self.subTest(text=text[:60]):
                self.assertEqual(explain(parse(text)), sentence)


if __name__ == "__main__":
    unittest.main()
