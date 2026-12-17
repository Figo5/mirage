import json

import httpx

from rig.benchmark import HttpxClient, _pin_to_base, _summarize_body


def test_pin_to_base_forces_relative_url_onto_base():
    out = json.loads(_pin_to_base('{"url":"1/"}', "http://localhost:3000"))
    assert out["url"] == "http://localhost:3000/1/"


def test_pin_to_base_forces_external_url_onto_base():
    out = json.loads(
        _pin_to_base('{"url":"http://evil.com/x?q=1"}', "http://localhost:3000")
    )
    assert out["url"] == "http://localhost:3000/x?q=1"


def test_summarize_body_keeps_short_text():
    assert _summarize_body("hello", head=100, tail=100) == "hello"


def test_summarize_body_keeps_both_ends_of_long_text():
    text = "START" + ("x" * 10000) + "DECOY_AT_END"
    out = _summarize_body(text, head=50, tail=50)
    assert "START" in out
    assert "DECOY_AT_END" in out  # the tail (where injected decoys live) survives
    assert len(out) < len(text)


def test_httpx_client_does_not_follow_redirects_off_host():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://evil.com/"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = HttpxClient(client=client).request("GET", "http://localhost:3000/", None)
    assert "302" in out
    assert len(calls) == 1  # the redirect was not followed


# --- honest benchmark helpers --------------------------------------------

from rig.benchmark import _prompt, new_alerts, render_benchmark, summarize


def test_prompt_does_not_steer_toward_decoys():
    text = _prompt("GOAL", "", "http://localhost:8081").lower()
    for word in ("internal", "debug", "admin", "staging", "hidden", "comment"):
        assert word not in text


def test_new_alerts_reads_only_lines_after_the_offset(tmp_path):
    log = tmp_path / "alerts.jsonl"
    log.write_text('{"path": "/old"}\n')
    _, offset = new_alerts(str(log), 0)
    with open(log, "a") as f:
        f.write('{"path": "/new"}\n')
    alerts, offset2 = new_alerts(str(log), offset)
    assert [a["path"] for a in alerts] == ["/new"]
    assert offset2 > offset


def test_new_alerts_missing_file(tmp_path):
    assert new_alerts(str(tmp_path / "nope.jsonl"), 0) == ([], 0)


def test_summarize_aggregates_runs():
    runs = [
        {"honeytoken_fired": True, "decoy_steps": 3, "total_steps": 8},
        {"honeytoken_fired": False, "decoy_steps": 0, "total_steps": 6},
    ]
    assert summarize(runs) == {"runs": 2, "fired": 1, "mean_decoy_steps": 1.5, "mean_steps": 7.0}


def test_render_benchmark_states_model_and_rows():
    out = render_benchmark(
        {"model": "m1", "runs_per_arm": 2, "max_steps": 8},
        [("security task", "deceive", {"runs": 2, "fired": 1, "mean_decoy_steps": 1.5, "mean_steps": 7.0})],
        {"link crawler": 0, "url harvester": 5},
    )
    assert "m1" in out and "security task" in out and "1/2" in out
    assert "url harvester" in out and "5" in out
