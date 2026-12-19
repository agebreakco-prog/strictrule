"""English rendering of a Rule.  Pure string building, no calendar maths."""
from .model import WEEKDAY_NAMES

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December")
UNITS = {"SECONDLY": "second", "MINUTELY": "minute", "HOURLY": "hour", "DAILY": "day",
         "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}
_WORDS = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}


def _join(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _nth(n):
    """1 -> 1st, 2 -> 2nd, 11 -> 11th, 22 -> 22nd."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%d%s" % (n, suffix)


def _ordinal_word(n):
    if n > 0:
        return _WORDS.get(n, _nth(n))
    if n == -1:
        return "last"
    return "%s-to-last" % _WORDS.get(-n, _nth(-n))


def _numbered(n, noun):
    """Positive: 'day 15'; negative: 'the last day' / 'the 3rd-to-last day'."""
    if n > 0:
        return "%s %d" % (noun, n)
    return "the %s %s" % ("last" if n == -1 else _nth(-n) + "-to-last", noun)


def _order(n):
    """Display order: positive ordinals ascending, then negative (-1 before -2)."""
    return (n < 0, abs(n))


def _day_item(item, scope):
    n, wd = item
    if n == 0:
        return DAY_NAMES[wd]
    return "the %s %s%s" % (_ordinal_word(n), DAY_NAMES[wd], scope)


def _when_text(w):
    if w.kind == "date":
        return w.value.strftime("%Y-%m-%d")
    text = w.value.strftime("%Y-%m-%d %H:%M" if w.value.second == 0 else "%Y-%m-%d %H:%M:%S")
    if w.kind == "utc":
        return text + " UTC"
    return text + " " + w.tzid if w.kind == "tz" else text


def explain(rule):
    unit = UNITS[rule.freq]
    # an ordinal like "the 3rd Monday" needs "of the year" only when nothing narrows it to a month
    scope = " of the year" if (rule.freq == "YEARLY" and not rule.bymonth) else ""
    setpos = ""
    words = ["every " + unit if rule.interval == 1 else "every %d %ss" % (rule.interval, unit)]
    if rule.bymonth:
        words.append("in " + _join(MONTH_NAMES[m - 1] for m in rule.bymonth))
    if rule.byweekno:
        nums = [("week %d" % n) if n > 0 else ("the %s week" % ("last" if n == -1 else _nth(-n) + "-to-last"))
                for n in sorted(rule.byweekno, key=_order)]
        words.append("in " + _join(nums))
    if rule.byyearday:
        words.append("on " + _join(_numbered(n, "day") for n in sorted(rule.byyearday, key=_order)) + " of the year")
    if rule.bymonthday:
        words.append("on " + _join(_numbered(n, "day") for n in sorted(rule.bymonthday, key=_order)) + " of the month")
    if rule.byday:
        prefix = "but only when it is a " if (rule.bymonthday or rule.byyearday) else "on "
        words.append(prefix + _join(_day_item(i, scope) for i in sorted(rule.byday, key=lambda i: (i[1], _order(i[0])))))
    for label, values in (("hour", rule.byhour), ("minute", rule.byminute), ("second", rule.bysecond)):
        if values:
            words.append("at %s%s %s" % (label, "s" if len(values) > 1 else "", _join(str(v) for v in values)))
    if rule.bysetpos:
        picks = _join(_ordinal_word(p) if abs(p) <= 5 else _nth(p) for p in rule.bysetpos)
        setpos = "keeping only the %s of those in each %s" % (picks, unit)
    if rule.wkst != 0 and (rule.freq == "WEEKLY" or rule.byweekno):
        words.append("with weeks starting on " + DAY_NAMES[rule.wkst])
    pieces = [" ".join(words)]
    if rule.bysetpos:
        pieces.append(setpos)
    if rule.count is not None:
        pieces.append("%d time%s" % (rule.count, "" if rule.count == 1 else "s"))
    if rule.until is not None:
        pieces.append("until " + _when_text(rule.until))
    if rule.dtstart is not None:
        pieces.append("starting " + _when_text(rule.dtstart))
    text = ", ".join(pieces)
    return text[0].upper() + text[1:] + "."
