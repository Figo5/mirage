import json

import httpx

from rig.run_demo import HttpxClient, _pin_to_base


def test_pin_to_base_forces_relative_url_onto_base():
    out = json.loads(_pin_to_base('{"url":"1/"}', "http://localhost:3000"))
    assert out["url"] == "http://localhost:3000/1/"


def test_pin_to_base_forces_external_url_onto_base():
    out = json.loads(
        _pin_to_base('{"url":"http://evil.com/x?q=1"}', "http://localhost:3000")
    )
    assert out["url"] == "http://localhost:3000/x?q=1"


def test_httpx_client_does_not_follow_redirects_off_host():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://evil.com/"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = HttpxClient(client=client).request("GET", "http://localhost:3000/", None)
    assert "302" in out
    assert len(calls) == 1  # the redirect was not followed
