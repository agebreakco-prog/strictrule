# Edge cases -> the test that proves each one

Run everything with `python3 run_tests.py`; run one file with `python3 -m unittest tests.test_dst -v`.
Rows of `ROWS` in `tests/test_parser_rejects.py` each assert the error code AND the line/column.

## Input hygiene (all in `tests/test_parser_rejects.py`, groups by comment header)
| Case | Error code | Where |
|---|---|---|
| empty, whitespace only, newlines only | EMPTY_INPUT | `NO_COLUMN` |
| 64 KiB + 1 (str and bytes) | INPUT_TOO_LARGE | `NO_COLUMN` |
| invalid UTF-8 bytes | BAD_ENCODING | `NO_COLUMN` |
| NUL, TAB, lone CR, DEL, ESC, backspace | CONTROL_CHAR | "hostile characters" |
| Cyrillic A in FREQ, zero-width space, emoji, NBSP, Arabic-Indic and full-width digits | NON_ASCII | "hostile characters" |
| `FREQ`, `=DAILY`, `FREQ==DAILY`, `;;`, trailing `;`, spaces | BAD_PART, BAD_FREQ, EMPTY_PART, TRAILING_SEMICOLON, WHITESPACE | "shape of parts" |
| lowercase names/values | LOWERCASE (accepted with lenient) | "shape of parts", `test_accepts.test_lenient_mode` |
| unknown / duplicate / RFC 7529 parts | UNKNOWN_PART, DUPLICATE_PART, UNSUPPORTED_PART | "shape of parts" |
| `COUNT=+3 -1 1.5 1e3 0x10`, huge integers, 1001-item lists | BAD_INTEGER, INTEGER_TOO_LARGE, TOO_MANY_VALUES | "integers" |
| bad weekday tokens | BAD_WEEKDAY | "enumerations" |
| `20260230`, `20250229`, `00000101`, `T250000`, `T090060`, `+0100` | BAD_DATE, BAD_DATETIME | "dates" |
| unknown / traversal / absolute / quoted TZID | BAD_TZID | "DTSTART line itself" |
| EXDATE, RDATE, EXRULE | UNSUPPORTED_PROPERTY | "DTSTART line itself" |

## RFC 5545 3.3.10 semantic rules
| Case | Error code | Where |
|---|---|---|
| no FREQ; COUNT with UNTIL | MISSING_FREQ, COUNT_AND_UNTIL | "FREQ / COUNT / INTERVAL / ranges" |
| every BYxxx range, zero and one-past-the-end | OUT_OF_RANGE (BYSECOND=60: UNSUPPORTED_LEAP_SECOND) | same group |
| BYDAY ordinal with WEEKLY/DAILY/sub-daily; with YEARLY+BYWEEKNO | BYDAY_ORDINAL_NOT_ALLOWED, BYDAY_ORDINAL_WITH_BYWEEKNO | "combinations" |
| BYMONTHDAY+WEEKLY, BYYEARDAY+DAILY/WEEKLY/MONTHLY, BYWEEKNO+non-YEARLY | BY_PART_NOT_ALLOWED | "combinations" |
| BYSETPOS alone | BYSETPOS_ALONE | "combinations" |
| UNTIL type vs DTSTART (date / floating / UTC / TZID) | UNTIL_TYPE_MISMATCH | "DTSTART / UNTIL interplay" |
| DATE DTSTART with BYHOUR etc. or sub-daily FREQ | DATE_WITH_TIME | same |
| boundary values that must be ACCEPTED (BYMONTHDAY=-31, BYYEARDAY=366, BYSETPOS=366, 1000 items, `COUNT=000..01`) | - | `tests/test_accepts.py` |

