"""Live dashboard HTML render."""

import base64
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import quote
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


def test_source_link_encodes_query_and_escapes_label():
    source = 'x+&ip=other"><script>alert(1)</script>'
    page = render_dashboard({source: _scored()["10.0.0.9"]}, [])
    href = f"/source?ip={quote(source, safe='')}"
    assert f'<a href="{href}">x+&amp;ip=other&quot;&gt;&lt;script&gt;' in page
    assert "<script>" not in page
    assert dashboard._source_ip(href) == source


def _request(ts, path, *, source="10.0.0.9", method="GET", decoy=False):
    return {"ts": ts, "source": source, "method": method, "path": path,
            "user_agent": "example", "decoy": decoy}


def test_timeline_orders_requests_and_labels_decoys():
    requests = [
        _request(1001, "/internal/apikey/abc?x=REDACTED", decoy=True),
        _request(999, "/first", method="POST"),
        _request(1002, "/missing-alert", decoy=True),
        _request(998, "/another-source", source="10.0.0.2"),
    ]
    alerts = _alerts() + [{**_alerts()[0], "source": "10.0.0.2", "decoy_type": "wrong"}]
    status, page = dashboard.render_timeline("10.0.0.9", requests, alerts)

    assert status == 200
    assert 'href="/"' in page
    assert 'http-equiv="refresh" content="3"' in page
    verdict = dashboard.score_sources(requests)["10.0.0.9"]
    assert verdict["label"] in page
    assert all(reason in page for reason in verdict["reasons"])
    assert "00:16:39</td><td>POST</td><td>/first" in page
    assert "00:16:41</td><td>GET</td><td>/internal/apikey/abc?x=REDACTED" in page
    assert page.index("/first") < page.index("/internal/apikey/abc") < page.index("/missing-alert")
    hit, missing = page.split("/internal/apikey/abc?x=REDACTED", 1)[1].split("/missing-alert", 1)
    assert 'class="badge"' in hit and "hidden_endpoint" in hit
    assert 'class="badge"' in missing and "hidden_endpoint" not in missing
    assert "/another-source" not in page and "wrong" not in page


def test_timeline_escapes_untrusted_values():
    source = '<script>source</script>'
    path = '/x"><script>alert(1)</script>'
    request = _request(1001, path, source=source, method="<method>", decoy=True)
    alert = {**request, "decoy_type": "<decoy>"}
    status, page = dashboard.render_timeline(source, [request], [alert])

    assert status == 200
    assert "/x&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;script&gt;source&lt;/script&gt;" in page
    assert "&lt;method&gt;" in page and "&lt;decoy&gt;" in page
    assert "<script>" not in page


def test_timeline_caps_at_most_recent_500_requests():
    requests = [_request(ts, f"/request/{ts:04}") for ts in reversed(range(502))]
    status, page = dashboard.render_timeline("10.0.0.9", requests, [])

    assert status == 200
    assert "most recent 500" in page
    assert page.count("<tr>") == 501  # header and 500 requests
    assert "/request/0000" not in page and "/request/0001" not in page
    assert page.index("/request/0002") < page.index("/request/0501")


@pytest.mark.parametrize("target", ["/source", "/source?ip=", "/source?ip=unknown", "/source?ip=%FF"])
def test_timeline_returns_404_for_missing_or_unknown_source(target):
    source = dashboard._source_ip(target)
    assert source is not None
    status, page = dashboard.render_timeline(source, [_request(999, "/first")], [])

    assert status == 404
    assert "Source not found" in page
    assert 'href="/"' in page


@pytest.mark.parametrize("target", ["/", "/other?ip=10.0.0.9", "/source/"])
def test_other_paths_keep_the_dashboard(target):
    assert dashboard._source_ip(target) is None


def test_source_response_reads_requests_outside_dashboard_window(tmp_path):
    req_log = tmp_path / "requests.jsonl"
    alert_log = tmp_path / "alerts.jsonl"
    recent = _request(1000, "/recent", source="10.0.0.2")
    recent["user_agent"] = "x" * 2_000_000
    req_log.write_text(json.dumps(_request(999, "/older")) + "\n" + json.dumps(recent) + "\n")

    status, page = dashboard._response("/source?ip=10.0.0.9", req_log, alert_log)
    assert status == 200
    assert b"/older" in page and b"/recent" not in page
    assert dashboard._response("/other?ip=10.0.0.9", req_log, alert_log) == (
        200, dashboard._page(req_log, alert_log)
    )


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
    req = tmp_path / "r.jsonl"
    ua = "\udcff" + "bad"
    lines = [{"ts": t, "source": "9.9.9.9", "method": "GET", "path": f"/p{t}",
              "user_agent": ua, "decoy": False} for t in (1.0, 2.0)]
    req.write_text("".join(json.dumps(l) + "\n" for l in lines))
    out = dashboard._page(str(req), str(tmp_path / "a.jsonl"))
    assert b"9.9.9.9" in out


def test_timeline_survives_records_missing_fields():
    from mirage.dashboard import render_timeline
    reqs = [{"source": "s", "method": "GET", "path": "/a", "ts": 2.0, "decoy": False, "user_agent": "x"},
            {"source": "s", "method": "GET", "ts": "bad"},
            {"source": "s", "path": "/b"}]
    status, page = render_timeline("s", reqs, [])
    assert status == 200 and "/a" in page


def test_timeline_reads_a_bounded_tail_of_the_log(tmp_path, monkeypatch):
    seen = {}

    def fake_read(path, max_bytes=2_000_000, *, source=None):
        seen[path] = max_bytes
        return [{"source": "s", "method": "GET", "path": "/", "ts": 1.0, "decoy": False, "user_agent": "x"}]

    monkeypatch.setattr(dashboard, "_read_jsonl", fake_read)
    dashboard._response("/source?ip=s", "req", "alerts")
    assert all(b is not None and b <= 20_000_000 for b in seen.values())
