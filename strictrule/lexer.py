"""Turn raw input into logical lines and reject hostile characters.

RFC 5545 3.1: a content line may be folded by inserting CRLF + one space or
tab; unfolding removes exactly that.  Column numbers in errors count
characters of the UNFOLDED line, which is what the CLI prints under the caret.
"""
import re

from .errors import RRuleError

MAX_INPUT = 64 * 1024

_FOLD = re.compile(r"\r?\n[ \t]")


def _check_chars(line, number):
    for index, ch in enumerate(line):
        code = ord(ch)
        if code < 0x20 or code == 0x7F:
            raise RRuleError("CONTROL_CHAR", "control character U+%04X in input" % code,
                             line=number, column=index + 1, source=_printable(line),
                             token=ch, hint="remove it; TAB, NUL and bare CR are not allowed")
        if code > 0x7E:
            raise RRuleError("NON_ASCII", "non-ASCII character %r (U+%04X); RFC 5545 rules are ASCII only"
                             % (ch, code), line=number, column=index + 1,
                             source=line, token=ch,
                             hint="look-alike letters (e.g. Cyrillic) and emoji are rejected on purpose")


def _printable(line):
    return "".join(c if 0x20 <= ord(c) < 0x7F else "?" for c in line)


def logical_lines(data):
    """Return the list of unfolded, character-checked lines of `data`.

    `data` may be str or bytes.  Raises RRuleError for empty input, input over
    64 KiB, invalid UTF-8, control characters and non-ASCII characters.
    """
    if isinstance(data, (bytes, bytearray)):
        if len(data) > MAX_INPUT:
            raise RRuleError("INPUT_TOO_LARGE", "input is %d bytes; the limit is %d" % (len(data), MAX_INPUT))
        try:
            data = bytes(data).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise RRuleError("BAD_ENCODING", "input is not valid UTF-8 (byte offset %d)" % exc.start) from None
    elif not isinstance(data, str):
        raise TypeError("rule text must be str or bytes, not %s" % type(data).__name__)
    if len(data) > MAX_INPUT:
        raise RRuleError("INPUT_TOO_LARGE", "input is %d characters; the limit is %d" % (len(data), MAX_INPUT))
    if data.strip() == "":
        raise RRuleError("EMPTY_INPUT", "input is empty", hint="example: FREQ=DAILY;COUNT=3")
    text = _FOLD.sub("", data)
    text = text.replace("\r\n", "\n")
    if text.endswith("\n"):
        text = text[:-1]
    lines = text.split("\n")
    for number, line in enumerate(lines, 1):
        if line == "":
            raise RRuleError("EMPTY_LINE", "empty line", line=number, column=1, source="",
                             hint="remove blank lines between properties")
        _check_chars(line, number)
    return lines
