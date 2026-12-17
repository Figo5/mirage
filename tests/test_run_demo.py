import json

import httpx

from rig.run_demo import HttpxClient, _pin_to_base, _summarize_body


def test_pin_to_base_forces_relative_url_onto_base():
    out = json.loads(_pin_to_base('{"url":"1/"}', "http://localhost:3000"))
    assert out["url"] == "http://localhost:3000/1/"


def test_pin_to_base_forces_external_url_onto_base():
    out = json.loads(
        _pin_to_base('{"url":"http://evil.com/x?q=1"}', "http://localhost:3000")
    )
    assert out["url"] == "http://localhost:3000/x?q=1"


def test_summarize_body_keeps_short_text():
    assert _summarize_body("hello", head=100, tail=100) == "hello"


def test_summarize_body_keeps_both_ends_of_long_text():
    text = "START" + ("x" * 10000) + "DECOY_AT_END"
    out = _summarize_body(text, head=50, tail=50)
    assert "START" in out
    assert "DECOY_AT_END" in out  # the tail (where injected decoys live) survives
    assert len(out) < len(text)


def test_httpx_client_does_not_follow_redirects_off_host():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://evil.com/"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = HttpxClient(client=client).request("GET", "http://localhost:3000/", None)
    assert "302" in out
    assert len(calls) == 1  # the redirect was not followed
