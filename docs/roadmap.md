# Delivery roadmap

Each phase should produce a runnable increment and evidence of its behavior.

1. **Unified API:** FastAPI schemas, deterministic mock adapter, provider interface, one Bedrock and one direct adapter; validate normalized errors and usage without live calls in CI.
2. **Interface:** React chat and comparison views; display model identity, failures, latency, and usage clearly.
3. **Routing:** Capability-aware policy, bounded retries/fallback, per-attempt usage, budget enforcement; exercise failure cases with mocked providers.
4. **RAG and agents:** Tenant-scoped S3 ingestion and OpenSearch retrieval with citations; LangGraph workflows with restricted tools and evaluation datasets.
5. **AWS:** Terraform networking, ECS, identity, secrets, logging, remote state, deployment and teardown runbooks; review costs before provisioning.
6. **Delivery and operations:** CI lint/type/test gates, dependency and secret scanning, OIDC deployment, telemetry, alerts, and load tests.
7. **Portfolio:** Architecture decisions, reproducible demo, evaluation results, documented limitations, and interview walkthrough.

Next implementation milestone: a locally runnable mock-backed `/v1/chat` endpoint with meaningful contract tests and clear setup instructions.
