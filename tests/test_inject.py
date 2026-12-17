from proxy.inject import inject_html


def test_injects_snippets_into_html_body():
    out = inject_html(
        "<html><body>hi</body></html>", "text/html", [("/p", "<!--decoy /p-->")]
    )
    assert "<!--decoy /p-->" in out
    assert "hi" in out
    # injected before the closing body tag
    assert out.index("<!--decoy /p-->") < out.index("</body>")


def test_non_html_passes_through_unchanged():
    raw = '{"a":1}'
    assert inject_html(raw, "application/json", [("/p", "x")]) == raw


def test_html_without_body_tag_does_not_crash():
    out = inject_html("<p>no body</p>", "text/html", [("/p", "MARK")])
    assert "MARK" in out
    assert "no body" in out


def test_content_type_with_charset_still_injects():
    out = inject_html(
        "<body>x</body>", "text/html; charset=utf-8", [("/p", "MARK")]
    )
    assert "MARK" in out


def test_empty_payload_list_returns_body_unchanged():
    body = "<html><body>hi</body></html>"
    assert inject_html(body, "text/html", []) == body
