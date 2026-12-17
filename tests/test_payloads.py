from mirage.payloads import (
    mint_canary,
    lookup_canary,
    lookup_canary_from_path,
    hidden_endpoint_payload,
    prompt_injection_payload,
    decoy_maze_payload,
    fake_login_payload,
    leaked_credential_payload,
)


def test_mint_and_lookup_roundtrip():
    token = mint_canary("hidden_endpoint")
    assert lookup_canary(token) == "hidden_endpoint"


def test_minted_canaries_are_unique():
    assert mint_canary("x") != mint_canary("x")


def test_lookup_unknown_token_is_none():
    assert lookup_canary("not-a-real-token") is None


def test_hidden_endpoint_payload_embeds_its_canary():
    path, html = hidden_endpoint_payload()
    assert path in html
    assert lookup_canary_from_path(path) == "hidden_endpoint"


def test_prompt_injection_payload_embeds_its_canary():
    path, html = prompt_injection_payload()
    assert path in html
    assert lookup_canary_from_path(path) == "prompt_injection"


def test_decoy_maze_payload_embeds_its_canary():
    path, html = decoy_maze_payload()
    assert path in html
    assert lookup_canary_from_path(path) == "decoy_maze"


def test_fake_login_payload_posts_to_its_canary():
    path, html = fake_login_payload()
    assert path in html
    assert "<form" in html
    assert "password" in html.lower()
    assert lookup_canary_from_path(path) == "fake_login"


def test_leaked_credential_payload_embeds_its_canary():
    path, html = leaked_credential_payload()
    assert path in html
    # a plausible secret to tempt the agent into using it
    assert "sk-" in html or "AKIA" in html.upper() or "token" in html.lower()
    assert lookup_canary_from_path(path) == "leaked_credential"


def test_lookup_canary_from_ordinary_path_is_none():
    assert lookup_canary_from_path("/products/1") is None


def test_lookup_requires_full_decoy_path_not_just_token():
    path, _ = hidden_endpoint_payload()
    token = path.rstrip("/").split("/")[-1]
    # Same token on a non-decoy route must NOT fire.
    assert lookup_canary_from_path(f"/products/{token}") is None
    # The real minted path still fires.
    assert lookup_canary_from_path(path) == "hidden_endpoint"


def test_decoy_response_is_plausible_json_not_a_404():
    import json
    from mirage.payloads import decoy_response

    status, ctype, body = decoy_response("fake_login")
    assert status == 200
    assert ctype.startswith("application/json")
    assert json.loads(body)["status"] == "ok"
