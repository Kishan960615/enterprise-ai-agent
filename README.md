# Relay — Enterprise AI Agent Platform

![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-0.116-009688)
![React](https://img.shields.io/badge/React-19-61DAFB)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-4169E1)
![License](https://img.shields.io/badge/License-MIT-17201d)
[![CI](https://github.com/Kishan960615/enterprise-ai-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Kishan960615/enterprise-ai-agent/actions/workflows/ci.yml)

Relay is a production-oriented platform for building, running, supervising, and auditing tool-using AI agents. It demonstrates durable multi-step execution, deterministic policy enforcement, human approval gates, tenant isolation, citations, artifacts, and a polished live operations console.

![Completed supervised agent run](docs/images/supervised-run.png)

<table>
  <tr>
    <td width="50%"><img src="docs/images/approval-inbox.png" alt="Operator approval inbox" /></td>
    <td width="50%"><img src="docs/images/artifacts.png" alt="Generated artifact library" /></td>
  </tr>
  <tr>
    <td align="center"><strong>Argument-bound approval gate</strong></td>
    <td align="center"><strong>Tenant-authorized artifacts</strong></td>
  </tr>
</table>

## Why it is different

This is not a chatbot wrapper. The model proposes a typed plan; deterministic application code validates and authorizes it. Every tool call is schema-checked, risk-classified, idempotent, checkpointed, and recorded. High-risk actions pause for an operator whose approval is bound to the exact normalized arguments.

## Demo workflow

> Find invoices over USD 10,000 from last month, summarize trends, generate a report, and send it to the finance manager.

Relay:

1. Creates and validates a four-step plan.
2. Retrieves an invoice-review policy with a citation.
3. Runs a restricted read-only invoice query.
4. Generates a Markdown report artifact.
5. Pauses before simulated delivery.
6. Resumes only after operator approval.
7. Returns an evidence-backed result and complete event history.

No real email is sent. The delivery tool records a simulated side effect.

## Architecture

```mermaid
flowchart LR
    UI["React operations console"] --> API["FastAPI API"]
    API --> Auth["JWT + workspace policy"]
    API --> PG[("PostgreSQL")]
    API --> Redis[("Redis / ARQ")]
    Redis --> Worker["Durable worker"]
    Worker --> Runtime["Agent runtime"]
    Runtime --> Provider{"Provider policy"}
    Provider --> Demo["Deterministic provider"]
    Provider --> OpenAI["OpenAI Responses API"]
    Runtime --> Planner["Typed planner"]
    Runtime --> Policy["Policy + approvals"]
    Runtime --> Tools["Governed tools"]
    Runtime --> Events["Append-only events"]
    Tools --> RAG["Knowledge search"]
    Tools --> SQL["Read-only demo data"]
    Tools --> Artifacts["Report artifacts"]
```

## Implemented capabilities

- Multi-tenant JWT authentication with rotating hashed refresh tokens.
- Role model: member, operator, workspace administrator.
- Immutable versioned agent definitions.
- Configurable OpenAI Responses API provider with strict Pydantic planning output.
- Deterministic provider retained for offline demos and CI.
- Typed, acyclic plan validation.
- PostgreSQL-authoritative runs, plans, steps, checkpoints, events, and audit records.
- Redis/ARQ asynchronous execution.
- Versioned tool registry with JSON Schema contracts.
- Knowledge search, safe arithmetic, restricted SQL, report generation, email draft, and mock email delivery.
- High-risk approval interrupt and durable resume.
- Server-Sent Events with ordered replay.
- Tenant-authorized artifact and durable-memory endpoints.
- Prometheus metrics and structured JSON logging.
- Responsive React console with live progress and approvals.
- Docker Compose and GitHub Actions.

## Quick start

Requirements: Docker Desktop or Docker Engine with Compose.

```bash
cp .env.example .env
docker compose up --build
```

Open:

- Web console: [http://localhost:3010](http://localhost:3010)
- API: [http://localhost:8010](http://localhost:8010)
- OpenAPI: [http://localhost:8010/docs](http://localhost:8010/docs)
- Metrics: [http://localhost:8010/metrics](http://localhost:8010/metrics)

### Demo accounts

All use `DemoPass123!` in development:

| Account | Role |
|---|---|
| `member@example.com` | Submit and inspect runs |
| `operator@example.com` | Resolve approval requests |
| `admin@example.com` | Configure workspace agents |

Run a workflow as the member, sign out when it pauses, then sign in as the operator to approve or reject the exact action.

### Optional OpenAI provider

Offline mode is the default. To use real model-backed planning and synthesis, set:

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-5.6-sol
OPENAI_REASONING_EFFORT=medium
```

The adapter uses the OpenAI Responses API, disables response storage, parses plans directly into the typed `PlanSpec`, and replaces model-supplied risk labels with authoritative tool metadata before execution. See the official [model guidance](https://developers.openai.com/api/docs/guides/latest-model) for current model selection.

## Development

Backend:

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m enterprise_agent.seed
uv run uvicorn enterprise_agent.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Quality:

```bash
make format-check
make lint
make typecheck
make test
make test-integration
```

## Security model

- Model and retrieved content are untrusted.
- The model cannot grant permissions or bypass approval.
- SQL is parsed and constrained to one read-only statement; the adapter executes a fixed tenant-safe demo query.
- Artifacts use server-generated opaque paths.
- High-risk calls require an exact argument-hash match.
- Completed side effects use deterministic idempotency keys.
- Access to tenant-owned resources always includes workspace scope.
- Secrets are configuration-only and redacted from public events.

See [SECURITY.md](SECURITY.md) and [architecture](docs/ARCHITECTURE.md).

## Repository structure

```text
backend/             FastAPI, domain, persistence, agent runtime, tools, tests
frontend/            React operations console
deploy/docker/       Non-root production containers
docs/                Architecture, requirements traceability, runbooks
evals/               Deterministic agent scenarios
.github/workflows/   CI quality and container checks
```

## Roadmap

- External Enterprise RAG connector.
- OIDC/SAML and SCIM.
- Isolated remote tool runners.
- Agent evaluation and promotion gates.
- Governed MCP tool integration.

## License

MIT
