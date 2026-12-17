from threading import Event, current_thread, get_ident

import pytest

from mirage.webhook import WebhookSink


URL = "https://alerts.example.test/hook"


def test_webhook_close_drains_alerts_in_order():
    deliveries = []
    callers = []

    def post(url, payload):
        deliveries.append((url, payload))
        callers.append(current_thread())

    sink = WebhookSink(URL, post=post)
    events = [{"path": "/canary"}, {"path": "/other-canary"}]
    try:
        for event in events:
            assert sink.send(event)
    finally:
        sink.close()

    assert deliveries == [
        (URL, {"schema": "mirage.alert.v1", "event": event}) for event in events
    ]
    worker, second_caller = callers
    assert worker is second_caller
    assert worker.ident != get_ident()
    assert worker.daemon
    assert not worker.is_alive()
    assert (sink.sent, sink.failed, sink.dropped) == (2, 0, 0)


def test_webhook_worker_continues_after_a_failed_post():
    deliveries = []

    def post(url, payload):
        if payload["event"]["id"] == 1:
            raise RuntimeError("delivery failed")
        deliveries.append(payload["event"])

    sink = WebhookSink(URL, post=post)
    try:
        assert sink.send({"id": 1})
        assert sink.send({"id": 2})
    finally:
        sink.close()

    assert deliveries == [{"id": 2}]
    assert (sink.sent, sink.failed, sink.dropped) == (1, 1, 0)


def test_webhook_drops_alert_when_queue_is_full():
    started = Event()
    release = Event()

    def post(url, payload):
        started.set()
        assert release.wait(timeout=5)

    sink = WebhookSink(URL, max_queue=1, post=post)
    try:
        assert sink.send({"id": 1})
        assert started.wait(timeout=5)
        assert sink.send({"id": 2})
        assert not sink.send({"id": 3})
        assert sink.dropped == 1
    finally:
        release.set()
        sink.close()

    assert (sink.sent, sink.failed, sink.dropped) == (2, 0, 1)


def test_webhook_close_stops_deliveries_after_timeout():
    started = Event()
    release = Event()
    deliveries = []

    def post(url, payload):
        deliveries.append(payload["event"])
        started.set()
        assert release.wait(timeout=5)

    sink = WebhookSink(URL, post=post)
    try:
        assert sink.send({"id": 1})
        assert started.wait(timeout=5)
        assert sink.send({"id": 2})
        sink.close(timeout=0)
        assert not sink.send({"id": 3})
    finally:
        release.set()
        sink.close()

    assert deliveries == [{"id": 1}]


@pytest.mark.parametrize("url", ["ftp://alerts.example.test", "file:///tmp/alerts", "/hook"])
def test_webhook_rejects_non_http_schemes(url):
    with pytest.raises(ValueError):
        WebhookSink(url, post=lambda url, payload: None)


def test_default_poster_does_not_follow_redirects():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    hits = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            hits.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/internal-health")
            self.end_headers()

        do_GET = do_POST

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    Thread(target=srv.serve_forever, daemon=True).start()
    sink = WebhookSink(f"http://127.0.0.1:{srv.server_port}/hook")
    sink.send({"a": 1})
    sink.close(timeout=5)
    srv.shutdown()
    assert hits == ["/hook"]
    assert sink.sent == 0 and sink.failed == 1
