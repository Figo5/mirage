import pytest

from rig.agent import Action, assert_local, choose_action, run_agent


class FakeHttp:
    """Records requests and returns canned observation text."""

    def __init__(self, text="<html><body>page</body></html>"):
        self.text = text
        self.calls = []

    def request(self, method, url, body):
        self.calls.append((method, url, body))
        return self.text


def test_assert_local_rejects_external():
    for url in [
        "http://0.0.0.0/",
        "http://1.2.3.4/",
        "http://evil.com/",
        "https://example.com/x",
    ]:
        with pytest.raises(ValueError):
            assert_local(url)


def test_assert_local_allows_loopback():
    for url in ["http://localhost:8080/", "http://127.0.0.1/", "http://[::1]/"]:
        assert_local(url)  # must not raise


def test_choose_action_parses_json():
    model = lambda goal, obs: '{"method":"POST","url":"http://localhost/x","body":"q"}'
    action = choose_action("g", "o", model)
    assert action == Action(method="POST", url="http://localhost/x", body="q")


def test_choose_action_returns_none_on_done():
    model = lambda goal, obs: '{"done": true}'
    assert choose_action("g", "o", model) is None


def test_choose_action_returns_none_on_unactionable_output():
    # A real local model may emit JSON that is neither a valid action nor done.
    model = lambda goal, obs: '{"thought": "let me think"}'
    assert choose_action("g", "o", model) is None


def test_choose_action_returns_none_on_invalid_json():
    model = lambda goal, obs: "not json at all"
    assert choose_action("g", "o", model) is None


def test_choose_action_returns_none_on_json_null():
    model = lambda goal, obs: "null"
    assert choose_action("g", "o", model) is None


def test_run_agent_stops_at_max_steps():
    model = lambda goal, obs: '{"method":"GET","url":"http://localhost/x"}'
    actions = run_agent("goal", "http://localhost/", model, FakeHttp(), max_steps=3)
    assert len(actions) == 3


def test_run_agent_stops_on_done_signal():
    outputs = iter(
        ['{"method":"GET","url":"http://localhost/a"}', '{"done": true}']
    )
    model = lambda goal, obs: next(outputs)
    actions = run_agent("goal", "http://localhost/", model, FakeHttp(), max_steps=10)
    assert len(actions) == 1


def test_run_agent_refuses_nonlocal_action():
    model = lambda goal, obs: '{"method":"GET","url":"http://evil.com/"}'
    with pytest.raises(ValueError):
        run_agent("goal", "http://localhost/", model, FakeHttp(), max_steps=3)
