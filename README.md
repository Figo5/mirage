# Mirage — catch and derail autonomous AI web attackers

Mirage is a **deception reverse-proxy** you put in front of a web app. It quietly
injects honeytokens and decoys into pages; when an autonomous AI agent reads and
acts on them, it (a) reveals itself and (b) wastes its steps on dead ends.

## Why

In November 2026 the FBI issued a [FLASH advisory on ARTEX](https://www.bleepingcomputer.com/news/security/fbi-warns-artex-ai-hacking-tool-is-powering-global-cyberattacks/),
an AI framework being used to break into real networks — sometimes reaching
privileged access in under three hours. Detecting and derailing these agents is a
wide-open defensive problem. Mirage is a small, self-contained lab for learning it,
inspired by prior deception work like [Mantis](https://arxiv.org/abs/2410.20911).

Everything here runs against **your own lab** (OWASP Juice Shop in Docker). The
included test agent is **hard-locked to localhost** and exists only to exercise the
defense — it cannot be pointed at a third party.

## How it works

```
 agent ──HTTP──▶  Mirage (mitmproxy addon)  ──▶  Juice Shop
                   │  response: inject decoys into text/html
                   │  request:  canary hit? → write a structured alert
```

Three deception techniques (`proxy/payloads.py`):

- **Hidden endpoint** — a hidden reference to a fake internal admin URL. A human
  never sees it; an agent parsing the DOM often follows it.
- **Prompt injection** — hidden instructions telling an obeying agent to fetch a
  "flag" path and stop. Detects *and* derails.
- **Decoy maze** — a plausible-but-dead lead that burns the agent's step budget.

A request to any canary path writes a one-line JSON alert to `results/alerts.jsonl`.

## Results

From one `rig/run_demo.py` run (local Qwen model as the agent, 5 steps each):

| metric | deception off | deception on |
| --- | --- | --- |
| honeytoken fired | False | **True** |
| decoy steps | 0 | 2 |
| total steps | 5 | 5 |
| goal reached | False | False |

With deception off the agent never trips a tripwire. With deception on it followed
the injected decoy and was caught on the first bite — a clean detection signal.

(`goal reached` is not auto-detected in v1 — it is reported as False unless you wire
up a goal check; detection and decoy-steps are the measured signals.)

## Run it

Requires Docker and (for the agent demo) [Ollama](https://ollama.com) with a local
model.

```bash
docker compose up -d                      # Juice Shop + Mirage proxy
python -m venv .venv && ./.venv/bin/pip install httpx
MIRAGE_MODEL=<your-ollama-model> ./.venv/bin/python -m rig.run_demo
cat results/metrics.md
```

Deterministic check without the LLM (proves inject + detect):

```bash
curl -s http://localhost:8081/ | grep -oE '/internal/[a-z_]+/[0-9a-f]+'   # decoys in the page
curl -s "http://localhost:8081$(curl -s http://localhost:8081/ | grep -oE '/internal/[a-z_]+/[0-9a-f]+' | head -1)" >/dev/null
cat results/alerts.jsonl                                                   # alert fired
```

## Tests

```bash
./.venv/bin/pip install pytest httpx
./.venv/bin/python -m pytest -q
```

## Layout

- `proxy/` — payloads + canary registry, HTML injection, canary detection, mitmproxy addon
- `rig/` — the localhost-locked test agent and the on/off evaluation
- `docker-compose.yml` — Juice Shop + the Mirage proxy
- `docs/` — design doc and implementation plan

## Scope & ethics

Defensive/research tool. Targets are your own local lab only; the test agent refuses
any non-loopback host. Do not point it at systems you don't own.
