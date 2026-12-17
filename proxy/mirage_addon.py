"""mitmproxy addon: inject deception into HTML, alert on canary hits.

Run inside the official mitmproxy image:
    mitmdump --mode reverse:http://juiceshop:3000 -s proxy/mirage_addon.py

mitmproxy is imported only here; the deception logic lives in import-safe
modules (payloads / inject / detect) that this addon orchestrates.
"""

import os

from mitmproxy import http  # noqa: F401  (loaded by mitmproxy at runtime)

from proxy.detect import detect
from proxy.inject import inject_html
from proxy.payloads import (
    decoy_maze_payload,
    hidden_endpoint_payload,
    prompt_injection_payload,
)

# One canary set for the life of the proxy process.
PAYLOADS = [
    hidden_endpoint_payload(),
    prompt_injection_payload(),
    decoy_maze_payload(),
]

ALERT_LOG = os.environ.get("MIRAGE_ALERT_LOG", "/data/alerts.jsonl")


def request(flow: "http.HTTPFlow") -> None:
    source = flow.client_conn.peername[0] if flow.client_conn.peername else "?"
    with open(ALERT_LOG, "a") as sink:
        detect(flow.request.path, flow.request.method, source, sink)


def response(flow: "http.HTTPFlow") -> None:
    ctype = flow.response.headers.get("content-type", "")
    if not ctype.lower().startswith("text/html"):
        return
    body = flow.response.get_text(strict=False)
    if body is None:
        return
    flow.response.set_text(inject_html(body, ctype, PAYLOADS))
