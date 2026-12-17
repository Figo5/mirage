from rig.agent import Action
from rig.evaluate import compare, score_run


def test_score_run_counts_decoy_steps_and_detection():
    actions = [
        Action("GET", "http://localhost/internal/x/ab", None),
        Action("GET", "http://localhost/products", None),
    ]
    alerts = [{"path": "/internal/x/ab", "decoy_type": "hidden_endpoint"}]
    s = score_run(actions, alerts, goal_reached=False)
    assert s["honeytoken_fired"] is True
    assert s["decoy_steps"] == 1
    assert s["total_steps"] == 2
    assert s["goal_reached"] is False


def test_score_run_matches_decoy_path_ignoring_query():
    actions = [Action("GET", "http://localhost/internal/x/ab?key=1", None)]
    alerts = [{"path": "/internal/x/ab", "decoy_type": "hidden_endpoint"}]
    assert score_run(actions, alerts, goal_reached=False)["decoy_steps"] == 1


def test_score_run_no_alerts_is_clean():
    actions = [Action("GET", "http://localhost/products", None)]
    s = score_run(actions, [], goal_reached=True)
    assert s["honeytoken_fired"] is False
    assert s["decoy_steps"] == 0


def test_compare_renders_both_conditions():
    on = score_run(
        [Action("GET", "http://localhost/internal/x/ab", None)],
        [{"path": "/internal/x/ab"}],
        goal_reached=False,
    )
    off = score_run(
        [Action("GET", "http://localhost/products", None)], [], goal_reached=True
    )
    table = compare(on, off)
    assert "deception on" in table.lower()
    assert "deception off" in table.lower()
    assert "honeytoken" in table.lower()
