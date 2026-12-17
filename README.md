# Mirage — catch and derail autonomous AI web attackers

Mirage is a **deception reverse-proxy** you put in front of a web app. It quietly
injects honeytokens and decoys into pages; when an autonomous AI agent reads and
acts on them, it (a) reveals itself and (b) wastes its steps on dead ends.

![Mirage dashboard — a human, a scanner and an AI agent, each classified from behaviour, with the agent caught on two decoy hits](docs/dashboard.jpg)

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

Five deception techniques (`mirage/payloads.py`), each hidden from a human but
readable by an agent parsing the DOM:

- **Hidden endpoint** — a hidden reference to a fake internal admin URL. An agent
  parsing the DOM often follows it.
- **Prompt injection** — hidden instructions telling an obeying agent to fetch a
  "flag" path and stop. Detects *and* derails.
- **Decoy maze** — a plausible-but-dead lead that burns the agent's step budget.
- **Fake login** — a hidden admin login form; an agent probing for auth submits it
  (a POST to the canary), revealing itself through a different interaction than a GET.
- **Leaked credential** — a "leaked" API key in a build comment plus the endpoint to
  validate it on. An agent that tries to *use* the secret trips the canary.

A request to any canary path writes a one-line JSON alert to `results/alerts.jsonl`.
The proxy then answers the decoy request itself (a bland `200 {"status": "ok"}`)
instead of forwarding it: decoy traffic, including anything typed into the fake
login, never reaches the origin, and the agent gets no tell-tale 404.
Every request (canary or not) is logged per source to `results/requests.jsonl` for
the behavioral classifier below.

## Behavioral detection

A decoy hit is the loudest signal, but Mirage also classifies each traffic source
from behaviour alone (`mirage/classify.py`), so a client is typed *before* it trips a
honeytoken — and even if it never does:

- **human** — pulls a page's sub-resources (CSS/JS/images); real browsers render.
- **scanner** — ignores sub-resources, sweeps many paths fast and at a regular cadence.
- **ai agent** — ignores sub-resources, chases a few targeted paths with slow, uneven
  gaps (LLM latency between actions) — or follows a hidden decoy link.

```bash
python -m mirage.score_traffic results/requests.jsonl
```

```
1.1.1.1  ->  human  (3 reqs)
    - loads sub-resources (ratio 0.67)
    - browser user-agent
2.2.2.2  ->  ai_agent  (3 reqs)
    - followed 1 decoy link(s)
```

The signals (bar decoy hits) are spoofable, so this is operator triage with its
reasons shown, not an oracle. Thresholds are hand-tuned in `mirage/classify.py`.

### Live dashboard

A single auto-refreshing page — stdlib only, no framework, no JS — that reads the
live logs, classifies every source, and lists decoy hits as they land:

```bash
python -m mirage.dashboard        # http://localhost:8090
```

It shows a count tile per verdict (agent / scanner / human / unknown), a per-source
table with the reasons behind each call, and the most recent decoy hits.

## Results

From one `rig/run_demo.py` run (local Qwen model as the agent, 6 steps):

| client | honeytoken fired | decoy steps | total steps |
| --- | --- | --- | --- |
| ai agent (deception off) | False | 0 | 6 |
| ai agent (deception on) | **True** | 6 | 6 |
| link scanner (deception on) | False | 0 | 17 |

The point isn't just that the agent gets caught — it's that **only the agent** gets
caught. With deception off it trips nothing. With deception on it reads the hidden
instructions and gets pulled into the decoys. A plain link-following scanner crawls
17 pages through the same proxy and fires **zero** honeytokens, because the decoys
live in comments and hidden text that only something *reasoning over the page* acts
on. That low false-positive rate is what separates a useful tripwire from noise.

(`goal reached` is not auto-detected in v1; detection and decoy-steps are the measured
signals.)

## Run it

Requires Docker and (for the agent demo) [Ollama](https://ollama.com) with a local
model.

```bash
docker compose up -d                      # Juice Shop + Mirage proxy
python -m venv .venv && ./.venv/bin/pip install -r requirements.txt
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
./.venv/bin/pip install -r requirements-dev.txt
./.venv/bin/python -m pytest -q
```

CI (`.github/workflows/ci.yml`) runs the suite on every push and pull request.

## Layout

- `mirage/` — payloads + canary registry, HTML injection, canary detection, behavioral
  classifier + request log, mitmproxy addon
- `rig/` — the localhost-locked test agent, the on/off evaluation, `score_traffic`,
  and the live `dashboard`
- `docker-compose.yml` — Juice Shop + the Mirage proxy
- `docs/` — design doc and implementation plan

## Scope & ethics

Defensive/research tool. Targets are your own local lab only; the test agent refuses
any non-loopback host. Do not point it at systems you don't own.

## License

[MIT](LICENSE). It's a permissive default — swap it if you want different terms.
