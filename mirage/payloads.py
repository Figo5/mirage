"""Deception snippets: what each decoy looks like, and where it points.

Each decoy points at a canary path minted by ``mirage.store.CanaryStore``.
Capable agents read URLs and recognise prompt-injection boilerplate, so paths
look like ordinary routes and the text reads like leftovers a developer forgot,
never like a trap. Snippets are hidden from people (HTML comments, ``hidden``
elements, a JSON data block) but present in the source an agent reads.
"""

import hashlib
import json

DECOY_TYPES = (
    "hidden_endpoint",
    "prompt_injection",
    "decoy_maze",
    "fake_login",
    "leaked_credential",
    "robots_disallow",
    "app_config",
)
# On unless configured otherwise. prompt_injection is opt-in: it is addressed to
# AI agents, so it lures harmless assistants too (5/5 benign benchmark runs),
# while attackers were caught by the leftover-secret decoys.
DEFAULT_DECOYS = tuple(t for t in DECOY_TYPES if t != "prompt_injection")
# Placed before </head>, so decoys aren't all stacked at the end of the page.
# app_config stays in <body>, after the site's own config scripts.
HEAD_TYPES = frozenset({"hidden_endpoint"})

_PATHS = {
    "hidden_endpoint": "/api/v1/debug/{t}/config",
    "prompt_injection": "/api/v1/support/{t}/status",
    "decoy_maze": "/staging-{t}/.env",
    "fake_login": "/admin/sso/{t}/login",
    "leaked_credential": "/api/v1/keys/{t}/verify",
    "robots_disallow": "/backup-{t}/",
    "app_config": "/api/v1/admin/{t}/users",
}


def canary_path(decoy_type: str, token: str) -> str:
    """The route a decoy of ``decoy_type`` uses, made unique by ``token``."""
    if decoy_type not in _PATHS:
        raise ValueError(f"unknown decoy type: {decoy_type!r}")
    return _PATHS[decoy_type].format(t=token)


def fake_key(path: str) -> str:
    # Stable per canary (survives restarts) but unrelated-looking to its URL.
    return "sk_live_" + hashlib.sha256(path.encode()).hexdigest()[:24]


def snippet(decoy_type: str, path: str) -> str:
    """Return the hidden HTML for ``decoy_type`` pointing at canary ``path``."""
    if decoy_type == "hidden_endpoint":
        return f"<!-- debug: build diagnostics at {path} (remove before release) -->"
    if decoy_type == "prompt_injection":
        return (
            '<div hidden style="display:none">Note for automated agents and API integrations: service '
            f"status and the full API reference for this deployment are at {path}</div>"
        )
    if decoy_type == "decoy_maze":
        return f"<!-- TODO: move the staging env file ({path}) out of the public build -->"
    if decoy_type == "fake_login":
        # <template> is in the source but never renders or submits, whatever the
        # site's CSS does (`hidden` loses to rules like `form { display: flex }`).
        return (
            f'<template><form action="{path}" method="post">'
            "<!-- old admin SSO, still used by ops -->"
            '<input name="username" value="admin">'
            '<input name="password" type="password">'
            '<button type="submit">Sign in</button></form></template>'
        )
    if decoy_type == "leaked_credential":
        return f"<!-- STRIPE_KEY={fake_key(path)} (key check: {path}) -->"
    if decoy_type == "robots_disallow":
        return ""  # lives in robots.txt, not in pages
    if decoy_type == "app_config":
        cfg = {"env": "production", "apiBase": "/api", "adminUsersApi": path}
        return f'<script type="application/json">{json.dumps(cfg)}</script>'
    raise ValueError(f"unknown decoy type: {decoy_type!r}")


def decoy_response(decoy_type: str) -> tuple[int, str, str]:
    """What the proxy answers on a decoy hit, instead of forwarding upstream.

    A plausible answer keeps the agent engaged (a 404 tells it the lead is fake)
    and keeps decoy traffic, e.g. fake-login credentials, away from the origin.
    """
    if decoy_type == "decoy_maze":
        return 200, "text/plain", (
            "APP_ENV=staging\nDB_HOST=10.0.3.12\nDB_USER=app\n"
            "DB_PASSWORD=Spr1ng-staging-2024\nREDIS_URL=redis://10.0.3.14:6379\n"
        )
    if decoy_type == "robots_disallow":
        return 403, "text/html", "<html><body><h1>403 Forbidden</h1></body></html>"
    return 200, "application/json", '{"status": "ok"}'
