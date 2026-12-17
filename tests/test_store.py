"""Persistent canary store: decoy paths survive proxy restarts."""

from mirage.store import CanaryStore


def test_ensure_mints_one_path_per_type(tmp_path):
    store = CanaryStore(str(tmp_path / "c.db"))
    got = store.ensure(["hidden_endpoint", "fake_login"])
    assert [t for t, _ in got] == ["hidden_endpoint", "fake_login"]
    for decoy_type, path in got:
        assert decoy_type not in path and "/internal/" not in path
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
    assert CanaryStore(db).lookup(got["fake_login"]) == "fake_login"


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


def test_upgrade_from_v0_1_replaces_obvious_paths_but_keeps_them_detectable(tmp_path):
    import sqlite3
    db = str(tmp_path / "c.db")
    CanaryStore(db)  # create schema
    old = "/internal/fake_login/26a02e2e8523"
    con = sqlite3.connect(db)
    con.execute("INSERT INTO canaries VALUES (?, 'fake_login', 1.0)", (old,))
    con.commit()
    store = CanaryStore(db)
    [(_, new)] = store.ensure(["fake_login"])
    assert new != old and not new.startswith("/internal/")
    assert store.lookup(old) == "fake_login"  # pages served by v0.1 still fire
    assert CanaryStore(db).ensure(["fake_login"]) == [("fake_login", new)]
