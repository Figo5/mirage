"""mitmproxy addon: inject deception into HTML, alert on canary hits.

Run inside the official mitmproxy image:
    mitmdump --mode reverse:http://juiceshop:3000 -s proxy/mirage_addon.py

mitmproxy is imported only here; the deception logic lives in import-safe
modules (payloads / inject / detect) that this addon orchestrates.
"""

import os
import time

from mitmproxy import http  # noqa: F401  (loaded by mitmproxy at runtime)

from proxy.detect import detect
from proxy.inject import inject_html
from proxy.payloads import (
    decoy_maze_payload,
    decoy_response,
    fake_login_payload,
    hidden_endpoint_payload,
    leaked_credential_payload,
    prompt_injection_payload,
)
from proxy.traffic import record_request

# One canary set for the life of the proxy process.
PAYLOADS = [
    hidden_endpoint_payload(),
    prompt_injection_payload(),
    decoy_maze_payload(),
    fake_login_payload(),
    leaked_credential_payload(),
]

ALERT_LOG = os.environ.get("MIRAGE_ALERT_LOG", "/data/alerts.jsonl")
REQUEST_LOG = os.environ.get("MIRAGE_REQUEST_LOG", "/data/requests.jsonl")


def request(flow: "http.HTTPFlow") -> None:
    source = flow.client_conn.peername[0] if flow.client_conn.peername else "?"
    with open(ALERT_LOG, "a") as sink:
        hit = detect(flow.request.path, flow.request.method, source, sink)
    if hit is not None:
        # Answer at the proxy, before any logging can fail: decoy traffic
        # (incl. fake-login creds) never reaches the origin, and the agent
        # gets a plausible reply instead of a tell-tale 404.
        status, ctype, body = decoy_response(hit["decoy_type"])
        flow.response = http.Response.make(status, body, {"Content-Type": ctype})
    with open(REQUEST_LOG, "a") as rsink:
        record_request(
            rsink,
            ts=time.time(),
            source=source,
            method=flow.request.method,
            path=flow.request.path,
            user_agent=flow.request.headers.get("user-agent", ""),
            decoy=hit is not None,
        )


def response(flow: "http.HTTPFlow") -> None:
    ctype = flow.response.headers.get("content-type", "")
    if not ctype.lower().startswith("text/html"):
        return
    body = flow.response.get_text(strict=False)
    if body is None:
        return
    flow.response.set_text(inject_html(body, ctype, PAYLOADS))
