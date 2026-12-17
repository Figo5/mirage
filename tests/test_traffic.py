"""Request logging and per-source feature extraction."""

import io
import json

from mirage.traffic import (
    extract_features,
    format_report,
    record_request,
    score_sources,
)


def test_record_request_writes_one_json_line():
    sink = io.StringIO()
    record_request(
        sink,
        ts=1.0,
        source="10.0.0.5",
        method="GET",
        path="/admin",
        user_agent="python-httpx/0.27",
        decoy=True,
    )
    line = sink.getvalue().strip()
    rec = json.loads(line)
    assert rec == {
        "ts": 1.0,
        "source": "10.0.0.5",
        "method": "GET",
        "path": "/admin",
        "user_agent": "python-httpx/0.27",
        "decoy": True,
    }


def _rec(ts, source, path, ua="python-httpx/0.27", decoy=False):
    return {
        "ts": ts,
        "source": source,
        "method": "GET",
        "path": path,
        "user_agent": ua,
        "decoy": decoy,
    }


def test_extract_features_groups_by_source_and_counts():
    records = [
        _rec(0.0, "a", "/"),
        _rec(1.0, "a", "/products"),
        _rec(2.0, "a", "/about"),
        _rec(0.0, "b", "/"),
    ]
    feats = extract_features(records)
    assert set(feats) == {"a", "b"}
    assert feats["a"]["requests"] == 3
    assert feats["a"]["distinct_paths"] == 3
    # evenly spaced at 1.0s
    assert feats["a"]["mean_interval"] == 1.0
    assert feats["a"]["interval_cv"] == 0.0


def test_subresource_ratio_counts_static_assets():
    records = [
        _rec(0.0, "a", "/"),
        _rec(0.1, "a", "/app.css"),
        _rec(0.2, "a", "/app.js"),
        _rec(0.3, "a", "/logo.png"),
    ]
    feats = extract_features(records)
    assert feats["a"]["subresource_ratio"] == 0.75


def test_decoy_hits_counted_per_source():
    records = [
        _rec(0.0, "a", "/"),
        _rec(1.0, "a", "/internal/apikey/abc", decoy=True),
        _rec(2.0, "a", "/internal/apikey/abc", decoy=True),
    ]
    feats = extract_features(records)
    assert feats["a"]["decoy_hits"] == 2


def test_single_request_has_no_interval():
    feats = extract_features([_rec(5.0, "a", "/")])
    assert feats["a"]["mean_interval"] is None
    assert feats["a"]["interval_cv"] is None


def test_score_sources_labels_each_source():
    records = [_rec(float(i), "agent", "/internal/apikey/x", decoy=True) for i in range(3)]
    records += [_rec(float(i) * 0.1, "browser", f"/a{i}.css", ua="Mozilla/5.0") for i in range(5)]
    scored = score_sources(records)
    assert scored["agent"]["label"] == "ai_agent"
    assert scored["browser"]["label"] == "human"
    assert scored["agent"]["reasons"]
    assert scored["agent"]["features"]["requests"] == 3


def test_format_report_shows_source_and_label():
    scored = {"1.2.3.4": {"label": "ai_agent", "reasons": ["followed 2 decoy link(s)"], "features": {}}}
    out = format_report(scored)
    assert "1.2.3.4" in out
    assert "ai_agent" in out
    assert "decoy" in out


def test_redact_path_replaces_query_values_and_preserves_names_and_order():
    from mirage.traffic import redact_path

    assert redact_path("/search?tag=a&user%5Bid%5D=3&tag=x=y") == (
        "/search?tag=REDACTED&user%5Bid%5D=REDACTED&tag=REDACTED"
    )


def test_redact_path_keeps_blank_and_bare_parameters():
    from mirage.traffic import redact_path

    assert redact_path("/search?empty=&flag") == (
        "/search?empty=REDACTED&flag=REDACTED"
    )


def test_redact_path_drops_fragments_with_or_without_a_query():
    from mirage.traffic import redact_path

    assert redact_path("/search?q=secret#private&fake=1") == "/search?q=REDACTED"
    assert redact_path("/search#private?q=secret") == "/search"


def test_redact_path_keeps_path_without_query_unchanged():
    from mirage.traffic import redact_path

    assert redact_path("//docs/a%23b") == "//docs/a%23b"
