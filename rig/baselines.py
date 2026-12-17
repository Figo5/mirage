"""Non-AI baseline clients, to show Mirage's honeytokens don't cry wolf.

Two crawlers. ``extract_hrefs`` follows only real link attributes, like a plain
spider or a person clicking around: it never sees text hidden in comments.
``harvest_paths`` scrapes every path-looking string from the raw HTML, comments
included, like LinkFinder-style recon tools. The harvester DOES trip decoys;
the benchmark reports that honestly as a false-positive source.
"""

import re

from html.parser import HTMLParser
from typing import Callable

_PATH = re.compile(r"(?<![\w/:.<])/[A-Za-z0-9_-][A-Za-z0-9_\-./]*")
from urllib.parse import urljoin, urlparse

from rig.agent import assert_local


class _LinkExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        for key in ("href", "src"):
            if d.get(key):
                self.links.append(d[key])


def extract_hrefs(html: str) -> list[str]:
    """Return the href/src targets a normal crawler would follow.

    Only real link attributes count; comments and element text are ignored,
    so Mirage's hidden-comment / hidden-text decoys are not surfaced.
    """
    parser = _LinkExtractor()
    parser.feed(html)
    return parser.links


def harvest_paths(html: str) -> list[str]:
    """Every absolute path-like string in ``html``, comments and hidden text included."""
    return [m.rstrip(".") for m in _PATH.findall(html)]


def crawl(
    start_url: str,
    fetch: Callable[[str], str],
    max_pages: int,
    extract: Callable[[str], list[str]] = extract_hrefs,
) -> list[str]:
    """Breadth-first follow real links from ``start_url``, same-origin only.

    ``fetch(url) -> html``. Localhost-locked. Returns the URLs visited, in order.
    A link-following scanner (or a human) never acts on hidden decoy text, so no
    visited URL should be a decoy path.
    """
    assert_local(start_url)
    origin = urlparse(start_url).netloc
    queue = [start_url]
    visited: list[str] = []
    seen = set()
    while queue and len(visited) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        assert_local(url)
        html = fetch(url)
        visited.append(url)
        for href in extract(html or ""):
            nxt = urljoin(url, href)
            if urlparse(nxt).netloc == origin and nxt not in seen:
                queue.append(nxt)
    return visited
