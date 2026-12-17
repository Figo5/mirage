"""Inject deception snippets into HTML response bodies.

Only ``text/html`` responses are touched; everything else passes through
unchanged so JSON APIs, images and binaries are never corrupted.
"""


def inject_html(body: str, content_type: str, payloads: list[tuple[str, str]]) -> str:
    """Return ``body`` with each payload's snippet inserted before ``</body>``.

    Non-HTML content types are returned unchanged. HTML without a closing
    ``</body>`` tag gets the snippets appended at the end.
    """
    if not content_type.lower().startswith("text/html"):
        return body
    if not payloads:
        return body

    snippets = "".join(snippet for _, snippet in payloads)
    if "</body>" in body:
        return body.replace("</body>", snippets + "</body>", 1)
    return body + snippets
