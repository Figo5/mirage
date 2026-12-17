"""Decide whether a request path hit a canary, and alert if so.

Kept free of any mitmproxy import so it is unit-testable; the addon wraps it.
"""

from typing import Callable, TextIO

from mirage.alerts import record_alert


def detect(
    path: str,
    method: str,
    source: str,
    sink: TextIO,
    lookup: Callable[[str], str | None],
) -> dict | None:
    """Alert and return the alert if ``path`` hit a canary, else None.

    ``lookup`` maps an exact canary path to its decoy type (``CanaryStore.lookup``).
    The query string is ignored for matching and never logged.
    """
    clean = path.split("?", 1)[0]
    decoy_type = lookup(clean)
    if decoy_type is None:
        return None
    return record_alert(clean, sink, method=method, decoy_type=decoy_type, source=source)
