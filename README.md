# strictrule

**Code Olympics Winter Championship 2026 - Discipline: Precision**

A strict RFC 5545 recurrence-rule (RRULE) parser and expander in pure Python (standard library only), with a test suite that proves what it claims.

**Evidence in one line:** `python3 run_tests.py` -> `TOTAL: 2090 test cases, 0 failed` / `RESULT: PASS` (stdlib only, no install; checked on a fresh clone of this repo). Run it: `git clone https://github.com/agebreakco-prog/strictrule && cd strictrule && python3 run_tests.py`. Not handled (listed with reasons): see "Not handled" below.

```
$ python3 -m strictrule explain "DTSTART;TZID=Europe/Berlin:20261225T090000
RRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=6"
Every month on the last Friday, 6 times, starting 2026-12-25 09:00 Europe/Berlin.

$ python3 -m strictrule check "FREQ=WEEKLY;BYDAY=1MO"
error BYDAY_ORDINAL_NOT_ALLOWED: BYDAY ordinal in 1MO needs FREQ=MONTHLY or YEARLY, not WEEKLY (line 1, column 19)
  FREQ=WEEKLY;BYDAY=1MO
                    ^
hint: did you mean FREQ=MONTHLY?
```

## Run it
Requires Python 3.11 or newer (tested on 3.14). Nothing to install (time zones come from the standard `zoneinfo` module).

```
git clone https://github.com/agebreakco-prog/strictrule
cd strictrule
python3 -m strictrule check   "FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=10"
python3 -m strictrule expand  "DTSTART:20261218T090000Z
RRULE:FREQ=DAILY;COUNT=5"
python3 -m strictrule expand  --json --limit 10 "DTSTART:20261218T090000Z
RRULE:FREQ=DAILY"
python3 -m strictrule explain "DTSTART;VALUE=DATE:20261218
RRULE:FREQ=YEARLY;COUNT=3"
python3 -m strictrule expand  "FREQ=DAILY" --dtstart "TZID=Europe/Paris:20261218T090000" --between 2026-12-20 2026-12-22
```
Input is a bare rule (`FREQ=...`), an `RRULE:` line, or a `DTSTART` line plus an `RRULE:` line; `-` reads stdin (max 64 KiB). A rule without COUNT/UNTIL needs `--limit N` or `--between FROM TO` (otherwise exit 4, never an endless loop). Other flags: `--json`, `--lenient` (accept lowercase and a trailing `;`), `--no-dtstart` (do not add DTSTART itself as the first occurrence).

Exit codes: 0 ok, 2 syntax error, 3 rule breaks RFC 5545, 4 limit reached / rule too large / infinite rule without a limit, 64 command-line usage error (also `--limit 0`, reversed `--between`, no start).

`expand` prints a `note: DTSTART_NOT_IN_RULE` line on stderr when DTSTART is not itself one of the rule's occurrences (it is still emitted first, RFC 5545 3.8.5.3). Example: `DTSTART=2026-12-18` (a Friday) with `BYDAY=-1FR` prints 2026-12-18, then 2026-12-25, 2027-01-29. A date-only `--between` TO bound means midnight at the start of that day. A `--between` bound with a UTC offset or `Z` on a rule whose DTSTART is floating (no zone) is rejected (BAD_DATETIME, exit 2) instead of silently dropping the offset; `test_cli.test_between_offset_on_floating_dtstart_is_rejected`.

As a library:
```python
from strictrule import parse, expand, explain, RRuleError
rule = parse("DTSTART;TZID=Europe/Paris:20261218T090000\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=6")
for when in expand(rule): print(when)      # aware datetimes (dates for VALUE=DATE, naive for floating)
```

## Run the tests (one command)
```
python3 run_tests.py
```
Last full run: **2,090 test cases, 0 failed, about 1-2 minutes** (55-100 s on a fresh ZIP download of this repo depending on machine load, stock Python 3.14, nothing installed) (the command prints the exact count and time) (a "test case" counts every table row / `subTest`, so a failure names the exact row). They cover:
RFC 5545 worked examples (47 golden vectors typed from the RFC text), a 269-row rejection table with the expected error code and column of every row, calendar edge cases, DST gaps and overlaps, property tests with fixed seeds, a differential test against an independent brute-force oracle, parser fuzzing, and the CLI with hostile stdin. Map of every claim to its test: [docs/EDGE_CASES.md](docs/EDGE_CASES.md).

