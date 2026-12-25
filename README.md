# Multi-LLM AI Gateway on AWS

A production-oriented portfolio platform for accessing multiple language models through one API. This repository includes a React + TypeScript chat interface, a runnable mock-backed FastAPI gateway, tests, and an architecture plan. OpenAI and Bedrock text adapters are implemented and opt-in; AWS deployment is planned.

## Planned capabilities

- Unified chat API with provider adapters and normalized usage reporting.
- React chat interface (implemented) and model comparison (planned).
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
.github/workflows/         API and frontend CI checks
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

Open [interactive API docs](http://127.0.0.1:8000/docs). No AWS account, API keys, or `.env` file is needed. The default is mock-only. Enable paid providers with the [live provider setup guide](docs/live-providers.md).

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

## Run the chat interface

Use Node.js 22.22.2 or newer and npm. Keep the FastAPI server running on port 8000 using the instructions above, then open another terminal:

```bash
cd apps/web
npm ci
npm run dev
```

Open the local URL printed by Vite (normally `http://127.0.0.1:5173`). The development server proxies `/v1` requests to `http://127.0.0.1:8000`, so browser credentials and CORS configuration are unnecessary. If that port is occupied, use the URL Vite prints.

The playground discovers available models, sends conversation history, shows the latest usage and latency, and lets you adjust the maximum output or start a new chat. Failed requests preserve your draft. Chat history stays in browser memory and resets on refresh.

**Default model:** `mock-echo` (no real inference). The OpenAI Responses and Bedrock Converse adapters are implemented. See [live provider setup](docs/live-providers.md) to configure API keys, IAM access, regions, and model IDs. No live models are enabled until you configure them.

Frontend checks:

```bash
cd apps/web
npm test
npm run build
```

The production build is written to `apps/web/dist`. Deploying it requires a same-origin reverse proxy for `/v1` to the gateway; `vite preview` alone does not configure that API connection. The local Vite development server is the supported interview demo setup for this milestone.

## Compare models side by side

Open **Compare models** in the playground. Configure at least two models using the [live provider guide](docs/live-providers.md); the selectors default to OpenAI and Bedrock when both are enabled. Choose two different models, enter one shared prompt, set an output budget, and click **Compare models**.

Both requests run concurrently through `/v1/chat` using identical prompt text and output limits, with no previous chat history. Each card independently shows its response or error, browser-observed latency, input/output/total usage, finish reason, request ID, and cost estimate when available. One failed request does not discard the other result. Running again sends two new requests and can incur two new charges.

Latency includes browser, network, gateway, and inference time; it is not a controlled benchmark. Token counts use each provider's tokenizer and may include reasoning; mock whitespace units are explicitly labeled. Equal output limits do not guarantee equal response lengths. Live cost remains **Not estimated** until pricing is configured. Results stay in browser memory. Automated comparison tests use simulated provider responses, without paid calls.

## Routing, fallback, and cost tracking

Select **Auto · intelligent routing** in Chat to use configured preference or lowest estimated cost. Opt into **Allow cross-provider fallback** to permit one alternate-provider attempt on transient failures. Configure current per-model token rates in `MODEL_PRICING_JSON`; inspect the decision, per-attempt costs, and **Refresh cost tracking** totals in the UI. See the [routing and cost demo guide](docs/routing-and-costs.md) for configuration, API examples, and accounting limitations. Aggregates are process-local and reset on restart; this milestone does not enforce spending budgets.

## Ask questions about documents (RAG)

The **Documents** view uploads UTF-8 `.txt`/`.md` files to S3, indexes overlapping chunks in OpenSearch Serverless, and generates answers with numbered citations and inspectable source excerpts. This milestone uses keyword retrieval (BM25), not vector embeddings. Configure a private bucket, a Serverless **SEARCH** collection, IAM/data access policies, and a live model using the [RAG AWS setup guide](docs/rag-setup.md). RAG is disabled by default; no cloud resources are provisioned automatically. This local demo uses one shared document workspace and has no tenant isolation yet.

## Multi-step agents with LangGraph

The **Agent** tab lets a live model choose document retrieval, bounded arithmetic, and final-answer actions in a LangGraph loop. It displays tool results, source excerpts, call counts, and known cost estimates. Runs allow at most four tool calls and five model calls. Follow the [interview demo guide](docs/agent-demo.md) and upload the included fictional rates document for a retrieval-and-calculation walkthrough.

## Docker and AWS ECS Fargate

The root Dockerfile packages React and FastAPI into one non-root container. Terraform creates an ECR repository (separate bootstrap root), then ECS Fargate behind an HTTPS ALB with restricted ingress, task IAM roles, Secrets Manager injection, and CloudWatch logs. It uses your existing VPC/subnets, certificate, and outbound connectivity. Follow [deployment and cleanup instructions](docs/deployment.md). No AWS resources are created until you review and apply Terraform.

## GitHub Actions CI/CD

The **Release to ECS** workflow gates deployment on tests, container smoke checks, and Terraform validation. With `CD_ENABLED=true` and a protected `production` environment, it assumes an AWS role through OIDC, pushes an immutable ECR image, deploys its digest to ECS, verifies the rollout, and attempts rollback on failure. Follow the [GitHub and AWS setup guide](docs/cicd.md). No long-lived AWS keys belong in GitHub; deployment is disabled until configured.

## Cognito authentication

The app supports Cognito Hosted UI sign-in with authorization code + PKCE and server-side access-token verification. ECS Terraform enables authentication and provisions the pool/client/domain/scope; set the required `app_url` and create users through Cognito. Chat/comparison are available to signed-in users; shared RAG, agents, and global metrics require the `admins` group. Follow [authentication setup and interview instructions](docs/authentication.md). Local mock development remains unauthenticated unless explicitly enabled.

## CloudWatch and OpenTelemetry

The gateway emits privacy-filtered request/model metrics to CloudWatch through EMF logs and OpenTelemetry traces through an ECS ADOT sidecar to X-Ray. Terraform adds a dashboard, operational alarms, and an SNS alert topic. Metrics cover latency, errors, provider tokens, fallback, known cost estimates, and unknown-charge attempts. Follow [monitoring setup and interview instructions](docs/monitoring.md); configure pricing, alert recipients, and thresholds before deploying. Prompts, document text, credentials, and user identifiers are excluded from application telemetry.

## Automated evaluations

Run `python -m evals.run --mode offline` for ten deterministic response/RAG/agent integration cases and a per-check JSON report. GitHub Actions runs these contracts and gates ECS releases. Opt-in `--mode live --allow-paid` evaluates an authenticated real gateway using synthetic documents and a dedicated RAG index. See [evaluation setup and interview walkthrough](docs/evaluations.md). Offline passes are scripted regression results, not real-model quality scores.
