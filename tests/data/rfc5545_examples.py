"""RFC 5545 section 3.8.5.3 worked examples, typed by hand from the RFC text.

Each entry: (name, DTSTART line, RRULE line, expected local dates).  Every
occurrence is at the DTSTART wall-clock time unless a (y, m, d, hh, mm) tuple
is given.  Infinite rules ("...") are listed for as long as the RFC lists
them and compared as a prefix.  DTSTART is America/New_York 1997 (EDT until
26 Oct 1997, EST after), so the examples also cross a DST change.
Nothing here was produced by running strictrule.
"""
NY = "DTSTART;TZID=America/New_York:"


def m(year, month, days):
    return [(year, month, d) for d in days]


EXAMPLES = []


def ex(name, start, rule, dates, infinite=False):
    EXAMPLES.append((name, NY + start, "RRULE:" + rule, dates, infinite))


ex("daily 10 times", "19970902T090000", "FREQ=DAILY;COUNT=10", m(1997, 9, range(2, 12)))
ex("daily until Dec 24", "19970902T090000", "FREQ=DAILY;UNTIL=19971224T000000Z",
   m(1997, 9, range(2, 31)) + m(1997, 10, range(1, 32)) + m(1997, 11, range(1, 31)) + m(1997, 12, range(1, 24)))
ex("every other day", "19970902T090000", "FREQ=DAILY;INTERVAL=2",
   m(1997, 9, range(2, 31, 2)) + m(1997, 10, range(2, 25, 2)) + m(1997, 10, [26, 28, 30])
   + m(1997, 11, range(1, 30, 2)) + m(1997, 12, range(1, 24, 2)), True)
ex("every 10 days 5 times", "19970902T090000", "FREQ=DAILY;INTERVAL=10;COUNT=5",
   m(1997, 9, [2, 12, 22]) + m(1997, 10, [2, 12]))
ex("every day in January 3 years (yearly form)", "19980101T090000",
   "FREQ=YEARLY;UNTIL=20000131T140000Z;BYMONTH=1;BYDAY=SU,MO,TU,WE,TH,FR,SA",
   m(1998, 1, range(1, 32)) + m(1999, 1, range(1, 32)) + m(2000, 1, range(1, 32)))
ex("every day in January 3 years (daily form)", "19980101T090000",
   "FREQ=DAILY;UNTIL=20000131T140000Z;BYMONTH=1",
   m(1998, 1, range(1, 32)) + m(1999, 1, range(1, 32)) + m(2000, 1, range(1, 32)))
ex("weekly 10 times", "19970902T090000", "FREQ=WEEKLY;COUNT=10",
   m(1997, 9, [2, 9, 16, 23, 30]) + m(1997, 10, [7, 14, 21, 28]) + m(1997, 11, [4]))
ex("weekly until Dec 24", "19970902T090000", "FREQ=WEEKLY;UNTIL=19971224T000000Z",
   m(1997, 9, [2, 9, 16, 23, 30]) + m(1997, 10, [7, 14, 21, 28]) + m(1997, 11, [4, 11, 18, 25])
   + m(1997, 12, [2, 9, 16, 23]))
ex("every other week", "19970902T090000", "FREQ=WEEKLY;INTERVAL=2;WKST=SU",
   m(1997, 9, [2, 16, 30]) + m(1997, 10, [14, 28]) + m(1997, 11, [11, 25]) + m(1997, 12, [9, 23])
   + m(1998, 1, [6, 20]) + m(1998, 2, [3, 17]), True)
ex("Tue+Thu until Oct 7", "19970902T090000", "FREQ=WEEKLY;UNTIL=19971007T000000Z;WKST=SU;BYDAY=TU,TH",
   m(1997, 9, [2, 4, 9, 11, 16, 18, 23, 25, 30]) + m(1997, 10, [2]))
ex("Tue+Thu count 10", "19970902T090000", "FREQ=WEEKLY;COUNT=10;WKST=SU;BYDAY=TU,TH",
   m(1997, 9, [2, 4, 9, 11, 16, 18, 23, 25, 30]) + m(1997, 10, [2]))
ex("every other week Mon Wed Fri until Dec 24", "19970901T090000",
   "FREQ=WEEKLY;INTERVAL=2;UNTIL=19971224T000000Z;WKST=SU;BYDAY=MO,WE,FR",
   m(1997, 9, [1, 3, 5, 15, 17, 19, 29]) + m(1997, 10, [1, 3, 13, 15, 17, 27, 29, 31])
   + m(1997, 11, [10, 12, 14, 24, 26, 28]) + m(1997, 12, [8, 10, 12, 22]))
ex("every other week Tue Thu 8 times", "19970902T090000", "FREQ=WEEKLY;INTERVAL=2;COUNT=8;WKST=SU;BYDAY=TU,TH",
   m(1997, 9, [2, 4, 16, 18, 30]) + m(1997, 10, [2, 14, 16]))
