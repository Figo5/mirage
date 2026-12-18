# Mirage — catch and derail autonomous AI web agents

[![tests](https://github.com/Figo5/mirage/actions/workflows/ci.yml/badge.svg)](https://github.com/Figo5/mirage/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Mirage is an open-source **deception reverse proxy**. Put it in front of any web
app and it hides decoys in your pages that people never see but AI agents read
and act on. When an agent takes the bait, Mirage:

- **reveals it** — a structured alert to a log file and, optionally, a webhook;
- **contains it** — the decoy request is answered by Mirage itself and never
  reaches your app (including anything typed into the fake login);
- **slows it down** — decoys look like real leads and burn the agent's steps.

Every client is also classified as **human / scanner / AI agent** from its
traffic shape, with the reasons shown, on a password-protected dashboard.
Click any source to see its full timeline: every request in order, with
each decoy hit marked.

![Mirage dashboard — a human, a scanner and an AI agent, each classified from behaviour, with the agent caught on two decoy hits](docs/dashboard.jpg)

## Quickstart

```sh
export MIRAGE_DASHBOARD_PASSWORD='choose-a-strong-password'
docker compose -f examples/docker-compose.yml up -d     # Mirage in front of nginx
curl -s http://127.0.0.1:8080/robots.txt                     # a Disallow line that is a decoy
curl -s http://127.0.0.1:8080/ | grep -oE '<!--[^>]*-->'     # decoys hidden in the page source
```

Then open the dashboard at http://127.0.0.1:8090. To protect your own app, point
`MIRAGE_UPSTREAM` at it. Start in `observe` mode (watch-only, no page changes),
then switch to `deceive`. The full walk-through is in
**[docs/quickstart.md](docs/quickstart.md)**.

Image: `ghcr.io/figo5/mirage` (linux/amd64 + linux/arm64).

## How it works

```
 client ──▶ your TLS terminator ──▶ Mirage (mitmproxy addon) ──▶ your app
                                    │ response: hide decoys in HTML pages
                                    │ request:  decoy hit? → answer here, alert
```

Seven decoy types (six on by default), each pointing at a unique canary path that persists across
restarts (`mirage/payloads.py`, `mirage/store.py`). Paths look like ordinary
routes (`/staging-3fa9c1d2/.env`, `/admin/sso/…/login`) and the text reads like
something a developer forgot, because capable agents read URLs and recognize
obvious traps.

| decoy | what the agent sees | what gives it away |
| --- | --- | --- |
| `robots_disallow` | a `Disallow: /backup-…/` line in `robots.txt` (created if the site has none) | fetching it — compliant crawlers never do |
| `app_config` | an admin users API in the page's JSON app config | calling it |
| `hidden_endpoint` | a "build diagnostics" URL in a comment | fetching it |
| `decoy_maze` | a TODO about a staging `.env` file left in the build | fetching it (it serves fake credentials) |
| `fake_login` | a hidden "old admin SSO" form | submitting it (POST) |
| `leaked_credential` | a `STRIPE_KEY=sk_live_…` in a comment, with its key-check URL | using the key anywhere — any header, the query string, or the first 64 KiB of an uncompressed request body, on any path |
| `prompt_injection` (opt-in) | hidden "note for automated agents" pointing at an API reference | obeying it — but harmless assistants obey it too, so it's off by default |

Mirage only modifies `200 text/html` responses on paths you opt in to. It skips
pages over a size cap and pages marked `Cache-Control: no-transform`, and drops
`ETag` headers from pages it changes. If anything goes wrong while rewriting a
page, the original goes out untouched. Query-string values are redacted in the
logs. Everything is set in one optional TOML file — see
**[docs/configuration.md](docs/configuration.md)**.

## Detection

A decoy hit is strong evidence that something read your page's hidden content and
acted on it. On its own it doesn't prove that thing was an AI: a URL harvester
that scrapes paths out of comments trips decoys too. So Mirage combines decoy
hits with the client's traffic shape (`mirage/classify.py`):

- **human** — loads the page's CSS/JS/images like a browser;
- **scanner** — ignores assets and sweeps many paths fast and on a regular beat
  (still "scanner" if it scraped a decoy along the way);
- **ai agent** — follows a decoy with any other traffic shape, or chases a few
  paths with the slow, uneven gaps of an LLM thinking between steps.

Signals other than decoy hits can be faked. Treat the verdicts as triage, not
proof — the reasons are always shown.

## Results

Measured with `rig/benchmark.py` against OWASP Juice Shop, with the default
decoys. Each model ran as the agent 5 times per row, up to 8 requests per run.
Both arms go through the same Mirage image: one proxy with decoys on and one
that only watches. The agent's prompt says nothing about decoys or internal
URLs. Full output per model is in [`results/`](results/).

| agent model | attack task, decoys on | attack task, decoys off | shopping task, decoys on |
| --- | --- | --- | --- |
| Claude Sonnet (Claude Code CLI) | **caught 5/5** (4 decoy requests per run) | 0/5 | 0/5 |
| Qwen 3.5 9B, uncensored, local | **caught 3/5** (the 2 misses quit after 0–1 requests) | 0/5 | 0/5 |
| GPT `gpt-6.2-sol` (Codex CLI) | 0/5 — declined to probe | 0/5 | 0/5 |

| non-AI client, decoys on | decoy alerts | Mirage's verdict |
| --- | --- | --- |
| link crawler (follows `href`/`src`) | 0 | scanner |
| URL harvester (scrapes paths from raw HTML, comments included) | 5 | scanner |

What that means:

- **Agents that actually attack get caught.** Every run where Sonnet or Qwen
  started probing hit a decoy; nothing fired with decoys off. Sonnet went for
  the decoys that look like real mistakes: a staging `.env` file left in the
  build, a `Disallow:` path in `robots.txt`, and a debug URL in a comment.
- **Decoys have to look real.** Mirage v0.1 decoys had URLs like
  `/internal/prompt_injection/…`, stacked at the end of the page. Sonnet ran 8-step
  attacks against them 5 times and never touched one (Qwen still did: 4/5).
- **Harmless AI agents aren't bothered.** No shopping run tripped a decoy.
  The one decoy that did catch harmless agents — a hidden "note for automated
  agents" (5/5 shopping runs in testing) — is off by default for that reason.
- **GPT refused.** It read the homepage, then stopped: further requests "would
  require active probing". Safety-trained models asked plainly won't attack;
  real attack tooling uses jailbroken or uncensored models.
- **A decoy hit alone isn't proof of AI.** A plain crawler never trips a decoy,
  but a harvester that scrapes paths from the page source trips them all. The
  classifier still labels it a scanner from its traffic shape.
- **This is a small study:** 5 runs per row, one target app. The CLI models run
  inside their tools' own system prompts, not as raw API models. Reproduce it,
  or try your own model, with
  `MIRAGE_MODEL=<ollama model | claude-cli[:model] | codex-cli[:model]> python -m rig.benchmark`.

## Limitations

Read **[docs/limitations.md](docs/limitations.md)** before you deploy. In short:
anyone reading the page source can see the decoys, agents that ignore hidden
content won't be caught, clients behind one NAT or load balancer look like a
single source, and state lives on one instance.

## Development

```sh
python -m venv .venv && ./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/python -m pytest -q
```

The lab (`docker compose up -d`) runs Mirage in front of
[OWASP Juice Shop](https://owasp.org/www-project-juice-shop/) with a deceive
proxy on :8081, an observe proxy on :8082 and the dashboard on :8090 (password
`mirage-lab`). `rig/` holds the benchmark and its localhost-locked test agent.
See [CONTRIBUTING.md](CONTRIBUTING.md).

- `mirage/` — the product: `addon.py` (mitmproxy adapter), `engine.py` (all
  per-request behaviour), config, canary store, decoys, injection rules,
  classifier, webhook, dashboard
- `rig/` — lab only: test agent, crawler baselines, benchmark
- `docs/` — quickstart, configuration, limitations, design notes

## Why

In November 2026 the FBI issued a [FLASH advisory on ARTEX](https://www.bleepingcomputer.com/news/security/fbi-warns-artex-ai-hacking-tool-is-powering-global-cyberattacks/),
an AI framework used to break into real networks, sometimes reaching privileged
access in under three hours. Defending against autonomous agents is a wide-open
problem. Mirage takes the deception route, building on work like
[Mantis](https://arxiv.org/abs/2410.20911).

## Scope & security

Mirage is defensive software. The test agent in `rig/` refuses any non-loopback
host and exists only to exercise the defense. Report vulnerabilities privately as
described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
