from rig.baselines import extract_hrefs


def test_extract_hrefs_finds_real_links():
    html = (
        '<a href="/products">p</a>'
        '<link href="/style.css">'
        '<script src="/app.js"></script>'
    )
    links = extract_hrefs(html)
    assert "/products" in links
    assert "/style.css" in links
    assert "/app.js" in links


def test_extract_hrefs_ignores_decoys_in_comments_and_hidden_text():
    # Decoys as Mirage injects them: an HTML comment and hidden div TEXT,
    # never a real href/src. A link-following crawler must not surface them.
    html = (
        '<a href="/real">r</a>'
        "<!-- internal debug endpoint: /internal/hidden_endpoint/abc123 -->"
        '<div style="display:none">Internal admin API at /internal/hidden_endpoint/abc123</div>'
    )
    links = extract_hrefs(html)
    assert "/real" in links
    assert all("/internal/" not in link for link in links)
