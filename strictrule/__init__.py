"""strictrule - a strict RFC 5545 recurrence-rule (RRULE) parser and expander.

    from strictrule import parse, expand
    rule = parse("DTSTART;TZID=Europe/Paris:20261218T090000\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=6")
    for when in expand(rule): print(when)
"""
from .errors import CODES, RRuleError
from .expand import expand, find_warnings as warnings, is_empty
from .explain import explain
from .model import Rule, When
from .parser import parse

__all__ = ["parse", "expand", "is_empty", "explain", "warnings", "Rule", "When", "RRuleError", "CODES"]
