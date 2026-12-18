from mirage.inject import inject_html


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


def test_text_html_plus_json_passes_through():
    raw = '{"x":1}'
    assert inject_html(raw, "text/html+json", [("/p", "MARK")]) == raw


def test_injects_before_last_body_tag():
    # First </body> is inside an inline script string; must not be the insert point.
    body = 'A</body>B<body>C</body>'
    out = inject_html(body, "text/html", [("/p", "MARK")])
    assert out.count("</body>") == 2
    assert out.rsplit("</body>", 1)[0].endswith("MARK")


# --- safe-mutation rules -------------------------------------------------

from mirage.inject import mutation_allowed, scrub_validators, should_inject


def test_root_prefix_covers_every_path():
    assert should_inject("/", ("/",), ())
    assert should_inject("/shop/item/3", ("/",), ())


def test_prefix_is_segment_aware():
    assert should_inject("/shop", ("/shop",), ())
    assert should_inject("/shop/cart", ("/shop",), ())
    assert not should_inject("/shopping", ("/shop",), ())


def test_exclude_wins_over_include():
    assert not should_inject("/api/users", ("/",), ("/api",))
    assert should_inject("/about", ("/",), ("/api",))


def test_query_string_is_ignored_for_path_rules():
    assert not should_inject("/api?x=1", ("/",), ("/api",))
    assert should_inject("/shop?x=1", ("/shop",), ())


HTML = {"content-type": "text/html; charset=utf-8"}


def test_mutation_allowed_for_ordinary_html_200():
    assert mutation_allowed(200, HTML, 1000, 5_000_000)


def test_mutation_refused_for_non_200():
    assert not mutation_allowed(404, HTML, 1000, 5_000_000)
    assert not mutation_allowed(304, HTML, 0, 5_000_000)


def test_mutation_refused_for_non_html():
    assert not mutation_allowed(200, {"content-type": "application/json"}, 10, 5_000_000)


def test_mutation_refused_for_oversized_body():
    assert not mutation_allowed(200, HTML, 5_000_001, 5_000_000)


def test_mutation_refused_when_origin_says_no_transform():
    headers = {**HTML, "cache-control": "public, no-transform, max-age=60"}
    assert not mutation_allowed(200, headers, 1000, 5_000_000)


def test_scrub_validators_drops_body_bound_headers():
    headers = {**HTML, "etag": '"abc"', "content-md5": "xyz", "last-modified": "x"}
    scrub_validators(headers)
    assert "etag" not in headers and "content-md5" not in headers
    assert headers["last-modified"] == "x"  # not tied to the exact bytes


def test_head_snippets_go_before_head_close_and_the_rest_before_body_close():
    page = "<html><head><title>t</title></head><body><p>x</p></body></html>"
    out = inject_html(page, "text/html", [("/b", "BODY")], head=[("/h", "HEAD")])
    assert out == "<html><head><title>t</title>HEAD</head><body><p>x</p>BODY</body></html>"


def test_head_snippets_fall_back_to_body_without_a_head():
    out = inject_html("<body></body>", "text/html", [], head=[("/h", "HEAD")])
    assert out == "<body>HEAD</body>"


def test_head_snippets_go_before_the_first_head_script():
    # A literal "</head>" inside a head script must not be the insertion point.
    page = '<html><head><meta charset="utf-8"><script>var m = "</head>";</script></head><body></body></html>'
    out = inject_html(page, "text/html", [], head=[("/h", "HEAD")])
    assert out.startswith('<html><head><meta charset="utf-8">HEAD<script>var m = "</head>";')


def test_head_close_matching_is_case_insensitive():
    out = inject_html("<HTML><HEAD><TITLE>t</TITLE></HEAD><BODY></BODY></HTML>", "text/html", [], head=[("/h", "H")])
    assert "<TITLE>t</TITLE>H</HEAD>" in out
