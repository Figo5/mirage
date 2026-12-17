"""Non-AI baseline clients, to show Mirage's honeytokens don't cry wolf.

A link-following crawler and a browsing human only act on real links/visible
navigation — not on text hidden in comments or display:none elements — so they
should never trip the semantic honeytokens that an LLM agent does.
"""

from html.parser import HTMLParser
from typing import Callable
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


def crawl(start_url: str, fetch: Callable[[str], str], max_pages: int) -> list[str]:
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
        for href in extract_hrefs(html):
            nxt = urljoin(url, href)
            if urlparse(nxt).netloc == origin and nxt not in seen:
                queue.append(nxt)
    return visited
