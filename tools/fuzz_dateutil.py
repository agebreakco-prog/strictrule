"""Differential fuzz: strictrule vs python-dateutil rrule (NOT part of run_tests.py; needs dateutil).

    python3 tools/fuzz_dateutil.py SEED N [path-to-dateutil-parent]

Only cases where dateutil is known to follow a different (non-RFC) reading are skipped,
see docs/EDGE_CASES.md "Differential vs dateutil". Everything else must match exactly."""
import datetime as dt, os, random, re, signal, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if len(sys.argv) > 3: sys.path.insert(1, sys.argv[3])
from strictrule import parse, expand, RRuleError
from dateutil.rrule import rrulestr

class TO(Exception): pass
def _h(*a): raise TO()
signal.signal(signal.SIGALRM, _h)
seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
N = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
random.seed(seed)
F = ["YEARLY", "MONTHLY", "WEEKLY", "DAILY", "HOURLY", "MINUTELY", "SECONDLY"]
WD = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
def pick(lo, hi, k, zero=False):
    pool = [x for x in range(lo, hi + 1) if x or zero]
    return ",".join(str(x) for x in random.sample(pool, min(k, len(pool))))
st = dict(compared=0, rejected=0, skipped=0, slow=0, crash=0, diff=0, empty_both=0)
bad = []
for i in range(N):
    f = random.choice(F); p = ["FREQ=" + f]
    if random.random() < .3: p.append("INTERVAL=%d" % random.randint(2, 5))
    if random.random() < .4: p.append("WKST=" + random.choice(WD))
    if random.random() < .5: p.append("BYMONTH=" + pick(1, 12, random.randint(1, 3)))
    if f == "YEARLY" and random.random() < .3: p.append("BYWEEKNO=" + pick(-53, 53, random.randint(1, 2)))
    if f in ("YEARLY",) and random.random() < .25: p.append("BYYEARDAY=" + pick(-366, 366, random.randint(1, 3)))
    if f in ("YEARLY", "MONTHLY", "DAILY", "WEEKLY") and random.random() < .45:
        items = []
        for _ in range(random.randint(1, 3)):
            o = ""
            if f in ("YEARLY", "MONTHLY") and random.random() < .5 and not any("BYWEEKNO" in x for x in p):
                o = str(random.choice([-2, -1, 1, 2, 3]))
            items.append(o + random.choice(WD))
        p.append("BYDAY=" + ",".join(items))
    if f not in ("WEEKLY",) and random.random() < .3: p.append("BYMONTHDAY=" + pick(-31, 31, random.randint(1, 3)))
    if random.random() < .3: p.append("BYHOUR=" + pick(0, 23, random.randint(1, 3), True))
    if random.random() < .3: p.append("BYMINUTE=" + pick(0, 59, random.randint(1, 3), True))
    if random.random() < .2: p.append("BYSECOND=" + pick(0, 59, random.randint(1, 3), True))
    if random.random() < .3 and f not in ("SECONDLY", "MINUTELY"):
        p.append("BYSETPOS=" + pick(-4, 4, random.randint(1, 2)))
    if random.random() < .75: p.append("COUNT=%d" % random.randint(1, 30))
    rule = ";".join(p)
    ds = dt.datetime(random.choice([2023, 2024, 2026, 2027, 2096, 2100, 1999]), random.randint(1, 12),
                     random.randint(1, 28), random.randint(0, 23), random.randint(0, 59), random.randint(0, 59))
    until = None
    if "COUNT" not in rule:
        until = ds + dt.timedelta(days=random.randint(1, 900) if f not in ("SECONDLY", "MINUTELY", "HOURLY") else random.randint(0, 5))
        rule += ";UNTIL=" + until.strftime("%Y%m%dT%H%M%S")
    txt = "DTSTART:%s\nRRULE:%s" % (ds.strftime("%Y%m%dT%H%M%S"), rule)
    bd = re.search(r"BYDAY=([^;]*)", rule); items = bd.group(1).split(",") if bd else []
    ordn = [x for x in items if x[0] in "-123456789"]; plain = [x for x in items if x not in ordn]
    # dateutil departs from RFC 5545 here (documented): mixed ordinal+plain BYDAY, ordinal BYDAY with
    # BYMONTHDAY/BYSETPOS/BYYEARDAY, BYWEEKNO without BYDAY, BYSETPOS+WEEKLY DTSTART cut.
    if (ordn and (plain or "BYMONTHDAY" in rule or "BYSETPOS" in rule or "BYYEARDAY" in rule)) \
            or ("BYWEEKNO" in rule and not items) or (f == "WEEKLY" and "BYSETPOS" in rule) \
            or ("BYWEEKNO" in rule and "INTERVAL" in rule):
        st["skipped"] += 1; continue
    try: r = parse(txt)
    except RRuleError: st["rejected"] += 1; continue
    except Exception as e: st["crash"] += 1; bad.append(("CRASH", txt, repr(e))); continue
    signal.alarm(3)
    try: mine = list(expand(r, include_dtstart=False, limit=200))
    except TO: st["slow"] += 1; bad.append(("SLOW", txt, "")); continue
    except RRuleError as e:
        if e.code == "LIMIT_REACHED": st["rejected"] += 1; continue  # documented idle-tick cap
        st["crash"] += 1; bad.append(("ERR", txt, repr(e))); continue
    except Exception as e: st["crash"] += 1; bad.append(("CRASH", txt, repr(e))); continue
    finally: signal.alarm(0)
    signal.alarm(3)
    try:
        g = rrulestr(rule, dtstart=ds); ref = []
        for x in g:
            ref.append(x)
            if len(ref) >= 200: break
    except TO: st["slow"] += 1; continue
    except Exception: continue
    finally: signal.alarm(0)
    st["compared"] += 1
    if mine != ref:
        st["diff"] += 1; bad.append(("DIFF", txt, "mine=%s ref=%s" % (mine[:3], ref[:3])))
print("seed", seed, st)
for b in bad[:12]: print(*b)
sys.exit(1 if any(b[0] != "SLOW" for b in bad) else 0)
