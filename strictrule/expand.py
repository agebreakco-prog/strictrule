"""Occurrence expansion: Rule -> lazy stream of dates / datetimes.

How it works (RFC 5545 3.3.10, the expand/limit table):
  1. DTSTART is the first occurrence (RFC 5545 3.8.5.3) unless include_dtstart=False.
  2. The timeline is cut into periods of FREQ x INTERVAL (a year, month, week,
     day, hour, minute or second).  For each period we build the SET of
     candidate local times: every day of the period that passes the BYxxx
     day filters, combined with the BYHOUR/BYMINUTE/BYSECOND time lists.
  3. BYSETPOS picks members of that set, DTSTART's own period is trimmed to
     times after DTSTART, COUNT / UNTIL end the stream.
Everything is computed on naive local wall-clock times; tz.resolve() turns
them into real instants at the very end (gap/overlap policy lives there).

Termination: the Gregorian calendar repeats every 400 years, so for FREQ >=
DAILY, if CYCLE consecutive periods produce nothing the rule can never produce
anything and the stream ends (EMPTY_RULE).  Sub-daily rules are proven only for
their day filters; time-of-day filters that never match are stopped by the
idle-tick cap MAX_IDLE_TICKS and reported as LIMIT_REACHED instead of guessed.
Size: one period holds at most MAX_PERIOD_CANDIDATES times (RULE_TOO_LARGE).
"""
from datetime import date, datetime, time, timedelta, timezone

from . import calmath
from .errors import RRuleError
from .tz import load_zone, resolve

MAX_IDLE_TICKS = 300000    # sub-daily ticks without any output before we give up
# One period (a year, month, week or day) is materialised as a list of
# candidate times so BYSETPOS can index it.  Day-count x time-of-day-count is
# capped so hostile lists (BYYEARDAY=1..366;BYHOUR=0..23;BYMINUTE=0..59;
# BYSECOND=0..59 is 31 million per year) fail fast with RULE_TOO_LARGE instead
# of eating gigabytes.  Normal rules are far below: "every second of one day"
# is 86,400.
MAX_PERIOD_CANDIDATES = 1000000

_SUB_STEP = {"HOURLY": 3600, "MINUTELY": 60, "SECONDLY": 1}


