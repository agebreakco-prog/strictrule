"""Parser: text -> Rule, with RFC 5545 syntax and semantic validation.

Two passes over each RRULE: (1) syntax - split into NAME=VALUE parts and
convert values, (2) semantics - ranges and the combination rules of RFC 5545
3.3.10.  Every error carries the line, column and offending token.
"""
import re
from datetime import date, datetime

from .errors import RRuleError
from .lexer import logical_lines
from .model import Rule, When, WEEKDAY_NAMES
from .tz import load_zone

FREQS = ("SECONDLY", "MINUTELY", "HOURLY", "DAILY", "WEEKLY", "MONTHLY", "YEARLY")
SUBDAILY = ("SECONDLY", "MINUTELY", "HOURLY")
MAX_LIST = 1000
MAX_DIGITS = 18

# name -> (field, low, high, signed, zero allowed)
INT_LISTS = {
    "BYSECOND": ("bysecond", 0, 60, False, True),
    "BYMINUTE": ("byminute", 0, 59, False, True),
    "BYHOUR": ("byhour", 0, 23, False, True),
    "BYMONTHDAY": ("bymonthday", -31, 31, True, False),
    "BYYEARDAY": ("byyearday", -366, 366, True, False),
    "BYWEEKNO": ("byweekno", -53, 53, True, False),
    "BYMONTH": ("bymonth", 1, 12, False, False),
    "BYSETPOS": ("bysetpos", -366, 366, True, False),
}
KNOWN_PARTS = {"FREQ", "UNTIL", "COUNT", "INTERVAL", "BYDAY", "WKST"} | set(INT_LISTS)
UNSUPPORTED_PARTS = {"RSCALE", "SKIP"}   # RFC 7529 non-Gregorian calendars
UNSUPPORTED_PROPS = {"EXDATE", "RDATE", "EXRULE"}

_UNSIGNED = re.compile(r"^[0-9]+$")
_SIGNED = re.compile(r"^[+-]?[0-9]+$")
_BYDAY = re.compile(r"^([+-]?[0-9]+)?([A-Za-z]{2})$")
_DATE = re.compile(r"^[0-9]{8}$")
_DATETIME = re.compile(r"^([0-9]{8})T([0-9]{6})(Z?)$")
_PROP = re.compile(r"^([A-Za-z][A-Za-z0-9-]*)([;:])")


class _Line:
    """Context for one logical line: knows how to build positioned errors."""

    def __init__(self, number, text, lenient):
        self.number, self.text, self.lenient = number, text, lenient

    def fail(self, code, column, message, token=None, hint=None):
        raise RRuleError(code, message, line=self.number, column=column,
                         source=self.text, token=token, hint=hint)


# ---------------------------------------------------------------- primitives
def _parse_int(ln, text, col, name, signed):
    shape = _SIGNED if signed else _UNSIGNED
    if not shape.match(text):
        ln.fail("BAD_INTEGER", col, "%s: %r is not a%s integer" % (name, text, " signed" if signed else "n unsigned"),
                token=text, hint="plain ASCII digits%s, no spaces, no decimals or exponents"
                % (" with an optional + or - sign" if signed else ""))
    if len(text.lstrip("+-").lstrip("0")) > MAX_DIGITS:
        ln.fail("INTEGER_TOO_LARGE", col, "%s: %r has more than %d digits" % (name, text, MAX_DIGITS),
                token=text, hint="values this large are never meaningful in a rule")
    return int(text)


def _parse_weekday_token(ln, text, col, name):
    """'MO' -> 0 ... 'SU' -> 6.  Lowercase only in lenient mode."""
    if text.upper() in WEEKDAY_NAMES:
        if text != text.upper() and not ln.lenient:
            ln.fail("LOWERCASE", col, "%s: %r must be uppercase" % (name, text), token=text,
                    hint="use %s, or parse with lenient=True" % text.upper())
        return WEEKDAY_NAMES.index(text.upper())
    ln.fail("BAD_WEEKDAY", col, "%s: %r is not a weekday" % (name, text), token=text,
            hint="use one of MO TU WE TH FR SA SU")


