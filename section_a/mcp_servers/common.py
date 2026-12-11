"""Shared helpers for the three MCP servers (stdlib only)."""
import os, sqlite3
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
_calls: dict = {}


def db():
    path = os.environ.get("DATA_DB")
    if not path or not os.path.exists(path):
        raise RuntimeError(f"DATA_DB not set or file missing: {path!r}")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def parse_dt(s, end_of_day=False):
    """Parse ISO-8601; naive values are taken as IST; date-only values mean start (or end) of that day."""
    d = datetime.fromisoformat(s)
    if len(s) == 10 and end_of_day:
        d = d.replace(hour=23, minute=59, second=59)
    return d if d.tzinfo else d.replace(tzinfo=IST)


def as_of_dt(as_of):
    return parse_dt(as_of) if as_of else datetime.now(IST)


def maybe_fault(tool):
    """Test hook: FAULT_INJECT='tool=N' fails the first N calls of that tool ('always' = every call)."""
    spec = os.environ.get("FAULT_INJECT", "")
    for part in filter(None, spec.split(",")):
        name, _, n = part.partition("=")
        if name == tool:
            _calls[tool] = _calls.get(tool, 0) + 1
            if n == "always" or _calls[tool] <= int(n or 1):
                raise RuntimeError(f"injected fault in {tool}")
