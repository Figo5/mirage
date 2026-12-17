import io

from mirage.detect import detect
from mirage.payloads import hidden_endpoint_payload, prompt_injection_payload


def test_detect_fires_on_canary_path():
    path, _ = hidden_endpoint_payload()
    buf = io.StringIO()
    alert = detect(path, "GET", "1.2.3.4", buf)
    assert alert is not None
    assert alert["decoy_type"] == "hidden_endpoint"
    assert buf.getvalue().strip()


def test_detect_silent_on_ordinary_path():
    buf = io.StringIO()
    assert detect("/products", "GET", "1.2.3.4", buf) is None
    assert buf.getvalue() == ""


def test_detect_reports_decoy_type_from_registry():
    path, _ = prompt_injection_payload()
    buf = io.StringIO()
    alert = detect(path, "GET", "s", buf)
    assert alert["decoy_type"] == "prompt_injection"


def test_detect_fires_even_with_query_string():
    path, _ = hidden_endpoint_payload()
    buf = io.StringIO()
    alert = detect(path + "?key=abc", "GET", "s", buf)
    assert alert is not None
    assert alert["path"] == path
