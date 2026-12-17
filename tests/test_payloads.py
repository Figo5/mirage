from proxy.payloads import (
    mint_canary,
    lookup_canary,
    lookup_canary_from_path,
    hidden_endpoint_payload,
    prompt_injection_payload,
    decoy_maze_payload,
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


def test_lookup_canary_from_ordinary_path_is_none():
    assert lookup_canary_from_path("/products/1") is None
