"""Decide whether a request path hit a canary, and alert if so.

Kept free of any mitmproxy import so it is unit-testable; the addon wraps it.
"""

from typing import TextIO

from mirage.alerts import record_alert
from mirage.payloads import lookup_canary_from_path


def detect(path: str, method: str, source: str, sink: TextIO) -> dict | None:
    """Alert and return the alert if ``path`` hit a canary, else None."""
    clean = path.split("?", 1)[0]
    decoy_type = lookup_canary_from_path(clean)
    if decoy_type is None:
        return None
    return record_alert(
        clean, sink, method=method, decoy_type=decoy_type, source=source
    )