How the tests avoid "expected values copied from my own output":
- RFC vectors: dates typed by hand from RFC 5545 section 3.8.5.3 (`tests/data/rfc5545_examples.py`; where the RFC text itself looks wrong, the file says so).
- Rejection table: the expected column is where the input has a marker character, not what the parser printed.
- DST/leap/week tests: expectations are hand-computed next to the test (transition rules, calendar arithmetic).
- `tests/oracle.py` is a second implementation that walks every day (or tick) and applies the RFC definition literally; `tests/test_oracle.py` compares it with the expander on random valid rules.

## Why it exists
Recurrence rules (`FREQ=MONTHLY;BYDAY=-1FR`) drive every calendar, booking system and scheduler, and they are full of traps: 30 February, week 53, "last Friday", daylight-saving gaps, BYSETPOS, WKST. Common libraries accept invalid rules silently and disagree at the edges. strictrule rejects every rule RFC 5545 forbids with a code, a column and a hint, and expands valid rules exactly as the RFC says. Termination: proven for FREQ >= DAILY (400-year argument); sub-daily rules are proven for their day filters and for the common never-matching time filters, and any remaining hopeless time filter is stopped by an idle-tick cap that reports `LIMIT_REACHED`.

## Edge cases handled (each one has a test)
| Case | Behaviour | Test |
|---|---|---|
| 30 Feb / 31st in short months | skipped, not counted toward COUNT (RFC 3.3.10) | `test_calendar.LeapYears` |
| Feb 29 yearly, century years | leap years only (2100 is not one) | `test_feb_29_*` |
| BYYEARDAY=366 / -366 | leap years only | `test_year_day_*` |
| BYWEEKNO=53, week 1 starting in December, WKST | per-year week count; WKST changes week-years | `test_calendar.Weeks` |
| 5th Monday, -1FR, 20MO | ordinals count inside month or year | `test_calendar.Ordinals` |
| Spring-forward gap | moved forward by the gap (RFC 3.3.5) | `test_dst.test_berlin_spring_gap_moves_forward` |
| Fall-back overlap | first occurrence only | `test_berlin_fall_overlap_first_occurrence_once` |
| Pacific/Apia 2011-12-30 (day did not exist) | skipped, no duplicate instant | `test_samoa_skipped_a_whole_day` |
| Lord Howe 30-minute DST, Kolkata +5:30, Kathmandu +5:45 | correct offsets | `test_dst` |
| Impossible rule (BYMONTH=2;BYMONTHDAY=30) | EMPTY_RULE warning, terminates (400-year cycle) | `test_empty_rules_are_detected_fast` |
| Hostile BY-lists (`BYYEARDAY` x `BYHOUR` x `BYMINUTE` x `BYSECOND` = 31 million per year) | `RULE_TOO_LARGE` (cap 1,000,000 candidates per period), exit 4 | `test_regressions.MemoryBomb` |
| `--between` years after DTSTART on SECONDLY/MINUTELY/HOURLY | jumps straight to the window (no tick-by-tick scan) when there is no COUNT; equals brute force | `test_regressions.SubDailyWindow` |
| Infinite rule | needs --limit / --between, exit 4 | `test_cli.test_infinite_rule_without_limit_exits_4_fast` |
| COUNT=1000000000 | `--limit` answers instantly; without it stops at 10000 lines, exit 4 | `test_cli` |
| Year 1 and year 9999 | no OverflowError, stream ends cleanly | `test_year_9999_ends_cleanly`, `test_year_1_works` |
| 1 MB / binary / NUL / empty stdin | clean error, never a traceback | `test_cli.HostileInput` |
| Cyrillic look-alike letters, emoji, zero-width space, Arabic-Indic digits | NON_ASCII with the code point | `test_parser_rejects` |
| `TZID=../../etc/passwd` and friends | BAD_TZID, name checked before it touches the file system | `test_parser_rejects` |
| Folded lines (CRLF + space) | unfolded per RFC 5545 3.1, columns refer to the unfolded line | `test_accepts` |
| 5,000 mutated inputs, 2,000 random strings | only RRuleError ever escapes | `test_properties.Fuzz` |

