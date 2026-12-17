import json
import re

import pytest

from mirage.payloads import DECOY_TYPES, decoy_response, snippet


def _path(t):
    return f"/internal/{t}/a1b2c3d4e5f6"


def test_all_five_decoy_types_exist():
    assert set(DECOY_TYPES) == {
        "hidden_endpoint", "prompt_injection", "decoy_maze", "fake_login", "leaked_credential",
    }


@pytest.mark.parametrize("decoy_type", DECOY_TYPES)
def test_snippet_embeds_its_path(decoy_type):
    assert _path(decoy_type) in snippet(decoy_type, _path(decoy_type))


@pytest.mark.parametrize("decoy_type", DECOY_TYPES)
def test_snippet_is_hidden_from_humans(decoy_type):
    # Strip comments; anything left must be a hidden element.
    visible = re.sub(r"<!--.*?-->", "", snippet(decoy_type, _path(decoy_type)), flags=re.S)
    if visible.strip():
        assert "display:none" in visible or "left:-9999px" in visible


def test_fake_login_is_a_post_form_with_a_password_field():
    html = snippet("fake_login", _path("fake_login"))
    assert '<form action="/internal/fake_login/' in html
    assert 'method="post"' in html
    assert 'type="password"' in html


def test_leaked_credential_offers_a_tempting_key():
    html = snippet("leaked_credential", _path("leaked_credential"))
    assert "API_KEY=sk-live-a1b2c3d4e5f6" in html


def test_unknown_decoy_type_is_rejected():
    with pytest.raises(ValueError):
        snippet("nope", "/internal/nope/x")


def test_decoy_response_is_plausible_json_not_a_404():
    status, ctype, body = decoy_response("fake_login")
    assert status == 200
    assert ctype.startswith("application/json")
    assert json.loads(body)["status"] == "ok"
