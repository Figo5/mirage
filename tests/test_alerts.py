import io
import json

from mirage.alerts import record_alert


def test_record_alert_writes_json_line_with_fields():
    buf = io.StringIO()
    alert = record_alert(
        "/internal/x/ab12",
        buf,
        method="GET",
        decoy_type="hidden_endpoint",
        source="1.2.3.4",
        ts=100.0,
    )
    line = json.loads(buf.getvalue().strip())
    assert line == alert
    assert {"ts", "path", "method", "decoy_type", "source"} <= line.keys()
    assert alert["ts"] == 100.0


def test_record_alert_defaults_ts_to_now():
    buf = io.StringIO()
    alert = record_alert(
        "/p", buf, method="POST", decoy_type="decoy_maze", source="::1"
    )
    assert isinstance(alert["ts"], float)
    assert alert["ts"] > 0


def test_record_alert_appends_one_line_per_call():
    buf = io.StringIO()
    record_alert("/a", buf, method="GET", decoy_type="x", source="s")
    record_alert("/b", buf, method="GET", decoy_type="y", source="s")
    assert buf.getvalue().count("\n") == 2
