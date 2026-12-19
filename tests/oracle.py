"""Independent brute-force reference implementation, used only by the tests.

Deliberately naive and written without importing anything from strictrule's
expander or calmath: it walks EVERY day (or every tick for sub-daily rules),
asks "does this day satisfy the RFC definition?" and groups the survivors
into periods.  Slow, obviously correct, and structured differently from
expand.py (which builds each period directly).  It works on naive local
datetimes, which is exactly what expand.py computes before time zones.
"""
import calendar
from functools import lru_cache
from datetime import date, datetime, timedelta

UNIT_SECONDS = {"HOURLY": 3600, "MINUTELY": 60, "SECONDLY": 1}


@lru_cache(maxsize=None)
def _first_week_start(year, wkst):
    """Start of week 1: first week (starting on wkst) with >= 4 days in `year`, found by scanning."""
    s = date(year, 1, 1) - timedelta(days=7)
    while True:
        days_in_year = sum(1 for i in range(7) if (s + timedelta(days=i)).year == year)
        if s.weekday() == wkst and days_in_year >= 4:
            return s
        s += timedelta(days=1)


@lru_cache(maxsize=None)
def _same_weekday_days(year, month, wd):
    """Days (as ints) of that weekday in the month, or dates in the year when month is None."""
    if month is not None:
        return [x for x in range(1, calendar.monthrange(year, month)[1] + 1) if date(year, month, x).weekday() == wd]
    start = date(year, 1, 1)
    return [start + timedelta(days=i) for i in range(366 if calendar.isleap(year) else 365)
            if (start + timedelta(days=i)).weekday() == wd]


def iso_like_week(d, wkst):
    """(week_year, week_number, weeks_in_week_year) by counting, not by formula.

    Week 1 of year Y is the first week (starting on wkst) with >= 4 days in Y.
    """
    first_week_start = lambda y: _first_week_start(y, wkst)

    start = d
    while start.weekday() != wkst:
        start -= timedelta(days=1)
    for year in (d.year + 1, d.year, d.year - 1):
        w1 = first_week_start(year)
        if start >= w1:
            n = (start - w1).days // 7 + 1
            total = (first_week_start(year + 1) - w1).days // 7
            return year, n, total
    raise AssertionError("unreachable")


def day_matches(d, c, week_year=None):
    """RFC 5545 day-level BYxxx definition for one calendar day."""
    if c["bymonth"] and d.month not in c["bymonth"]:
        return False
    if c["bymonthday"]:
        last = calendar.monthrange(d.year, d.month)[1]
        if not any(v == d.day or (v < 0 and last + v + 1 == d.day) for v in c["bymonthday"]):
            return False
    if c["byyearday"]:
        n = (d - date(d.year, 1, 1)).days + 1
        total = 366 if calendar.isleap(d.year) else 365
        if not any(v == n or (v < 0 and total + v + 1 == n) for v in c["byyearday"]):
            return False
    if c["byweekno"]:
        wy, n, total = iso_like_week(d, c["wkst"])
        if wy != week_year:
            return False
        if not any(v == n or (v < 0 and total + v + 1 == n) for v in c["byweekno"]):
            return False
    if c["byday"]:
        ok = False
        for ordinal, wd in c["byday"]:
            if d.weekday() != wd:
                continue
            if ordinal == 0:
                ok = True
            else:
                if c["ord_scope"] == "month":
                    same = _same_weekday_days(d.year, d.month, wd)
                    pos = same.index(d.day)
                else:
                    same = _same_weekday_days(d.year, None, wd)
                    pos = same.index(d)
                ok = ok or (pos + 1 == ordinal if ordinal > 0 else pos - len(same) == ordinal)
        if not ok:
            return False
    return True


