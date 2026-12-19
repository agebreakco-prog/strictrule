"""Layer 7: the command line, run as a real subprocess; exit codes, streams, JSON, hostile stdin."""
import json
import os
import subprocess
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = "DTSTART:20261218T090000Z\n"


def cli(*args, stdin=None, timeout=20):
    start = time.time()
    p = subprocess.run([sys.executable, "-m", "strictrule", *args], cwd=ROOT, input=stdin,
                       capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"), time.time() - start


class Cli(unittest.TestCase):
    def test_check_valid(self):
        code, out, err, _ = cli("check", "FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=10")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[0], "valid")
        self.assertIn("RRULE:FREQ=WEEKLY;COUNT=10;BYDAY=MO,WE,FR", out)
        self.assertIn("meaning: Every week on Monday, Wednesday and Friday, 10 times.", out)
        self.assertEqual(err, "")

    def test_check_syntax_error_exit_2_with_caret(self):
        code, out, err, _ = cli("check", "FREQ=DAILY;COUNT=x")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")                           # errors go to stderr only
        lines = err.splitlines()
        self.assertTrue(lines[0].startswith("error BAD_INTEGER"))
        self.assertEqual(lines[1], "  FREQ=DAILY;COUNT=x")
        self.assertEqual(lines[2], "  " + " " * 17 + "^")    # caret under column 18

    def test_check_semantic_error_exit_3(self):
        code, _, err, _ = cli("check", "FREQ=WEEKLY;BYDAY=1MO")
        self.assertEqual(code, 3)
        self.assertIn("BYDAY_ORDINAL_NOT_ALLOWED", err)
        self.assertIn("hint: did you mean FREQ=MONTHLY?", err)

    def test_check_json(self):
        code, out, _, _ = cli("check", "--json", "FREQ=DAILY;COUNT=0")
        self.assertEqual(code, 3)
        data = json.loads(out)
        self.assertFalse(data["valid"])
        self.assertEqual((data["error"]["code"], data["error"]["column"]), ("OUT_OF_RANGE", 18))
        code, out, _, _ = cli("check", "--json", "FREQ=DAILY;COUNT=2")
        self.assertTrue(json.loads(out)["valid"])

    def test_check_reports_warnings(self):
        code, out, _, _ = cli("check", START + "RRULE:FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30")
        self.assertEqual(code, 0)
        self.assertIn("warning EMPTY_RULE", out)
        code, out, _, _ = cli("check", "DTSTART:20261218T090000Z\nRRULE:FREQ=MONTHLY;BYDAY=MO;COUNT=2")
        self.assertIn("warning DTSTART_NOT_IN_RULE", out)

    def test_expand_basic(self):
        code, out, err, _ = cli("expand", START + "RRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["2026-12-18T09:00:00Z", "2026-12-19T09:00:00Z", "2026-12-20T09:00:00Z"])

    def test_expand_dtstart_option_and_limit(self):
        code, out, _, _ = cli("expand", "FREQ=DAILY", "--dtstart", "TZID=Europe/Paris:20261218T090000", "--limit", "2")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["2026-12-18T09:00:00+01:00", "2026-12-19T09:00:00+01:00"])

    def test_expand_between(self):
        code, out, _, _ = cli("expand", "FREQ=DAILY", "--dtstart", "20261218T090000Z",
                              "--between", "2026-12-20", "2026-12-22T09:00:00Z")
        self.assertEqual(out.splitlines(), ["2026-12-20T09:00:00Z", "2026-12-21T09:00:00Z", "2026-12-22T09:00:00Z"])

    def test_expand_json(self):
        code, out, _, _ = cli("expand", "--json", "--limit", "2", START + "RRULE:FREQ=DAILY")
        data = json.loads(out)
        self.assertEqual(data["occurrences"], ["2026-12-18T09:00:00Z", "2026-12-19T09:00:00Z"])
        self.assertFalse(data["truncated"])

    def test_expand_date_values(self):
        code, out, _, _ = cli("expand", "DTSTART;VALUE=DATE:20261230\nRRULE:FREQ=DAILY;COUNT=3")
        self.assertEqual(out.splitlines(), ["2026-12-30", "2026-12-31", "2027-01-01"])

    def test_infinite_rule_without_limit_exits_4_fast(self):
        code, out, err, took = cli("expand", START + "RRULE:FREQ=DAILY")
        self.assertEqual(code, 4)
        self.assertEqual(out, "")
        self.assertIn("INFINITE_RULE", err)
        self.assertIn("--limit", err)
        self.assertLess(took, 5)

    def test_huge_count_with_limit_is_fast(self):
        code, out, _, took = cli("expand", START + "RRULE:FREQ=DAILY;COUNT=1000000000", "--limit", "5")
        self.assertEqual((code, len(out.splitlines())), (0, 5))
        self.assertLess(took, 5)

    def test_huge_count_without_limit_stops_with_exit_4(self):
        code, out, err, took = cli("expand", START + "RRULE:FREQ=DAILY;COUNT=1000000000", timeout=30)
        self.assertEqual(code, 4)
        self.assertEqual(len(out.splitlines()), 10000)
        self.assertIn("LIMIT_REACHED", err)
        self.assertLess(took, 15)

    def test_expand_needs_dtstart(self):
        code, _, err, _ = cli("expand", "FREQ=DAILY;COUNT=2")
        self.assertEqual(code, 64)
        self.assertIn("MISSING_DTSTART", err)

    def test_empty_rule_prints_nothing_but_dtstart(self):
        code, out, _, _ = cli("expand", START + "RRULE:FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30;COUNT=5")
        self.assertEqual((code, out.splitlines()), (0, ["2026-12-18T09:00:00Z"]))

    def test_no_dtstart_flag(self):
        code, out, err, _ = cli("expand", "--no-dtstart", "DTSTART:20261218T090000Z\nRRULE:FREQ=MONTHLY;BYDAY=MO;COUNT=2")
        self.assertEqual(out.splitlines(), ["2026-12-21T09:00:00Z", "2026-12-28T09:00:00Z"])

    def test_explain(self):
        code, out, _, _ = cli("explain", "DTSTART;TZID=Europe/Berlin:20261225T090000\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=6")
        self.assertEqual(out.strip(), "Every month on the last Friday, 6 times, starting 2026-12-25 09:00 Europe/Berlin.")

    def test_lenient_flag(self):
        self.assertEqual(cli("check", "freq=daily;")[0], 2)
        self.assertEqual(cli("check", "--lenient", "freq=daily;")[0], 0)

    def test_usage_errors_exit_64(self):
        self.assertEqual(cli("frobnicate")[0], 64)
        self.assertEqual(cli()[0], 64)
        self.assertEqual(cli("expand", "FREQ=DAILY", "--limit", "x")[0], 64)

    def test_bad_between_is_a_clean_error(self):
        code, _, err, _ = cli("expand", "FREQ=DAILY", "--dtstart", "20261218T090000Z", "--between", "yesterday", "today")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def test_limit_zero_rejected(self):
        code, _, err, _ = cli("expand", START + "RRULE:FREQ=DAILY", "--limit", "0")
        self.assertEqual(code, 64)

    def test_between_offset_on_floating_dtstart_is_rejected(self):
        # review 2026-12-19 item 7c: the offset used to be dropped silently
        for bound in ("2026-12-20T09:00:00Z", "2026-12-20T09:00:00+02:00"):
            code, out, err, _ = cli("expand", "DTSTART:20261218T090000\nRRULE:FREQ=DAILY", "--between", bound, "2026-12-22")
            self.assertEqual(code, 2, bound)
            self.assertEqual(out, "")
            self.assertIn("BAD_DATETIME", err)
            self.assertIn("floating", err)
        code, out, _, _ = cli("expand", "DTSTART:20261218T090000\nRRULE:FREQ=DAILY", "--between", "2026-12-20T09:00:00", "2026-12-21")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[0], "2026-12-20T09:00:00")

    def test_reversed_between_is_usage_error(self):
        code, out, err, _ = cli("expand", START + "RRULE:FREQ=DAILY", "--between", "2026-02-01", "2026-01-01")
        self.assertEqual((code, out), (64, ""))
        self.assertIn("FROM is after TO", err)

    def test_stdin_input(self):
        code, out, _, _ = cli("expand", "-", stdin=(START + "RRULE:FREQ=DAILY;COUNT=2").encode())
        self.assertEqual((code, len(out.splitlines())), (0, 2))
        code, out, _, _ = cli("check", stdin=b"FREQ=DAILY;COUNT=2")
        self.assertEqual(code, 0)


