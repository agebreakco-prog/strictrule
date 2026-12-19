"""Layer 2: the rejection table.  Every row is hand-written: input, error code, position.

The marker character below (BAR) sits right before the token the error must
point at; it is removed before parsing, and its position gives the expected
line and column.  So expected columns come from reading the input, never from
running the parser.
"""
import unittest

from strictrule import CODES, RRuleError, parse

BAR = "¦"      # broken bar, only used inside this file
D = "FREQ=DAILY"
DT = "DTSTART:20261218T090000Z\nRRULE:"
DTZ = "DTSTART;TZID=Europe/Paris:20261218T090000\nRRULE:"
DTF = "DTSTART:20261218T090000\nRRULE:"
DTD = "DTSTART;VALUE=DATE:20261218\nRRULE:"

ROWS = [
    # ---- syntax: shape of parts ------------------------------------------------
    (BAR + "FREQ", "BAD_PART"),
    (BAR + "DAILY", "BAD_PART"),
    (D + ";" + BAR + "COUNT", "BAD_PART"),
    (BAR + "=DAILY", "BAD_PART"),
    ("FREQ=" + BAR, "EMPTY_VALUE"),
    ("FREQ=" + BAR + "=DAILY", "BAD_FREQ"),
    (D + ";" + BAR + ";COUNT=2", "EMPTY_PART"),
    (D + ";COUNT=2;" + BAR + ";", "EMPTY_PART"),
    (D + BAR + ";", "TRAILING_SEMICOLON"),
    (D + ";COUNT=2" + BAR + ";", "TRAILING_SEMICOLON"),
    (BAR + "freq=DAILY", "LOWERCASE"),
    ("FREQ=" + BAR + "daily", "LOWERCASE"),
    ("FREQ=" + BAR + "Daily", "LOWERCASE"),
    (D + ";" + BAR + "count=1", "LOWERCASE"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "mo", "LOWERCASE"),
    ("FREQ=WEEKLY;BYDAY=MO," + BAR + "tu", "LOWERCASE"),
    ("FREQ=WEEKLY;WKST=" + BAR + "su", "LOWERCASE"),
    (D + ";" + BAR + "FOO=1", "UNKNOWN_PART"),
    (D + ";" + BAR + "X-NAME=1", "UNKNOWN_PART"),
    (D + ";" + BAR + "BYEASTER=1", "UNKNOWN_PART"),
    (D + ";" + BAR + "COUNTS=1", "UNKNOWN_PART"),
    (D + ";" + BAR + "RSCALE=GREGORIAN", "UNSUPPORTED_PART"),
    (D + ";" + BAR + "SKIP=OMIT", "UNSUPPORTED_PART"),
    (D + ";COUNT=1;" + BAR + "COUNT=2", "DUPLICATE_PART"),
    (D + ";" + BAR + "FREQ=WEEKLY", "DUPLICATE_PART"),
    (D + ";INTERVAL=2;BYHOUR=1;" + BAR + "INTERVAL=3", "DUPLICATE_PART"),
    (D + ";" + BAR + " COUNT=2", "WHITESPACE"),
    ("FREQ=" + BAR + " DAILY", "WHITESPACE"),
    ("FREQ" + BAR + " = DAILY", "WHITESPACE"),
    (D + ";COUNT=" + BAR + " 2", "WHITESPACE"),
    (D + BAR + " ", "WHITESPACE"),
    (BAR + " FREQ=DAILY", "WHITESPACE"),
    ("RRULE:" + BAR, "EMPTY_VALUE"),
    (D + ";COUNT=" + BAR, "EMPTY_VALUE"),
    (D + ";INTERVAL=" + BAR, "EMPTY_VALUE"),
    (D + ";UNTIL=" + BAR, "EMPTY_VALUE"),
    ("FREQ=WEEKLY;BYDAY=" + BAR, "EMPTY_VALUE"),
    ("FREQ=WEEKLY;WKST=" + BAR, "EMPTY_VALUE"),
    ("FREQ=WEEKLY;BYDAY=MO," + BAR, "EMPTY_VALUE"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + ",MO", "EMPTY_VALUE"),
    ("FREQ=WEEKLY;BYDAY=MO," + BAR + ",TU", "EMPTY_VALUE"),
    ("FREQ=MONTHLY;BYMONTHDAY=1," + BAR + ",3", "EMPTY_VALUE"),
    ("FREQ=MONTHLY;BYMONTHDAY=1," + BAR, "EMPTY_VALUE"),
    ("FREQ=YEARLY;BYMONTH=" + BAR + ",1", "EMPTY_VALUE"),
    ("FREQ=DAILY;BYHOUR=1," + BAR, "EMPTY_VALUE"),
    # ---- syntax: integers ---------------------------------------------------------
    (D + ";COUNT=" + BAR + "+3", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "-1", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "1.5", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "1e3", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "0x10", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "abc", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "1_0", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "1,2", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "--1", "BAD_INTEGER"),
    (D + ";INTERVAL=" + BAR + "+1", "BAD_INTEGER"),
    (D + ";INTERVAL=" + BAR + "-2", "BAD_INTEGER"),
    (D + ";INTERVAL=" + BAR + "two", "BAD_INTEGER"),
    (D + ";BYHOUR=" + BAR + "+9", "BAD_INTEGER"),
    (D + ";BYHOUR=" + BAR + "-1", "BAD_INTEGER"),
    (D + ";BYMINUTE=" + BAR + "1.0", "BAD_INTEGER"),
    (D + ";BYSECOND=" + BAR + "x", "BAD_INTEGER"),
    ("FREQ=YEARLY;BYMONTH=" + BAR + "+1", "BAD_INTEGER"),
    ("FREQ=YEARLY;BYMONTH=1," + BAR + "Jan", "BAD_INTEGER"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "1.5", "BAD_INTEGER"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "--1", "BAD_INTEGER"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "+", "BAD_INTEGER"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "-", "BAD_INTEGER"),
    ("FREQ=MONTHLY;BYMONTHDAY=1," + BAR + "x", "BAD_INTEGER"),
    ("FREQ=YEARLY;BYYEARDAY=" + BAR + "1e2", "BAD_INTEGER"),
    ("FREQ=YEARLY;BYWEEKNO=" + BAR + "one", "BAD_INTEGER"),
    ("FREQ=MONTHLY;BYDAY=MO;BYSETPOS=" + BAR + "last", "BAD_INTEGER"),
    (D + ";COUNT=" + BAR + "99999999999999999999999", "INTEGER_TOO_LARGE"),
    (D + ";INTERVAL=" + BAR + "1000000000000000000000", "INTEGER_TOO_LARGE"),
    (D + ";BYHOUR=" + BAR + "9999999999999999999", "INTEGER_TOO_LARGE"),
    ("FREQ=MONTHLY;BYDAY=" + BAR + "99999999999999999999MO", "INTEGER_TOO_LARGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "-99999999999999999999", "INTEGER_TOO_LARGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + ",".join(["1"] * 1001),
     "TOO_MANY_VALUES"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + ",".join(["MO"] * 1001), "TOO_MANY_VALUES"),
    # ---- syntax: enumerations -----------------------------------------------------
    ("FREQ=" + BAR + "DAILYY", "BAD_FREQ"),
    ("FREQ=" + BAR + "YEARLY2", "BAD_FREQ"),
    ("FREQ=" + BAR + "DAILY,WEEKLY", "BAD_FREQ"),
    ("FREQ=" + BAR + "NEVER", "BAD_FREQ"),
    ("FREQ=" + BAR + "ANNUALLY", "BAD_FREQ"),
    ("FREQ=" + BAR + "DAY", "BAD_FREQ"),
    ("FREQ=" + BAR + "1", "BAD_FREQ"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "XX", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "MOO", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "M", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "1", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "MONDAY", "BAD_WEEKDAY"),
    ("FREQ=MONTHLY;BYDAY=1" + BAR + "XX", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;BYDAY=MO," + BAR + "FOO", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;BYDAY=" + BAR + "M1", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;WKST=" + BAR + "XX", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;WKST=" + BAR + "1MO", "BAD_WEEKDAY"),
    ("FREQ=WEEKLY;WKST=" + BAR + "MO,TU", "BAD_WEEKDAY"),
    # ---- syntax: dates --------------------------------------------------------------
    (D + ";UNTIL=" + BAR + "20261332", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20260230", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20260431", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20250229", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "00000101", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20261301", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20260001", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20260100", "BAD_DATE"),
    (D + ";UNTIL=" + BAR + "20261218T250000Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T096000Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T090060Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T240000Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T0900Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "2026-12-18", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218t090000Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T090000ZZ", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T090000+0100", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "202612", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261232T000000Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20260230T000000Z", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "tomorrow", "BAD_DATETIME"),
    (D + ";UNTIL=" + BAR + "20261218T", "BAD_DATETIME"),
    # ---- semantic: FREQ / COUNT / INTERVAL / ranges -----------------------------------
    (BAR + "COUNT=2", "MISSING_FREQ"),
    (BAR + "INTERVAL=2;COUNT=3", "MISSING_FREQ"),
    (BAR + "BYDAY=MO", "MISSING_FREQ"),
    (D + ";COUNT=2;" + BAR + "UNTIL=20261231T000000Z", "COUNT_AND_UNTIL"),
    (D + ";UNTIL=20261231T000000Z;" + BAR + "COUNT=2", "COUNT_AND_UNTIL"),
    (D + ";UNTIL=20261231;INTERVAL=2;" + BAR + "COUNT=2", "COUNT_AND_UNTIL"),
    (D + ";COUNT=" + BAR + "0", "OUT_OF_RANGE"),
    (D + ";COUNT=" + BAR + "000", "OUT_OF_RANGE"),
    (D + ";INTERVAL=" + BAR + "0", "OUT_OF_RANGE"),
    (D + ";BYSECOND=" + BAR + "60", "UNSUPPORTED_LEAP_SECOND"),
    (D + ";BYSECOND=1," + BAR + "60", "UNSUPPORTED_LEAP_SECOND"),
    (D + ";BYSECOND=" + BAR + "61", "OUT_OF_RANGE"),
    (D + ";BYMINUTE=" + BAR + "60", "OUT_OF_RANGE"),
    (D + ";BYMINUTE=0," + BAR + "99", "OUT_OF_RANGE"),
    (D + ";BYHOUR=" + BAR + "24", "OUT_OF_RANGE"),
    (D + ";BYHOUR=1,2," + BAR + "25", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "0", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "32", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "-32", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=1," + BAR + "0", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYMONTHDAY=" + BAR + "+0", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYYEARDAY=" + BAR + "0", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYYEARDAY=" + BAR + "367", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYYEARDAY=" + BAR + "-367", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYYEARDAY=1," + BAR + "400", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYWEEKNO=" + BAR + "0", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYWEEKNO=" + BAR + "54", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYWEEKNO=" + BAR + "-54", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYMONTH=" + BAR + "0", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYMONTH=" + BAR + "13", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYMONTH=1," + BAR + "13", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYMONTH=1;BYSETPOS=" + BAR + "0", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYMONTH=1;BYSETPOS=" + BAR + "367", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYMONTH=1;BYSETPOS=" + BAR + "-367", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYDAY=" + BAR + "0MO", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYDAY=" + BAR + "+0MO", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYDAY=" + BAR + "-0MO", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYDAY=" + BAR + "6MO", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYDAY=" + BAR + "-6MO", "OUT_OF_RANGE"),
    ("FREQ=MONTHLY;BYDAY=MO," + BAR + "100TU", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYDAY=" + BAR + "54MO", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYDAY=" + BAR + "-54MO", "OUT_OF_RANGE"),
    ("FREQ=YEARLY;BYDAY=" + BAR + "0SU", "OUT_OF_RANGE"),
    # ---- semantic: combinations (RFC 5545 3.3.10) ------------------------------------------
    ("FREQ=WEEKLY;BYDAY=" + BAR + "1MO", "BYDAY_ORDINAL_NOT_ALLOWED"),
    ("FREQ=DAILY;BYDAY=" + BAR + "-1FR", "BYDAY_ORDINAL_NOT_ALLOWED"),
    ("FREQ=HOURLY;BYDAY=" + BAR + "2TU", "BYDAY_ORDINAL_NOT_ALLOWED"),
    ("FREQ=MINUTELY;BYDAY=" + BAR + "+1MO", "BYDAY_ORDINAL_NOT_ALLOWED"),
    ("FREQ=SECONDLY;BYDAY=MO," + BAR + "1TU", "BYDAY_ORDINAL_NOT_ALLOWED"),
    ("FREQ=YEARLY;BYWEEKNO=20;BYDAY=" + BAR + "1MO", "BYDAY_ORDINAL_WITH_BYWEEKNO"),
    ("FREQ=YEARLY;BYDAY=" + BAR + "-1MO;BYWEEKNO=20", "BYDAY_ORDINAL_WITH_BYWEEKNO"),
    ("FREQ=WEEKLY;" + BAR + "BYMONTHDAY=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=DAILY;" + BAR + "BYYEARDAY=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=WEEKLY;" + BAR + "BYYEARDAY=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=MONTHLY;" + BAR + "BYYEARDAY=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=MONTHLY;" + BAR + "BYWEEKNO=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=DAILY;" + BAR + "BYWEEKNO=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=WEEKLY;" + BAR + "BYWEEKNO=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=HOURLY;" + BAR + "BYWEEKNO=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=SECONDLY;" + BAR + "BYWEEKNO=1", "BY_PART_NOT_ALLOWED"),
    ("FREQ=MONTHLY;" + BAR + "BYSETPOS=1", "BYSETPOS_ALONE"),
    ("FREQ=DAILY;COUNT=2;" + BAR + "BYSETPOS=-1", "BYSETPOS_ALONE"),
    ("FREQ=YEARLY;INTERVAL=2;" + BAR + "BYSETPOS=1", "BYSETPOS_ALONE"),
    ("FREQ=WEEKLY;WKST=SU;" + BAR + "BYSETPOS=1", "BYSETPOS_ALONE"),
    # ---- DTSTART / UNTIL interplay -------------------------------------------------------------
    (DT + D + ";UNTIL=" + BAR + "20261231", "UNTIL_TYPE_MISMATCH"),
    (DT + D + ";UNTIL=" + BAR + "20261231T000000", "UNTIL_TYPE_MISMATCH"),
    (DTZ + D + ";UNTIL=" + BAR + "20261231T000000", "UNTIL_TYPE_MISMATCH"),
    (DTZ + D + ";UNTIL=" + BAR + "20261231", "UNTIL_TYPE_MISMATCH"),
    (DTF + D + ";UNTIL=" + BAR + "20261231T000000Z", "UNTIL_TYPE_MISMATCH"),
    (DTF + D + ";UNTIL=" + BAR + "20261231", "UNTIL_TYPE_MISMATCH"),
    (DTD + D + ";UNTIL=" + BAR + "20261231T000000Z", "UNTIL_TYPE_MISMATCH"),
    (DTD + D + ";UNTIL=" + BAR + "20261231T000000", "UNTIL_TYPE_MISMATCH"),
    (DTD + D + ";" + BAR + "BYHOUR=9", "DATE_WITH_TIME"),
    (DTD + D + ";" + BAR + "BYMINUTE=1", "DATE_WITH_TIME"),
    (DTD + D + ";" + BAR + "BYSECOND=1", "DATE_WITH_TIME"),
    (DTD + BAR + "FREQ=HOURLY", "DATE_WITH_TIME"),
    (DTD + BAR + "FREQ=MINUTELY", "DATE_WITH_TIME"),
    (DTD + BAR + "FREQ=SECONDLY", "DATE_WITH_TIME"),
    # ---- DTSTART line itself ------------------------------------------------------------------------
    ("DTSTART;TZID=" + BAR + "Mars/Olympus:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "../../etc/passwd:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "/etc/passwd:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "Europe/../Asia/Tokyo:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "Europe:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "Europe/Paris/:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + ":20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "Europe\\Paris:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "\"Europe/Paris\":20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "Not_A_Zone:20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "A" * 70 + ":20261218T090000\nRRULE:" + D, "BAD_TZID"),
    ("DTSTART;TZID=" + BAR + "Europe/Paris:20261218T090000Z\nRRULE:" + D, "BAD_PARAM"),
    ("DTSTART;TZID=Europe/Paris;" + BAR + "TZID=Asia/Tokyo:20261218T090000\nRRULE:" + D, "BAD_PARAM"),
    ("DTSTART;" + BAR + "FOO=1:20261218T090000\nRRULE:" + D, "BAD_PARAM"),
    ("DTSTART;" + BAR + "TZID:20261218T090000\nRRULE:" + D, "BAD_PARAM"),
    ("DTSTART;VALUE=" + BAR + "TEXT:20261218T090000\nRRULE:" + D, "BAD_PARAM"),
    ("DTSTART;TZID=" + BAR + "Europe/Paris;VALUE=DATE:20261218\nRRULE:" + D, "BAD_PARAM"),
    ("DTSTART;VALUE=DATE:" + BAR + "20261218T090000\nRRULE:" + D, "BAD_DATE"),
    ("DTSTART;VALUE=DATE-TIME:" + BAR + "20261218\nRRULE:" + D, "BAD_DATETIME"),
    ("DTSTART:" + BAR + "20261218\nRRULE:" + D, "BAD_DATETIME"),
    ("DTSTART:" + BAR + "20261301T090000Z\nRRULE:" + D, "BAD_DATETIME"),
    ("DTSTART:" + BAR + "20260230T090000\nRRULE:" + D, "BAD_DATETIME"),
    ("DTSTART:" + BAR + "20261218T240000Z\nRRULE:" + D, "BAD_DATETIME"),
    ("DTSTART:" + BAR + "20261218T090000Zextra\nRRULE:" + D, "BAD_DATETIME"),
    ("DTSTART;VALUE=DATE:" + BAR + "20261232\nRRULE:" + D, "BAD_DATE"),
    ("DTSTART:" + BAR + "\nRRULE:" + D, "EMPTY_VALUE"),
    ("DTSTART;TZID=Europe/Paris" + BAR + "\nRRULE:" + D, "BAD_PROPERTY"),
    (BAR + "DTSTART 20261218T090000Z\nRRULE:" + D, "BAD_PROPERTY"),
    (BAR + "DTSTART=20261218T090000Z\nRRULE:" + D, "BAD_PROPERTY"),
    (BAR + "SUMMARY:x\nRRULE:" + D, "BAD_PROPERTY"),
    ("RRULE:" + D + "\n" + BAR + "FREQ=WEEKLY", "BAD_PROPERTY"),
    ("DTSTART:20261218T090000Z\nRRULE:FREQ=DAILY\n" + BAR + "RRULE:FREQ=WEEKLY", "DUPLICATE_PROPERTY"),
    ("RRULE:" + D + "\n" + BAR + "RRULE:FREQ=WEEKLY", "DUPLICATE_PROPERTY"),
    ("DTSTART:20261218T090000Z\n" + BAR + "DTSTART:20261219T090000Z\nRRULE:" + D, "DUPLICATE_PROPERTY"),
    (BAR + "EXDATE:20261218T090000Z\nRRULE:" + D, "UNSUPPORTED_PROPERTY"),
    ("RRULE:" + D + "\n" + BAR + "EXDATE:20261218T090000Z", "UNSUPPORTED_PROPERTY"),
    ("RRULE:" + D + "\n" + BAR + "RDATE:20261218T090000Z", "UNSUPPORTED_PROPERTY"),
    (BAR + "EXRULE:FREQ=DAILY", "UNSUPPORTED_PROPERTY"),
    ("DTSTART:20261218T090000Z\n" + BAR + "\nRRULE:" + D, "EMPTY_LINE"),
    ("RRULE:" + D + "\n" + BAR + "\n\nDTSTART:20261218T090000Z", "EMPTY_LINE"),
    # ---- hostile characters ------------------------------------------------------------------------------
    ("FREQ=D" + BAR + "АILY", "NON_ASCII"),                       # Cyrillic capital A
    ("FREQ=DAILY;" + BAR + "​COUNT=2", "NON_ASCII"),               # zero-width space
    ("FREQ=DAILY;COUNT=2;" + BAR + "\U0001F600", "NON_ASCII"),           # emoji
    ("FREQ=DAILY;COUNT=" + BAR + "٣", "NON_ASCII"),                 # Arabic-Indic digit three
    ("FREQ=DAILY;COUNT=" + BAR + "１", "NON_ASCII"),                 # full-width digit one
    ("FREQ=DAILY;COUNT=2" + BAR + " ", "NON_ASCII"),                # no-break space
    ("FREQ=" + BAR + " DAILY", "NON_ASCII"),                        # line separator
    ("FREQ=DAILY;" + BAR + "éCOUNT=2", "NON_ASCII"),
    ("FREQ=DAILY;COUNT=2" + BAR + "\x00", "CONTROL_CHAR"),
    ("FREQ=DAILY;" + BAR + "\tCOUNT=2", "CONTROL_CHAR"),
    ("FREQ=DAILY" + BAR + "\rCOUNT=1", "CONTROL_CHAR"),
    ("FREQ=DAILY;COUNT=2" + BAR + "\x7f", "CONTROL_CHAR"),
    (BAR + "\x1b[31mFREQ=DAILY", "CONTROL_CHAR"),
    ("FREQ=DAILY;COUNT=2" + BAR + "\x0b", "CONTROL_CHAR"),
    ("FREQ=" + BAR + "\x08DAILY", "CONTROL_CHAR"),
]


