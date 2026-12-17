"""The proxy's per-request behaviour, tested without mitmproxy."""

import json

from mirage.config import Config
from mirage.engine import Engine
from mirage.store import CanaryStore

PAGE = "<html><body><h1>Shop</h1></body></html>"


class FakeWebhook:
    def __init__(self):
        self.events = []

    def send(self, event):
        self.events.append(event)
        return True


def _engine(tmp_path, **cfg):
    cfg.setdefault("state_dir", str(tmp_path))
    hook = FakeWebhook()
    eng = Engine(Config(**cfg), CanaryStore(":memory:"), webhook=hook)
    return eng, hook


def _lines(tmp_path, name):
    p = tmp_path / name
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def _decoy(eng, decoy_type):
    return dict(eng.canaries)[decoy_type]


def test_deceive_answers_decoy_hit_at_the_proxy(tmp_path):
    eng, hook = _engine(tmp_path)
    reply = eng.on_request(_decoy(eng, "fake_login"), "POST", "10.0.0.9", "agent/1")
    assert reply is not None and reply[0] == 200
    [alert] = _lines(tmp_path, "alerts.jsonl")
    assert alert["decoy_type"] == "fake_login"
    assert hook.events == [alert]
    [req] = _lines(tmp_path, "requests.jsonl")
    assert req["decoy"] is True and req["user_agent"] == "agent/1"


def test_observe_forwards_but_still_alerts(tmp_path):
    eng, hook = _engine(tmp_path, mode="observe")
    assert eng.on_request(_decoy(eng, "hidden_endpoint"), "GET", "s", "ua") is None
    assert len(_lines(tmp_path, "alerts.jsonl")) == 1
    assert len(hook.events) == 1


def test_ordinary_request_is_logged_not_alerted(tmp_path):
    eng, hook = _engine(tmp_path)
    assert eng.on_request("/products", "GET", "s", "ua") is None
    assert _lines(tmp_path, "alerts.jsonl") == []
    assert hook.events == []
    assert _lines(tmp_path, "requests.jsonl")[0]["path"] == "/products"


def test_query_values_redacted_in_request_log(tmp_path):
    eng, _ = _engine(tmp_path)
    eng.on_request("/search?q=secret&page=2", "GET", "s", "ua")
    assert _lines(tmp_path, "requests.jsonl")[0]["path"] == "/search?q=REDACTED&page=REDACTED"


def test_redaction_can_be_turned_off(tmp_path):
    eng, _ = _engine(tmp_path, redact_query=False)
    eng.on_request("/search?q=x", "GET", "s", "ua")
    assert _lines(tmp_path, "requests.jsonl")[0]["path"] == "/search?q=x"


def test_logging_failure_never_lets_a_decoy_through(tmp_path):
    eng, _ = _engine(tmp_path, state_dir=str(tmp_path / "does-not-exist"))
    reply = eng.on_request(_decoy(eng, "fake_login"), "POST", "s", "ua")
    assert reply is not None  # still answered at the proxy, no exception


def test_deceive_injects_configured_decoys_and_scrubs_etag(tmp_path):
    eng, _ = _engine(tmp_path, decoys=("fake_login", "decoy_maze"))
    headers = {"content-type": "text/html", "etag": '"v1"'}
    out = eng.on_response("/", 200, headers, PAGE)
    assert _decoy(eng, "fake_login") in out and _decoy(eng, "decoy_maze") in out
    assert "/internal/hidden_endpoint/" not in out
    assert "etag" not in headers


def test_observe_never_modifies_pages(tmp_path):
    eng, _ = _engine(tmp_path, mode="observe")
    assert eng.on_response("/", 200, {"content-type": "text/html"}, PAGE) is None


def test_ineligible_responses_untouched(tmp_path):
    eng, _ = _engine(tmp_path, exclude_paths=("/admin",))
    html = {"content-type": "text/html"}
    assert eng.on_response("/admin/x", 200, dict(html), PAGE) is None
    assert eng.on_response("/", 200, {"content-type": "application/json"}, "{}") is None
    assert eng.on_response("/", 404, dict(html), PAGE) is None
    nt = {**html, "cache-control": "no-transform"}
    assert eng.on_response("/", 200, nt, PAGE) is None


def test_canaries_reused_across_engines_sharing_a_store(tmp_path):
    store = CanaryStore(str(tmp_path / "c.db"))
    a = Engine(Config(state_dir=str(tmp_path)), store)
    b = Engine(Config(state_dir=str(tmp_path)), CanaryStore(str(tmp_path / "c.db")))
    assert a.canaries == b.canaries
