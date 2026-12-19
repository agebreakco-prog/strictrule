"""Random VALID rule generator (stdlib random, seeded) shared by the property tests."""
import random

DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
FREQS = ["YEARLY", "MONTHLY", "WEEKLY", "DAILY", "HOURLY", "MINUTELY", "SECONDLY"]


def _sample(rng, pool, k):
    return sorted(rng.sample(pool, min(k, len(pool))))


def random_rule_text(rng, freq=None, dtstart_kind="floating"):
    """Return (DTSTART line, RRULE text) that the parser must accept."""
    freq = freq or rng.choice(FREQS)
    parts = ["FREQ=" + freq]
    if rng.random() < 0.5:
        parts.append("INTERVAL=%d" % rng.randint(1, 4 if freq in ("YEARLY", "MONTHLY") else 7))
    sub = freq in ("HOURLY", "MINUTELY", "SECONDLY")
    chosen = set()
    if freq == "YEARLY" and rng.random() < 0.25:
        chosen.add("BYWEEKNO")
    if freq in ("YEARLY",) or sub:
        if rng.random() < 0.25 and "BYWEEKNO" not in chosen:
            chosen.add("BYYEARDAY")
    if freq != "WEEKLY" and rng.random() < 0.35:
        chosen.add("BYMONTHDAY")
    if rng.random() < 0.45:
        chosen.add("BYDAY")
    if rng.random() < 0.35:
        chosen.add("BYMONTH")
    if rng.random() < (0.5 if not sub else 0.3):
        chosen.add("BYHOUR")
    if rng.random() < 0.3 and freq != "SECONDLY" or (freq == "SECONDLY" and rng.random() < 0.2):
        chosen.add("BYMINUTE")
    if rng.random() < 0.15 and freq != "SECONDLY":
        chosen.add("BYSECOND")
    if "BYWEEKNO" in chosen:
        parts.append("BYWEEKNO=" + ",".join(str(x) for x in _sample(rng, list(range(-5, 0)) + list(range(1, 54)), rng.randint(1, 3))))
    if "BYYEARDAY" in chosen:
        parts.append("BYYEARDAY=" + ",".join(str(x) for x in _sample(rng, list(range(-366, 0)) + list(range(1, 367)), rng.randint(1, 3))))
    if "BYMONTHDAY" in chosen:
        parts.append("BYMONTHDAY=" + ",".join(str(x) for x in _sample(rng, list(range(-31, 0)) + list(range(1, 32)), rng.randint(1, 3))))
    if "BYMONTH" in chosen:
        parts.append("BYMONTH=" + ",".join(str(x) for x in _sample(rng, list(range(1, 13)), rng.randint(1, 4))))
    if "BYDAY" in chosen:
        items = []
        for d in _sample(rng, DAYS, rng.randint(1, 3)):
            ordinal_ok = freq in ("MONTHLY", "YEARLY") and "BYWEEKNO" not in chosen
            if ordinal_ok and rng.random() < 0.5:
                limit = 5 if freq == "MONTHLY" else 53
                if freq == "YEARLY" and "BYMONTH" in chosen:
                    limit = 5
                d = str(rng.choice([n for n in range(-limit, limit + 1) if n])) + d
            items.append(d)
        parts.append("BYDAY=" + ",".join(items))
    if "BYHOUR" in chosen:
        parts.append("BYHOUR=" + ",".join(str(x) for x in _sample(rng, list(range(24)), rng.randint(1, 3))))
    if "BYMINUTE" in chosen:
        parts.append("BYMINUTE=" + ",".join(str(x) for x in _sample(rng, list(range(0, 60, 5)), rng.randint(1, 3))))
    if "BYSECOND" in chosen:
        parts.append("BYSECOND=" + ",".join(str(x) for x in _sample(rng, list(range(0, 60, 15)), rng.randint(1, 2))))
    if len(parts) > 1 and any(not p.startswith("INTERVAL") for p in parts[1:]) and rng.random() < 0.3:
        parts.append("BYSETPOS=" + ",".join(str(x) for x in _sample(rng, [-3, -2, -1, 1, 2, 3], rng.randint(1, 2))))
    if rng.random() < 0.3:
        parts.append("WKST=" + rng.choice(DAYS))
    if rng.random() < 0.5:
        parts.append("COUNT=%d" % rng.randint(1, 30))
    start = "20%02d%02d%02dT%02d%02d%02d" % (rng.randint(20, 30), rng.randint(1, 12), rng.randint(1, 28),
                                           rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59))
    return start, ";".join(parts)
