"""Per-source request log and the features the classifier reads from it.

Kept mitmproxy-free so it unit-tests standalone; the addon calls record_request
per request and extract_features offline (or on a timer) to score each source.
"""

import json
import statistics
from typing import Iterable, TextIO

from mirage.classify import classify

_ASSET_SUFFIXES = (
    ".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
    ".woff", ".woff2", ".ttf", ".map", ".webp",
)


def record_request(
    sink: TextIO,
    *,
    ts: float,
    source: str,
    method: str,
    path: str,
    user_agent: str,
    decoy: bool,
) -> dict:
    """Write one request as a JSON line and return it."""
    rec = {
        "ts": ts,
        "source": source,
        "method": method,
        "path": path,
        "user_agent": user_agent,
        "decoy": decoy,
    }
    sink.write(json.dumps(rec) + "\n")
    return rec


def redact_path(path: str) -> str:
    """Remove the fragment and redact query values while preserving names."""
    path_without_fragment = path.partition("#")[0]
    base, _, query = path_without_fragment.partition("?")
    if not query:
        return path_without_fragment
    redacted = "&".join(
        f"{parameter.partition('=')[0]}=REDACTED" if parameter else ""
        for parameter in query.split("&")
    )
    return f"{base}?{redacted}"


def _is_asset(path: str) -> bool:
    return path.split("?", 1)[0].lower().endswith(_ASSET_SUFFIXES)


def extract_features(records: Iterable[dict]) -> dict[str, dict]:
    """Group request records by source and compute classifier features."""
    by_source: dict[str, list[dict]] = {}
    for r in records:
        by_source.setdefault(r["source"], []).append(r)

    feats: dict[str, dict] = {}
    for source, recs in by_source.items():
        recs.sort(key=lambda r: r["ts"])
        times = [r["ts"] for r in recs]
        gaps = [b - a for a, b in zip(times, times[1:])]
        mean_gap = statistics.fmean(gaps) if gaps else None
        if len(gaps) >= 2 and mean_gap:
            cv = statistics.pstdev(gaps) / mean_gap
        elif gaps:
            cv = 0.0
        else:
            cv = None
        feats[source] = {
            "requests": len(recs),
            "distinct_paths": len({r["path"] for r in recs}),
            "subresource_ratio": sum(_is_asset(r["path"]) for r in recs) / len(recs),
            "mean_interval": mean_gap,
            "interval_cv": cv,
            "user_agent": recs[-1]["user_agent"],
            "decoy_hits": sum(bool(r.get("decoy")) for r in recs),
        }
    return feats


def score_sources(records: Iterable[dict]) -> dict[str, dict]:
    """Classify every source: {source: {label, reasons, features}}."""
    scored = {}
    for source, feats in extract_features(records).items():
        label, reasons = classify(feats)
        scored[source] = {"label": label, "reasons": reasons, "features": feats}
    return scored


def format_report(scored: dict[str, dict]) -> str:
    """Human-readable per-source verdict."""
    lines = []
    for source in sorted(scored):
        v = scored[source]
        n = v["features"].get("requests", "?")
        lines.append(f"{source}  ->  {v['label']}  ({n} reqs)")
        for r in v["reasons"]:
            lines.append(f"    - {r}")
    return "\n".join(lines)
