# Current status and next steps

“Implemented” means code, tests and instructions exist. It does not imply live provider access or an AWS deployment has been validated in a user's account.

| Area | Implemented | Remaining |
| --- | --- | --- |
| API and UI | Mock, OpenAI, Bedrock; chat and comparison | Streaming, broader model compatibility |
| Routing/costs | Deterministic policies, opt-in fallback, known/unknown estimates | Hard budgets, durable tenant ledger, adaptive policy |
| RAG | S3 + lexical OpenSearch retrieval, citations | Vector/hybrid retrieval, PDF parsing, deletion/deduplication, ingestion jobs |
| Agents | Bounded LangGraph loop, retrieval and calculator | Checkpointing, cancellation, more tools with authorization |
| Identity | Cognito PKCE, server JWT verification, admin shared resources | Tenant-scoped retrieval, immediate token invalidation, richer roles |
| AWS delivery | Docker, ECS/ALB/IAM, OIDC release pipeline | Verified live rollout, autoscaling, resilience/load tests |
| Monitoring | EMF metrics, dashboard/alarms, ADOT/X-Ray | Live export verification, delivery heartbeat, operational SLOs |
| Evaluations | Synthetic cases, negative graders, offline CI and live runner | Holdout/domain corpus, human grading, entailment checks and repeated trials |
| Portfolio | README, diagrams, actual local screenshots and interview guides | Add verified live evidence only after running it safely |

Recommended next milestone: provision an isolated, budgeted AWS demo environment, validate Cognito → provider → RAG → agent → telemetry end to end, record actual results, and clean up. Then prioritize tenant isolation and spending/rate controls before adding untrusted users.