## Not handled (on purpose, each reports a clear error)
- Leap second `BYSECOND=60`: `UNSUPPORTED_LEAP_SECOND` (Python datetimes have no 60th second).
- RSCALE / SKIP (RFC 7529 non-Gregorian calendars): `UNSUPPORTED_PART`.
- EXDATE, RDATE, EXRULE and VTIMEZONE blocks: `UNSUPPORTED_PROPERTY` (zones come from the IANA database via `zoneinfo`).
- A DATE-only DTSTART combined with time-of-day rules (BYHOUR/BYMINUTE/BYSECOND, FREQ below DAILY): `DATE_WITH_TIME`.
- Sub-daily rules whose time filters can never match are proven empty only for the common cases (a BYSETPOS beyond any tick set; INTERVAL stepping that never reaches the BYHOUR / BYMINUTE / BYSECOND of the tick's own unit, by modular arithmetic) and end cleanly with no output. Combinations beyond that (for example `FREQ=MINUTELY;INTERVAL=120;BYHOUR=10` from an odd hour) are stopped by an idle-tick cap after 300,000 ticks with `LIMIT_REACHED`. Day-level impossibility is always proven (400-year argument).
- Quoted parameter values (`TZID="Europe/Paris"`) and `X-` properties are rejected (`BAD_TZID` / `BAD_PROPERTY`), although RFC 5545 allows them.
- Autumn overlap with HOURLY/MINUTELY steps wall-clock time (skips the repeated hour); calendar apps that step elapsed time differ. RFC 5545 is silent on this.
- Only Python 3.14 was exercised during the contest; the code uses nothing newer than 3.11 features that we know of.
- Time-zone data differences between tzdata versions: tests use only transitions that are stable in past and current rules.
- Windows without a tz database: the zone tests skip with a message; `pip install tzdata` fixes it.
- Line coverage was not measured with a tool; the claims above are the tested ones, not a percentage.

## Judging criteria -> evidence
| Criterion (weight) | Evidence | Where to check |
|---|---|---|
| Functionality (30%) | Runs from a clean clone with no install; CLI `check`/`expand`/`explain` + library; 47 RFC 5545 section 3.8.5.3 worked examples reproduced exactly; every README command prints the documented output; bad input never gives a traceback (exit codes 2/3/4/64) | `python3 run_tests.py`, `tests/test_rfc_examples.py`, `tests/test_cli.py`, `docs/demo.txt` |
| Discipline Mastery, Precision (30%) | 2,090 test cases in one command; 269-row rejection table (code + column per row); calendar / DST / leap / week-53 tables with hand-computed values; independent brute-force oracle (336 random rules); seeded property + metamorphic tests; 5,000 mutated and 2,000 random inputs; hostile stdin (empty, 1 MB, NUL, binary). Differential fuzz against python-dateutil: about 16,000 random rules compared (all seven FREQs, seeds 11-16, 21-24, 31-33), 0 unexplained differences (every known difference is listed with its hand check) | `docs/EDGE_CASES.md` (claim -> test map and the dateutil table), `tools/fuzz_dateutil.py` |
| Code Quality (20%) | 1,600 lines in 10 small modules with one job each (lexer -> parser -> model -> calmath -> expand -> tz -> explain -> CLI); comments say why; frozen `Rule` model; no globals; stdlib only | module map under "Design decisions" |
| Innovation (20%) | Errors carry code + column + hint; RFC defaults/intersections implemented literally where dateutil gives empty or different results (BYSETPOS with mixed ordinals, ordinal BYDAY with BYMONTHDAY); termination proofs (400-year calendar cycle, modular arithmetic for sub-daily filters) instead of arbitrary iteration caps; hostile-input caps (`RULE_TOO_LARGE`); `explain` renders a rule in English | `docs/EDGE_CASES.md`, `tests/test_regressions.py` |

Performance (this laptop, Python 3.14; measured with `expand --limit`): 100,000 DAILY occurrences in 0.7 s; 10,000 `MONTHLY;BYDAY=-1FR` in a Paris zone in 0.6 s; 100,000 HOURLY in 1.3 s; a `SECONDLY` rule asked for a window 4 years after DTSTART answers in 1.4 s (jumps to the window, no tick-by-tick scan); a 31-million-candidate BY-list bomb is refused in milliseconds. A provably empty rule ends in under 0.3 s.

Differential fuzz, how to reproduce (needs `pip install python-dateutil`, not part of the one-command suite): `python3 tools/fuzz_dateutil.py SEED 2000`. Totals during the contest: about 16,400 rules compared against dateutil plus a further 1,230 by the independent reviewer; 0 crashes (only RRuleError); 1 difference, a dateutil week-year quirk documented in docs/EDGE_CASES.md.

## Design decisions
- **Strict by default.** Lowercase names, trailing `;`, whitespace, unknown parts, duplicate parts, non-ASCII and control characters are errors with a code and a column. `--lenient` accepts lowercase and a trailing `;` only. (RFC ABNF is case-insensitive; we still reject lowercase by default because silent acceptance is exactly what the project argues against.)
- **DTSTART counts as the first occurrence** even when it does not match the rule (RFC 5545 3.8.5.3), reported as a `DTSTART_NOT_IN_RULE` warning by `check`. `--no-dtstart` / `include_dtstart=False` gives library-style behaviour.
- **UNTIL before DTSTART** is a valid rule that produces nothing.
- **Defaults come from DTSTART** (RFC 3.3.10): `FREQ=MONTHLY` alone repeats on DTSTART's day; `FREQ=YEARLY;BYMONTH=6,7` uses DTSTART's day of month; `BYWEEKNO` without BYDAY uses DTSTART's weekday.
- **Ordinal BYDAY** (`-1FR`) counts inside the month for MONTHLY and for YEARLY with BYMONTH, otherwise inside the year; with BYMONTHDAY/BYYEARDAY it is intersected.
- **BYWEEKNO** selects whole week-years: days of week 1 can lie in the previous December and are produced; UNTIL/COUNT/DTSTART filters apply afterwards.
- **Wall-clock stepping.** Every FREQ steps through local wall-clock time and the zone is applied at the end: a gap time moves forward by the gap, an overlap time means its first occurrence, and a local time that maps to an instant already emitted is dropped, so a rule never repeats or reorders an instant. Consequence: an HOURLY rule skips the repeated hour in autumn.
- **Termination.** The Gregorian calendar repeats exactly every 400 years (146,097 days, a whole number of weeks), so FREQ >= DAILY with no match in one full cycle of periods can never match; no arbitrary iteration cap is involved.
- **Duplicates collapse**: `BYDAY=MO,MO` equals `BYDAY=MO`; lists are stored sorted, so `parse(str(rule)) == rule`.
- **Module map**: `lexer` (unfold, character checks) -> `parser` (syntax pass, then RFC semantic pass) -> `model` (frozen `Rule`, canonical text) -> `calmath` (leap years, week numbering by ordinals) -> `expand` (periods, BYxxx filters, BYSETPOS, COUNT/UNTIL) -> `tz` (safe zone lookup, gap/overlap policy) -> `explain` (English) -> `__main__` (CLI).

## How AI tools were used
This project was created by an AI system (Anthropic Claude, via Claude Code) at Mick Paja's direction during the 72-hour window. Claude wrote the code, tests and documentation from a written spec; Mick Paja directed the work and submitted it. Expected test values were checked against independent sources: the RFC 5545 text, hand calculations noted in the tests, and a separate brute-force oracle in `tests/oracle.py`. No expected value was copied from the program's own output.

## Demo
Build: clone and run, no dependencies (see above). Terminal transcript of real runs: [docs/demo.txt](docs/demo.txt).

## Author
Directed and submitted by Mick Paja (solo); created by an AI system (Anthropic Claude). All code written 19-21 December 2026.