def _split(marked):
    """-> (text, line, column) with the marker removed (column None if no marker)."""
    if BAR not in marked:
        return marked, None, None
    idx = marked.index(BAR)
    text = marked.replace(BAR, "", 1)
    before = text[:idx]
    line = before.count("\n") + 1
    col = idx - (before.rfind("\n") + 1) + 1
    return text, line, col


# Inputs where no single column can be named.
NO_COLUMN = [
    ("", "EMPTY_INPUT"), ("   ", "EMPTY_INPUT"), ("\n", "EMPTY_INPUT"), ("\r\n\r\n", "EMPTY_INPUT"),
    ("\t", "EMPTY_INPUT"), (" \n \n", "EMPTY_INPUT"),
    ("A" * 65537, "INPUT_TOO_LARGE"),
    ("FREQ=DAILY;BYMONTHDAY=" + ",".join(["1"] * 40000), "INPUT_TOO_LARGE"),
    (b"\xff\xfeFREQ=DAILY", "BAD_ENCODING"),
    (b"FREQ=DAILY;\xc3\x28", "BAD_ENCODING"),
    (b"A" * 65537, "INPUT_TOO_LARGE"),
    ("DTSTART:20261218T090000Z", "MISSING_RRULE"),
    ("DTSTART:20261218T090000Z\n", "MISSING_RRULE"),
]