def criteria(rule):
    """Fill the RFC defaults from DTSTART (same reading of the RFC as the spec)."""
    dt = rule.dtstart.value
    c = {"bymonth": set(rule.bymonth), "bymonthday": set(rule.bymonthday), "byyearday": set(rule.byyearday),
         "byweekno": set(rule.byweekno), "byday": list(rule.byday), "wkst": rule.wkst}
    f = rule.freq
    nothing_day = not (c["byweekno"] or c["byyearday"] or c["bymonthday"] or c["byday"])
    if f == "YEARLY" and nothing_day:
        c["bymonthday"] = {dt.day}
        if not c["bymonth"]:
            c["bymonth"] = {dt.month}
    elif f == "YEARLY" and c["byweekno"] and not (c["byday"] or c["byyearday"] or c["bymonthday"]):
        c["byday"] = [(0, dt.weekday())]
    elif f == "MONTHLY" and not (c["bymonthday"] or c["byday"]):
        c["bymonthday"] = {dt.day}
    elif f == "WEEKLY" and not c["byday"]:
        c["byday"] = [(0, dt.weekday())]
    c["ord_scope"] = "month" if (f == "MONTHLY" or (f == "YEARLY" and c["bymonth"])) else "year"
    return c


def pick(candidates, setpos):
    if not setpos:
        return candidates
    out = []
    for i, cand in enumerate(candidates):
        n = len(candidates)
        if (i + 1) in setpos or (i - n) in setpos:
            out.append(cand)
    return out


def occurrences(rule, horizon, include_dtstart=True):
    """All occurrences (naive datetimes) up to and including `horizon`, honouring COUNT."""
    dt = rule.dtstart.value
    c = criteria(rule)
    f, step = rule.freq, rule.interval
    found = []
    if f in UNIT_SECONDS:
        found = _subdaily(rule, c, dt, horizon)
    else:
        found = _daily_or_coarser(rule, c, dt, horizon)
    found = sorted(set(x for x in found if x > dt or (x == dt and not include_dtstart)))
    if include_dtstart:
        found = [dt] + found
    if rule.count is not None:
        found = found[:rule.count]
    return [x for x in found if x <= horizon]


def _times(rule, dt):
    hours = list(rule.byhour) or [dt.hour]
    minutes = list(rule.byminute) or [dt.minute]
    seconds = list(rule.bysecond) or [dt.second]
    return [(h, m, s) for h in sorted(hours) for m in sorted(minutes) for s in sorted(seconds)]


def _daily_or_coarser(rule, c, dt, horizon):
    f, step = rule.freq, rule.interval
    wk_start = dt.date()
    while wk_start.weekday() != rule.wkst:
        wk_start -= timedelta(days=1)

    def period_of(d):
        if f == "YEARLY":
            return iso_like_week(d, rule.wkst)[0] if c["byweekno"] else d.year
        if f == "MONTHLY":
            return d.year * 12 + d.month - 1
        if f == "WEEKLY":
            return (d - wk_start).days // 7 + 100000      # floor division keeps earlier weeks negative
        return d.toordinal()

    p0 = period_of(dt.date())
    times = _times(rule, dt)
    groups = {}
    d = date(max(dt.year - 1, 1), 1, 1)
    # enumerate past the horizon so the last period is complete (BYSETPOS needs the whole set)
    extra = {"YEARLY": 400, "MONTHLY": 40, "WEEKLY": 8, "DAILY": 2}[f]
    while d <= horizon.date() + timedelta(days=extra):
        p = period_of(d)
        if p >= p0 and (p - p0) % step == 0 and day_matches(d, c, p if f == "YEARLY" else None):
            groups.setdefault(p, []).extend(datetime(d.year, d.month, d.day, h, m, s) for h, m, s in times)
        d += timedelta(days=1)
    out = []
    for p in sorted(groups):
        out.extend(pick(sorted(groups[p]), rule.bysetpos))
    return out


def _subdaily(rule, c, dt, horizon):
    unit = UNIT_SECONDS[rule.freq]
    step = timedelta(seconds=unit * rule.interval)
    out, t = [], dt
    hours, minutes, seconds = set(rule.byhour), set(rule.byminute), set(rule.bysecond)
    while t <= horizon + timedelta(hours=1):
        if day_matches(t.date(), c) and (not hours or t.hour in hours):
            tick = []
            if rule.freq == "HOURLY":
                for m in (minutes or [dt.minute]):
                    for s in (seconds or [dt.second]):
                        tick.append(t.replace(minute=m, second=s))
            elif rule.freq == "MINUTELY":
                if not minutes or t.minute in minutes:
                    for s in (seconds or [dt.second]):
                        tick.append(t.replace(second=s))
            else:
                if (not minutes or t.minute in minutes) and (not seconds or t.second in seconds):
                    tick.append(t)
            out.extend(pick(sorted(tick), rule.bysetpos))
        t += step
    return out
