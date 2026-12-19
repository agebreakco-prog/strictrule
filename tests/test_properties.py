"""Layer 5: property tests (seeded) and parser fuzzing.

Invariants are checked with predicates written here, not with the expander's
own helpers.  Every failure message carries the seed and the rule.
"""
import random
import unittest
from datetime import datetime, timedelta, timezone

from strictrule import RRuleError, expand, parse
from tests.gen import random_rule_text

ZONES = ["UTC", "Europe/Berlin", "America/New_York", "Asia/Kolkata", "Australia/Lord_Howe", "Pacific/Apia", None]


def _zone_ok(name):
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(name)
        return True
    except Exception:
        return False


def build(rng):
    start, body = random_rule_text(rng, rng.choice(["YEARLY", "MONTHLY", "WEEKLY", "DAILY"]))
    zone = rng.choice([z for z in ZONES if z is None or _zone_ok(z)])
    head = "DTSTART:%sZ" % start if zone == "UTC" else (
        "DTSTART:%s" % start if zone is None else "DTSTART;TZID=%s:%s" % (zone, start))
    return head + "\nRRULE:" + body


def first(rule, n):
    return list(expand(rule, limit=n))


class Properties(unittest.TestCase):
    N = 300

    def test_invariants(self):
        rng = random.Random(20261219)
        for i in range(self.N):
            text = build(rng)
            with self.subTest(i=i, rule=text):
                rule = parse(text)
                occ = first(rule, 40)
                self.assertGreaterEqual(len(occ), 1)
                self.assertEqual(occ[0].replace(tzinfo=None), rule.dtstart.value)               # 4: DTSTART first
                instants = [o.astimezone(timezone.utc) if o.tzinfo else o for o in occ]
                self.assertTrue(all(a < b for a, b in zip(instants, instants[1:])), "not strictly increasing")  # 1
                if rule.count is not None:
                    self.assertLessEqual(len(occ), rule.count)                                    # 3
                    full = first(rule, rule.count + 5)
                    self.assertLessEqual(len(full), rule.count)
                # 2: every occurrence after DTSTART satisfies the limiting parts (independent predicates)
                for o in occ[1:]:
                    self._check_filters(rule, o.replace(tzinfo=None), text)

    def _check_filters(self, rule, o, text):
        if rule.bymonth:
            self.assertIn(o.month, rule.bymonth, text)
        if rule.byhour:
            self.assertIn(o.hour, rule.byhour, text)
        if rule.byminute:
            self.assertIn(o.minute, rule.byminute, text)
        if rule.bysecond:
            self.assertIn(o.second, rule.bysecond, text)
        plain = [wd for n, wd in rule.byday if n == 0]
        if rule.byday and not any(n for n, _ in rule.byday):
            self.assertIn(o.weekday(), plain, text)
        if rule.byday:
            self.assertIn(o.weekday(), [wd for _, wd in rule.byday], text)
        if rule.bymonthday and not rule.bysetpos:
            from calendar import monthrange
            last = monthrange(o.year, o.month)[1]
            self.assertTrue(o.day in rule.bymonthday or (o.day - last - 1) in rule.bymonthday, text)

    def test_until_bound(self):
        rng = random.Random(77)
        for i in range(120):
            start, body = random_rule_text(rng, rng.choice(["DAILY", "WEEKLY", "MONTHLY"]))
            body = ";".join(p for p in body.split(";") if not p.startswith("COUNT"))
            until = datetime.strptime(start, "%Y%m%dT%H%M%S") + timedelta(days=rng.randint(0, 200))
            text = "DTSTART:%sZ\nRRULE:%s;UNTIL=%sZ" % (start, body, until.strftime("%Y%m%dT%H%M%S"))
            with self.subTest(i=i, rule=text):
                rule = parse(text)
                occ = first(rule, 300)
                self.assertTrue(all(o.replace(tzinfo=None) <= until for o in occ))

    def test_round_trip(self):
        rng = random.Random(5)
        for i in range(500):
            text = build(rng)
            with self.subTest(i=i, rule=text):
                rule = parse(text)
                self.assertEqual(parse(str(rule)), rule)
                self.assertEqual(str(parse(str(rule))), str(rule))

    def test_between_equals_slice_of_full_expansion(self):
        rng = random.Random(9)
        for i in range(80):
            text = build(rng)
            with self.subTest(i=i, rule=text):
                rule = parse(text)
                full = first(rule, 60)
                if len(full) < 4:
                    continue
                a, b = full[1], full[len(full) // 2 + 1]
                got = list(expand(rule, between=(a, b)))
                self.assertEqual(got, [o for o in full if a <= o <= b])

    def test_limit_is_a_prefix(self):
        rng = random.Random(11)
        for i in range(60):
            text = build(rng)
            with self.subTest(i=i, rule=text):
                rule = parse(text)
                self.assertEqual(first(rule, 5), first(rule, 20)[:5])


class Metamorphic(unittest.TestCase):
    """Relations between two runs that must hold whatever the rule is (floating DTSTART, no zone noise)."""

    def _rules(self, n=30):
        rng = random.Random(20261219)
        for _ in range(n):
            start, body = random_rule_text(rng, rng.choice(["YEARLY", "MONTHLY", "WEEKLY", "DAILY"]))
            yield start, body

    def test_400_year_shift(self):
        # the Gregorian calendar repeats every 146,097 days: shifting DTSTART by 400 years shifts every occurrence by 400 years
        for start, body in self._rules():
            body = body.split(";COUNT")[0].split(";UNTIL")[0]
            y = int(start[:4])
            if y > 1500:
                continue
            a = parse("DTSTART:%s\nRRULE:%s;COUNT=12" % (start, body))
            b = parse("DTSTART:%s\nRRULE:%s;COUNT=12" % ("%04d" % (y + 400) + start[4:], body))
            with self.subTest(rule=body, start=start):
                self.assertEqual([o.replace(year=o.year + 400) for o in expand(a)], list(expand(b)))

    def test_byday_order_and_duplicates_do_not_matter(self):
        for start, body in self._rules():
            if "BYDAY=" not in body:
                continue
            parts = body.split(";")
            i = next(k for k, x in enumerate(parts) if x.startswith("BYDAY="))
            items = parts[i][6:].split(",")
            shuffled = items[::-1] + items[:1]
            alt = ";".join(parts[:i] + ["BYDAY=" + ",".join(shuffled)] + parts[i + 1:])
            with self.subTest(rule=body):
                self.assertEqual(first(parse("DTSTART:%s\nRRULE:%s" % (start, body)), 8),
                                 first(parse("DTSTART:%s\nRRULE:%s" % (start, alt)), 8))

    def test_count_equals_prefix_of_unbounded(self):
        for start, body in self._rules():
            if "COUNT=" in body or "UNTIL=" in body:
                continue
            with self.subTest(rule=body):
                full = first(parse("DTSTART:%s\nRRULE:%s" % (start, body)), 7)
                capped = list(expand(parse("DTSTART:%s\nRRULE:%s;COUNT=7" % (start, body))))
                self.assertEqual(full[:len(capped)], capped)


class Fuzz(unittest.TestCase):
    """The parser may only ever raise RRuleError, whatever the bytes."""

    SEEDS = [
        "FREQ=DAILY;COUNT=3", "DTSTART;TZID=Europe/Paris:20261218T090000\nRRULE:FREQ=MONTHLY;BYDAY=-1FR;COUNT=6",
        "FREQ=YEARLY;BYMONTH=1,2,3;BYWEEKNO=5;UNTIL=20301231T000000Z;WKST=SU",
        "DTSTART;VALUE=DATE:20261218\nRRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,TU;BYSETPOS=1",
    ]
    ALPHABET = "FREQ=DAILYWEKMOUNTHSBYAD;,:-+0123456789TZ\n\r \t\x00Аé\U0001F600"

    def mutate(self, rng, text):
        chars = list(text)
        for _ in range(rng.randint(1, 4)):
            op = rng.choice(["flip", "delete", "dup", "insert", "swap", "truncate"])
            if not chars:
                break
            i = rng.randrange(len(chars))
            if op == "flip":
                chars[i] = rng.choice(self.ALPHABET)
            elif op == "delete":
                del chars[i]
            elif op == "dup":
                chars[i:i] = chars[i:i + rng.randint(1, 6)]
            elif op == "insert":
                chars.insert(i, rng.choice(self.ALPHABET))
            elif op == "swap" and len(chars) > 1:
                j = rng.randrange(len(chars))
                chars[i], chars[j] = chars[j], chars[i]
            else:
                chars = chars[:i]
        return "".join(chars)

    def test_5000_mutated_inputs_never_leak_other_exceptions(self):
        rng = random.Random(31337)
        accepted = rejected = 0
        for i in range(5000):
            text = self.mutate(rng, rng.choice(self.SEEDS))
            try:
                rule = parse(text)
                accepted += 1
                if rule.dtstart is not None:         # whatever parses must also expand without leaking
                    try:
                        list(expand(rule, limit=3))
                    except RRuleError:
                        pass
            except RRuleError:
                rejected += 1
            except Exception as exc:                  # pragma: no cover - this is the failure we hunt
                self.fail("seed 31337 #%d %r leaked %s: %s" % (i, text, type(exc).__name__, exc))
        self.assertGreater(accepted, 50)
        self.assertGreater(rejected, 500)

    def test_random_garbage_strings(self):
        rng = random.Random(99)
        for i in range(2000):
            text = "".join(chr(rng.choice([rng.randrange(0, 128), rng.randrange(0, 0x3000)])) for _ in range(rng.randint(1, 60)))
            try:
                parse(text)
            except RRuleError:
                pass

    def test_deep_and_wide_inputs(self):
        for text in ["FREQ=DAILY;" + "BYMONTH=1;" * 3000, "(" * 10000, "FREQ=" + "D" * 60000, ";" * 60000,
                     "=" * 60000, "DTSTART:" * 5000, "RRULE:" * 9000, "\n" * 60000 + "x"]:
            with self.subTest(len=len(text)):
                with self.assertRaises(RRuleError):
                    parse(text)


if __name__ == "__main__":
    unittest.main()
