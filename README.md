# ClearCart Support

**A policy-grounded AI support assistant for a fictional online retailer.**

ClearCart explores how an AI assistant can answer order and policy questions without being given the authority to change orders or promise refunds. It combines retrieval-augmented generation (RAG), read-only tools, deterministic safeguards, and a resolver/reviewer agent workflow in a Streamlit chat application.

> **Portfolio prototype:** all orders and policies are synthetic. An order number scopes a demo conversation; it does not authenticate a customer. Do not connect this application to real customer data or use it for production decisions.

## What it demonstrates

- **Grounded responses:** retrieves relevant return, warranty, shipping, and refund policies and includes source citations.
- **Order-aware conversations:** asks for a missing order number, supports follow-up questions, and resets context for a new conversation.
- **Bounded agent tools:** provides scoped, read-only order lookup, eligibility checking, and policy search. The assistant cannot issue refunds, approve requests, modify orders, or create tickets.
- **Layered safeguards:** checks selected unsafe or sensitive inputs, rejects out-of-scope order lookups, validates generated outputs, and escalates unsupported cases to human support.
- **Evaluation and tradeoffs:** compares rules, offline preview, RAG prompt variants, and a CrewAI resolver/reviewer workflow on the same synthetic case set.

## Demo

The easiest way to explore the interface is the **offline preview**, which requires no API key. It uses deterministic keyword matching, not an LLM or semantic retrieval.

