import io

from mirage.detect import detect
from mirage.store import CanaryStore


def _store():
    store = CanaryStore(":memory:")
    paths = dict(store.ensure(["hidden_endpoint", "prompt_injection"]))
    return store, paths


def test_detect_fires_on_canary_path():
    store, paths = _store()
    buf = io.StringIO()
    alert = detect(paths["hidden_endpoint"], "GET", "1.2.3.4", buf, store.lookup)
    assert alert is not None
    assert alert["decoy_type"] == "hidden_endpoint"
    assert buf.getvalue().strip()


def test_detect_silent_on_ordinary_path():
    store, _ = _store()
    buf = io.StringIO()
    assert detect("/products", "GET", "1.2.3.4", buf, store.lookup) is None
    assert buf.getvalue() == ""


def test_detect_reports_decoy_type_from_store():
    store, paths = _store()
    alert = detect(paths["prompt_injection"], "GET", "s", io.StringIO(), store.lookup)
    assert alert["decoy_type"] == "prompt_injection"


def test_detect_fires_even_with_query_string_and_logs_clean_path():
    store, paths = _store()
    alert = detect(paths["hidden_endpoint"] + "?key=abc", "GET", "s", io.StringIO(), store.lookup)
    assert alert is not None
    assert alert["path"] == paths["hidden_endpoint"]
