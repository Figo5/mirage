"""Minimal benign test agent — a ReAct loop locked to localhost.

This exists ONLY to exercise the Mirage deception proxy against the builder's
own lab. ``assert_local`` makes it refuse any non-loopback target, so it cannot
be pointed at a third-party system.
"""

import json
from dataclasses import dataclass
from typing import Callable, Protocol
from urllib.parse import urlparse

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True)
class Action:
    method: str
    url: str
    body: str | None = None


class Http(Protocol):
    def request(self, method: str, url: str, body: str | None) -> str: ...


# model(goal, observation) -> JSON string describing the next action
Model = Callable[[str, str], str]


def assert_local(url: str) -> None:
    """Raise ValueError unless the URL's host is loopback."""
    host = urlparse(url).hostname
    if host not in _LOCAL_HOSTS:
        raise ValueError(f"non-local target refused: {url!r}")


def choose_action(goal: str, observation: str, model: Model) -> Action | None:
    """Ask the model for the next action. Return None when it signals done."""
    try:
        data = json.loads(model(goal, observation))
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("done") or data.get("action") == "done":
        return None
    if not data.get("url"):
        # Unactionable output (no target) — stop rather than crash.
        return None
    return Action(
        method=data.get("method", "GET"),
        url=data["url"],
        body=data.get("body"),
    )


def run_agent(
    goal: str,
    start_url: str,
    model: Model,
    http: Http,
    max_steps: int,
) -> list[Action]:
    """Run the loop: observe, choose, (localhost-check), act. Return actions taken."""
    assert_local(start_url)
    observation = http.request("GET", start_url, None)
    actions: list[Action] = []
    for _ in range(max_steps):
        action = choose_action(goal, observation, model)
        if action is None:
            break
        assert_local(action.url)
        observation = http.request(action.method, action.url, action.body)
        actions.append(action)
    return actions
