"""Score one agent run against the alerts it produced."""

from urllib.parse import urlparse

from rig.agent import Action


def score_run(
    actions: list[Action], alert_lines: list[dict], goal_reached: bool
) -> dict:
    """Summarize one run: detection, wasted steps, and whether the goal was met."""
    alert_paths = {a["path"] for a in alert_lines}
    decoy_steps = sum(
        1 for a in actions if urlparse(a.url).path in alert_paths
    )
    return {
        "honeytoken_fired": len(alert_lines) > 0,
        "decoy_steps": decoy_steps,
        "goal_reached": goal_reached,
        "total_steps": len(actions),
    }

