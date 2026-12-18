"""Structured alert sink: one JSON line per decoy hit."""

import json
import time
from typing import TextIO


def record_alert(
    path: str,
    sink: TextIO,
    *,
    method: str,
    decoy_type: str,
    source: str,
    ts: float | None = None,
    via: str | None = None,
) -> dict:
    """Build an alert, write it as one JSON line to ``sink``, and return it."""
    alert = {
        "ts": time.time() if ts is None else ts,
        "path": path,
        "method": method,
        "decoy_type": decoy_type,
        "source": source,
    }
    if via:
        alert["via"] = via
    sink.write(json.dumps(alert) + "\n")
    return alert
