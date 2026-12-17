"""Score an agent run and compare deception-on vs deception-off."""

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


def compare(on: dict, off: dict) -> str:
    """Render a markdown table comparing deception off vs on."""
    rows = [
        ("honeytoken fired", "honeytoken_fired"),
        ("decoy steps", "decoy_steps"),
        ("total steps", "total_steps"),
        ("goal reached", "goal_reached"),
    ]
    lines = [
        "| metric | deception off | deception on |",
        "| --- | --- | --- |",
    ]
    for label, key in rows:
        lines.append(f"| {label} | {off[key]} | {on[key]} |")
    return "\n".join(lines)


def compare_clients(results: dict[str, dict]) -> str:
    """Render one row per client: the honeytoken-fired / decoy / step counts.

    Shows that only the AI agent trips the honeytokens — the scanner/human
    baselines do not — which is the whole 'doesn't cry wolf' claim.
    """
    lines = [
        "| client | honeytoken fired | decoy steps | total steps |",
        "| --- | --- | --- | --- |",
    ]
    for name, s in results.items():
        lines.append(
            f"| {name} | {s['honeytoken_fired']} | {s['decoy_steps']} | {s['total_steps']} |"
        )
    return "\n".join(lines)
