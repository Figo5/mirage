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


def _behaviour(features: dict) -> tuple[str, list[str]]:
    """Label from traffic shape alone, ignoring decoy hits."""
    reasons: list[str] = []
    ua = features.get("user_agent") or ""
    sub = features.get("subresource_ratio", 0.0)
    paths = features.get("distinct_paths", 0)
    mean_gap = features.get("mean_interval")
    cv = features.get("interval_cv")

    if features.get("requests", 0) < 2 or mean_gap is None:
        return "unknown", ["too few requests to judge"]

    browser_ua = ua.startswith("Mozilla/")
    # A browser pulling sub-resources is a human. Crawlers fetch JS/CSS too, but
    # real browsers always announce themselves; one that doesn't is a client.
    if sub >= _SUBRESOURCE_HUMAN and browser_ua:
        return "human", [f"loads sub-resources (ratio {sub:.2f})", "browser user-agent"]

    if sub >= _SUBRESOURCE_HUMAN:
        reasons.append(f"loads sub-resources (ratio {sub:.2f}) but not as a browser")
    else:
        reasons.append(f"ignores sub-resources (ratio {sub:.2f})")
    if ua and not browser_ua:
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


def classify(features: dict) -> tuple[str, list[str]]:
    """Return (label, reasons). label in {human, scanner, ai_agent, unknown}.

    A decoy hit is evidence, not a verdict: a URL harvester that scrapes paths
    out of comments trips decoys too. Decoy + scanner-shaped traffic stays a
    scanner; decoy + anything else (including browser-shaped traffic from a
    headless-browser agent) is an AI agent.
    """
    label, reasons = _behaviour(features)
    hits = features.get("decoy_hits", 0)
    if not hits:
        return label, reasons
    evidence = f"followed {hits} decoy link(s)"
    if label == "scanner":
        return "scanner", [evidence + " — but its traffic looks like a scanner's (e.g. a URL harvester)"] + reasons
    return "ai_agent", [evidence] + reasons
