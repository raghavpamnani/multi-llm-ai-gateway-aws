# Architecture proposal

## Request flow

```mermaid
flowchart LR
    User --> Web[React web client]
    Web --> ALB[HTTPS load balancer]
    ALB --> API[FastAPI on ECS Fargate]
    Cognito[Cognito identity] --> API
    API --> Policy[Routing and budget policy]
    Policy --> Providers[Provider adapters]
    Providers --> Bedrock[Amazon Bedrock]
    Providers --> External[OpenAI and Anthropic APIs]
    Providers --> SageMaker[SageMaker endpoint: optional]
    API --> RAG[Retrieval service: later phase]
    RAG --> S3[S3 source documents]
    RAG --> Search[OpenSearch vector index]
    API --> Telemetry[OpenTelemetry and CloudWatch]
    Secrets[Secrets Manager] --> API
```

## Boundaries and decisions

The browser calls only the gateway; provider credentials stay server-side. FastAPI validates identity and request limits before routing. Each provider adapter translates a common chat contract into provider-specific requests and normalizes responses, errors, and token usage. Bedrock exposes selected Amazon, Anthropic, and Meta models; direct APIs are separate adapter choices. Model availability, regional access, pricing, and API compatibility must be verified during implementation.

Begin with a deterministic mock provider, then one Bedrock adapter and one direct provider. Add SageMaker only when a concrete hosted-model use case justifies its operational cost. Keep LangGraph and retrieval behind separate service interfaces so basic chat remains independently testable.

## API direction

Version endpoints under `/v1`. Start with `POST /v1/chat`, `GET /v1/models`, and separate liveness/readiness probes. Chat requests carry messages, optional model choice, output limits, and a request ID. Responses include the selected provider/model, text, finish reason, usage, and an explicitly labeled cost estimate. Define streaming semantics in a later API decision before implementation.

Routing must respect model capabilities, tenant allowlists, latency preferences, and budgets. Fallback is bounded and observable; do not retry invalid requests or silently switch models after streaming output begins. Apply deadlines and cancellation across provider calls. Track usage per attempt, including failed or retried calls where usage is available.

## Security and operations

- Verify Cognito token signatures, issuer, audience, and expiry server-side.
- Use least-privilege ECS task roles and Secrets Manager for direct-provider secrets.
- Run tasks in private subnets; explicitly design outbound access for external providers.
- Apply request size limits, per-tenant rate limits, and spending controls.
- Exclude prompts, completions, secrets, and retrieved content from telemetry by default.
- Isolate retrieval by authenticated tenant at ingestion and query time; treat documents and model output as untrusted data.
- Require explicit authorization for agent tools and bound steps, time, and spend.
- Use encrypted remote Terraform state with locking; never commit state.
- Deploy through reviewed GitHub Actions using AWS OIDC and environment protections.

OpenSearch, NAT, load balancers, and model endpoints have ongoing costs. Keep them out of the initial local scaffold; document estimates and teardown procedures before deployment.

## Open decisions

Choose the initial AWS region, allowed models, monthly development budget, tenant model, retention policy, and streaming contract before implementing the corresponding deployment or feature.
