"""Classify a traffic source as human, scanner, or AI agent from behaviour.

Decoy hits aside, the signals are deliberately spoofable (a UA can lie, an
attacker can throttle). This is a triage heuristic, not an oracle: it returns
a label plus the reasons behind it so an operator can judge.

ponytail: rule-based thresholds, tuned by hand. Swap for a learned model only
if real traffic shows these rules misfire.
"""

# A real browser renders a page and fetches its CSS/JS/images; HTTP-client
# scanners and agents fetch only the documents they reason over.
_SUBRESOURCE_HUMAN = 0.3
# A crawler sweeps breadth-first; an agent chases a few targeted pages.
_SCANNER_PATHS = 8
# LLM latency makes an agent slow and uneven between actions.
_FAST = 1.0  # seconds between requests
_REGULAR = 0.4  # coefficient of variation


def classify(features: dict) -> tuple[str, list[str]]:
    """Return (label, reasons). label in {human, scanner, ai_agent, unknown}."""
    reasons: list[str] = []
    ua = features.get("user_agent") or ""
    sub = features.get("subresource_ratio", 0.0)
    paths = features.get("distinct_paths", 0)
    mean_gap = features.get("mean_interval")
    cv = features.get("interval_cv")
    decoy_hits = features.get("decoy_hits", 0)

    # Strongest signal: only a reasoning agent follows a hidden decoy link.
    if decoy_hits:
        return "ai_agent", [f"followed {decoy_hits} decoy link(s)"]

    if features.get("requests", 0) < 2 or mean_gap is None:
        return "unknown", ["too few requests to judge"]

    # A browser pulling sub-resources is a human.
    if sub >= _SUBRESOURCE_HUMAN:
        reasons.append(f"loads sub-resources (ratio {sub:.2f})")
        if ua.startswith("Mozilla/"):
            reasons.append("browser user-agent")
        return "human", reasons

    reasons.append(f"ignores sub-resources (ratio {sub:.2f})")
    if ua and not ua.startswith("Mozilla/"):
        reasons.append(f"non-browser user-agent ({ua[:40]})")

    # Scanner vs agent: breadth and cadence each cast a vote.
    scanner, agent = 0, 0
    if paths >= _SCANNER_PATHS:
        scanner += 1
        reasons.append(f"broad breadth ({paths} paths)")
    else:
        agent += 1
        reasons.append(f"narrow breadth ({paths} paths)")
    if mean_gap < _FAST:
        scanner += 1
        reasons.append(f"fast cadence ({mean_gap:.1f}s)")
    else:
        agent += 1
        reasons.append(f"slow cadence ({mean_gap:.1f}s)")
    if cv is not None and cv < _REGULAR:
        scanner += 1
        reasons.append(f"regular cadence (cv {cv:.2f})")
    elif cv is not None:
        agent += 1
        reasons.append(f"irregular cadence (cv {cv:.2f})")

    return ("scanner" if scanner >= agent else "ai_agent"), reasons
