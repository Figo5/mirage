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


def test_observe_contains_and_alerts(tmp_path):
    eng, hook = _engine(tmp_path, mode="observe")
    assert eng.on_request(_decoy(eng, "hidden_endpoint"), "GET", "s", "ua") is not None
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
    assert "/api/v1/debug/" not in out  # hidden_endpoint isn't configured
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


# --- review fixes -----------------------------------------------------------

HTML = {"content-type": "text/html; charset=utf-8"}


def test_observe_still_contains_previously_issued_canaries(tmp_path):
    # A page served in deceive mode can submit its fake login after a rollback
    # to observe: the canary must still be answered here, never forwarded.
    eng, _ = _engine(tmp_path, mode="observe")
    assert eng.on_request(_decoy(eng, "fake_login"), "POST", "1.2.3.4", "x") is not None


def test_head_decoy_reply_has_no_body(tmp_path):
    eng, _ = _engine(tmp_path)
    status, _, body = eng.on_request(_decoy(eng, "hidden_endpoint"), "HEAD", "1.2.3.4", "x")
    assert status == 200 and body == ""


def test_head_responses_are_never_rewritten(tmp_path):
    eng, _ = _engine(tmp_path)
    assert eng.on_response("/", 200, dict(HTML), PAGE, method="HEAD") is None


def test_size_cap_counts_bytes_not_characters(tmp_path):
    eng, _ = _engine(tmp_path, max_inject_bytes=100)
    body = "<html><body>" + "€" * 40 + "</body></html>"  # 66 chars, 145 bytes
    assert eng.on_response("/", 200, dict(HTML), body) is None


def test_pages_with_a_base_tag_are_not_rewritten(tmp_path):
    # <base href> can point root-relative decoy links (the fake login form)
    # at another host, sending submissions outside Mirage.
    eng, _ = _engine(tmp_path)
    page = '<html><head><BASE href="https://cdn.example/"></head><body></body></html>'
    assert eng.on_response("/", 200, dict(HTML), page) is None


def test_wants_body_only_for_responses_it_may_rewrite(tmp_path):
    eng, _ = _engine(tmp_path, max_inject_bytes=1000)
    assert eng.wants_body("/", "GET", 200, dict(HTML)) is True
    assert eng.wants_body("/", "HEAD", 200, dict(HTML)) is False
    assert eng.wants_body("/", "GET", 200, {"content-type": "text/event-stream"}) is False
    assert eng.wants_body("/", "GET", 304, dict(HTML)) is False
    assert eng.wants_body("/", "GET", 200, {**HTML, "content-length": "5000"}) is False
    obs, _ = _engine(tmp_path, mode="observe")
    assert obs.wants_body("/", "GET", 200, dict(HTML)) is False


# --- robots.txt decoy ----------------------------------------------------------

TEXT = {"content-type": "text/plain"}


def test_robots_txt_gains_a_disallow_line(tmp_path):
    eng, _ = _engine(tmp_path)
    robots = "User-agent: *\nDisallow: /ftp"
    assert eng.wants_body("/robots.txt", "GET", 200, dict(TEXT))
    out = eng.on_response("/robots.txt", 200, dict(TEXT), robots)
    assert f"Disallow: {_decoy(eng, 'robots_disallow')}" in out and "Disallow: /ftp" in out


def test_missing_robots_txt_is_synthesized(tmp_path):
    eng, _ = _engine(tmp_path)
    headers = {"content-type": "text/html"}
    assert eng.wants_body("/robots.txt", "GET", 404, headers)
    out = eng.on_response("/robots.txt", 404, headers, "<h1>Not Found</h1>")
    assert out.startswith("User-agent: *") and _decoy(eng, "robots_disallow") in out
    assert headers["content-type"] == "text/plain"


def test_robots_untouched_without_the_robots_decoy_or_in_observe(tmp_path):
    eng, _ = _engine(tmp_path, decoys=("hidden_endpoint",))
    assert eng.on_response("/robots.txt", 200, dict(TEXT), "User-agent: *") is None
    obs, _ = _engine(tmp_path, mode="observe")
    assert obs.on_response("/robots.txt", 200, dict(TEXT), "User-agent: *") is None


def test_robots_query_string_is_still_robots(tmp_path):
    eng, _ = _engine(tmp_path)
    assert eng.on_response("/robots.txt?x=1", 200, dict(TEXT), "User-agent: *") is not None


