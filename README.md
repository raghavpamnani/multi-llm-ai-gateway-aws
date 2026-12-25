# Unified AI Model Gateway on AWS

**One interface for model access, comparison, document answers, and bounded agents.**

A portfolio implementation of an AI gateway built with React, FastAPI, OpenAI, Amazon Bedrock, and LangGraph, with Terraform deployment to ECS Fargate. It demonstrates application development alongside cloud delivery, identity, observability, and evaluation.

[Quick start](#run-locally-without-api-keys) · [Architecture](docs/architecture.md) · [Interview demo](docs/interview-demo.md) · [Interview Q&A](docs/interview-questions.md) · [AWS deployment](docs/deployment.md)

![Actual local chat interface using Mock Echo](docs/screenshots/chat-desktop.png)

*Actual local screenshot: Mock Echo demonstrates the request flow without real inference. Document/agent setup and mobile screenshots are in the [gallery](docs/screenshots/README.md). No screenshots claim live AWS deployment or paid-provider access.*

## What the project demonstrates

| Capability | Implementation |
| --- | --- |
| Unified model access | Validated `/v1/chat` contract; OpenAI Responses and Bedrock Converse adapters; mock default |
| Model comparison | Concurrent requests with shared input, independent errors, latency, token usage and estimates |
| Policy routing | Configured preference or lowest estimated cost; explicit, bounded cross-provider fallback |
| Cost accounting | Per-attempt known estimates and unknown charges; process counters and persistent CloudWatch metrics |
| Document RAG | S3 originals, overlapping chunks in OpenSearch Serverless SEARCH, BM25 retrieval, inspectable citations |
| Agentic workflow | LangGraph model/tool loop with document retrieval and arithmetic; four-tool/five-model-call limit |
| Authentication | Cognito code + PKCE sign-in, server-side JWT verification, administrator-only shared resources |
| Delivery | Docker, ECR, ECS Fargate, HTTPS ALB, Terraform and GitHub Actions OIDC releases |
| Monitoring | CloudWatch EMF metrics/dashboard/alarms, SNS and OpenTelemetry → ADOT → X-Ray tracing |
| Evaluations | Ten sample response/RAG/agent cases, transparent graders, offline CI gate and opt-in live runner |

**Scope:** this is a production-oriented portfolio, not a claim of production readiness. Live provider/account access and AWS rollout require your own setup. Document storage is shared between administrators; tenant isolation, hard budgets, rate limiting, streaming, vector retrieval, persistent billing and SageMaker adapters are not implemented. See [current status and next steps](docs/roadmap.md).

## Architecture at a glance

```mermaid
flowchart LR
    Browser[React + TypeScript] -->|HTTPS / Bearer token| ALB[Application Load Balancer]
    Browser <-->|Code + PKCE| Cognito[Amazon Cognito]
    ALB --> API[FastAPI on ECS Fargate]
    API --> Router[Routing + accounting]
    Router --> OpenAI[OpenAI Responses]
    Router --> Bedrock[Amazon Bedrock Converse]
    API --> RAG[Document retrieval]
    RAG --> S3[Amazon S3 originals]
    RAG --> Search[OpenSearch BM25 index]
    API --> Agent[LangGraph tool loop]
    Agent --> RAG
    Agent --> Calculator[Bounded arithmetic]
    Agent --> Router
    API --> CW[CloudWatch metrics / logs]
    API --> ADOT[OpenTelemetry + ADOT]
    ADOT --> XRay[AWS X-Ray]
```

The [architecture guide](docs/architecture.md) includes deployment, authentication, RAG/agent, and release diagrams, plus concrete design tradeoffs.

## Run locally without API keys

Requires **Python 3.11+**, **Node.js 22.22.2+**, and npm. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e './services/gateway[dev]'
python -m uvicorn gateway.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd apps/web
npm ci
npm run dev
```

Open the URL Vite prints, normally **http://127.0.0.1:5173**. With no environment configuration, the app uses `mock-echo`, authentication is off, and no AWS/model calls occur. Keep this mode on localhost. The development proxy forwards `/v1` and `/auth` to FastAPI. Local API docs: **http://127.0.0.1:8000/docs** (disabled when auth is enabled).

```bash
curl http://127.0.0.1:8000/v1/models
curl http://127.0.0.1:8000/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"model":"mock-echo","messages":[{"role":"user","content":"Explain an AI gateway"}]}'
```

Mock usage counts whitespace units, not real tokens. To load configuration explicitly, copy `.env.example` to ignored `.env`, edit locally, then start Uvicorn with `--env-file .env`. Never put provider secrets in frontend `VITE_` variables.

## Enable the full demo

| Step | Guide | Prerequisites |
| --- | --- | --- |
| Real responses and comparison | [OpenAI / Bedrock](docs/live-providers.md) | OpenAI API billing/key or AWS credentials, model access and Region |
| Routing and fallback | [Routing / costs](docs/routing-and-costs.md) | Enabled live model IDs and current token-price configuration |
| Document questions | [RAG setup](docs/rag-setup.md) | Private S3 bucket, OpenSearch Serverless SEARCH collection/index and policies |
| Multi-step tools | [LangGraph demo](docs/agent-demo.md) | Live model; RAG optional for calculator-only tasks |
| AWS hosting and cleanup | [Docker / Terraform](docs/deployment.md) | VPC/subnets/egress, ACM certificate, hostname and AWS permissions |
| Automated releases | [GitHub OIDC CI/CD](docs/cicd.md) | Existing ECS/ECR, AWS trust role, protected GitHub environment |
| Sign-in and roles | [Cognito](docs/authentication.md) | Required Terraform `app_url`, created users and optional `admins` membership |
| Dashboards and alerts | [Monitoring](docs/monitoring.md) | Terraform apply, new ECS release, confirmed SNS recipient |
| Quality checks | [Evaluations](docs/evaluations.md) | Offline: no keys; live: dedicated authenticated evaluation environment |

OpenAI models use `openai/<model-id>`; Bedrock models/profiles use `bedrock/<id>`. Compatibility, availability, access and pricing vary. Direct Anthropic, GPT-OSS hosting and SageMaker endpoint adapters are not assumed or implemented. Bedrock supports only the compatible text models you explicitly configure.

## Validate the project

```bash
# Activated Python environment, repository root
python -m pytest services/gateway/tests -q
python -m evals.run --mode offline

# Frontend
cd apps/web
npm test
npm run build
```

Terraform checks: `terraform -chdir=infra/terraform init -backend=false`, then `terraform -chdir=infra/terraform validate`; repeat for `registry` and `oidc`. These checks do not create AWS resources. Docker build/smoke checks run in CI; Docker was unavailable in the authoring environment.

Offline evaluation passes demonstrate scripted integration contracts, not real-model quality. Live evaluation requires `--allow-paid`, a Cognito admin access token and an isolated RAG corpus. Reports distinguish modes and never include raw responses or credentials. The [Actions tab](https://github.com/raghavpamnani/multi-llm-ai-gateway-aws/actions) shows actual CI outcomes; no uptime, benchmark, or deployment claims are inferred from the source code.

## Repository map

```text
apps/web/                   React chat, comparison, documents, agent and sign-in UI
services/gateway/            FastAPI contracts, adapters, routing, RAG, agents and telemetry
infra/terraform/             ECS/Cognito/monitoring service root
infra/terraform/registry/    ECR bootstrap root
infra/terraform/oidc/        GitHub deployment-role root
evals/                      Synthetic datasets, fixture responses, graders and runner
scripts/                    ECS task-definition renderer
examples/                   Fictional interview document
.github/workflows/          Tests, infrastructure, evaluations and gated release
docs/                       Architecture, screenshots, setup, demos and interview Q&A
```

## Security and operational boundaries

- Provider credentials stay on the server; ECS uses Secrets Manager and task roles. GitHub deploys with OIDC, without long-lived AWS keys.
- Cognito validates access tokens server-side. Shared RAG, agents and global usage require `admins`; ordinary users can chat/compare. Issued tokens can remain valid until expiry after logout or role changes.
- Fallback can send the prompt to another provider and incur another charge. It is opt-in and never substitutes a mock response for live inference.
- Telemetry excludes prompts, completions, document content, credentials and user IDs. Cost estimates are incomplete when usage/pricing is unknown and are not spending caps.
- AWS resources and live calls cost money. Review plans, retain protected state, and follow [cleanup instructions](docs/deployment.md#costs-and-cleanup).
- Do not commit credentials, Terraform state, private reports, or company documents. Review staged changes and enable repository secret scanning where available.

## Present it in an interview

Use the [step-by-step walkthrough](docs/interview-demo.md) for a five-minute local demonstration or a longer configured AWS demonstration. Prepare with the [question bank](docs/interview-questions.md). Show actual behavior and discuss tradeoffs: provider abstraction, bounded failure recovery, citation limits, tool authorization, OIDC trust, and observability without prompt logging.
