"""Inject deception snippets into HTML response bodies.

Only ``text/html`` responses are touched; everything else passes through
unchanged so JSON APIs, images and binaries are never corrupted.
"""


def inject_html(body: str, content_type: str, payloads: list[tuple[str, str]]) -> str:
    """Return ``body`` with each payload's snippet inserted before the final
    ``</body>``.

    Non-HTML content types are returned unchanged. The media type is matched
    exactly (so ``text/html+json`` is not treated as HTML). HTML without a
    closing ``</body>`` tag gets the snippets appended at the end.
    """
    mime = content_type.split(";", 1)[0].strip().lower()
    if mime != "text/html":
        return body
    if not payloads:
        return body

    snippets = "".join(snippet for _, snippet in payloads)
    idx = body.rfind("</body>")
    if idx != -1:
        return body[:idx] + snippets + body[idx:]
    return body + snippets
