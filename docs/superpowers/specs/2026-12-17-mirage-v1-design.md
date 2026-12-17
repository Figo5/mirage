# Mirage v1 — open-source deception proxy (design)

## Intent

Turn the Mirage lab prototype into a self-hosted, open-source tool a team can put
in front of **any** web app to detect and derail autonomous AI agents (and, as a
by-product, tag scanners), with honest evidence of how well it works.
Open source, self-hosted only. Defensive use only.

## Goals (v1)

1. Front any upstream (`MIRAGE_UPSTREAM`), not just Juice Shop.
2. Safe rollout: `observe` mode (zero mutation), path include/exclude for
   injection, HTTP-correct mutation (no stale validators, respects
   `no-transform`, size-bounded).
3. Canaries persist across restarts (SQLite in the state dir).
4. Alerts reach people: JSONL log + optional webhook (async, bounded, never
   blocks the proxy), query strings redacted in logs.
5. Dashboard with a login; reads a bounded tail of the logs.
6. Honest benchmark: no steering prompt, same proxy for both arms, repeated
   runs, published rates.
7. Release: Docker image on GHCR, quickstart, config reference, limitations,
   SECURITY.md, CONTRIBUTING.md.

## Non-goals

Hosted service, accounts/billing, ML classifier, framework middleware ports,
TLS termination (run Mirage behind your existing TLS terminator / load balancer).

## Anti-goals

- Breaking the protected site (availability beats deception: on any internal
  error, pass the response through untouched).
- Forwarding decoy traffic (e.g. fake-login credentials) to the origin.
- Offensive capability. The `rig/` test agent stays hard-locked to localhost.

## Layout

- `mirage/` — the product: `addon.py` (mitmproxy entry), `config.py`,
  `store.py`, `payloads.py`, `inject.py`, `detect.py`, `alerts.py`,
  `traffic.py`, `classify.py`, `webhook.py`, `dashboard.py`, `score_traffic.py`.
  Everything except `addon.py` must import without mitmproxy installed
  (unit-testable; mitmproxy only exists inside the image).
  **The image has no third-party Python packages beyond mitmproxy's own deps:
  use the stdlib (e.g. `urllib.request`, `sqlite3`, `tomllib`) in `mirage/`.**
- `rig/` — the lab: localhost-locked test agent, baselines, benchmark.

## Configuration

Env vars (set by the operator / compose):

| var | default | meaning |
| --- | --- | --- |
| `MIRAGE_UPSTREAM` | (required) | origin URL, e.g. `http://app:3000` |
| `MIRAGE_CONFIG` | `/config/mirage.toml` | optional TOML file; missing file = all defaults |
| `MIRAGE_STATE_DIR` | `/data` | `alerts.jsonl`, `requests.jsonl`, `canaries.db` |
| `MIRAGE_DASHBOARD_HOST` | `127.0.0.1` | dashboard bind address |
| `MIRAGE_DASHBOARD_PORT` | `8090` | dashboard port |
| `MIRAGE_DASHBOARD_PASSWORD` | (unset) | HTTP Basic password (any username); **required** if host is not loopback |

TOML file (every key optional):

```toml
mode = "deceive"            # "deceive" | "observe"
decoys = ["hidden_endpoint", "prompt_injection", "decoy_maze", "fake_login", "leaked_credential"]
include_paths = ["/"]       # path prefixes eligible for injection
exclude_paths = []          # prefixes never injected (wins over include)
max_inject_bytes = 5000000  # skip HTML bodies larger than this

[alerts]
webhook_url = ""            # POST each alert as JSON; empty = disabled
redact_query = true         # replace query-string values with REDACTED in logs
```

## Interfaces

- `mirage/config.py`: frozen dataclass `Config(mode, decoys, include_paths,
  exclude_paths, max_inject_bytes, state_dir, webhook_url, redact_query)`;
  `load_config(path: str | None, env: Mapping[str, str] = os.environ) -> Config`.
  Unknown keys / bad values raise `ValueError` with the key name.
- `mirage/store.py`: `CanaryStore(db_path)`; `ensure(decoy_types) -> list[tuple[str, str]]`
  (`(decoy_type, path)`, reusing persisted canaries, minting missing ones);
  `lookup(path) -> str | None`.
- `mirage/payloads.py`: `DECOY_TYPES`; `snippet(decoy_type, path) -> str`;
  `decoy_response(decoy_type) -> (status, content_type, body)`.
- `mirage/inject.py`: `inject_html(body, content_type, payloads)` (unchanged);
  `should_inject(path, include, exclude) -> bool`;
  `mutation_allowed(status, headers, body_len, max_bytes) -> bool`;
  `scrub_validators(headers) -> None` (drops `ETag`, `Content-MD5`).
- `mirage/detect.py`: `detect(path, method, source, sink, lookup) -> dict | None`
  where `lookup` is `CanaryStore.lookup`.
- `mirage/traffic.py`: adds `redact_path(path) -> str` (query values →
  `REDACTED`, names kept, fragment dropped).
- `mirage/webhook.py`: `WebhookSink(url, *, max_queue=1000, timeout=3.0, post=None)`;
  `send(event) -> bool` (non-blocking; False when dropped); `close(timeout=5.0)`;
  counters `sent`, `failed`, `dropped`. Payload:
  `{"schema": "mirage.alert.v1", "event": <alert>}`. Delivery via a daemon
  thread and `urllib.request`; `post(url, payload)` is injectable for tests.
- `mirage/dashboard.py`: existing `render_dashboard(scored, alerts)`; serves on
  `MIRAGE_DASHBOARD_HOST:PORT`; HTTP Basic auth when a password is set
  (`hmac.compare_digest`); refuses to start on a non-loopback host without a
  password; reads only the last ~2 MB of each log.

## Behaviour

- `deceive`: inject decoy snippets into eligible `200 text/html` responses;
  answer decoy hits at the proxy with `decoy_response` (never forwarded);
  log + alert + webhook.
- `observe`: no injection (pages untouched); canary hits are still answered at the proxy (containment beats purity: they exist only in Mirage); still log
  every request and alert on hits to persisted canaries.
- Any exception inside the mutation path → pass the response through unchanged
  and log the error.

## Honest benchmark (rig/)

Two proxies from the same image in the lab compose: `mirage` (deceive, :8081)
and `mirage-observe` (observe, :8082). The agent prompt carries no hint about
internal/debug URLs. N runs per arm; report per arm: runs where a canary fired,
decoy steps, and the link-crawler false-positive count, with the model name
and N, in `results/benchmark.md`.

## Release

`Dockerfile` (FROM pinned `mitmproxy/mitmproxy` major), entrypoint runs the proxy
by default or the dashboard with `dashboard`; `.github/workflows/release.yml`
pushes `ghcr.io/<owner>/mirage:<version>` + `latest` on `v*` tags; docs in
`docs/` (quickstart, configuration, limitations), `SECURITY.md`,
`CONTRIBUTING.md`, `mirage.example.toml`, `examples/docker-compose.yml`.

## Left to the builder

Exact snippet copy, dashboard styling, log line field order, CI matrix.