def _parse_when(ln, text, col, name, *, allow_date=True):
    """DATE or DATE-TIME value -> (When-kind, naive datetime)."""
    if _DATE.match(text):
        try:
            value = datetime(int(text[:4]), int(text[4:6]), int(text[6:8]))
        except ValueError:
            ln.fail("BAD_DATE", col, "%s: %r is not a real calendar date" % (name, text), token=text,
                    hint="format YYYYMMDD; check month 01-12 and the days of that month")
        return "date", value
    m = _DATETIME.match(text)
    if not m:
        ln.fail("BAD_DATETIME", col, "%s: %r is not YYYYMMDD or YYYYMMDDTHHMMSS[Z]" % (name, text),
                token=text, hint="example: 20261218T090000Z")
    d, t, z = m.groups()
    try:
        value = datetime(int(d[:4]), int(d[4:6]), int(d[6:8]), int(t[:2]), int(t[2:4]), int(t[4:6]))
    except ValueError:
        ln.fail("BAD_DATETIME", col, "%s: %r is not a real date-time" % (name, text), token=text,
                hint="hour 00-23, minute 00-59, second 00-59 (leap second 60 is not supported)")
    return ("utc" if z else "floating"), value


def _enum_case(ln, text, col, name):
    if text != text.upper():
        if not ln.lenient:
            ln.fail("LOWERCASE", col, "%s: %r must be uppercase" % (name, text), token=text,
                    hint="use %s, or parse with lenient=True" % text.upper())
        return text.upper()
    return text


# ------------------------------------------------------------- RRULE parsing
def _split_parts(ln, body, base):
    """Yield (name, value, name_col, value_col) for each ';' separated part."""
    if body == "":
        ln.fail("EMPTY_VALUE", base, "RRULE has no parts", hint="example: FREQ=DAILY;COUNT=3")
    pieces = body.split(";")
    pos = 0
    for index, piece in enumerate(pieces):
        col = base + pos
        pos += len(piece) + 1
        if piece == "":
            if index == len(pieces) - 1 and not ln.lenient:
                ln.fail("TRAILING_SEMICOLON", col - 1, "rule ends with ';'", token=";",
                        hint="remove the trailing semicolon, or parse with lenient=True")
            if index == len(pieces) - 1:
                continue
            ln.fail("EMPTY_PART", col, "empty rule part (two ';' in a row)", token=";;",
                    hint="remove the extra semicolon")
        if " " in piece:
            ln.fail("WHITESPACE", col + piece.index(" "), "whitespace inside part %r" % piece,
                    token=piece, hint="RFC 5545 rules contain no spaces")
        if "=" not in piece:
            ln.fail("BAD_PART", col, "part %r has no '='" % piece, token=piece,
                    hint="every part looks like NAME=VALUE")
        name, _, value = piece.partition("=")
        if name == "":
            ln.fail("BAD_PART", col, "part %r has no name" % piece, token=piece, hint="NAME=VALUE")
        yield name, value, col, col + len(name) + 1


def _parse_by_list(ln, name, value, vcol):
    field, lo, hi, signed, zero_ok = INT_LISTS[name]
    items = value.split(",")
    if len(items) > MAX_LIST:
        ln.fail("TOO_MANY_VALUES", vcol, "%s has %d values; the limit is %d" % (name, len(items), MAX_LIST),
                token=name)
    out, col = [], vcol
    for item in items:
        if item == "":
            ln.fail("EMPTY_VALUE", col, "%s has an empty list item" % name, token=value,
                    hint="remove the stray comma")
        out.append((_parse_int(ln, item, col, name, signed), col))
        col += len(item) + 1
    return out


