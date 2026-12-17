# Configuration

The release image reads its environment and the optional TOML file at
`MIRAGE_CONFIG`. A missing file uses the defaults below. All TOML keys are
optional. Unknown keys and invalid values raise an error that identifies the
key.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `MIRAGE_UPSTREAM` | Required for the proxy | Origin URL reachable from the proxy, such as `http://app:3000`. The client's `Host` header is passed through unchanged; to send the upstream's host instead, append `--set keep_host_header=false` to the container command. |
| `MIRAGE_CONFIG` | `/config/mirage.toml` | Path to the optional TOML file. |
| `MIRAGE_STATE_DIR` | `/data` | Directory containing `alerts.jsonl`, `requests.jsonl`, and `canaries.db`. Give the proxy write access and the dashboard read access. |
| `MIRAGE_DASHBOARD_HOST` | `127.0.0.1` | Address the dashboard listens on. |
| `MIRAGE_DASHBOARD_PORT` | `8090` | Port the dashboard listens on. |
| `MIRAGE_DASHBOARD_PASSWORD` | Unset | Enables HTTP Basic authentication with any username. Required when the dashboard binds to a non-loopback address. |

The Compose example also accepts `MIRAGE_CONFIG_FILE` in the host environment
to select the file mounted at `/config/mirage.toml`. It defaults to
`mirage.example.toml` at the repository root. Use an absolute path for a custom
file.

## TOML keys

| Key | Default | Purpose |
| --- | --- | --- |
| `mode` | `"deceive"` | `deceive` injects decoys and answers canary hits at the proxy. `observe` passes traffic through unchanged and logs requests. In both modes a request to a canary path is alerted and answered by Mirage, so a page served before a switch to `observe` can't leak a fake-login submission to the origin. |
| `decoys` | `["hidden_endpoint", "decoy_maze", "fake_login", "leaked_credential", "robots_disallow", "app_config"]` | Decoy types to use in deceive mode. `prompt_injection` is also available but off by default: it is addressed to AI agents, so it lures harmless assistants as well as attackers. `robots_disallow` adds a line to `/robots.txt` (or serves a minimal one if the site has none); the rest go in HTML pages. |
| `include_paths` | `["/"]` | Request path prefixes eligible for injection. |
| `exclude_paths` | `[]` | Request path prefixes to skip. Exclusions take precedence over inclusions. |
| `max_inject_bytes` | `5000000` | Maximum HTML response body size in bytes eligible for injection. |
| `alerts.webhook_url` | `""` | Destination for alert POSTs. An empty string disables delivery. |
| `alerts.redact_query` | `true` | Replaces query-string values in logged paths with `REDACTED` and drops fragments. Query parameter names are preserved. |

Injection applies to eligible `200 text/html` responses and respects
`Cache-Control: no-transform`. Webhook POSTs carry a JSON object with
`schema` set to `mirage.alert.v1` and the alert in `event`. Delivery is
asynchronous and can drop alerts when the queue fills. The dashboard reads
roughly the last 2 MB of each JSONL log.

[Example TOML file](../mirage.example.toml)
