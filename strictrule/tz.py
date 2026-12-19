"""Time-zone handling: safe zone lookup and the gap/overlap policy.

Occurrences are computed as local wall-clock times (RFC 5545 3.3.10) and only
turned into absolute instants here.  The policy follows RFC 5545 3.3.5:
  * a local time that does not exist (spring-forward gap) is interpreted with
    the UTC offset in force before the gap, i.e. it moves forward by the gap;
  * a local time that happens twice (fall-back overlap) means its FIRST
    occurrence (fold=0), and the second pass is never emitted.
"""
import re
from datetime import datetime, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python < 3.9 is out of scope
    ZoneInfo = None

from .errors import RRuleError

# Letters, digits and _ + - in segments separated by single slashes.  This
# alone blocks "../../etc/passwd", absolute paths, NUL bytes and backslashes
# before the name ever reaches the file system.
_TZID_RE = re.compile(r"^[A-Za-z0-9_+\-]+(/[A-Za-z0-9_+\-]+)*$")
_cache = {}


def load_zone(tzid, *, line=None, column=None, source=None):
    """ZoneInfo for `tzid` or RRuleError(BAD_TZID); never touches odd paths."""
    if tzid in _cache:
        return _cache[tzid]
    if not _TZID_RE.match(tzid or "") or len(tzid) > 64 or ".." in tzid.split("/"):
        raise RRuleError("BAD_TZID", "unsafe or malformed time zone id %r" % tzid,
                         line=line, column=column, source=source, token=tzid,
                         hint="use an IANA name such as Europe/Paris")
    try:
        zone = ZoneInfo(tzid)
    except Exception as exc:  # ZoneInfoNotFoundError, IsADirectoryError, ValueError ...
        raise RRuleError("BAD_TZID", "unknown time zone %r (%s)" % (tzid, type(exc).__name__),
                         line=line, column=column, source=source, token=tzid,
                         hint="check the spelling; on Windows run: pip install tzdata") from None
    _cache[tzid] = zone
    return zone


def resolve(naive, zone):
    """Aware datetime for a local wall-clock time, applying the gap policy.

    datetime.replace(tzinfo=zone) with fold=0 already means "offset before the
    transition" for both gaps and overlaps; going through UTC and back
    normalises a gap time to the real wall-clock reading (02:30 -> 03:30).
    """
    return naive.replace(tzinfo=zone).astimezone(timezone.utc).astimezone(zone)