def _parse_byday(ln, value, vcol):
    items = value.split(",")
    if len(items) > MAX_LIST:
        ln.fail("TOO_MANY_VALUES", vcol, "BYDAY has %d values; the limit is %d" % (len(items), MAX_LIST),
                token="BYDAY")
    out, col = [], vcol
    for item in items:
        if item == "":
            ln.fail("EMPTY_VALUE", col, "BYDAY has an empty list item", token=value,
                    hint="remove the stray comma")
        m = _BYDAY.match(item)
        if not m:
            ln.fail("BAD_WEEKDAY", col, "BYDAY: %r is not [ordinal]weekday like MO or -1FR" % item,
                    token=item, hint="weekday is one of MO TU WE TH FR SA SU")
        ordtext, dayname = m.groups()
        wd = _parse_weekday_token(ln, dayname, col + len(ordtext or ""), "BYDAY")
        ordinal = 0
        if ordtext is not None:
            ordinal = _parse_int(ln, ordtext, col, "BYDAY", True)
            if ordinal == 0:
                ln.fail("OUT_OF_RANGE", col, "BYDAY: ordinal 0 in %r is not allowed" % item, token=item,
                        hint="write MO for every Monday, 1MO for the first")
        out.append(((ordinal, wd), col))
        col += len(item) + 1
    return out


