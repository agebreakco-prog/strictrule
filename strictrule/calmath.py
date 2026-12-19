"""Pure Gregorian calendar maths (no dependency on the stdlib `calendar`).

Named calmath so that nothing in the package shadows the stdlib module.
Week numbering follows RFC 5545 3.3.10: week 1 is the first week that has at
least four days in the year, weeks start on WKST (0 = Monday .. 6 = Sunday).
Ordinals (date.toordinal) are used instead of dates wherever a week may start
before 0001-01-01, so that year 1 and year 9999 never raise OverflowError.
"""
from datetime import date

CYCLE_YEARS = 400
CYCLE_DAYS = 146097          # days in 400 Gregorian years
CYCLE_WEEKS = CYCLE_DAYS // 7   # 20871: the cycle is a whole number of weeks
CYCLE_MONTHS = 12 * CYCLE_YEARS

_MDAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def is_leap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def year_length(year):
    return 366 if is_leap(year) else 365


def days_in_month(year, month):
    if month == 2 and is_leap(year):
        return 29
    return _MDAYS[month - 1]


def _jan1_ordinal(year):
    if year <= 9999:
        return date(year, 1, 1).toordinal()
    return date(9999, 12, 31).toordinal() + 1 + (year - 10000) * 366  # only used for year 10000


def week1_start(year, wkst):
    """Ordinal of the first day of week 1 of `year` (may be <= 0 for year 1)."""
    jan4 = _jan1_ordinal(year) + 3
    weekday = (jan4 - 1) % 7            # ordinal 1 (0001-01-01) is a Monday
    return jan4 - ((weekday - wkst) % 7)


def weeks_in_year(year, wkst):
    """52 or 53."""
    return (week1_start(year + 1, wkst) - week1_start(year, wkst)) // 7


def week_of(d, wkst):
    """(week_year, week_number, weeks_in_that_year) of date `d`.

    The week-year is the year that holds the week's 4th day.  Days of year 1
    that belong to week-year 0 return (0, 0, 0).
    """
    s = d.toordinal() - ((d.weekday() - wkst) % 7)   # first day of d's week
    mid = s + 3
    if mid < 1:
        return (0, 0, 0)
    wy = date.fromordinal(mid).year
    n = (s - week1_start(wy, wkst)) // 7 + 1
    return (wy, n, weeks_in_year(wy, wkst))


def day_of_year(d):
    return d.toordinal() - date(d.year, 1, 1).toordinal() + 1
