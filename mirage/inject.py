"""Inject deception snippets into HTML response bodies.

Only ``text/html`` responses are touched; everything else passes through
unchanged so JSON APIs, images and binaries are never corrupted.
"""

import re

_HEAD_CLOSE = re.compile(r"</head\s*>", re.IGNORECASE)
_SCRIPT = re.compile(r"<script\b", re.IGNORECASE)



def inject_html(
    body: str, content_type: str, payloads: list[tuple[str, str]], head=()
) -> str:
    """Return ``body`` with each payload's snippet inserted before the final
    ``</body>``, and each ``head`` snippet before the first ``</head>``.

    Non-HTML content types are returned unchanged. The media type is matched
    exactly (so ``text/html+json`` is not treated as HTML). HTML without a
    closing ``</body>`` tag gets the snippets appended at the end.
    """
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime != "text/html":
        return body
    if not payloads and not head:
        return body

    head_html = "".join(s for _, s in head)
    close = _HEAD_CLOSE.search(body)
    if close and head_html:
        # Before the head's first <script>: a "</head>" inside script text is
        # not the real tag, and splitting a script breaks the site.
        i = close.start()
        script = _SCRIPT.search(body, 0, i)
        if script:
            i = script.start()
        body = body[:i] + head_html + body[i:]
    elif head_html:
        payloads = list(head) + list(payloads)
    snippets = "".join(snippet for _, snippet in payloads)
    idx = body.rfind("</body>")
    if idx != -1:
        return body[:idx] + snippets + body[idx:]
    return body + snippets


def _matches(path: str, prefix: str) -> bool:
    """Segment-aware prefix match: ``/shop`` covers ``/shop/x``, not ``/shopping``."""
    if prefix == "/" or path == prefix:
        return True
    return path.startswith(prefix if prefix.endswith("/") else prefix + "/")


def should_inject(path: str, include: tuple[str, ...], exclude: tuple[str, ...]) -> bool:
    """True if ``path`` is opted in by ``include`` and not opted out by ``exclude``."""
    clean = path.split("?", 1)[0]
    if any(_matches(clean, p) for p in exclude):
        return False
    return any(_matches(clean, p) for p in include)


def mutation_allowed(status: int, headers, body_len: int, max_bytes: int) -> bool:
    """Only touch complete, ordinary HTML pages the origin allows us to transform.

    ``headers`` is any case-insensitive mapping (mitmproxy ``Headers``) or a dict
    with lowercase keys.
    """
    if status != 200 or body_len > max_bytes:
        return False
    mime = headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if mime != "text/html":
        return False
    return "no-transform" not in headers.get("cache-control", "").lower()


def scrub_validators(headers) -> None:
    """Drop headers that vouch for the exact original bytes, which we changed."""
    for name in ("etag", "content-md5"):
        if name in headers:
            del headers[name]