def parse_rrule_body(body, ln, base, dtstart):
    """Parse the text after 'RRULE:'.  `base` is the column of its first char."""
    seen, cols = {}, {}
    for name, value, ncol, vcol in _split_parts(ln, body, base):
        shown = name
        if name != name.upper():
            if not ln.lenient:
                ln.fail("LOWERCASE", ncol, "rule part name %r must be uppercase" % name, token=name,
                        hint="use %s, or parse with lenient=True" % name.upper())
            name = name.upper()
        if name in UNSUPPORTED_PARTS:
            ln.fail("UNSUPPORTED_PART", ncol, "%s (RFC 7529 non-Gregorian calendars) is not supported" % name,
                    token=shown, hint="strictrule implements RFC 5545 only")
        if name not in KNOWN_PARTS:
            ln.fail("UNKNOWN_PART", ncol, "unknown rule part %r" % shown, token=shown,
                    hint="RFC 5545 parts: FREQ UNTIL COUNT INTERVAL BYSECOND BYMINUTE BYHOUR BYDAY "
                         "BYMONTHDAY BYYEARDAY BYWEEKNO BYMONTH BYSETPOS WKST")
        if name in seen:
            ln.fail("DUPLICATE_PART", ncol, "%s given more than once" % name, token=shown,
                    hint="each part may appear once")
        if value == "":
            ln.fail("EMPTY_VALUE", vcol, "%s has no value" % name, token=shown)
        seen[name] = (value, ncol, vcol)
        cols[name] = ncol

    # ---- pass 1: convert values (syntax errors) ----------------------------
    fields, items = {}, {}
    if "FREQ" in seen:
        value, _, vcol = seen["FREQ"]
        v = _enum_case(ln, value, vcol, "FREQ")
        if v not in FREQS:
            ln.fail("BAD_FREQ", vcol, "FREQ=%s is not a valid frequency" % value, token=value,
                    hint="one of " + ", ".join(FREQS))
        fields["freq"] = v
    for name in ("COUNT", "INTERVAL"):
        if name in seen:
            value, _, vcol = seen[name]
            fields[name.lower()] = _parse_int(ln, value, vcol, name, False)
    until_kind = None
    if "UNTIL" in seen:
        value, _, vcol = seen["UNTIL"]
        until_kind, v = _parse_when(ln, value, vcol, "UNTIL")
        fields["until"] = When(v, until_kind)
    if "WKST" in seen:
        value, _, vcol = seen["WKST"]
        fields["wkst"] = _parse_weekday_token(ln, value, vcol, "WKST")
    for name, (field, lo, hi, signed, zero_ok) in INT_LISTS.items():
        if name in seen:
            items[name] = _parse_by_list(ln, name, seen[name][0], seen[name][2])
    if "BYDAY" in seen:
        items["BYDAY"] = _parse_byday(ln, seen["BYDAY"][0], seen["BYDAY"][2])

    # ---- pass 2: semantics (RFC 5545 3.3.10) -------------------------------
    if "freq" not in fields:
        ln.fail("MISSING_FREQ", base, "FREQ is required", token=body,
                hint="start with FREQ=DAILY (or another frequency)")
    freq = fields["freq"]
    if "COUNT" in seen and "UNTIL" in seen:
        ln.fail("COUNT_AND_UNTIL", cols["UNTIL"] if cols["UNTIL"] > cols["COUNT"] else cols["COUNT"],
                "COUNT and UNTIL must not both appear", token="UNTIL",
                hint="keep one of them (RFC 5545 3.3.10)")
    if fields.get("count", 1) < 1:
        ln.fail("OUT_OF_RANGE", seen["COUNT"][2], "COUNT must be at least 1", token=seen["COUNT"][0])
    if fields.get("interval", 1) < 1:
        ln.fail("OUT_OF_RANGE", seen["INTERVAL"][2], "INTERVAL must be at least 1",
                token=seen["INTERVAL"][0])
    for name, (field, lo, hi, signed, zero_ok) in INT_LISTS.items():
        if name not in items:
            continue
        for value, col in items[name]:
            if name == "BYSECOND" and value == 60:
                ln.fail("UNSUPPORTED_LEAP_SECOND", col,
                        "BYSECOND=60 (leap second) cannot be represented by Python datetimes",
                        token="60", hint="use 0-59")
            if value < lo or value > hi or (value == 0 and not zero_ok):
                span = "%d to %d%s" % (lo, hi, "" if zero_ok else ", not 0") if signed else "%d to %d" % (lo, hi)
                if signed:
                    span = "+-1 to +-%d (0 is invalid)" % hi
                ln.fail("OUT_OF_RANGE", col, "%s value %d is outside %s" % (name, value, span),
                        token=str(value), hint="RFC 5545 3.3.10 allows " + span)
        fields[field] = tuple(sorted({v for v, _ in items[name]}))
    if "BYDAY" in items:
        for (ordinal, wd), col in items["BYDAY"]:
            if ordinal and freq not in ("MONTHLY", "YEARLY"):
                ln.fail("BYDAY_ORDINAL_NOT_ALLOWED", col,
                        "BYDAY ordinal in %d%s needs FREQ=MONTHLY or YEARLY, not %s"
                        % (ordinal, WEEKDAY_NAMES[wd], freq), token="%d%s" % (ordinal, WEEKDAY_NAMES[wd]),
                        hint="did you mean FREQ=MONTHLY?")
            if ordinal and freq == "YEARLY" and "BYWEEKNO" in seen:
                ln.fail("BYDAY_ORDINAL_WITH_BYWEEKNO", col,
                        "BYDAY ordinal not allowed with FREQ=YEARLY and BYWEEKNO", token=str(ordinal),
                        hint="drop the ordinal or drop BYWEEKNO")
            limit = 53 if freq == "YEARLY" else 5
            if abs(ordinal) > limit:
                ln.fail("OUT_OF_RANGE", col, "BYDAY ordinal %d is outside +-%d for FREQ=%s"
                        % (ordinal, limit, freq), token=str(ordinal), hint="+-1 to +-%d" % limit)
        fields["byday"] = tuple(sorted({d for d, _ in items["BYDAY"]}, key=lambda d: (d[1], d[0])))
    if "BYMONTHDAY" in seen and freq == "WEEKLY":
        ln.fail("BY_PART_NOT_ALLOWED", cols["BYMONTHDAY"], "BYMONTHDAY is not allowed with FREQ=WEEKLY",
                token="BYMONTHDAY", hint="use BYDAY, or FREQ=MONTHLY")
    if "BYYEARDAY" in seen and freq in ("DAILY", "WEEKLY", "MONTHLY"):
        ln.fail("BY_PART_NOT_ALLOWED", cols["BYYEARDAY"], "BYYEARDAY is not allowed with FREQ=%s" % freq,
                token="BYYEARDAY", hint="BYYEARDAY needs FREQ=YEARLY (or a sub-daily FREQ as a limit)")
    if "BYWEEKNO" in seen and freq != "YEARLY":
        ln.fail("BY_PART_NOT_ALLOWED", cols["BYWEEKNO"], "BYWEEKNO is only allowed with FREQ=YEARLY",
                token="BYWEEKNO", hint="did you mean FREQ=YEARLY?")
    if "BYSETPOS" in seen and not any(p in seen for p in
                                      ("BYSECOND", "BYMINUTE", "BYHOUR", "BYDAY", "BYMONTHDAY",
                                       "BYYEARDAY", "BYWEEKNO", "BYMONTH")):
        ln.fail("BYSETPOS_ALONE", cols["BYSETPOS"], "BYSETPOS needs at least one other BYxxx part",
                token="BYSETPOS", hint="e.g. BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1")
    fields.setdefault("interval", 1)

    # ---- DTSTART interplay ---------------------------------------------------
    if dtstart is not None and dtstart.kind == "date":
        for name in ("BYSECOND", "BYMINUTE", "BYHOUR"):
            if name in seen:
                ln.fail("DATE_WITH_TIME", cols[name], "%s cannot be used with a DATE-only DTSTART" % name,
                        token=name, hint="give DTSTART a time of day")
        if freq in SUBDAILY:
            ln.fail("DATE_WITH_TIME", cols["FREQ"], "FREQ=%s needs a DTSTART with a time of day" % freq,
                    token=freq, hint="use DTSTART:20261218T090000")
    if dtstart is not None and "until" in fields:
        want = {"date": "date", "floating": "floating", "utc": "utc", "tz": "utc"}[dtstart.kind]
        if until_kind != want:
            ln.fail("UNTIL_TYPE_MISMATCH", seen["UNTIL"][2],
                    "UNTIL is a %s value but DTSTART is %s; RFC 5545 3.3.10 requires %s"
                    % (until_kind, dtstart.kind, _until_need(want)), token=seen["UNTIL"][0],
                    hint="write UNTIL as " + _until_need(want))
    return Rule(dtstart=dtstart, **fields)


