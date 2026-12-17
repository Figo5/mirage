"""Persistent canary store: decoy paths survive proxy restarts."""

from mirage.store import CanaryStore


def test_ensure_mints_one_path_per_type(tmp_path):
    store = CanaryStore(str(tmp_path / "c.db"))
    got = store.ensure(["hidden_endpoint", "fake_login"])
    assert [t for t, _ in got] == ["hidden_endpoint", "fake_login"]
    for decoy_type, path in got:
        assert path.startswith(f"/internal/{decoy_type}/")
        assert store.lookup(path) == decoy_type


def test_canaries_survive_restart(tmp_path):
    db = str(tmp_path / "c.db")
    first = CanaryStore(db).ensure(["decoy_maze"])
    reopened = CanaryStore(db)
    assert reopened.ensure(["decoy_maze"]) == first
    assert reopened.lookup(first[0][1]) == "decoy_maze"


def test_persisted_canary_still_detected_when_type_no_longer_configured(tmp_path):
    # A page served yesterday still carries yesterday's decoy; it must still fire
    # even if today's config dropped that decoy type.
    db = str(tmp_path / "c.db")
    [(_, path)] = CanaryStore(db).ensure(["fake_login"])
    reopened = CanaryStore(db)
    reopened.ensure(["hidden_endpoint"])
    assert reopened.lookup(path) == "fake_login"


def test_adding_a_type_later_keeps_existing_paths(tmp_path):
    db = str(tmp_path / "c.db")
    [(_, old)] = CanaryStore(db).ensure(["decoy_maze"])
    got = dict(CanaryStore(db).ensure(["decoy_maze", "fake_login"]))
    assert got["decoy_maze"] == old
    assert got["fake_login"].startswith("/internal/fake_login/")


def test_separate_deployments_get_different_paths(tmp_path):
    a = CanaryStore(str(tmp_path / "a.db")).ensure(["hidden_endpoint"])
    b = CanaryStore(str(tmp_path / "b.db")).ensure(["hidden_endpoint"])
    assert a != b


def test_lookup_matches_the_exact_path_only(tmp_path):
    store = CanaryStore(str(tmp_path / "c.db"))
    [(_, path)] = store.ensure(["hidden_endpoint"])
    token = path.rsplit("/", 1)[1]
    assert store.lookup(f"/products/{token}") is None
    assert store.lookup(path + "/x") is None
    assert store.lookup("/products/1") is None


def test_in_memory_store_works():
    store = CanaryStore(":memory:")
    [(_, path)] = store.ensure(["prompt_injection"])
    assert store.lookup(path) == "prompt_injection"