ex("monthly first Friday 10 times", "19970905T090000", "FREQ=MONTHLY;COUNT=10;BYDAY=1FR",
   m(1997, 9, [5]) + m(1997, 10, [3]) + m(1997, 11, [7]) + m(1997, 12, [5]) + m(1998, 1, [2]) + m(1998, 2, [6])
   + m(1998, 3, [6]) + m(1998, 4, [3]) + m(1998, 5, [1]) + m(1998, 6, [5]))
ex("monthly first Friday until Dec 24", "19970905T090000", "FREQ=MONTHLY;UNTIL=19971224T000000Z;BYDAY=1FR",
   m(1997, 9, [5]) + m(1997, 10, [3]) + m(1997, 11, [7]) + m(1997, 12, [5]))
ex("every other month first and last Sunday", "19970907T090000", "FREQ=MONTHLY;INTERVAL=2;COUNT=10;BYDAY=1SU,-1SU",
   m(1997, 9, [7, 28]) + m(1997, 11, [2, 30]) + m(1998, 1, [4, 25]) + m(1998, 3, [1, 29]) + m(1998, 5, [3, 31]))
ex("second-to-last Monday", "19970922T090000", "FREQ=MONTHLY;COUNT=6;BYDAY=-2MO",
   m(1997, 9, [22]) + m(1997, 10, [20]) + m(1997, 11, [17]) + m(1997, 12, [22]) + m(1998, 1, [19]) + m(1998, 2, [16]))
ex("third-to-last day", "19970928T090000", "FREQ=MONTHLY;BYMONTHDAY=-3",
   m(1997, 9, [28]) + m(1997, 10, [29]) + m(1997, 11, [28]) + m(1997, 12, [29]) + m(1998, 1, [29]) + m(1998, 2, [26]), True)
ex("2nd and 15th", "19970902T090000", "FREQ=MONTHLY;COUNT=10;BYMONTHDAY=2,15",
   m(1997, 9, [2, 15]) + m(1997, 10, [2, 15]) + m(1997, 11, [2, 15]) + m(1997, 12, [2, 15]) + m(1998, 1, [2, 15]))
ex("first and last day", "19970930T090000", "FREQ=MONTHLY;COUNT=10;BYMONTHDAY=1,-1",
   m(1997, 9, [30]) + m(1997, 10, [1, 31]) + m(1997, 11, [1, 30]) + m(1997, 12, [1, 31]) + m(1998, 1, [1, 31])
   + m(1998, 2, [1]))
ex("every 18 months 10th-15th", "19970910T090000", "FREQ=MONTHLY;INTERVAL=18;COUNT=10;BYMONTHDAY=10,11,12,13,14,15",
   m(1997, 9, range(10, 16)) + m(1999, 3, [10, 11, 12, 13]))
ex("every Tuesday every other month", "19970902T090000", "FREQ=MONTHLY;INTERVAL=2;BYDAY=TU",
   m(1997, 9, [2, 9, 16, 23, 30]) + m(1997, 11, [4, 11, 18, 25]) + m(1998, 1, [6, 13, 20, 27])
   + m(1998, 3, [3, 10, 17, 24, 31]), True)
ex("yearly June and July", "19970610T090000", "FREQ=YEARLY;COUNT=10;BYMONTH=6,7",
   [(1997, 6, 10), (1997, 7, 10), (1998, 6, 10), (1998, 7, 10), (1999, 6, 10), (1999, 7, 10),
    (2000, 6, 10), (2000, 7, 10), (2001, 6, 10), (2001, 7, 10)])
ex("every other year Jan Feb Mar", "19970310T090000", "FREQ=YEARLY;INTERVAL=2;COUNT=10;BYMONTH=1,2,3",
   [(1997, 3, 10), (1999, 1, 10), (1999, 2, 10), (1999, 3, 10), (2001, 1, 10), (2001, 2, 10), (2001, 3, 10),
    (2003, 1, 10), (2003, 2, 10), (2003, 3, 10)])
ex("every 3rd year day 1 100 200", "19970101T090000", "FREQ=YEARLY;INTERVAL=3;COUNT=10;BYYEARDAY=1,100,200",
   [(1997, 1, 1), (1997, 4, 10), (1997, 7, 19), (2000, 1, 1), (2000, 4, 9), (2000, 7, 18),
    (2003, 1, 1), (2003, 4, 10), (2003, 7, 19), (2006, 1, 1)])
ex("20th Monday of the year", "19970519T090000", "FREQ=YEARLY;BYDAY=20MO",
   [(1997, 5, 19), (1998, 5, 18), (1999, 5, 17)], True)
ex("Monday of week 20", "19970512T090000", "FREQ=YEARLY;BYWEEKNO=20;BYDAY=MO",
   [(1997, 5, 12), (1998, 5, 11), (1999, 5, 17)], True)
ex("every Thursday in March", "19970313T090000", "FREQ=YEARLY;BYMONTH=3;BYDAY=TH",
   m(1997, 3, [13, 20, 27]) + m(1998, 3, [5, 12, 19, 26]) + m(1999, 3, [4, 11, 18, 25]), True)