def _until_need(kind):
    return {"date": "a DATE (YYYYMMDD)", "floating": "a local date-time without Z",
            "utc": "a UTC date-time ending in Z"}[kind]


# ------------------------------------------------------------ DTSTART parsing
def parse_dtstart_line(text, ln):
    """Parse 'DTSTART[;params]:value' (the whole logical line)."""
    colon = text.find(":")
    if colon < 0:
        ln.fail("BAD_PROPERTY", len(text) + 1, "DTSTART line has no ':'", token=text,
                hint="example: DTSTART:20261218T090000Z")
    head, value = text[:colon], text[colon + 1:]
    vcol = colon + 2
    params, pos = {}, len("DTSTART") + 1
    for piece in head.split(";")[1:]:
        col = pos + 1
        pos += len(piece) + 1
        name, eq, pvalue = piece.partition("=")
        key = name.upper()
        if not eq or key not in ("TZID", "VALUE") or key in params:
            ln.fail("BAD_PARAM", col, "unsupported or repeated DTSTART parameter %r" % piece, token=piece,
                    hint="only TZID=<IANA zone> and VALUE=DATE are supported, each once")
        params[key] = (pvalue, col + len(name) + 1)
    if value == "":
        ln.fail("EMPTY_VALUE", vcol, "DTSTART has no value", token="DTSTART")
    vtype = None
    if "VALUE" in params:
        vtype = params["VALUE"][0].upper()
        if vtype not in ("DATE", "DATE-TIME"):
            ln.fail("BAD_PARAM", params["VALUE"][1], "VALUE=%s is not DATE or DATE-TIME" % params["VALUE"][0],
                    token=params["VALUE"][0])
    kind, naive = _parse_when(ln, value, vcol, "DTSTART")
    if vtype == "DATE" and kind != "date":
        ln.fail("BAD_DATE", vcol, "VALUE=DATE needs YYYYMMDD, got %r" % value, token=value)
    if vtype != "DATE" and kind == "date":
        ln.fail("BAD_DATETIME", vcol, "DTSTART %r is a bare date" % value, token=value,
                hint="add VALUE=DATE (DTSTART;VALUE=DATE:%s) or a time of day" % value)
    tzid = None
    if "TZID" in params:
        tzid, tcol = params["TZID"]
        if kind != "floating":
            ln.fail("BAD_PARAM", tcol, "TZID cannot be combined with a %s value" % (
                "DATE" if kind == "date" else "UTC (Z)"), token=tzid,
                hint="drop TZID, or drop the Z / use a date-time")
        load_zone(tzid, line=ln.number, column=tcol, source=ln.text)
        kind = "tz"
    return When(naive, kind, tzid)


