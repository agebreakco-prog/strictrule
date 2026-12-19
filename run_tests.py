#!/usr/bin/env python3
"""One command for the whole suite:  python3 run_tests.py

Wraps unittest discovery, prints a pass/fail line per test file and a total.
Exit status 0 only if every test passed (skips are reported, not hidden).
"""
import sys
import time
import unittest
from collections import OrderedDict


class _Result(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.per_file = OrderedDict()

    def _bump(self, test, key):
        name = test.id().split(".")[1] if test.id().count(".") >= 2 else test.id()
        row = self.per_file.setdefault(name, {"ok": 0, "fail": 0, "skip": 0})
        row[key] += 1

    def addSuccess(self, test):
        super().addSuccess(test)
        self._bump(test, "ok")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._bump(test, "fail")

    def addError(self, test, err):
        super().addError(test, err)
        self._bump(test, "fail")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._bump(test, "skip")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        self._bump(test, "ok" if err is None else "fail")


def main():
    verbose = "-v" in sys.argv
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    runner = unittest.TextTestRunner(verbosity=2 if verbose else 0, resultclass=_Result)
    start = time.time()
    result = runner.run(suite)
    took = time.time() - start
    print("\nper file:")
    for name, row in result.per_file.items():
        print("  %-28s %4d passed, %d failed, %d skipped" % (name, row["ok"], row["fail"], row["skip"]))
    total = sum(r["ok"] + r["fail"] + r["skip"] for r in result.per_file.values())
    bad = len(result.failures) + len(result.errors)
    print("\nTOTAL: %d test cases (tests + table rows/subtests), %d failed, %d skipped, %.1f s"
          % (total, bad, len(result.skipped), took))
    print("RESULT: " + ("PASS" if result.wasSuccessful() else "FAIL"))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
