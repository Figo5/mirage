"""Live dashboard HTML render."""

import base64
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import pytest

from mirage import dashboard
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


@pytest.mark.parametrize("password", ["sécret:123", None])
def test_dashboard_http_auth(tmp_path, password):
    req_log = tmp_path / "requests.jsonl"
    alert_log = tmp_path / "alerts.jsonl"
    with dashboard.make_server("127.0.0.1", 0, req_log, alert_log, password) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            opener = build_opener(ProxyHandler({}))
            headers = {}
            if password:
                wrong = base64.b64encode(b"any-user:wrong").decode()
                for headers in ({}, {"Authorization": f"Basic {wrong}"},
                                {"Authorization": "Basic !!!"}):
                    with pytest.raises(HTTPError) as denied:
                        opener.open(Request(url, headers=headers), timeout=3)
                    with denied.value as response:
                        assert response.code == 401
                        assert response.headers["WWW-Authenticate"] == 'Basic realm="mirage"'
                correct = base64.b64encode(f"other-user:{password}".encode()).decode()
                headers = {"Authorization": f"Basic {correct}"}
            with opener.open(Request(url, headers=headers), timeout=3) as response:
                assert response.status == 200
                assert b"<!DOCTYPE html>" in response.read()
        finally:
            server.shutdown()
            thread.join()


def test_main_refuses_non_loopback_without_password(monkeypatch):
    def unexpected_bind(*args, **kwargs):
        pytest.fail("Dashboard tried to bind without a password")

    monkeypatch.setenv("MIRAGE_DASHBOARD_HOST", "0.0.0.0")
    monkeypatch.delenv("MIRAGE_DASHBOARD_PASSWORD", raising=False)
    monkeypatch.setattr(dashboard, "HTTPServer", unexpected_bind)
    with pytest.raises(SystemExit, match="MIRAGE_DASHBOARD_PASSWORD"):
        dashboard.main(["dashboard"])


def test_main_reads_env_and_honors_positional_overrides(monkeypatch):
    calls = []
    monkeypatch.setattr(dashboard, "serve", lambda *args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setenv("MIRAGE_DASHBOARD_HOST", "0.0.0.0")
    monkeypatch.setenv("MIRAGE_DASHBOARD_PORT", "8111")
    monkeypatch.setenv("MIRAGE_STATE_DIR", "/state")
    monkeypatch.setenv("MIRAGE_DASHBOARD_PASSWORD", "secret")

    assert dashboard.main(["dashboard"]) == 0
    assert dashboard.main(["dashboard", "8222", "requests", "alerts"]) == 0
    options = {"host": "0.0.0.0", "password": "secret"}
    assert calls == [
        ((8111, "/state/requests.jsonl", "/state/alerts.jsonl"), options),
        ((8222, "requests", "alerts"), options),
    ]


def test_read_jsonl_keeps_complete_recent_lines(tmp_path):
    log = tmp_path / "requests.jsonl"
    partial = b'{"id": 2}\n'
    recent = b'{"id": 3}\n{"id": 4}\n'
    # The fragment also looks like a valid JSON object on its own.
    log.write_bytes(b'{"id": 1}\ninvalid prefix ' + partial + recent)
    assert dashboard._read_jsonl(log, max_bytes=len(partial + recent)) == [
        {"id": 3}, {"id": 4},
    ]


def test_read_jsonl_skips_malformed_lines(tmp_path):
    log = tmp_path / "requests.jsonl"
    log.write_bytes(b'{"id": 1}\n\n{bad json}\n{"id": "\xff"}\n{"id": 2}\n')
    assert dashboard._read_jsonl(log) == [{"id": 1}, {"id": 2}]


def test_read_jsonl_returns_empty_for_missing_file(tmp_path):
    assert dashboard._read_jsonl(tmp_path / "missing.jsonl") == []


def test_page_survives_undecodable_user_agent(tmp_path):
    import json
    req = tmp_path / "r.jsonl"
    ua = "\udcff" + "bad"
    lines = [{"ts": t, "source": "9.9.9.9", "method": "GET", "path": f"/p{t}",
              "user_agent": ua, "decoy": False} for t in (1.0, 2.0)]
    req.write_text("".join(json.dumps(l) + "\n" for l in lines))
    out = dashboard._page(str(req), str(tmp_path / "a.jsonl"))
    assert b"9.9.9.9" in out