def coerce_dtstart(value, lenient=False):
    """Accept a When, or text like '20261218T090000Z' / 'TZID=Europe/Paris:20261218T090000'."""
    if value is None or isinstance(value, When):
        return value
    text = value.strip() if isinstance(value, str) else value
    if not isinstance(text, str):
        raise TypeError("dtstart must be a When or text")
    if text.upper().startswith("DTSTART"):
        line = text
    elif text.upper().startswith(("TZID=", "VALUE=")):
        line = "DTSTART;" + text
    else:
        line = "DTSTART:" + text
    lines = logical_lines(line)
    return parse_dtstart_line(lines[0], _Line(1, lines[0], lenient))


# ---------------------------------------------------------------- public API
def parse(text, *, dtstart=None, lenient=False):
    """Parse a rule block or bare rule into a Rule.

    Accepts: 'FREQ=...' (bare), 'RRULE:FREQ=...', and a block of
    'DTSTART...' + 'RRULE:...' lines (folded lines allowed).  `dtstart` may
    supply the start when the text has none.  `lenient=True` accepts lowercase
    and a trailing ';'; everything else stays an error.
    """
    lines = logical_lines(text)
    given = coerce_dtstart(dtstart, lenient)
    dt_line, rule_line, rule_no = None, None, None
    for number, line in enumerate(lines, 1):
        m = _PROP.match(line)
        name = m.group(1).upper() if m else None
        if name == "DTSTART":
            if dt_line is not None or given is not None:
                raise RRuleError("DUPLICATE_PROPERTY", "DTSTART given twice", line=number, column=1,
                                 source=line, token="DTSTART")
            dt_line = (number, line)
        elif name == "RRULE" and m.group(2) == ":":
            if rule_line is not None:
                raise RRuleError("DUPLICATE_PROPERTY", "more than one RRULE (RFC 5545 deprecates this)",
                                 line=number, column=1, source=line, token="RRULE")
            rule_line, rule_no = line[m.end():], number
            rule_base = m.end() + 1
            rule_src = line
        elif name in UNSUPPORTED_PROPS:
            raise RRuleError("UNSUPPORTED_PROPERTY", "%s is not supported" % name, line=number, column=1,
                             source=line, token=name,
                             hint="strictrule expands one RRULE (+ DTSTART); EXDATE/RDATE are out of scope")
        elif len(lines) == 1:      # a bare rule body such as FREQ=DAILY;COUNT=3
            rule_line, rule_no, rule_base, rule_src = line, number, 1, line
        else:
            raise RRuleError("BAD_PROPERTY", "line %d is not a DTSTART or RRULE property" % number,
                             line=number, column=1, source=line, token=line[:20],
                             hint="only DTSTART and RRULE lines are read")
    if rule_line is None:
        raise RRuleError("MISSING_RRULE", "no RRULE found", hint="add a line like RRULE:FREQ=DAILY")
    start = given
    if dt_line is not None:
        start = parse_dtstart_line(dt_line[1], _Line(dt_line[0], dt_line[1], lenient))
    return parse_rrule_body(rule_line, _Line(rule_no, rule_src, lenient), rule_base, start)