class _Plan:
    """The rule with RFC defaults filled in from DTSTART (computed once)."""

    def __init__(self, rule):
        dt = rule.dtstart.value
        self.rule, self.freq, self.interval, self.wkst = rule, rule.freq, rule.interval, rule.wkst
        self.dt = dt
        self.bymonth = set(rule.bymonth)
        self.bymonthday = set(rule.bymonthday)
        self.byyearday = set(rule.byyearday)
        self.byweekno = set(rule.byweekno)
        self.byday = list(rule.byday)
        self.bysetpos = rule.bysetpos
        f = self.freq
        # RFC 5545 3.3.10: information the rule leaves out comes from DTSTART.
        if f == "YEARLY":
            if not (self.byweekno or self.byyearday or self.bymonthday or self.byday):
                self.bymonthday = {dt.day}
                if not self.bymonth:
                    self.bymonth = {dt.month}
            elif self.byweekno and not (self.byday or self.byyearday or self.bymonthday):
                self.byday = [(0, dt.weekday())]
        elif f == "MONTHLY":
            if not (self.bymonthday or self.byday):
                self.bymonthday = {dt.day}
        elif f == "WEEKLY":
            if not self.byday:
                self.byday = [(0, dt.weekday())]
        # Ordinal BYDAY values count inside the month (MONTHLY, or YEARLY with
        # BYMONTH) or inside the year (YEARLY without BYMONTH).
        self.ord_in_month = f == "MONTHLY" or (f == "YEARLY" and bool(self.bymonth))
        self.plain_days = {wd for n, wd in self.byday if n == 0}
        self.ord_days = [(n, wd) for n, wd in self.byday if n != 0]
        # Time-of-day lists.  For sub-daily FREQs the parts above the FREQ
        # unit are limits; the parts below it expand.
        self.hours = self.minutes = self.seconds = None   # None = "not a list"
        self.limit_hour = self.limit_minute = self.limit_second = None
        if f in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
            self.hours = list(rule.byhour) or [dt.hour]
            self.minutes = list(rule.byminute) or [dt.minute]
            self.seconds = list(rule.bysecond) or [dt.second]
        elif f == "HOURLY":
            self.limit_hour = set(rule.byhour) or None
            self.minutes = list(rule.byminute) or None
            self.seconds = list(rule.bysecond) or None
        elif f == "MINUTELY":
            self.limit_hour = set(rule.byhour) or None
            self.limit_minute = set(rule.byminute) or None
            self.seconds = list(rule.bysecond) or None
        else:
            self.limit_hour = set(rule.byhour) or None
            self.limit_minute = set(rule.byminute) or None
            self.limit_second = set(rule.bysecond) or None

    # ------------------------------------------------------------ day filters
    def day_ok(self, d, week_year=None):
        """Does calendar day `d` satisfy every day-level BYxxx part?"""
        if self.bymonth and d.month not in self.bymonth:
            return False
        if self.bymonthday:
            n = calmath.days_in_month(d.year, d.month)
            if d.day not in self.bymonthday and (d.day - n - 1) not in self.bymonthday:
                return False
        if self.byyearday:
            y = calmath.day_of_year(d)
            if y not in self.byyearday and (y - calmath.year_length(d.year) - 1) not in self.byyearday:
                return False
        if self.byweekno:
            wy, wn, total = calmath.week_of(d, self.wkst)
            if wy != week_year or (wn not in self.byweekno and (wn - total - 1) not in self.byweekno):
                return False
        if self.byday:
            wd = d.weekday()
            if wd in self.plain_days:
                return True
            for n, w in self.ord_days:
                if w == wd and self._nth_ok(d, n):
                    return True
            return False
        return True

    def _nth_ok(self, d, n):
        if self.ord_in_month:
            position = (d.day - 1) // 7 + 1
            from_end = (calmath.days_in_month(d.year, d.month) - d.day) // 7 + 1
        else:
            y = calmath.day_of_year(d)
            position = (y - 1) // 7 + 1
            from_end = (calmath.year_length(d.year) - y) // 7 + 1
        return position == n if n > 0 else from_end == -n

    def day_ok_subdaily(self, d):
        return self.day_ok(d)


def _days(first, last):
    """Dates for ordinals first..last inclusive, clamped to year 1..9999."""
    lo = max(first, 1)
    hi = min(last, date.max.toordinal())
    return (date.fromordinal(o) for o in range(lo, hi + 1))


def _apply_setpos(cands, setpos):
    if not setpos:
        return cands
    chosen = set()
    n = len(cands)
    for p in setpos:
        i = p - 1 if p > 0 else n + p
        if 0 <= i < n:
            chosen.add(i)
    return [cands[i] for i in sorted(chosen)]


def _times(plan):
    return [time(h, m, s) for h in plan.hours for m in plan.minutes for s in plan.seconds]


def _day_periods(plan):
    """Periods for YEARLY/MONTHLY/WEEKLY/DAILY: yields (candidate list, period_start_date)."""
    f, step, dt = plan.freq, plan.interval, plan.dt
    times = sorted(_times(plan))
    k = 0
    if f == "YEARLY":
        year = calmath.week_of(dt.date(), plan.wkst)[0] if plan.byweekno else dt.year
        while True:
            y = year + k * step
            if y > 9999:
                return
            if y < 1:
                k += 1
                continue
            if plan.byweekno:
                first = calmath.week1_start(y, plan.wkst)
                days = _days(first, calmath.week1_start(y + 1, plan.wkst) - 1)
            elif plan.bymonth:
                days = (date(y, m, d) for m in sorted(plan.bymonth)
                        for d in range(1, calmath.days_in_month(y, m) + 1))
            else:
                days = _days(date(y, 1, 1).toordinal(), date(y, 12, 31).toordinal())
            yield _build(plan, days, times, y), None
            k += 1
    elif f == "MONTHLY":
        base = dt.year * 12 + dt.month - 1
        while True:
            idx = base + k * step
            y, m = divmod(idx, 12)
            m += 1
            if y > 9999:
                return
            if plan.bymonth and m not in plan.bymonth:     # cheap skip: whole month filtered out
                yield [], None
                k += 1
                continue
            days = (date(y, m, d) for d in range(1, calmath.days_in_month(y, m) + 1))
            yield _build(plan, days, times, None), None
            k += 1
    elif f == "WEEKLY":
        start = dt.date().toordinal() - ((dt.date().weekday() - plan.wkst) % 7)
        while True:
            s = start + k * step * 7
            if s > date.max.toordinal():
                return
            yield _build(plan, _days(s, s + 6), times, None), None
            k += 1
    else:  # DAILY
        start = dt.date().toordinal()
        while True:
            s = start + k * step
            if s > date.max.toordinal():
                return
            yield _build(plan, _days(s, s), times, None), None
            k += 1


