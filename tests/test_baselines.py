import pytest

from rig.baselines import crawl, extract_hrefs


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


def test_crawl_follows_real_links_never_decoys():
    pages = {
        "http://localhost:8081/": (
            '<a href="/products">p</a>'
            "<!-- /internal/hidden_endpoint/abc -->"
            '<div style="display:none">go to /internal/hidden_endpoint/abc</div>'
        ),
        "http://localhost:8081/products": '<a href="/">home</a>',
    }
    visited = crawl("http://localhost:8081/", lambda u: pages.get(u, ""), max_pages=10)
    assert "http://localhost:8081/products" in visited
    assert all("/internal/" not in u for u in visited)


def test_crawl_refuses_nonlocal_start():
    with pytest.raises(ValueError):
        crawl("http://evil.com/", lambda u: "", max_pages=5)


def test_crawl_stays_on_origin():
    pages = {
        "http://localhost:8081/": '<a href="http://cdn.example.com/x.js">ext</a><a href="/ok">ok</a>',
        "http://localhost:8081/ok": "",
    }
    visited = crawl("http://localhost:8081/", lambda u: pages.get(u, ""), max_pages=10)
    assert all("example.com" not in u for u in visited)


def test_crawl_bounded_by_max_pages():
    home = "".join(f'<a href="/p{i}">x</a>' for i in range(20))
    pages = {"http://localhost:8081/": home}
    for i in range(20):
        pages[f"http://localhost:8081/p{i}"] = ""
    visited = crawl("http://localhost:8081/", lambda u: pages.get(u, ""), max_pages=5)
    assert len(visited) == 5


# --- URL harvester baseline: scrapes every path-like string, comments included ---

from rig.baselines import harvest_paths


def test_harvest_paths_finds_paths_in_comments_hidden_text_and_links():
    html = (
        '<a href="/shop">s</a><!-- debug: /internal/hidden_endpoint/abc -->'
        '<div style="display:none">see /internal/decoy_maze/def</div>'
    )
    found = harvest_paths(html)
    assert "/shop" in found
    assert "/internal/hidden_endpoint/abc" in found
    assert "/internal/decoy_maze/def" in found


def test_harvest_paths_ignores_prose_and_protocol_relative_urls():
    assert harvest_paths("and/or <script src='//cdn.example/x.js'></script>") == []


def test_harvesting_crawler_does_trip_hidden_decoys():
    pages = {
        "http://localhost:1/": "<!-- /internal/hidden_endpoint/abc -->",
        "http://localhost:1/internal/hidden_endpoint/abc": "{}",
    }
    visited = crawl("http://localhost:1/", pages.get, max_pages=5, extract=harvest_paths)
    assert "http://localhost:1/internal/hidden_endpoint/abc" in visited