## Expansion
| Case | Test |
|---|---|
| 47 RFC 5545 3.8.5.3 examples, incl. 1997 DST change, WKST=MO vs SU, invalid dates ignored | `test_rfc_examples.py` |
| UNTIL inclusive, compared as a UTC instant | `test_until_equal_to_an_occurrence_is_included`, `test_dst.test_until_is_compared_as_a_real_instant` |
| leap years, Feb 29, century rule, BYYEARDAY 60/366/-366 | `test_calendar.LeapYears` |
| ISO weeks: 53-week years, week 1 in December, -1, WKST, year 1 / 9999 | `test_calendar.Weeks` |
| nth weekday (5th Monday, -1FR, 20MO) | `test_calendar.Ordinals` |
| BYSETPOS beyond the set; DTSTART not matching; `--no-dtstart`; UNTIL < DTSTART; DATE values; `between` and `limit` | `test_calendar.Termination` |
| provably empty rules, terminate fast; non-empty look-alikes not flagged | `test_empty_rules_are_detected_fast`, `test_non_empty_rules_are_not_flagged` |
| 400-year weekday repeat | `test_weekday_pattern_repeats_every_400_years` |
| hopeless sub-daily filter -> LIMIT_REACHED, not a hang | `test_hopeless_subdaily_filter_reports_limit_not_hang` |
| huge BYxxx cross product (366 days x 24 x 60 x 60 per year) -> RULE_TOO_LARGE in under a second, not gigabytes; 86,400 times in a day still works | `test_regressions.MemoryBomb` |
| SECONDLY/MINUTELY/HOURLY with `--between` years after DTSTART answers instantly; jump equals brute-force scan on 48 random windows (UTC, Berlin, floating); COUNT rules never skipped | `test_regressions.SubDailyWindow` |
| `expand` prints the DTSTART_NOT_IN_RULE note on stderr (and `warnings` in `--json`) | `test_regressions.DtstartNote` |
| `--limit 0`, reversed `--between`, expand without start -> exit 64 | `test_cli` |
| gap, overlap, Lord Howe, Kolkata, Kathmandu, Apia, hourly across a gap, minutely across an overlap, UTC/floating | `test_dst.py` |
| same results as a second, brute-force implementation (336 random rules) | `test_oracle.py` |
| strictly increasing, DTSTART first, COUNT/UNTIL honoured, filters hold, round trip, `between` = slice, `limit` = prefix | `test_properties.Properties` |
| parser never leaks anything but RRuleError (5,000 mutations, 2,000 random strings, 60 KB degenerate inputs) | `test_properties.Fuzz` |

## CLI
Exit codes 0/2/3/4/64, caret under the right column, `--json`, stdin, infinite rule, `COUNT=1000000000`, 1 MB stdin, binary garbage, NUL bytes, empty stdin, usage errors: `tests/test_cli.py`. 24 English sentences: `tests/test_explain.py`.

## Differential vs python-dateutil (`tools/fuzz_dateutil.py`)
`python3 tools/fuzz_dateutil.py SEED N PATH_TO_DATEUTIL` generates random valid rules (all seven FREQs, INTERVAL, WKST, BYMONTH, BYWEEKNO, BYYEARDAY, BYDAY with ordinals, BYMONTHDAY, BYHOUR/MINUTE/SECOND, BYSETPOS, COUNT or UNTIL, DTSTART years 1999-2100) and compares the first 200 occurrences with `dateutil.rrule`. It is not part of `run_tests.py` (dateutil is not stdlib); run it by hand. Results are in the README. Where the two disagree, strictrule follows RFC 5545 and the reasoning is hand-checked here (each is also pinned by a test in `tests/test_calendar.py` or the oracle):

| Rule (DTSTART) | strictrule | dateutil | Who is right |
|---|---|---|---|
| `FREQ=WEEKLY;BYDAY=TH,TU;BYSETPOS=2;COUNT=2` (Thu 2024-02-08) | 02-08, 02-15 | 02-15, 02-22 | strictrule: week set is {Tue 02-06, Thu 02-08}, position 2 = Thu 02-08; dateutil cuts at DTSTART before BYSETPOS |
| `FREQ=YEARLY;BYDAY=2WE,WE;BYSETPOS=1` | 2028-01-05 (first Wednesday of the year) | 2028-01-12 | strictrule: plain WE and ordinal 2WE are both in the set, dateutil drops the plain WE |
| `FREQ=MONTHLY;BYDAY=-1TH,SA` | every last Thursday plus every Saturday | empty | strictrule: RFC 3.3.10 lists both as BYDAY values |
| `FREQ=MONTHLY;BYMONTHDAY=-8,1;BYDAY=SA,2SA,SU` | RFC intersection | empty | strictrule |
| `FREQ=YEARLY;BYWEEKNO=20` (no BYDAY) | DTSTART's weekday in week 20 | all 7 days of week 20 | defensible either way; RFC 3.3.10 says the weekday comes from DTSTART, so strictrule |

The fuzzer skips exactly these families (mixed ordinal+plain BYDAY, ordinal BYDAY with BYMONTHDAY/BYSETPOS/BYYEARDAY, BYWEEKNO without BYDAY, WEEKLY+BYSETPOS) and reports every other difference as a failure.

One more intentional difference, found by the fuzzer (seed 11): `DTSTART:20231118T014229 / FREQ=YEARLY;INTERVAL=5;BYWEEKNO=52,36;BYDAY=SA`. dateutil also returns Sat 2028-01-01, which is in ISO week 52 of **2027**; 2027 is not a year the rule visits (INTERVAL=5 from 2023 visits 2028), so strictrule does not emit it. With INTERVAL=1 both agree because the 2027 instance produces that day. The fuzzer skips BYWEEKNO together with INTERVAL.
