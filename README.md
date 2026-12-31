# Event-Driven AI Triage Pipeline

An event-driven microservices pipeline where a consumer reads support ticket events from a message broker (Redpanda), triages them with a fixed three-step LLM pipeline (Gemini), and writes structured decisions to a database (Postgres). Includes a React dashboard, Prometheus metrics, and a Grafana dashboard for real-time observability.

Demonstrates the event-driven architecture pattern used by companies like Trendyol and Hepsiburada, extended with an LLM pipeline in the consumer.

> **All event data is synthetic and clearly labeled as such.** The project demonstrates the architecture pattern, not real customer data processing.

## Architecture

```
                     ┌──────────────┐
                     │  React UI    │
                     │  :5173 (dev) │
                     └──────┬───────┘
                            │ /api/*
                            ▼
[Producer] → [Redpanda] → [AI Consumer] → [Postgres]
   │            │               │              ▲
   │       support-tickets  Gemini API         │
   │                        ┌───┴───┐          │
   └── synthetic        classify → urgency     │
       tickets               → draft response  │
                                               │
                     [FastAPI :8000] ───────────┘
                     GET  /events       — Kafka triage results
                     GET  /stats        — classification stats
                     POST /events       — submit to Kafka
                     POST /api/tickets  — create ticket (frontend)
                     POST /api/tickets/{id}/process — AI triage
                     GET  /api/tickets  — list tickets

                     ┌─────────────┐
                     │ Prometheus  │──── scrapes ──→ :8001 (consumer)
                     │  :9090      │──── scrapes ──→ :8000 (API /metrics)
                     └──────┬──────┘
                            │
                     ┌──────▼──────┐
                     │  Grafana    │
                     │  :3000      │
                     └─────────────┘
```

## Quick Start

### Option A: Docker Compose

```bash
# 1. Set up your Gemini API key (free at https://aistudio.google.com/apikey)
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY

# 2. Start everything (Redpanda, Postgres, API + frontend, Prometheus, Grafana)
docker compose up -d --build
```

### Option B: Kubernetes (kind)

```bash
# Prerequisites: docker, kind, kubectl
# 1. Set up your .env (same as above)
cp .env.example .env

# 2. Create cluster and deploy everything
bash scripts/k8s-setup.sh

# Tear down when done
bash scripts/k8s-teardown.sh
```

