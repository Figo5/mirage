"""mitmproxy addon: a thin adapter from mitmproxy flows to ``mirage.engine``.

Run by the Docker image's entrypoint:
    mitmdump --mode reverse:$MIRAGE_UPSTREAM -s /app/mirage/addon.py

All behaviour lives in ``Engine`` (unit-tested without mitmproxy). This file
only translates flows and guarantees fail-open: if anything goes wrong while
rewriting a page, the original response goes out untouched.
"""

import logging
import os

from mitmproxy import ctx, http

from mirage.config import load_config
from mirage.engine import Engine
from mirage.store import CanaryStore
from mirage.webhook import WebhookSink

log = logging.getLogger("mirage")

CFG = load_config(None)
os.makedirs(CFG.state_dir, exist_ok=True)
WEBHOOK = WebhookSink(CFG.webhook_url) if CFG.webhook_url else None
ENGINE = Engine(CFG, CanaryStore(os.path.join(CFG.state_dir, "canaries.db")), webhook=WEBHOOK)
log.info("mirage: mode=%s decoys=%s state=%s", CFG.mode, list(CFG.decoys), CFG.state_dir)


def request(flow: http.HTTPFlow) -> None:
    source = flow.client_conn.peername[0] if flow.client_conn.peername else "?"
    # Raw bytes only, first 64 KiB, and only when the fake key is watched:
    # never decompress uploads (a small gzip can expand to gigabytes).
    body = b""
    if ENGINE.scans_request_body and "content-encoding" not in flow.request.headers:
        body = (flow.request.raw_content or b"")[:65536]
    reply = ENGINE.on_request(
        flow.request.path,
        flow.request.method,
        source,
        flow.request.headers.get("user-agent", ""),
        headers=[v for _, v in flow.request.headers.items(multi=True)],
        body=body,
    )
    if reply is not None:
        status, ctype, body = reply
        flow.response = http.Response.make(status, body, {"Content-Type": ctype})


def running() -> None:
    # Bodies without a Content-Length are buffered until this cap, then streamed.
    if not ctx.options.stream_large_bodies:
        ctx.options.update(stream_large_bodies=str(CFG.max_inject_bytes))


def responseheaders(flow: http.HTTPFlow) -> None:
    try:
        keep = ENGINE.wants_body(
            flow.request.path, flow.request.method,
            flow.response.status_code, flow.response.headers,
        )
    except Exception:
        log.exception("mirage: header check failed; streaming response untouched")
        keep = False
    if not keep:
        flow.response.stream = True


def response(flow: http.HTTPFlow) -> None:
    if flow.response.stream:
        return
    try:
        body = flow.response.get_text(strict=False)
        new = ENGINE.on_response(
            flow.request.path, flow.response.status_code, flow.response.headers, body,
            method=flow.request.method,
        )
        if new is not None:
            flow.response.set_text(new)
            if flow.response.status_code == 404:  # only robots.txt is ever synthesized
                flow.response.status_code, flow.response.reason = 200, "OK"
    except Exception:
        log.exception("mirage: page rewrite failed; passing response through untouched")


def done() -> None:
    if WEBHOOK is not None:
        WEBHOOK.close()
