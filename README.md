# Multi-LLM AI Gateway on AWS

A production-oriented portfolio platform for accessing multiple language models through one API. This repository includes a runnable mock-backed FastAPI gateway, tests, and an architecture plan. Live provider integrations and AWS deployment are planned.

## Planned capabilities

- Unified chat API with provider adapters and normalized usage reporting.
- React chat and model comparison interface.
- Policy-based routing, explicit fallback, request budgets, and cost estimates.
- Tenant-isolated retrieval and bounded agent workflows.
- Terraform-managed AWS infrastructure, CI checks, and operational telemetry.

## Repository layout

```text
apps/web/                  React + TypeScript interface
services/gateway/          Python + FastAPI gateway
packages/contracts/        Shared API contracts and examples
infra/terraform/           AWS infrastructure modules and environments
evals/                     Evaluation datasets and scoring harness
docs/                      Architecture, decisions, and roadmap
.github/workflows/         CI/CD workflows (to be implemented)
```

Start with [architecture](docs/architecture.md) and the [delivery roadmap](docs/roadmap.md).

## Credential hygiene

Use `.env.example` as a template for local configuration. Keep real keys in ignored local files or AWS Secrets Manager. Use short-lived AWS identities and GitHub OIDC for deployment. Never commit Terraform state, customer prompts, private documents, credentials, or company information. Ignore rules are only a safeguard: inspect staged changes and enable repository secret scanning before publishing.

## Development status

The mock API supports model discovery, validated chat requests, health checks, and OpenAPI documentation. No cloud resources or paid model calls are used. The project is not production-ready.

## Run the mock gateway locally

Requires Python 3.11 or newer. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e './services/gateway[dev]'
python -m uvicorn gateway.main:app --reload --host 127.0.0.1 --port 8000
```

Open [interactive API docs](http://127.0.0.1:8000/docs). No AWS account, API keys, or `.env` file is needed. This milestone always uses the mock provider; environment settings do not enable live inference.

```bash
curl http://127.0.0.1:8000/v1/models
curl http://127.0.0.1:8000/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"model":"mock-echo","messages":[{"role":"user","content":"Explain an AI gateway"}],"max_output_tokens":256}'
```

The response includes a unique request ID, mock model identity, echoed text, finish reason, usage, and zero estimated cost. Usage is measured in whitespace-separated units for demo purposes, not real tokenizer counts. Output is deterministic except for the request ID. Unknown models return HTTP 404; invalid requests return HTTP 422. Streaming is not supported.

Run tests in a separate terminal with the virtual environment activated:

```bash
python -m pytest services/gateway/tests -q
```

For an interview demo, show model discovery, a chat request, output truncation with `max_output_tokens: 3`, and validation errors in `/docs`. Explain the `Provider` interface as the extension point for Bedrock and direct providers. Authentication, rate limiting, real inference, and AWS deployment remain future milestones; bind this unauthenticated demo to localhost.