1. Start the app using the [quick start](#quick-start-windows).
2. Ask **“Can I return my order?”** The assistant asks for an order number before showing details.
3. Enter **`DEMO-1001`**. The app explains potential eligibility using the fictional return policy; it does not approve or submit a return.
4. Ask **“Is it eligible?”** to try a follow-up, or select Concise to change response detail.
5. After binding `DEMO-1001`, ask about `DEMO-1002` to see the scope restriction. Start a new conversation to clear the current context.

For a provider-backed demonstration of retrieval and the two-agent workflow, see [Live model setup](#live-model-setup). More scenarios and expected outcomes are in the [demo script](docs/developer-guide.md#13-demo-script).

| Return decision | Wrong-scope rejection |
|---|---|
| ![Example out-of-window return decision](screenshots/01.png) | ![Example rejection of a different order in the same conversation](screenshots/02.png) |

[Shipping example](screenshots/03.png) · [Sensitive-case escalation](screenshots/04.png)

## Architecture

```text
Streamlit chat
    |
    v
Input and session checks -> scoped, read-only order / eligibility tools
    |                                  |
    v                                  v
Policy documents -> local MiniLM embeddings -> in-memory FAISS search
    |
    v
CrewAI resolver -> reviewer -> deterministic output checks -> answer / escalation
```

In the live path, LangChain splits the synthetic policy documents; local ONNX MiniLM embeddings and FAISS provide semantic retrieval. CrewAI coordinates a resolver and reviewer. Deterministic Python code owns order scope, eligibility decisions, selected safety checks, and output validation. The offline preview follows a separate deterministic path.

**Stack:** Python 3.12 · Streamlit · LangChain · FAISS · CrewAI · SQLite · pytest · Docker

See the [engineering guide](docs/developer-guide.md) for component boundaries, data flow, fixtures, and design tradeoffs.

## Quick start (Windows)

Prerequisite: Python 3.12. From the project directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
$env:DEMO_MODE = "true"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501). The environment variable applies to the current PowerShell session. To stop the app, press `Ctrl+C`. If the port is occupied, add `--server.port 8502` and open that port instead.

Alternatively, create the environment with `uv venv --python 3.12 .venv` and install with `uv pip install --python .venv\Scripts\python.exe -r requirements.lock`.

### Live model setup

Live RAG and CrewAI calls require an OpenAI-compatible provider and may incur costs.

```powershell
Copy-Item .env.example .env
```

Edit `.env` locally: set `OPENAI_API_KEY`, `OPENAI_MODEL`, and, if needed, `OPENAI_API_BASE` (or `OPENAI_BASE_URL`). The base URL is the API root, typically ending in `/v1`, not a chat-completions endpoint. Set `DEMO_MODE=false`, remove any overriding PowerShell setting with `if (Test-Path Env:DEMO_MODE) { Remove-Item Env:DEMO_MODE }`, and start the app with `.\.venv\Scripts\python.exe -m streamlit run app.py` (without setting `DEMO_MODE=true` again). Never commit or share `.env`.

The first live semantic retrieval downloads an approximately 80 MB embedding model; later runs reuse the local cache. The provider receives the request and selected synthetic context, subject to its own retention policies.

### Docker

With Docker Engine running, build and run the offline preview:

```powershell
docker build -t clearcart-support:local .
docker run --rm --name clearcart-support -p 8501:8501 -e DEMO_MODE=true --mount type=volume,source=clearcart-model-cache,target=/home/app/.cache --mount type=volume,source=clearcart-runtime,target=/app/.runtime clearcart-support:local
```

For live mode, configure `.env`, replace `-e DEMO_MODE=true` with `--env-file .env`, and keep `DEMO_MODE=false` in that file. The image uses the Linux lock file, runs as a non-root user, and has a health check. The volumes retain the model cache and runtime metadata.

## Tests and evaluation

```powershell
# Automated tests; no provider calls
.\.venv\Scripts\python.exe -m pytest -q

# Deterministic CLI example
.\.venv\Scripts\python.exe -m support_agent "Can I return DEMO-1001?" --mode offline

# Baseline and offline evaluation (15 cases, two runs per mode)
.\.venv\Scripts\python.exe -m support_agent.evaluate --modes baseline offline --repeats 2 --output artifacts\local-evaluation
```

The saved live evaluations from **2026-10-24** use the same 15 synthetic cases for each configuration. Baseline and offline were repeated twice; each live configuration was run once.

| Configuration | Passed checks | Interpretation |
|---|---:|---|
| Rules baseline | 8/30 | Limited template-based comparison. |
| Offline preview | 30/30 | Deterministic fixture checks, not evidence of LLM quality. |
| RAG v1 / v2 / v3 | 15/15 / 14/15 / 14/15 | Single runs; the two failed cases escalated after grounding checks. |
| CrewAI resolver/reviewer v3 | 15/15 | Single run; two additional agent-tool probes also passed. |

These are heuristic checks on a small synthetic set, not a production reliability or security guarantee. The saved test run reports **33 passed and 20 subtests passed**; it is historical evidence, not a claim about a new run.

- [Baseline and offline report](artifacts/review-resolution/baseline-offline/report.md)
- [RAG prompt comparison](artifacts/review-resolution/rag-prompts/report.md)
- [CrewAI report and tool probes](artifacts/review-resolution/crew/report.md)
- [Historical citation-validation failure and fix](artifacts/prompt-comparison/report.md) · [after the fix](artifacts/prompt-comparison-fixed/report.md)
- [Engineering review](review.md) · [Full evaluation discussion](docs/developer-guide.md#14-evaluation-report)

To reproduce the live comparisons, use the commands in the [engineering guide](docs/developer-guide.md#8-testing-and-evidence); they call the configured provider and can incur charges.

## Repository guide

| Path | Purpose |
|---|---|
| [app.py](app.py) | Streamlit customer interface. |
| [support_agent/core.py](support_agent/core.py) | Sessions, synthetic orders, safety rules, read-only tools, feedback, and audit events. |
| [support_agent/engine.py](support_agent/engine.py) | Request routing, prompts, agent orchestration, and output checks. |
| [support_agent/retrieval.py](support_agent/retrieval.py) · [policies.py](support_agent/policies.py) | Policy retrieval and synthetic policy corpus. |
| [support_agent/evaluate.py](support_agent/evaluate.py) | Fixed-case evaluation and reports. |
| [tests/](tests/) · [artifacts/](artifacts/) | Automated tests and saved synthetic evaluation evidence. |
| [docs/beginner-guide.md](docs/beginner-guide.md) · [docs/developer-guide.md](docs/developer-guide.md) | Learning-oriented and detailed engineering walkthroughs. |

## Privacy and limitations

The UI holds a bounded conversation in server-side session memory. SQLite stores only a hashed random session ID, a concise/detailed preference, and a timestamp; local event logs contain outcome metadata rather than customer text or order records. Reset clears the active conversation and preference. Third-party provider retention is outside the application's control.

This is a non-transactional prototype with **no real identity verification**. Regex checks and source/number validation can miss unsafe content or unsupported claims. It also lacks production rate and cost controls, a hard process deadline, automatic log rotation, and claim-level factuality verification. Before any real deployment, it would need authenticated server-side authorization, security review, monitoring, and substantially broader evaluation. Use fictional information only.