ex("Thursdays in June July August", "19970605T090000", "FREQ=YEARLY;BYDAY=TH;BYMONTH=6,7,8",
   m(1997, 6, [5, 12, 19, 26]) + m(1997, 7, [3, 10, 17, 24, 31]) + m(1997, 8, [7, 14, 21, 28])
   + m(1998, 6, [4, 11, 18, 25]) + m(1998, 7, [2, 9, 16, 23, 30]) + m(1998, 8, [6, 13, 20, 27])
   + m(1999, 6, [3, 10, 17, 24]) + m(1999, 7, [1, 8, 15, 22, 29]) + m(1999, 8, [5, 12, 19, 26]), True)
# The RFC removes 1997-09-02 with an EXDATE; EXDATE is out of scope, so we list DTSTART first
# (it is the first occurrence by 3.8.5.3 even though it is not a Friday the 13th).
ex("Friday the 13th", "19970902T090000", "FREQ=MONTHLY;BYDAY=FR;BYMONTHDAY=13",
   [(1997, 9, 2), (1998, 2, 13), (1998, 3, 13), (1998, 11, 13), (1999, 8, 13), (2000, 10, 13)], True)
ex("first Saturday after first Sunday", "19970913T090000", "FREQ=MONTHLY;BYDAY=SA;BYMONTHDAY=7,8,9,10,11,12,13",
   [(1997, 9, 13), (1997, 10, 11), (1997, 11, 8), (1997, 12, 13), (1998, 1, 10), (1998, 2, 7), (1998, 3, 7),
    (1998, 4, 11), (1998, 5, 9), (1998, 6, 13)], True)
ex("US presidential election day", "19961105T090000",
   "FREQ=YEARLY;INTERVAL=4;BYMONTH=11;BYDAY=TU;BYMONTHDAY=2,3,4,5,6,7,8",
   [(1996, 11, 5), (2000, 11, 7), (2004, 11, 2)], True)
ex("3rd of Tue/Wed/Thu in month", "19970904T090000", "FREQ=MONTHLY;COUNT=3;BYDAY=TU,WE,TH;BYSETPOS=3",
   [(1997, 9, 4), (1997, 10, 7), (1997, 11, 6)])
ex("second-to-last weekday", "19970929T090000", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-2",
   [(1997, 9, 29), (1997, 10, 30), (1997, 11, 27), (1997, 12, 30), (1998, 1, 29), (1998, 2, 26), (1998, 3, 30)], True)
ex("last weekday of month", "19970930T090000", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1",
   [(1997, 9, 30), (1997, 10, 31), (1997, 11, 28), (1997, 12, 31), (1998, 1, 30), (1998, 2, 27), (1998, 3, 31)], True)
ex("every 15 minutes 6 times", "19970902T090000", "FREQ=MINUTELY;INTERVAL=15;COUNT=6",
   [(1997, 9, 2, 9, 0), (1997, 9, 2, 9, 15), (1997, 9, 2, 9, 30), (1997, 9, 2, 9, 45), (1997, 9, 2, 10, 0),
    (1997, 9, 2, 10, 15)])
ex("every 90 minutes 4 times", "19970902T090000", "FREQ=MINUTELY;INTERVAL=90;COUNT=4",
   [(1997, 9, 2, 9, 0), (1997, 9, 2, 10, 30), (1997, 9, 2, 12, 0), (1997, 9, 2, 13, 30)])
# The RFC prints UNTIL=19970902T170000Z for this one, but 17:00Z is 13:00 EDT, which would stop
# after 12:00; the RFC's own list (09:00, 12:00, 15:00) fits 17:00 EDT = 21:00Z, which we use.
ex("every 3 hours until 17:00 local", "19970902T090000", "FREQ=HOURLY;INTERVAL=3;UNTIL=19970902T210000Z",
   [(1997, 9, 2, 9, 0), (1997, 9, 2, 12, 0), (1997, 9, 2, 15, 0)])
_slots = [(1997, 9, 2, h, mi) for h in range(9, 17) for mi in (0, 20, 40)]
ex("every 20 minutes 9:00-16:40 (daily form), first day", "19970902T090000",
   "FREQ=DAILY;BYHOUR=9,10,11,12,13,14,15,16;BYMINUTE=0,20,40;COUNT=24", _slots)
ex("every 20 minutes 9:00-16:40 (minutely form), first day", "19970902T090000",
   "FREQ=MINUTELY;INTERVAL=20;BYHOUR=9,10,11,12,13,14,15,16;COUNT=24", _slots)
ex("WKST=MO changes the result", "19970805T090000", "FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=MO",
   [(1997, 8, 5), (1997, 8, 10), (1997, 8, 19), (1997, 8, 24)])
ex("WKST=SU changes the result", "19970805T090000", "FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=TU,SU;WKST=SU",
   [(1997, 8, 5), (1997, 8, 17), (1997, 8, 19), (1997, 8, 31)])
ex("invalid dates are ignored", "20070115T090000", "FREQ=MONTHLY;BYMONTHDAY=15,30;COUNT=5",
   [(2007, 1, 15), (2007, 1, 30), (2007, 2, 15), (2007, 3, 15), (2007, 3, 30)])
