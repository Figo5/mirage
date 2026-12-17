import pytest

from mirage.config import load_config
from mirage.payloads import DEFAULT_DECOYS


def _write(tmp_path, text):
    p = tmp_path / "mirage.toml"
    p.write_text(text)
    return str(p)


def test_missing_file_gives_safe_defaults(tmp_path):
    cfg = load_config(str(tmp_path / "missing.toml"), env={})
    assert cfg.mode == "deceive"
    assert cfg.decoys == DEFAULT_DECOYS
    assert cfg.include_paths == ("/",)
    assert cfg.exclude_paths == ()
    assert cfg.max_inject_bytes == 5_000_000
    assert cfg.state_dir == "/data"
    assert cfg.webhook_url == ""
    assert cfg.redact_query is True


def test_state_dir_comes_from_env(tmp_path):
    cfg = load_config(str(tmp_path / "missing.toml"), env={"MIRAGE_STATE_DIR": "/srv/m"})
    assert cfg.state_dir == "/srv/m"


def test_path_defaults_to_mirage_config_env(tmp_path):
    path = _write(tmp_path, 'mode = "observe"\n')
    assert load_config(None, env={"MIRAGE_CONFIG": path}).mode == "observe"


def test_file_values_are_loaded(tmp_path):
    path = _write(
        tmp_path,
        """
mode = "observe"
decoys = ["fake_login", "decoy_maze"]
include_paths = ["/shop"]
exclude_paths = ["/shop/api"]
max_inject_bytes = 1000

[alerts]
webhook_url = "https://hooks.example.test/x"
redact_query = false
""",
    )
    cfg = load_config(path, env={})
    assert cfg.mode == "observe"
    assert cfg.decoys == ("fake_login", "decoy_maze")
    assert cfg.include_paths == ("/shop",)
    assert cfg.exclude_paths == ("/shop/api",)
    assert cfg.max_inject_bytes == 1000
    assert cfg.webhook_url == "https://hooks.example.test/x"
    assert cfg.redact_query is False


@pytest.mark.parametrize(
    "text, key",
    [
        ('mod = "deceive"\n', "mod"),
        ('[alerts]\nwebhook = "x"\n', "alerts.webhook"),
        ('mode = "attack"\n', "mode"),
        ('decoys = ["nope"]\n', "decoys"),
        ('decoys = "fake_login"\n', "decoys"),
        ('include_paths = ["shop"]\n', "include_paths"),
        ("max_inject_bytes = -1\n", "max_inject_bytes"),
        ('[alerts]\nredact_query = "yes"\n', "alerts.redact_query"),
        ("mode = [\n", "mirage.toml"),
    ],
)
def test_bad_config_names_the_problem(tmp_path, text, key):
    with pytest.raises(ValueError, match=key.replace(".", r"\.")):
        load_config(_write(tmp_path, text), env={})


def test_check_command_exits_nonzero_on_bad_config(tmp_path, capsys):
    from mirage.config import main

    bad = _write(tmp_path, 'mode = "attack"\n')
    assert main(env={"MIRAGE_CONFIG": bad}) == 1
    assert "mode" in capsys.readouterr().err


def test_check_command_prints_effective_config(tmp_path, capsys):
    from mirage.config import main

    assert main(env={"MIRAGE_CONFIG": str(tmp_path / "none.toml")}) == 0
    assert "mode=deceive" in capsys.readouterr().out


def test_check_command_does_not_print_webhook_secret(tmp_path, capsys):
    from mirage.config import main
    cfg = tmp_path / "m.toml"
    cfg.write_text('[alerts]\nwebhook_url = "https://hooks.example/services/T0/B0/SECRETTOKEN"\n')
    assert main({"MIRAGE_CONFIG": str(cfg), "MIRAGE_STATE_DIR": str(tmp_path)}) == 0
    out = capsys.readouterr().out
    assert "SECRETTOKEN" not in out and "webhook_url=set" in out


def test_agent_note_decoy_is_opt_in(tmp_path):
    # It's addressed to AI agents, so it lures harmless assistants too (benchmark:
    # 5/5 shopping runs). Attackers were caught by the other decoys.
    cfg = load_config(str(tmp_path / "missing.toml"), env={})
    assert "prompt_injection" not in cfg.decoys
    f = tmp_path / "m.toml"
    f.write_text('decoys = ["prompt_injection"]\n')
    assert load_config(str(f), env={}).decoys == ("prompt_injection",)