Open [http://localhost:8000](http://localhost:8000) for the dashboard and [http://localhost:3000](http://localhost:3000) for Grafana.

```bash
# (Optional) Run the Kafka consumer for autonomous processing
uv sync
uv run consume

# (Optional) Run the producer to generate Kafka events
uv run produce
```

### Frontend Development

```bash
# For hot-reload development (requires uv sync first):
uv run api                        # API on :8000
cd frontend && npm install && npm run dev   # Vite on :5173, proxies /api/* to :8000
```

**Grafana:** Open [http://localhost:3000](http://localhost:3000) — no login required.

## Tech Stack

- **Python 3.12+** — producer, consumer, and API
- **React + Vite** — frontend dashboard with customer and admin views
- **Redpanda** — Kafka-compatible message broker (single binary, no ZooKeeper)
- **Postgres 16** — stores triage results and tickets with idempotent writes
- **Gemini 3.6 Flash** — LLM for classification and triage (free tier)
- **FastAPI** — REST API for pipeline inspection + serves built frontend
- **Prometheus** — metrics collection via pull-based scraping
- **Grafana** — pre-built dashboard with 12 panels
- **Docker Compose** — local infrastructure orchestration
- **Kubernetes (kind)** — local K8s deployment with plain YAML manifests
- **GitHub Actions** — CI pipeline with lint and tests on every push

## Frontend

The React dashboard has two views:

**Customer View** (`/`) — submit a support ticket and look up its status by ticket ID.

**Admin View** (`/admin`) — monitor ticket stats, generate synthetic tickets, and trigger AI triage processing on individual tickets.

Two data paths feed the same AI pipeline:
- **Kafka path** (autonomous): producer → Redpanda → consumer → Postgres
- **API path** (interactive): frontend → `/api/tickets` → `triage_ticket()` → Postgres

## LLM Pipeline

The consumer runs three fixed LLM steps for each support ticket:

1. **Classify** — determines ticket category (7 types) and detects language
2. **Assess Urgency** — assigns urgency level and suggests an action
3. **Draft Response** — writes a reply in the customer's language

Each step feeds its output as context to the next. Failed events retry with exponential backoff; events that exhaust retries go to a dead-letter topic.

## Observability

The Grafana dashboard at [http://localhost:3000](http://localhost:3000) shows:

| Row | Panels |
|-----|--------|
| Overview | Events processed, processing rate, error rate, DLT count |
| Performance | Triage duration by step (p50/p95), DB save latency |
| Distribution | Events by category (donut), events by urgency (donut) |
| Errors | Error rate by type, retries over time |
| API | Request rate by endpoint, API latency (p95) |

Metrics are exposed at:
- Consumer: `http://localhost:8001/metrics`
- API: `http://localhost:8000/metrics`
- Prometheus targets: `http://localhost:9090/targets`

## Measured

The three LLM steps were run on **100 made-up support tickets** (50 Turkish, 50 English; 48 of
them difficult on purpose: sarcasm, misleading subjects, a prompt injection). One run on
2026-12-31 with `gemini-3.5-flash-lite`, called from an Apple M5 Pro laptop. Kafka and Postgres
are not part of these numbers.

| Measure | Result | Always giving the most common answer |
|---|---|---|
| Category correct (7 types) | **91 / 100** | 15 / 100 |
| Urgency correct (4 levels) | **85 / 100** | 43 / 100 |
| Urgency correct or one level off | 96 / 100 | |
| Category and urgency both correct | 79 / 100 | |
| Output matches the schema on the first try | 100 / 100 | |
| Reply in the customer's language | 100 / 100 | |
| **Reply claims something the pipeline can't back up** (lower is better) | **37 / 100** | |
| Reply has a language mistake (lower is better) | 13 / 50 Turkish, 0 / 50 English | |
| Time per ticket, including retries | median 2.9 s, p95 11.0 s | |

**What the mistakes show**

- **The prompt's gaps matter most.** Where the prompt settles the answer, category was right on
  49 of 50 tickets and urgency on 48 of 50. Where it doesn't, they fell to 42 and 37 of 50.
- **All 3 overdue large refunds were rated `medium` instead of `critical`.** The prompt names both
  "large refunds" (critical) and "refund delays" (medium), and never says how large is large.
- **Valid output is not the same as a good reply.** Every output passed the schema, yet some
  replies said an order was cancelled or invented a return policy. The draft prompt gives the
  model no company facts and never tells it not to promise actions, so replies need a person's
  approval before they are sent.

**How far to trust this**

- An AI (Claude) wrote the tickets and the answer key, following written
  [label rules](eval/LABEL_RULES.md) that I reviewed. I labelled the 20 separate practice tickets
  myself: before seeing the key, I matched it on category for 18 and on urgency for 11, so urgency
  is partly a matter of opinion.
- The AI also checked the replies with written [reply rules](eval/REPLY_RULES.md). I checked 11 of
  them: we agreed on claims for all 11 (some of which we had discussed first) and on language for
  8. The other 3 had a misspelling I had missed.
- With 100 tickets the scores are rough: the 95% range is 84–95% for category and 77–91% for
  urgency. The prompts were not changed for this test.
- The default model, `gemini-3.6-flash`, wasn't used: its free tier allowed 20 calls a day, enough
  for 6 tickets.

Every wrong ticket is listed in the [full report](eval/results/final_gemini-3.5-flash-lite_2026-12-31_144013.md). To repeat it:

```bash
# Needs GEMINI_API_KEY in .env. Makes about 300 calls in 25 minutes or more;
# if it stops at a daily limit, the same command carries on later.
GEMINI_MODEL=gemini-3.5-flash-lite uv run --group eval python eval/measure.py run final --rpm 12 --max-calls 400
uv run --group eval python eval/measure.py report final
```

The reply check is a separate step by hand: `python3 eval/review.py`.

## CI/CD

**GitHub Actions** runs lint and tests on every push and pull request to `main`:

- **Lint** — `ruff check` on all Python source and test files
- **Tests** — 59 tests via pytest (models, API endpoints, prompts, metrics, consumer retries)

A local **pre-push git hook** (`scripts/pre-push`) runs the same checks before allowing a push, so broken code never reaches the remote.

## Project Structure

```
src/triage_pipeline/
├── config.py      # pydantic-settings configuration
├── models.py      # domain models (events, triage results, intermediate models)
├── producer.py    # synthetic event generator + Kafka producer
├── consumer.py    # Kafka consumer + retry/DLT + metrics instrumentation
├── agent.py       # 3-step LLM pipeline (classify → urgency → draft)
├── llm.py         # original V0 single-call implementation
├── db.py          # Postgres persistence and query helpers
├── api.py         # FastAPI REST API + HTTP metrics + SPA serving
└── metrics.py     # Prometheus metric definitions

frontend/src/
├── main.jsx           # React entry point
├── App.jsx            # Router layout (/ and /admin)
├── App.css            # Styles with CSS custom properties + dark mode
├── api.js             # Fetch wrapper for all API calls
├── pages/
│   ├── CustomerView.jsx   # Ticket form + status lookup
│   └── AdminView.jsx      # Stats cards + ticket table + controls
└── components/
    ├── TicketForm.jsx     # Controlled form (name, email, subject, message)
    ├── TicketTable.jsx    # Expandable rows with per-row Process button
    ├── TicketDetail.jsx   # Full triage result view
    └── StatusBadge.jsx    # Color-coded status/urgency pill

monitoring/
├── prometheus.yml                          # scrape configuration
└── grafana/
    ├── provisioning/
    │   ├── datasources/prometheus.yml      # auto-provision Prometheus datasource
    │   └── dashboards/dashboards.yml       # dashboard file provider
    └── dashboards/
        └── triage-pipeline.json            # pre-built 12-panel dashboard

k8s/
├── kind-config.yaml         # kind cluster with NodePort mappings
├── namespace.yaml           # triage-pipeline namespace
├── secrets.yaml             # template (real secret created by setup script)
├── postgres.yaml            # ConfigMap + PVC + Deployment + Service
├── redpanda.yaml            # PVC + Deployment + ClusterIP Service
├── redpanda-console.yaml    # Deployment + NodePort Service
├── triage-api.yaml          # Deployment (init containers, readiness probe) + NodePort
├── triage-consumer.yaml     # Deployment (command override) + ClusterIP Service
├── prometheus.yaml          # ConfigMap + PVC + Deployment + NodePort Service
└── grafana.yaml             # ConfigMaps + PVC + Deployment + NodePort Service

scripts/
├── init_db.sql              # Postgres schema
├── pre-push                 # git hook: lint + test before push
├── k8s-setup.sh             # one-command K8s deployment
└── k8s-teardown.sh          # cluster cleanup

.github/workflows/
└── ci.yml                   # GitHub Actions: lint + test on push/PR
```

## Ports

| Service | Port | URL |
|---------|------|-----|
| Redpanda (Kafka) | 19092 | — |
| Redpanda Console | 8090 | http://localhost:8090 |
| Postgres | 5433 | — |
| FastAPI | 8000 | http://localhost:8000 |
| Vite Dev Server | 5173 | http://localhost:5173 |
| Consumer Metrics | 8001 | http://localhost:8001/metrics |
| Prometheus | 9090 | http://localhost:9090 |
| Grafana | 3000 | http://localhost:3000 |

### Kubernetes (kind) Port Mapping

| Host Port | NodePort | Service |
|-----------|----------|---------|
| 8000 | 30080 | triage-api |
| 3000 | 30300 | grafana |
| 9090 | 30090 | prometheus |
| 8090 | 30890 | redpanda-console |

## Version Roadmap

- **V0** — Core pipeline: produce → consume → triage → store
- **V1** — Multi-step LLM pipeline, retry/DLT, FastAPI API
- **V2** — Prometheus + Grafana observability
- **V3** — React frontend dashboard
- **V4** (current) — Kubernetes deployment via kind
