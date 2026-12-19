"""Immutable data model and canonical serialisation.

`str(rule)` always produces canonical RFC 5545 text and
`parse(str(rule)) == rule` holds for every rule the parser accepts
(tests/test_properties.py checks this on thousands of random rules).
"""
from dataclasses import dataclass
from datetime import datetime

WEEKDAY_NAMES = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


@dataclass(frozen=True)
class When:
    """A DTSTART or UNTIL value.

    kind: "date"     DATE value (no time of day)
          "floating" local time with no zone
          "utc"      absolute time, written with a trailing Z
          "tz"       local time in the IANA zone `tzid` (DTSTART only)
    value is always a naive datetime (midnight for dates): the wall-clock
    reading as written.  The zone is only applied when occurrences are output.
    """
    value: datetime
    kind: str
    tzid: str = None

    def ical(self):
        v = self.value
        if self.kind == "date":
            return v.strftime("%Y%m%d")
        text = v.strftime("%Y%m%dT%H%M%S")
        return text + "Z" if self.kind == "utc" else text


def _ints(values):
    return ",".join(str(v) for v in values)


def _day(item):
    ordinal, weekday = item
    return (str(ordinal) if ordinal else "") + WEEKDAY_NAMES[weekday]


@dataclass(frozen=True)
class Rule:
    freq: str
    interval: int = 1
    count: int = None
    until: When = None
    bysecond: tuple = ()
    byminute: tuple = ()
    byhour: tuple = ()
    byday: tuple = ()        # ((ordinal, weekday), ...); ordinal 0 = every such weekday
    bymonthday: tuple = ()
    byyearday: tuple = ()
    byweekno: tuple = ()
    bymonth: tuple = ()
    bysetpos: tuple = ()
    wkst: int = 0            # 0 = Monday, the RFC default
    dtstart: When = None

    def rrule_text(self):
        """The RRULE value only (no 'RRULE:' prefix), canonical part order."""
        parts = ["FREQ=" + self.freq]
        if self.until is not None:
            parts.append("UNTIL=" + self.until.ical())
        if self.count is not None:
            parts.append("COUNT=%d" % self.count)
        if self.interval != 1:
            parts.append("INTERVAL=%d" % self.interval)
        for name, values in (("BYSECOND", self.bysecond), ("BYMINUTE", self.byminute),
                             ("BYHOUR", self.byhour)):
            if values:
                parts.append("%s=%s" % (name, _ints(values)))
        if self.byday:
            parts.append("BYDAY=" + ",".join(_day(i) for i in self.byday))
        for name, values in (("BYMONTHDAY", self.bymonthday), ("BYYEARDAY", self.byyearday),
                             ("BYWEEKNO", self.byweekno), ("BYMONTH", self.bymonth),
                             ("BYSETPOS", self.bysetpos)):
            if values:
                parts.append("%s=%s" % (name, _ints(values)))
        if self.wkst != 0:
            parts.append("WKST=" + WEEKDAY_NAMES[self.wkst])
        return ";".join(parts)

    def dtstart_text(self):
        d = self.dtstart
        if d is None:
            return None
        if d.kind == "date":
            return "DTSTART;VALUE=DATE:" + d.ical()
        if d.kind == "tz":
            return "DTSTART;TZID=%s:%s" % (d.tzid, d.ical())
        return "DTSTART:" + d.ical()

    def __str__(self):
        head = self.dtstart_text()
        body = "RRULE:" + self.rrule_text()
        return body if head is None else head + "\n" + body