def _build(plan, days, times, week_year):
    good = [d for d in days if plan.day_ok(d, week_year)]
    if len(good) * len(times) > MAX_PERIOD_CANDIDATES:
        raise RRuleError("RULE_TOO_LARGE",
                         "one period has %d days x %d times of day = %d candidates (limit %d)"
                         % (len(good), len(times), len(good) * len(times), MAX_PERIOD_CANDIDATES),
                         hint="shorten the BYHOUR/BYMINUTE/BYSECOND lists or use a smaller FREQ")
    out = [datetime.combine(d, t) for d in good for t in times]
    return _apply_setpos(out, plan.bysetpos)


def _subdaily(plan, skip_to=None):
    """Sub-daily stream.  Yields lists of candidates, one list per tick.

    A tick is one HOUR/MINUTE/SECOND x INTERVAL step from DTSTART.  When a
    tick lands on a day that fails the day filters we jump straight to the
    first tick of the next day (keeping the interval grid), so a rule like
    SECONDLY;BYMONTH=6 does not crawl through five months of seconds.
    """
    step = timedelta(seconds=_SUB_STEP[plan.freq] * plan.interval)
    start = plan.dt
    if _subdaily_provably_empty(plan):
        return
    k = 0
    if skip_to is not None and skip_to > start:
        # jump straight to the first tick that can matter: ceil((skip_to-start)/step),
        # minus one tick because one tick can emit candidates earlier than itself
        # (HOURLY;BYMINUTE puts minutes before the tick's own minute)
        k = max(0, -((start - skip_to) // step) - 1)
    bad_days = 0
    while True:
        try:
            t = start + k * step
        except OverflowError:
            return
        if not plan.day_ok(t.date()):
            bad_days += 1
            if bad_days > calmath.CYCLE_DAYS + 1:
                return
            try:
                midnight = datetime.combine(t.date() + timedelta(days=1), time.min)
            except OverflowError:
                return
            k = max(k + 1, -((start - midnight) // step))   # ceil((midnight-start)/step)
            yield []
            continue
        bad_days = 0
        # same trick one level down: skip to the next hour / minute when the
        # BYHOUR / BYMINUTE limit rejects the current one
        boundary = None
        if plan.limit_hour is not None and t.hour not in plan.limit_hour:
            boundary = t.replace(minute=0, second=0) + timedelta(hours=1)
        elif plan.freq in ("MINUTELY", "SECONDLY") and plan.limit_minute is not None \
                and t.minute not in plan.limit_minute:
            boundary = t.replace(second=0) + timedelta(minutes=1)
        if boundary is not None:
            k = max(k + 1, -((start - boundary) // step))
            yield []
            continue
        yield _subdaily_tick(plan, t)
        k += 1


def _subdaily_provably_empty(plan):
    """Cheap proofs that a sub-daily rule can never match (so it ends cleanly
    instead of burning the idle-tick cap and reporting LIMIT_REACHED).

    1. BYSETPOS names only positions beyond the largest possible set per tick.
    2. The tick's own field (hour for HOURLY, minute for MINUTELY, second for
       SECONDLY) steps by INTERVAL modulo 24/60/60 and never reaches a value
       the matching BYxxx filter allows (a gcd argument).
    """
    f, dt, n = plan.freq, plan.dt, plan.interval
    if plan.bysetpos:
        if f == "HOURLY":
            biggest = len(plan.minutes or [0]) * len(plan.seconds or [0])
        elif f == "MINUTELY":
            biggest = len(plan.seconds or [0])
        else:
            biggest = 1
        if all(abs(p) > biggest for p in plan.bysetpos):
            return True
    field = {"HOURLY": (dt.hour, 24, plan.limit_hour),
             "MINUTELY": (dt.minute, 60, plan.limit_minute),
             "SECONDLY": (dt.second, 60, plan.limit_second)}[f]
    value, modulus, allowed = field
    if allowed is not None:
        reachable = {(value + i * n) % modulus for i in range(modulus)}
        if not reachable & set(allowed):
            return True
    return False


def _subdaily_tick(plan, t):
    if plan.limit_hour is not None and t.hour not in plan.limit_hour:
        return []
    f = plan.freq
    if f == "HOURLY":
        minutes = plan.minutes or [t.minute]
        seconds = plan.seconds or [t.second]
        cands = [t.replace(minute=m, second=s) for m in minutes for s in seconds]
    elif f == "MINUTELY":
        if plan.limit_minute is not None and t.minute not in plan.limit_minute:
            return []
        seconds = plan.seconds or [t.second]
        cands = [t.replace(second=s) for s in seconds]
    else:
        if plan.limit_minute is not None and t.minute not in plan.limit_minute:
            return []
        if plan.limit_second is not None and t.second not in plan.limit_second:
            return []
        cands = [t]
    return _apply_setpos(sorted(set(cands)), plan.bysetpos)


def _cycle_periods(plan):
    """How many consecutive empty periods prove the rule is empty."""
    return {"YEARLY": calmath.CYCLE_YEARS, "MONTHLY": calmath.CYCLE_MONTHS,
            "WEEKLY": calmath.CYCLE_WEEKS, "DAILY": calmath.CYCLE_DAYS}.get(plan.freq, 0) + 2


def _local_stream(plan, floor, include_floor, skip_to=None):
    """Naive local candidates in increasing order, strictly after `floor`
    (or equal when include_floor).  Ends when the rule is provably exhausted.
    Raises LIMIT_REACHED for hopeless sub-daily filters."""
    subdaily = plan.freq in _SUB_STEP
    if plan.freq == "DAILY" and plan.bysetpos:
        # a day holds at most |BYHOUR| x |BYMINUTE| x |BYSECOND| candidates, so positions beyond that never exist
        if all(abs(p) > len(plan.hours) * len(plan.minutes) * len(plan.seconds) for p in plan.bysetpos):
            return
    periods = _subdaily(plan, skip_to) if subdaily else (p for p, _ in _day_periods(plan))
    idle_limit = MAX_IDLE_TICKS if subdaily else _cycle_periods(plan)
    idle = 0
    last = None
    try:
        for cands in periods:
            produced = False
            for c in cands:
                if c < floor or (c == floor and not include_floor):
                    continue
                if last is not None and c <= last:
                    continue
                last = c
                produced = True
                yield c
            idle = 0 if produced else idle + 1
            if idle > idle_limit:
                if subdaily:
                    raise RRuleError("LIMIT_REACHED",
                                     "no occurrence within %d ticks; the time filters may never match" % idle_limit,
                                     hint="check BYHOUR/BYMINUTE/BYSECOND against INTERVAL")
                return
    except RRuleError:
        raise
    except (OverflowError, ValueError):
        # ran off the end of year 9999 (datetime.max); the stream simply ends
        return


def is_empty(rule):
    """True when the rule can never produce an occurrence after DTSTART.

    Decided exactly by the 400-year argument for FREQ >= DAILY and for the day
    filters of sub-daily rules; time-of-day filters that never match are not
    proven (returns False).
    """
    if rule.dtstart is None:
        raise RRuleError("MISSING_DTSTART", "is_empty needs a DTSTART")
    plan = _Plan(rule)
    try:
        for _ in _local_stream(plan, plan.dt, False):
            return False
    except RRuleError:
        return False
    return True


def _to_output(naive, kind, zone):
    if kind == "date":
        return naive.date()
    if kind == "floating":
        return naive
    if kind == "utc":
        return naive.replace(tzinfo=timezone.utc)
    return resolve(naive, zone)


def _to_naive_local(value, kind, zone):
    """Inverse of _to_output for a window bound (never raises on odd input)."""
    try:
        if kind == "floating":
            return value
        if kind == "utc":
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.astimezone(zone).replace(tzinfo=None)
    except (OverflowError, ValueError):
        return datetime.min


def _until_ok(occ, until, kind):
    u = until.value
    if until.kind == "date":
        return (occ if kind == "date" else occ.date()) <= u.date()
    if until.kind == "floating":
        return occ <= u
    return occ <= u.replace(tzinfo=timezone.utc)


def expand(rule, *, limit=None, between=None, include_dtstart=True):
    """Lazily yield the rule's occurrences.

    kind of DTSTART decides the type: date -> datetime.date, floating -> naive
    datetime, utc / tz -> aware datetime.  `limit`: stop after that many.
    `between`: (start, end) inclusive bounds of the same type as the output.
    Unbounded rules are fine here (it is a generator); the CLI refuses them.
    """
    if rule.dtstart is None:
        raise RRuleError("MISSING_DTSTART", "expanding a rule needs a DTSTART",
                         hint="pass dtstart=... or put a DTSTART line before the RRULE")
    if limit is not None and limit <= 0:
        return
    plan = _Plan(rule)
    kind = rule.dtstart.kind
    zone = load_zone(rule.dtstart.tzid) if kind == "tz" else None
    seen = emitted = 0
    last_out = None

    # Sub-daily rules would otherwise walk every second/minute/hour up to the
    # window.  Skipping is only safe when no COUNT needs the earlier matches.
    skip_to = None
    if between is not None and plan.freq in _SUB_STEP and rule.count is None:
        try:
            skip_to = _to_naive_local(between[0], kind, zone) - timedelta(days=2)   # margin: DST shifts, gap policy
        except OverflowError:
            skip_to = None

    def stream():
        if include_dtstart:
            yield plan.dt
        yield from _local_stream(plan, plan.dt, not include_dtstart, skip_to)

    for naive in stream():
        try:
            occ = _to_output(naive, kind, zone)
        except OverflowError:
            return
        if last_out is not None and occ <= last_out:
            continue      # the gap policy can map two local times to one instant
        if rule.until is not None and not _until_ok(occ, rule.until, kind):
            return
        last_out = occ
        seen += 1                       # COUNT counts every occurrence, also before `between`
        if rule.count is not None and seen > rule.count:
            return
        if between is not None:
            if occ > between[1]:
                return
            if occ < between[0]:
                continue
        yield occ
        emitted += 1
        if limit is not None and emitted >= limit:
            return


DTSTART_NOTE = ("DTSTART does not match the rule; it is still the first "
                "occurrence (RFC 5545 3.8.5.3). Use no_dtstart / --no-dtstart to drop it.")


def dtstart_in_rule(rule):
    """True when DTSTART itself is one of the rule's own occurrences."""
    plan = _Plan(rule)
    try:
        first = next(_local_stream(plan, plan.dt, True), None)
    except RRuleError:
        return True            # cannot tell; do not claim a mismatch
    return first == plan.dt


def find_warnings(rule):
    """Non-fatal findings for a valid rule: list of (code, text)."""
    found = []
    if rule.dtstart is None:
        return found
    plan = _Plan(rule)
    if is_empty(rule):
        found.append(("EMPTY_RULE", "the rule never matches a date after DTSTART (checked over a full "
                                    "400-year calendar cycle)"))
    if not dtstart_in_rule(rule):
        found.append(("DTSTART_NOT_IN_RULE", DTSTART_NOTE))
    if rule.until is not None and next(expand(rule, limit=1), None) is None:
        found.append(("UNTIL_BEFORE_DTSTART", "UNTIL is before DTSTART, so the rule produces nothing"))
    return found