class RejectionTable(unittest.TestCase):
    def test_table_size(self):
        self.assertGreaterEqual(len(ROWS) + len(NO_COLUMN), 150)

    def test_rows(self):
        for marked, code in ROWS:
            text, line, col = _split(marked)
            with self.subTest(input=text[:60], code=code):
                with self.assertRaises(RRuleError) as cm:
                    parse(text)
                err = cm.exception
                self.assertEqual(err.code, code, str(err))
                self.assertEqual((err.line, err.column), (line, col), str(err))
                self.assertIn("column %d" % col, str(err))          # message names the position
                if err.code not in ("CONTROL_CHAR",) and err.token is not None:
                    self.assertIn(err.token, err.render(), "offending token missing from message")

    def test_rows_without_column(self):
        for text, code in NO_COLUMN:
            with self.subTest(input=str(text)[:30], code=code):
                with self.assertRaises(RRuleError) as cm:
                    parse(text)
                self.assertEqual(cm.exception.code, code)

    def test_exit_kinds(self):
        """Syntax errors map to exit 2, semantic ones to exit 3."""
        for marked, code in ROWS:
            text, _, _ = _split(marked)
            with self.assertRaises(RRuleError) as cm:
                parse(text)
            self.assertEqual(cm.exception.exit_code, 3 if CODES[code][0] == "semantic" else 2, code)

    def test_every_table_code_is_registered(self):
        for _, code in ROWS + NO_COLUMN:
            self.assertIn(code, CODES)

    def test_every_parse_time_code_has_a_row(self):
        """Claim 'every error code is tested': all codes except the two runtime limits appear here."""
        used = {code for _, code in ROWS + NO_COLUMN}
        missing = set(CODES) - used - {"INFINITE_RULE", "LIMIT_REACHED", "MISSING_DTSTART", "RULE_TOO_LARGE"}
        self.assertEqual(missing, set())


if __name__ == "__main__":
    unittest.main()
