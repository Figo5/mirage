"""Live dashboard HTML render."""

from mirage.dashboard import render_dashboard


def _scored():
    return {
        "10.0.0.9": {
            "label": "ai_agent",
            "reasons": ["followed 2 decoy link(s)"],
            "features": {"requests": 7},
        },
        "10.0.0.2": {
            "label": "human",
            "reasons": ["loads sub-resources (ratio 0.70)"],
            "features": {"requests": 30},
        },
    }


def _alerts():
    return [
        {"ts": 1000.0, "source": "10.0.0.9", "path": "/internal/apikey/abc",
         "method": "GET", "decoy_type": "hidden_endpoint"},
    ]


def test_render_is_html_and_lists_sources():
    html = render_dashboard(_scored(), _alerts())
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert "10.0.0.9" in html
    assert "ai_agent" in html
    assert "10.0.0.2" in html


def test_render_shows_label_counts():
    html = render_dashboard(_scored(), _alerts())
    # one agent, one human summarised somewhere
    assert "ai_agent" in html and "human" in html


def test_render_lists_recent_alerts_with_path():
    html = render_dashboard(_scored(), _alerts())
    assert "/internal/apikey/abc" in html
    assert "hidden_endpoint" in html


def test_render_escapes_untrusted_values():
    scored = {
        "x": {"label": "scanner", "reasons": ["non-browser user-agent (<script>)"],
              "features": {"requests": 3}},
    }
    html = render_dashboard(scored, [])
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_render_handles_empty():
    html = render_dashboard({}, [])
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert "No traffic yet" in html
