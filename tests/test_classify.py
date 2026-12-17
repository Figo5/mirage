"""Behavioral client classifier: human vs scanner vs AI agent."""

from mirage.classify import classify


def test_browser_loading_assets_is_human():
    label, reasons = classify(
        {
            "requests": 30,
            "distinct_paths": 6,
            "subresource_ratio": 0.7,
            "mean_interval": 0.1,
            "interval_cv": 1.2,
            "user_agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537 Chrome/120",
            "decoy_hits": 0,
        }
    )
    assert label == "human"
    assert any("sub-resource" in r for r in reasons)


def test_broad_fast_regular_client_is_scanner():
    label, reasons = classify(
        {
            "requests": 40,
            "distinct_paths": 25,
            "subresource_ratio": 0.0,
            "mean_interval": 0.2,
            "interval_cv": 0.1,
            "user_agent": "python-httpx/0.27",
            "decoy_hits": 0,
        }
    )
    assert label == "scanner"
    assert any("breadth" in r or "paths" in r for r in reasons)


def test_narrow_slow_irregular_client_is_ai_agent():
    label, reasons = classify(
        {
            "requests": 8,
            "distinct_paths": 5,
            "subresource_ratio": 0.0,
            "mean_interval": 3.0,
            "interval_cv": 0.8,
            "user_agent": "python-httpx/0.27",
            "decoy_hits": 0,
        }
    )
    assert label == "ai_agent"


def test_decoy_hit_with_scanner_behaviour_is_a_scanner():
    # A URL harvester scrapes decoy paths out of comments and sweeps them fast:
    # the decoy hit is evidence, but the behaviour says scanner, not agent.
    label, reasons = classify(
        {
            "requests": 40,
            "distinct_paths": 25,
            "subresource_ratio": 0.0,
            "mean_interval": 0.2,
            "interval_cv": 0.1,
            "user_agent": "python-httpx/0.27",
            "decoy_hits": 2,
        }
    )
    assert label == "scanner"
    assert any("decoy" in r for r in reasons)


def test_decoy_hit_with_browser_behaviour_is_an_ai_agent():
    # A browser-driven agent loads assets like a human; only the decoy gives it away.
    label, reasons = classify(
        {
            "requests": 30,
            "distinct_paths": 6,
            "subresource_ratio": 0.7,
            "mean_interval": 2.5,
            "interval_cv": 0.9,
            "user_agent": "Mozilla/5.0 (X11) HeadlessChrome/120",
            "decoy_hits": 1,
        }
    )
    assert label == "ai_agent"
    assert any("decoy" in r for r in reasons)


def test_decoy_hit_with_agent_behaviour_is_an_ai_agent():
    label, _ = classify(
        {
            "requests": 6,
            "distinct_paths": 4,
            "subresource_ratio": 0.0,
            "mean_interval": 4.0,
            "interval_cv": 0.7,
            "user_agent": "python-httpx/0.27",
            "decoy_hits": 1,
        }
    )
    assert label == "ai_agent"


def test_single_decoy_request_is_an_ai_agent():
    label, reasons = classify(
        {
            "requests": 1,
            "distinct_paths": 1,
            "subresource_ratio": 0.0,
            "mean_interval": None,
            "interval_cv": None,
            "user_agent": "curl/8",
            "decoy_hits": 1,
        }
    )
    assert label == "ai_agent"
    assert any("decoy" in r for r in reasons)


def test_too_little_data_is_unknown():
    label, reasons = classify(
        {
            "requests": 1,
            "distinct_paths": 1,
            "subresource_ratio": 0.0,
            "mean_interval": None,
            "interval_cv": None,
            "user_agent": "python-httpx/0.27",
            "decoy_hits": 0,
        }
    )
    assert label == "unknown"


def test_asset_loading_crawler_without_browser_ua_is_not_human():
    # Measured in the lab: an href/src crawler fetches JS/CSS (ratio 0.88) but
    # identifies as python-httpx. Real browsers always send a browser UA.
    label, reasons = classify(
        {
            "requests": 17,
            "distinct_paths": 17,
            "subresource_ratio": 0.88,
            "mean_interval": 0.05,
            "interval_cv": 0.3,
            "user_agent": "python-httpx/0.29.0",
            "decoy_hits": 0,
        }
    )
    assert label == "scanner"
    assert any("non-browser" in r for r in reasons)


def test_scanner_decoy_reason_does_not_claim_breadth_it_lacks():
    _, reasons = classify(
        {
            "requests": 6, "distinct_paths": 6, "subresource_ratio": 0.0,
            "mean_interval": 0.02, "interval_cv": 0.36,
            "user_agent": "python-httpx/0.29.0", "decoy_hits": 5,
        }
    )
    assert "broad" not in reasons[0]