class HostileInput(unittest.TestCase):
    def _clean_failure(self, stdin, want_code, command="check"):
        code, out, err, took = cli(command, "-", stdin=stdin)
        self.assertNotIn("Traceback", err)
        self.assertEqual(code, want_code, err)
        self.assertLess(took, 10)
        return err

    def test_one_megabyte_on_stdin(self):
        err = self._clean_failure(b"FREQ=DAILY;BYMONTHDAY=" + b"1," * 600000 + b"1", 2)
        self.assertIn("INPUT_TOO_LARGE", err)

    def test_binary_garbage(self):
        import random
        rng = random.Random(7)
        junk = bytes(rng.randrange(256) for _ in range(5000))
        err = self._clean_failure(junk, 2)
        self.assertRegex(err, "BAD_ENCODING|NON_ASCII|CONTROL_CHAR")

    def test_empty_stdin(self):
        self.assertIn("EMPTY_INPUT", self._clean_failure(b"", 2))

    def test_only_newlines(self):
        self.assertIn("EMPTY_INPUT", self._clean_failure(b"\n\n\n", 2))

    def test_nul_bytes(self):
        self.assertIn("CONTROL_CHAR", self._clean_failure(b"FREQ=DAILY;COUNT=2\x00", 2))

    def test_deeply_repeated_parts(self):
        self._clean_failure(("FREQ=DAILY;" * 5000).encode(), 2)

    def test_many_byday_values_under_limit(self):
        code, out, err, took = cli("check", "FREQ=WEEKLY;BYDAY=" + ",".join(["MO", "TU", "WE"] * 300))
        self.assertEqual(code, 0, err)

    def test_long_valid_rule_text_just_under_limit(self):
        body = "FREQ=YEARLY;BYMONTH=1;BYMONTHDAY=" + ",".join(["1"] * 1000)
        self.assertLess(len(body), 65536)
        self.assertEqual(cli("check", body)[0], 0)


if __name__ == "__main__":
    unittest.main()
