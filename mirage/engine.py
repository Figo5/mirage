"""Mirage's per-request behaviour, free of mitmproxy so it is fully testable.

``addon.py`` is a thin adapter that feeds mitmproxy flows into an ``Engine``.

Safety order matters: decide and build the decoy reply first (pure, no I/O),
then log. A logging/alerting failure is reported and swallowed; it can never
let decoy traffic through to the origin or break a page.
"""

import logging
import os
import re
import time

from mirage.alerts import record_alert
from mirage.config import Config
from mirage.inject import inject_html, mutation_allowed, scrub_validators, should_inject
from mirage.payloads import HEAD_TYPES, decoy_response, fake_key, snippet
from mirage.store import CanaryStore
from mirage.traffic import record_request, redact_path

log = logging.getLogger("mirage")
_BASE_TAG = re.compile(r"<base\b", re.IGNORECASE)


class Engine:
    def __init__(self, cfg: Config, store: CanaryStore, webhook=None):
        self.cfg = cfg
        self.store = store
        self.webhook = webhook
        self.canaries = store.ensure(cfg.decoys)  # [(decoy_type, path)]
        self._head = [(p, snippet(t, p)) for t, p in self.canaries if t in HEAD_TYPES]
        self._body = [
            (p, snippet(t, p)) for t, p in self.canaries
            if t not in HEAD_TYPES and t != "robots_disallow"
        ]
        self._robots = dict(self.canaries).get("robots_disallow")
        # The leaked key is itself a honeytoken: using it anywhere gives the client away.
        self._keys = [fake_key(p) for t, p in self.canaries if t == "leaked_credential"]
        self._alert_log = os.path.join(cfg.state_dir, "alerts.jsonl")
        self._request_log = os.path.join(cfg.state_dir, "requests.jsonl")

    def on_request(
        self, path: str, method: str, source: str, user_agent: str,
        headers=(), body: bytes = b"",
    ):
        """Return ``(status, content_type, body)`` to answer at the proxy, or None to forward.

        ``headers`` is an iterable of header values; ``body`` the request body.
        """
        clean = path.split("?", 1)[0]
        decoy_type = self.store.lookup(clean)
        reply, via = None, None
        # Canary paths exist only in Mirage, so answer them in every mode: a page
        # served before a rollback to observe must not leak submissions upstream.
        if decoy_type is not None:
            status, ctype, text = decoy_response(decoy_type)
            reply = (status, ctype, "" if method == "HEAD" else text)
        elif self._uses_key(path, headers, body):
            # Forwarded: the key is fake, so the origin just rejects it.
            decoy_type, via = "leaked_credential", "key_used"
        try:
            self._record(path, clean, method, source, user_agent, decoy_type, via)
        except Exception:
            log.exception("mirage: failed to record request %s", clean)
        return reply

    def _uses_key(self, path, headers, body) -> bool:
        if not self._keys:
            return False
        head = body[:65536]  # ponytail: first 64 KiB only; keys sit in small forms/JSON
        for key in self._keys:
            if key in path or key.encode() in head or any(key in v for v in headers):
                return True
        return False

    def _record(self, path, clean, method, source, user_agent, decoy_type, via=None):
        if decoy_type is not None:
            with open(self._alert_log, "a") as sink:
                alert = record_alert(
                    clean, sink, method=method, decoy_type=decoy_type, source=source, via=via
                )
            if self.webhook is not None:
                self.webhook.send(alert)
        with open(self._request_log, "a") as sink:
            record_request(
                sink,
                ts=time.time(),
                source=source,
                method=method,
                path=redact_path(path) if self.cfg.redact_query else path,
                user_agent=user_agent,
                decoy=decoy_type is not None,
            )

    def wants_body(self, path: str, method: str, status: int, headers) -> bool:
        """Decide from headers alone whether a response may be rewritten.

        False means stream it straight through: never buffer downloads, event
        streams or anything else Mirage won't touch.
        """
        if self.cfg.mode != "deceive":
            return False
        if path.split("?", 1)[0] == "/robots.txt":
            return (
                self._robots is not None and method in ("GET", "HEAD") and status in (200, 404)
                and should_inject(path, self.cfg.include_paths, self.cfg.exclude_paths)
                and "no-transform" not in headers.get("cache-control", "").lower()
            )
        if method == "HEAD":
            return False
        if not should_inject(path, self.cfg.include_paths, self.cfg.exclude_paths):
            return False
        try:
            declared = int(headers.get("content-length", "0"))
        except ValueError:
            return False
        return mutation_allowed(status, headers, declared, self.cfg.max_inject_bytes)

    def on_response(
        self, path: str, status: int, headers, body: str | None, method: str = "GET"
    ) -> str | None:
        """Return the new body to send, or None to leave the response untouched.

        ``headers`` is mutated in place (validators scrubbed) only when the body changes.
        """
        if body is None or not self.wants_body(path, method, status, headers):
            return None
        if len(body.encode("utf-8", "surrogatepass")) > self.cfg.max_inject_bytes:
            return None
        if path.split("?", 1)[0] == "/robots.txt":
            return self._robots_txt(status, headers, body, method)
        if _BASE_TAG.search(body):  # <base href> could send decoy links off-site
            return None
        new = inject_html(body, headers.get("content-type", ""), self._body, head=self._head)
        if new == body:
            return None
        scrub_validators(headers)
        return new

    @property
    def scans_request_body(self) -> bool:
        """Whether request bodies are worth reading (only to spot the fake key)."""
        return bool(self._keys)

    def _robots_txt(self, status, headers, body, method="GET"):
        """Add the decoy to every group: compliant crawlers skip it, attackers go there.

        A missing robots.txt (404) gets a minimal one; the adapter turns the 404
        into a 200 when the body changes. HEAD gets the same status, no body.
        """
        rule = f"Disallow: {self._robots}"
        if status == 404:
            headers["content-type"] = "text/plain"
            scrub_validators(headers)
            return "" if method == "HEAD" else f"User-agent: *\n{rule}\n"
        if method == "HEAD":
            return None
        if headers.get("content-type", "").split(";", 1)[0].strip().lower() != "text/plain":
            return None
        scrub_validators(headers)
        return _add_disallow(body, rule)


def _add_disallow(text: str, rule: str) -> str:
    """Insert ``rule`` into every user-agent group (RFC 9309), adding ``*`` if absent."""
    out, in_agents, wildcard = [], False, False
    for line in text.splitlines():
        field = line.split("#", 1)[0].strip()
        is_agent = field.lower().startswith("user-agent:")
        if in_agents and not is_agent:
            out.append(rule)
        if is_agent and field.split(":", 1)[1].strip() == "*":
            wildcard = True
        out.append(line)
        in_agents = is_agent
    if in_agents:
        out.append(rule)
    if not wildcard:
        out += ["", "User-agent: *", rule]
    return "\n".join(out) + "\n"
