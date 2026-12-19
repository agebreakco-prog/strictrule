"""Error type and the table of error codes.

Every failure the library can report is an RRuleError with a stable `code`,
a human message, the 1-based line/column of the offending token and a hint.
Codes are grouped by kind; the CLI maps the kind to an exit code:
syntax -> 2, semantic -> 3, limit -> 4.
"""

SYNTAX = "syntax"
SEMANTIC = "semantic"
LIMIT = "limit"

# code -> (kind, one-line meaning).  tests/test_errors.py checks that every
# code raised anywhere in the package is listed here.
CODES = {
    # --- input / characters -------------------------------------------------
    "EMPTY_INPUT": (SYNTAX, "input is empty or only whitespace"),
    "INPUT_TOO_LARGE": (SYNTAX, "input is larger than 64 KiB"),
    "BAD_ENCODING": (SYNTAX, "input bytes are not valid UTF-8"),
    "CONTROL_CHAR": (SYNTAX, "control character (NUL, TAB, lone CR, ...) in input"),
    "NON_ASCII": (SYNTAX, "non-ASCII character (look-alike letters, emoji, ...)"),
    "EMPTY_LINE": (SYNTAX, "empty line between properties"),
    "WHITESPACE": (SYNTAX, "whitespace inside a rule"),
    # --- RRULE parts --------------------------------------------------------
    "BAD_PART": (SYNTAX, "rule part without NAME=VALUE shape"),
    "UNKNOWN_PART": (SYNTAX, "unknown rule part name"),
    "UNSUPPORTED_PART": (SYNTAX, "valid in another RFC but not supported (RSCALE, SKIP)"),
    "DUPLICATE_PART": (SYNTAX, "rule part given twice"),
    "EMPTY_VALUE": (SYNTAX, "rule part or list item has no value"),
    "EMPTY_PART": (SYNTAX, "empty rule part (';;')"),
    "TRAILING_SEMICOLON": (SYNTAX, "rule ends with ';'"),
    "LOWERCASE": (SYNTAX, "lowercase name/value (only accepted with lenient=True)"),
    "BAD_INTEGER": (SYNTAX, "not a plain ASCII integer"),
    "INTEGER_TOO_LARGE": (SYNTAX, "integer has more than 18 digits"),
    "TOO_MANY_VALUES": (SYNTAX, "more than 1000 values in one list"),
    "BAD_FREQ": (SYNTAX, "FREQ is not one of SECONDLY..YEARLY"),
    "BAD_WEEKDAY": (SYNTAX, "not a weekday like MO or -1FR"),
    "BAD_DATE": (SYNTAX, "not a valid calendar date YYYYMMDD"),
    "BAD_DATETIME": (SYNTAX, "not a valid date-time YYYYMMDDTHHMMSS[Z]"),
    "BAD_TZID": (SYNTAX, "unknown or unsafe time zone identifier"),
    # --- properties ---------------------------------------------------------
    "BAD_PARAM": (SYNTAX, "bad or unsupported property parameter"),
    "BAD_PROPERTY": (SYNTAX, "line is not a property"),
    "UNSUPPORTED_PROPERTY": (SYNTAX, "property recognised but not supported (EXDATE, RDATE, EXRULE)"),
    "DUPLICATE_PROPERTY": (SYNTAX, "DTSTART or RRULE given twice"),
    "MISSING_RRULE": (SYNTAX, "no RRULE found"),
    # --- RFC 5545 3.3.10 semantic rules -------------------------------------
    "MISSING_FREQ": (SEMANTIC, "FREQ is required"),
    "COUNT_AND_UNTIL": (SEMANTIC, "COUNT and UNTIL are mutually exclusive"),
    "OUT_OF_RANGE": (SEMANTIC, "value outside the range RFC 5545 allows"),
    "UNSUPPORTED_LEAP_SECOND": (SEMANTIC, "BYSECOND=60 cannot be represented"),
    "BYDAY_ORDINAL_NOT_ALLOWED": (SEMANTIC, "numeric BYDAY needs FREQ=MONTHLY or YEARLY"),
    "BYDAY_ORDINAL_WITH_BYWEEKNO": (SEMANTIC, "numeric BYDAY with YEARLY and BYWEEKNO"),
    "BY_PART_NOT_ALLOWED": (SEMANTIC, "BYxxx part not allowed with this FREQ"),
    "BYSETPOS_ALONE": (SEMANTIC, "BYSETPOS needs another BYxxx part"),
    "UNTIL_TYPE_MISMATCH": (SEMANTIC, "UNTIL value type does not match DTSTART"),
    "DATE_WITH_TIME": (SEMANTIC, "time-of-day rule on a DATE-only DTSTART"),
    "MISSING_DTSTART": (SEMANTIC, "expansion needs a DTSTART"),
    # --- limits -------------------------------------------------------------
    "INFINITE_RULE": (LIMIT, "no COUNT/UNTIL and no --limit/--between"),
    "LIMIT_REACHED": (LIMIT, "safety limit hit before the rule ended"),
    "RULE_TOO_LARGE": (LIMIT, "one period of the rule has more than 1,000,000 candidate times"),
}

EXIT_CODES = {SYNTAX: 2, SEMANTIC: 3, LIMIT: 4}


class RRuleError(ValueError):
    """The one exception type the public API raises for bad input."""

    def __init__(self, code, message, *, line=None, column=None,
                 hint=None, source=None, token=None):
        if code not in CODES:  # a typo in our own code must not go unnoticed
            raise KeyError("unregistered error code " + code)
        self.code = code
        self.kind = CODES[code][0]
        self.message = message
        self.line = line
        self.column = column
        self.hint = hint
        self.source = source
        self.token = token
        where = ""
        if column is not None:
            where = " (line %d, column %d)" % (line or 1, column)
        super().__init__("%s: %s%s" % (code, message, where))

    @property
    def exit_code(self):
        return EXIT_CODES[self.kind]

    def render(self):
        """Multi-line text: message, the source line and a caret under the token."""
        out = [str(self)]
        if self.source is not None and self.column is not None:
            out.append("  " + self.source)
            out.append("  " + " " * (self.column - 1) + "^")
        if self.hint:
            out.append("hint: " + self.hint)
        return "\n".join(out)

    def to_dict(self):
        return {"code": self.code, "kind": self.kind, "message": self.message,
                "line": self.line, "column": self.column, "hint": self.hint,
                "token": self.token}
