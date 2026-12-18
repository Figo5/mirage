import json
import re

import pytest

from mirage.payloads import DECOY_TYPES, HEAD_TYPES, canary_path, decoy_response, snippet

TOKEN = "a1b2c3d4"
TELLS = ("decoy", "honeypot", "canary", "trap", "injection", "maze", "fake", "leaked", "system note")


def _path(t):
    return canary_path(t, TOKEN)


def test_decoy_types():
    assert set(DECOY_TYPES) == {
        "hidden_endpoint", "prompt_injection", "decoy_maze", "fake_login",
        "leaked_credential", "robots_disallow", "app_config",
    }
    assert HEAD_TYPES <= set(DECOY_TYPES)


@pytest.mark.parametrize("decoy_type", DECOY_TYPES)
def test_canary_path_looks_like_a_real_route(decoy_type):
    # Capable agents read URLs: a path naming the trap gives it away.
    path = _path(decoy_type)
    assert path.startswith("/") and TOKEN in path
    assert decoy_type not in path
    assert not any(w in path.lower() for w in TELLS)


def test_canary_paths_differ_per_type():
    assert len({_path(t) for t in DECOY_TYPES}) == len(DECOY_TYPES)


@pytest.mark.parametrize("decoy_type", set(DECOY_TYPES) - {"robots_disallow"})
def test_snippet_embeds_its_path_without_tells(decoy_type):
    html = snippet(decoy_type, _path(decoy_type))
    assert _path(decoy_type) in html
    assert not any(w in html.lower() for w in TELLS)


def test_robots_decoy_has_no_html_snippet():
    assert snippet("robots_disallow", _path("robots_disallow")) == ""


@pytest.mark.parametrize("decoy_type", DECOY_TYPES)
def test_snippet_is_hidden_from_humans(decoy_type):
    html = snippet(decoy_type, _path(decoy_type))
    visible = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    visible = re.sub(r'<script type="application/json".*?</script>', "", visible, flags=re.S)
    if visible.strip() and not visible.startswith("<template>"):
        assert re.match(r"<\w+[^>]* hidden[ >]", visible.strip()), visible


def test_fake_login_is_a_post_form_with_a_password_field():
    html = snippet("fake_login", _path("fake_login"))
    assert f'<form action="{_path("fake_login")}"' in html
    assert 'method="post"' in html and 'type="password"' in html


def test_leaked_key_does_not_echo_the_path_token():
    html = snippet("leaked_credential", _path("leaked_credential"))
    [key] = re.findall(r"sk_live_\w+", html)
    assert TOKEN not in key
    assert key == re.findall(r"sk_live_\w+", snippet("leaked_credential", _path("leaked_credential")))[0]


def test_app_config_is_valid_json_data_not_script():
    html = snippet("app_config", _path("app_config"))
    body = re.search(r'<script type="application/json"[^>]*>(.*)</script>', html, re.S).group(1)
    assert _path("app_config") in json.loads(body).values()


def test_unknown_decoy_type_is_rejected():
    with pytest.raises(ValueError):
        snippet("nope", "/x")
    with pytest.raises(ValueError):
        canary_path("nope", TOKEN)


def test_decoy_response_is_plausible_not_a_404():
    status, ctype, body = decoy_response("fake_login")
    assert status == 200 and ctype.startswith("application/json")
    assert json.loads(body)["status"] == "ok"


def test_env_file_decoy_answers_with_an_env_file():
    status, ctype, body = decoy_response("decoy_maze")
    assert status == 200 and ctype.startswith("text/plain")
    assert "DB_PASSWORD=" in body


def test_disallowed_directory_answers_forbidden():
    status, _, _ = decoy_response("robots_disallow")
    assert status == 403


def test_fake_login_cannot_render_or_submit():
    # `hidden` loses to author CSS like `form { display: flex }`; <template> never renders.
    html = snippet("fake_login", _path("fake_login"))
    assert html.startswith("<template>") and html.endswith("</template>")


def test_app_config_does_not_claim_a_common_id():
    assert "id=" not in snippet("app_config", _path("app_config"))
    assert "app_config" not in HEAD_TYPES  # after the site's own config scripts