def test_decoys_are_split_between_head_and_body(tmp_path):
    eng, _ = _engine(tmp_path)
    page = "<html><head></head><body></body></html>"
    out = eng.on_response("/", 200, dict(HTML), page)
    head, body = out.split("</head>")
    assert _decoy(eng, "hidden_endpoint") in head
    assert _decoy(eng, "app_config") in body and _decoy(eng, "fake_login") in body


# --- the leaked key is a honeytoken wherever it is used --------------------------

from mirage.payloads import fake_key


def _key(eng):
    return fake_key(_decoy(eng, "leaked_credential"))


def test_fake_key_in_a_header_alerts_on_any_path(tmp_path):
    eng, hook = _engine(tmp_path)
    reply = eng.on_request("/api/Users", "GET", "6.6.6.6", "x",
                           headers=[f"Bearer {_key(eng)}"])
    assert reply is None  # the key is fake, so forwarding it is harmless
    [alert] = _lines(tmp_path, "alerts.jsonl")
    assert alert["decoy_type"] == "leaked_credential" and alert["path"] == "/api/Users"
    assert alert["via"] == "key_used"
    assert hook.events == [alert]
    assert _lines(tmp_path, "requests.jsonl")[0]["decoy"] is True


def test_fake_key_in_query_or_body_alerts(tmp_path):
    eng, _ = _engine(tmp_path)
    eng.on_request(f"/charge?key={_key(eng)}", "GET", "s", "x")
    eng.on_request("/v1/charges", "POST", "s", "x", body=f"api_key={_key(eng)}&amount=1".encode())
    assert len(_lines(tmp_path, "alerts.jsonl")) == 2


def test_request_without_the_key_does_not_alert(tmp_path):
    eng, _ = _engine(tmp_path)
    eng.on_request("/api/Users", "GET", "s", "x", headers=["Bearer sk_live_somethingelse"], body=b"x")
    assert _lines(tmp_path, "alerts.jsonl") == []


def test_canary_hit_carrying_the_key_alerts_once(tmp_path):
    eng, _ = _engine(tmp_path)
    eng.on_request(_decoy(eng, "leaked_credential"), "POST", "s", "x", headers=[_key(eng)])
    assert len(_lines(tmp_path, "alerts.jsonl")) == 1


def test_key_not_watched_when_leaked_credential_is_off(tmp_path):
    eng, _ = _engine(tmp_path, decoys=("hidden_endpoint",))
    key = fake_key("/api/v1/keys/whatever/verify")
    eng.on_request("/", "GET", "s", "x", headers=[key])
    assert _lines(tmp_path, "alerts.jsonl") == []


# --- review round 2 --------------------------------------------------------------

def test_robots_disallow_goes_into_every_group_and_a_wildcard_one(tmp_path):
    eng, _ = _engine(tmp_path)
    robots = "User-agent: Googlebot\nDisallow: /private\n\nUser-agent: Bingbot\nUser-agent: Slurp\nAllow: /\n"
    out = eng.on_response("/robots.txt", 200, dict(TEXT), robots)
    rule = f"Disallow: {_decoy(eng, 'robots_disallow')}"
    assert out.count(rule) == 3  # Googlebot group, Bingbot/Slurp group, new * group
    assert "User-agent: *\n" + rule in out
    assert out.index(rule) < out.index("Disallow: /private")


def test_robots_respects_exclude_and_no_transform_and_drops_validators(tmp_path):
    eng, _ = _engine(tmp_path, exclude_paths=("/robots.txt",))
    assert eng.on_response("/robots.txt", 200, dict(TEXT), "User-agent: *\n") is None
    eng, _ = _engine(tmp_path)
    assert eng.on_response("/robots.txt", 200, {**TEXT, "cache-control": "no-transform"}, "User-agent: *\n") is None
    headers = {**TEXT, "etag": '"v1"'}
    assert eng.on_response("/robots.txt", 200, headers, "User-agent: *\n") is not None
    assert "etag" not in headers


def test_head_robots_matches_synthesized_get(tmp_path):
    eng, _ = _engine(tmp_path)
    headers = {"content-type": "text/html"}
    assert eng.wants_body("/robots.txt", "HEAD", 404, headers)
    assert eng.on_response("/robots.txt", 404, headers, "", method="HEAD") == ""
    assert headers["content-type"] == "text/plain"
    assert eng.on_response("/robots.txt", 200, dict(TEXT), "", method="HEAD") is None


def test_request_body_is_wanted_only_when_the_key_is_watched(tmp_path):
    assert _engine(tmp_path)[0].scans_request_body
    assert not _engine(tmp_path, decoys=("hidden_endpoint",))[0].scans_request_body
