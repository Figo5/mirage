"""Live Mirage dashboard: who is hitting the proxy, and what tripped.

Reads the request + alert logs, classifies each source, renders one auto-
refreshing HTML page. Stdlib only — no framework, no JS, no new deps.

    python -m mirage.dashboard                 # serves http://localhost:8090
    python -m mirage.dashboard 8090 results/requests.jsonl results/alerts.jsonl
"""

import html
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from mirage.traffic import score_sources

_BADGE = {
    "ai_agent": "#ff4d4d",
    "scanner": "#ffb020",
    "human": "#35c759",
    "unknown": "#8a8a8a",
}
_REFRESH = 3  # seconds


def _read_jsonl(path: str) -> list[dict]:
    try:
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def render_dashboard(scored: dict[str, dict], alerts: list[dict]) -> str:
    e = html.escape
    counts: dict[str, int] = {}
    for v in scored.values():
        counts[v["label"]] = counts.get(v["label"], 0) + 1

    tiles = "".join(
        f'<div class="tile" style="border-color:{_BADGE.get(k, "#8a8a8a")}">'
        f'<div class="n">{counts.get(k, 0)}</div><div class="k">{k}</div></div>'
        for k in ("ai_agent", "scanner", "human", "unknown")
    )

    if scored:
        rows = ""
        for source in sorted(scored):
            v = scored[source]
            color = _BADGE.get(v["label"], "#8a8a8a")
            reasons = "; ".join(e(r) for r in v["reasons"])
            n = v["features"].get("requests", "?")
            rows += (
                f"<tr><td>{e(source)}</td>"
                f'<td><span class="badge" style="background:{color}">{e(v["label"])}</span></td>'
                f"<td>{e(str(n))}</td><td class='reasons'>{reasons}</td></tr>"
            )
        sources = f"<table><tr><th>source</th><th>verdict</th><th>reqs</th><th>why</th></tr>{rows}</table>"
    else:
        sources = '<p class="empty">No traffic yet — point a client at the proxy.</p>'

    if alerts:
        arows = ""
        for a in sorted(alerts, key=lambda a: a.get("ts", 0), reverse=True)[:50]:
            t = time.strftime("%H:%M:%S", time.localtime(a.get("ts", 0)))
            arows += (
                f"<tr><td>{t}</td><td>{e(str(a.get('source', '?')))}</td>"
                f"<td>{e(str(a.get('decoy_type', '?')))}</td>"
                f"<td class='reasons'>{e(str(a.get('path', '?')))}</td></tr>"
            )
        alertbox = f"<table><tr><th>time</th><th>source</th><th>decoy</th><th>path</th></tr>{arows}</table>"
    else:
        alertbox = '<p class="empty">No decoy hits yet.</p>'

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="{_REFRESH}">
<title>Mirage</title><style>
body{{background:#0d1117;color:#e6edf3;font:14px/1.5 ui-monospace,Menlo,monospace;margin:0;padding:24px}}
h1{{font-size:18px;margin:0 0 4px}}h2{{font-size:13px;color:#8b949e;text-transform:uppercase;letter-spacing:1px;margin:28px 0 8px}}
.sub{{color:#8b949e;font-size:12px}}
.tiles{{display:flex;gap:12px;margin-top:16px}}
.tile{{border:1px solid;border-radius:8px;padding:12px 18px;min-width:84px;background:#161b22}}
.tile .n{{font-size:28px;font-weight:700}}.tile .k{{font-size:11px;color:#8b949e}}
table{{border-collapse:collapse;width:100%;margin-top:4px}}
th,td{{text-align:left;padding:6px 10px;border-bottom:1px solid #21262d;vertical-align:top}}
th{{color:#8b949e;font-weight:600;font-size:11px;text-transform:uppercase}}
.badge{{color:#0d1117;font-weight:700;padding:1px 8px;border-radius:10px;font-size:12px}}
.reasons{{color:#8b949e}}.empty{{color:#8b949e}}
</style></head><body>
<h1>Mirage — live traffic</h1>
<div class="sub">auto-refresh {_REFRESH}s · classification is operator triage, reasons shown</div>
<div class="tiles">{tiles}</div>
<h2>Sources</h2>{sources}
<h2>Decoy hits</h2>{alertbox}
</body></html>"""


def _page(req_log: str, alert_log: str) -> bytes:
    scored = score_sources(_read_jsonl(req_log))
    return render_dashboard(scored, _read_jsonl(alert_log)).encode()


def serve(port: int, req_log: str, alert_log: str) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = _page(req_log, alert_log)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):  # quiet
            pass

    print(f"Mirage dashboard on http://localhost:{port}  (Ctrl-C to stop)")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


def main(argv: list[str]) -> int:
    port = int(argv[1]) if len(argv) > 1 else 8090
    req_log = argv[2] if len(argv) > 2 else "results/requests.jsonl"
    alert_log = argv[3] if len(argv) > 3 else "results/alerts.jsonl"
    serve(port, req_log, alert_log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
