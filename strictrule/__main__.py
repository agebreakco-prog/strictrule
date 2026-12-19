"""Command line: python3 -m strictrule check|expand|explain RULE

Exit codes: 0 ok, 2 syntax error, 3 rule breaks RFC 5545, 4 limit reached, rule too
large or rule without end and without --limit/--between, 64 command-line usage
error (also --limit 0, reversed --between, expand without a start).
RULE may be '-' (or omitted) to read the rule from stdin (at most 64 KiB).
"""
import argparse
import json
import sys
from datetime import date, datetime, timezone

from .errors import RRuleError
from .explain import explain as explain_text
from .expand import DTSTART_NOTE, dtstart_in_rule, expand, find_warnings
from .lexer import MAX_INPUT
from .parser import parse

MAX_OUTPUT = 10000      # lines printed when the user gives no --limit


class _Parser(argparse.ArgumentParser):
    def error(self, message):          # argparse's default exit code 2 would clash with "syntax error"
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(64)


def _build_parser():
    p = _Parser(prog="strictrule", description="Strict RFC 5545 recurrence-rule tool.")
    sub = p.add_subparsers(dest="command", required=True)
    for name, helptext in (("check", "validate a rule and describe it"),
                           ("expand", "list the occurrences"),
                           ("explain", "describe the rule in English")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("rule", nargs="?", default="-", help="rule text, or - for stdin")
        s.add_argument("--dtstart", help="start, e.g. 20261218T090000Z or TZID=Europe/Paris:20261218T090000")
        s.add_argument("--json", action="store_true", help="machine-readable output")
        s.add_argument("--lenient", action="store_true", help="accept lowercase and a trailing ';'")
        if name == "expand":
            s.add_argument("--limit", type=int, help="print at most N occurrences")
            s.add_argument("--between", nargs=2, metavar=("FROM", "TO"),
                           help="only occurrences inside [FROM, TO] (ISO 8601)")
            s.add_argument("--no-dtstart", action="store_true",
                           help="do not add DTSTART itself as first occurrence (dateutil style)")
    return p


def _read_rule(arg):
    if arg != "-":
        return arg
    data = sys.stdin.buffer.read(MAX_INPUT + 2)   # never slurp an unbounded stream
    return data


def _fmt(value):
    if isinstance(value, datetime) and value.tzinfo is timezone.utc:
        return value.replace(tzinfo=None).isoformat() + "Z"
    return value.isoformat()


def _parse_bound(text, rule):
    """ISO 8601 text -> value comparable with the rule's occurrences."""
    kind = rule.dtstart.kind
    try:
        if "T" not in text and " " not in text:
            d = date.fromisoformat(text)
            if kind == "date":
                return d
            return _parse_bound(d.isoformat() + "T00:00:00", rule)
        v = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise RRuleError("BAD_DATETIME", "--between value %r is not an ISO 8601 date or date-time" % text,
                         token=text, hint="example: 2027-01-01 or 2027-01-01T00:00:00Z")
    if kind == "date":
        return v.date()
    if kind == "floating":
        # A floating DTSTART has no zone, so an offset on the bound has no defined meaning;
        # dropping it silently would shift the window by hours. Reject instead.
        if v.tzinfo is not None:
            raise RRuleError("BAD_DATETIME", "--between value %r has a UTC offset but DTSTART is floating (no zone)" % text,
                             token=text, hint="drop the offset/Z, or give DTSTART a zone (TZID=... or ...Z)")
        return v
    if v.tzinfo is None:
        if kind == "tz":
            from .tz import load_zone
            return v.replace(tzinfo=load_zone(rule.dtstart.tzid))
        return v.replace(tzinfo=timezone.utc)
    return v


def _fail(err, as_json, out=sys.stdout):
    if as_json:
        json.dump({"valid": False, "error": err.to_dict()}, out, indent=2)
        out.write("\n")
    else:
        sys.stderr.write("error " + err.render() + "\n")
    return getattr(err, "usage_exit", err.exit_code)


def _usage(err):
    """Command-line misuse (not a bad rule): exit 64, like argparse errors."""
    err.usage_exit = 64
    return err


def main(argv=None):
    args = _build_parser().parse_args(argv)
    try:
        rule = parse(_read_rule(args.rule), dtstart=args.dtstart, lenient=args.lenient)
        return _run(args, rule)
    except RRuleError as err:
        return _fail(err, args.json)
    except BrokenPipeError:     # e.g. `... | head`
        return 0


def _run(args, rule):
    if args.command == "explain":
        text = explain_text(rule)
        if args.json:
            print(json.dumps({"explanation": text, "rule": str(rule)}, indent=2))
        else:
            print(text)
        return 0
    if args.command == "check":
        notes = find_warnings(rule)
        text = explain_text(rule)
        if args.json:
            print(json.dumps({"valid": True, "canonical": str(rule), "explanation": text,
                              "warnings": [{"code": c, "message": m} for c, m in notes]}, indent=2))
        else:
            print("valid")
            print(str(rule))
            print("meaning: " + text)
            for code, msg in notes:
                print("warning %s: %s" % (code, msg))
        return 0
    return _expand(args, rule)


def _expand(args, rule):
    if rule.dtstart is None:
        raise _usage(RRuleError("MISSING_DTSTART", "expand needs a start",
                                hint="add --dtstart 20261218T090000Z or a DTSTART line"))
    if args.limit is not None and args.limit < 1:
        raise _usage(RRuleError("OUT_OF_RANGE", "--limit must be at least 1", token=str(args.limit)))
    between = None
    if args.between:
        between = (_parse_bound(args.between[0], rule), _parse_bound(args.between[1], rule))
        if between[0] > between[1]:
            raise _usage(RRuleError("OUT_OF_RANGE", "--between FROM is after TO", token=" ".join(args.between),
                                    hint="a date-only TO means midnight at the start of that day"))
    if rule.count is None and rule.until is None and args.limit is None and between is None:
        raise RRuleError("INFINITE_RULE", "this rule never ends (no COUNT or UNTIL)",
                         hint="add --limit N or --between FROM TO")
    cap = args.limit if args.limit is not None else MAX_OUTPUT
    warnings = []
    if not args.no_dtstart and not dtstart_in_rule(rule):
        warnings.append(("DTSTART_NOT_IN_RULE", DTSTART_NOTE))
    found, truncated = [], False
    for occ in expand(rule, limit=cap + 1, between=between, include_dtstart=not args.no_dtstart):
        if len(found) >= cap:
            truncated = args.limit is None
            break
        found.append(occ)
    lines = [_fmt(o) for o in found]
    if args.json:
        print(json.dumps({"rule": str(rule), "count": len(lines), "truncated": truncated,
                          "warnings": [{"code": c, "message": m} for c, m in warnings],
                          "occurrences": lines}, indent=2))
    else:
        for line in lines:
            print(line)
        for code, msg in warnings:
            sys.stderr.write("note: %s: %s\n" % (code, msg))
        if not lines:
            sys.stderr.write("note: the rule produces no occurrences\n")
    if truncated:
        sys.stderr.write("error LIMIT_REACHED: more than %d occurrences, stopped after %d "
                         "(use --limit N or --between FROM TO)\n" % (MAX_OUTPUT, MAX_OUTPUT))
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
