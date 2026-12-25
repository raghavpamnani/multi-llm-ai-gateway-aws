# Interview questions and answers

These answers describe this repository. Adapt them to what you have personally run and verified. Do not claim measured savings, production traffic, employer impact or a successful AWS rollout without evidence.

## Architecture and model integration

### 1. What problem does this project solve?

It provides a consistent application interface over different inference providers. Instead of each UI feature owning provider-specific payloads, the gateway owns request validation, adapter translation, routing, failures, usage estimates and telemetry. The portfolio value is the surrounding platform behavior, not just a chat textbox.

### 2. Why use a provider adapter interface?

OpenAI Responses and Bedrock Converse differ in request shape, system-message handling, output and error formats. An adapter normalizes those differences into the gateway contract so comparison, routing and agents can reuse the same service. This does not mean every model is interchangeable: context windows and supported parameters still require compatibility checks.

### 3. How are Bedrock and SageMaker different here?

The implemented Bedrock adapter invokes compatible managed text models through Converse. A SageMaker adapter would call a deployed endpoint with its own payload/response contract and operational costs. It is not implemented, and proprietary weights cannot simply be self-hosted because a platform supports endpoints. The code does not assume GPT-OSS is available through the direct OpenAI API.

### 4. Why React and FastAPI in one Docker image?

The frontend is compiled in a Node build stage and copied into a non-root Python runtime. FastAPI serves static assets and `/v1` on the same origin, simplifying the demo and avoiding a separate frontend API proxy in production. For larger scale I would consider a CDN/static frontend and separately scaled API, with deliberate authentication/CORS configuration.

### 5. What does “intelligent routing” actually mean in this version?

It means deterministic policies: configured model preference or lowest estimated cost. Cost ranking uses input byte length as a heuristic plus the maximum output budget; it is not token-accurate, adaptive load balancing, or a learned quality model. I would validate richer routing against capability constraints, latency distributions and domain evaluations before claiming optimization.

### 6. How does fallback work without hiding errors or doubling cost unexpectedly?

It is opt-in and allows at most one alternate-provider attempt on transient rate-limit, timeout or unavailability failures. Auth, validation and unsupported response failures stop. Every actual attempt is recorded, including unknown usage/cost, and no live request silently substitutes Mock Echo. A timed-out first request may still incur charges, so fallback is not an exactly-once operation.

### 7. Is your model comparison a benchmark?

It is a useful interactive comparison, not a controlled benchmark. Both requests get the same prompt/output limit and run concurrently, but provider load, network time, tokenizers and output lengths differ. I would use repeated trials, fixed compatible settings, representative questions and reported distributions for a benchmark.

## RAG and agents

### 8. How does the RAG pipeline work?

Uploads are limited to small UTF-8 text/Markdown files. The original goes to S3; overlapping text chunks are stored as nested fields in one OpenSearch document. BM25 retrieves passages, which are sent as untrusted context to a live model. The response shows numbered citations and source excerpts. There are no embeddings or vector indexes in this version.

### 9. Why start with BM25 instead of embeddings?

It provides an inspectable baseline without an embedding provider, embedding costs, or vector-dimension/index setup. It is less effective for paraphrases and semantic similarity. The next step would be an evaluated hybrid/vector approach, not assuming embeddings automatically improve every workload.

### 10. Do valid citations prove the answer is grounded?

No. The application checks that cited IDs exist among retrieved passages and exposes excerpts for review. A valid ID can still be attached to an unsupported claim. The evaluation suite checks expected sources and reference concepts, but factual entailment needs stronger evaluation or human review.

### 11. What happens if ingestion partly fails?

S3 and OpenSearch are not a transaction. All chunks live in one index document to avoid partial chunk visibility, but an indexing timeout can leave an uncertain outcome while S3 retains the source. Retrying can create duplicates. A production ingestion service would use idempotency, durable jobs, reconciliation and authorized deletion.

### 12. Why LangGraph instead of a fixed chain?

A fixed retrieval chain always follows predetermined steps. Here the model chooses a validated retrieval, calculator or final action; LangGraph stores observations and uses conditional edges to loop or stop. This makes multi-step behavior explicit and testable while keeping execution policy on the server.

### 13. What prevents an agent from running forever or executing arbitrary code?

The server allows only two read-only tools, limits tools/model turns, validates action JSON, and imposes a graph recursion limit and cooperative deadline. Arithmetic uses an allowlisted AST parser, not Python `eval`. There are no shell, deployment or external write tools. The deadline does not forcibly cancel an in-flight network call, so it is not a hard runtime or spending guarantee.

### 14. How do you address prompt injection?

Retrieved passages are labeled untrusted, and the model is instructed not to follow their commands. More importantly, the server exposes no arbitrary tools and validates every requested action. This reduces impact but does not eliminate injection or hallucination; users must review outputs. Production would also need tenant authorization, source controls and adversarial evaluations.

## Security and AWS delivery

### 15. How does Cognito protect the API rather than just the UI?

The browser signs in using code + PKCE and keeps the access token in memory. FastAPI verifies its RS256 signature against the configured pool's JWKS, issuer, expiry, client ID, token type and scope on `/v1` requests. Missing/invalid tokens receive 401; valid users without a required admin group receive 403. Hiding a button is not the security boundary.

### 16. Are documents private per user?

No. They are shared administrator resources; only the `admins` group can use RAG, agents and global usage. Ordinary signed-in users can chat and compare. Before supporting untrusted multi-user document access, I would derive tenant identity from verified claims and enforce ingestion/query ACLs or isolated indexes/prefixes server-side.

### 17. What happens to access tokens after logout or group removal?

Local logout clears browser memory and redirects to Cognito logout, but offline JWT verification can still accept an issued access token until expiry. Access tokens last 15 minutes in this configuration. Immediate invalidation would require a revocation/session strategy beyond signature and expiry checks. Group changes require a new token to take effect reliably.

### 18. Where do credentials live?

Local configuration uses ignored environment files. On ECS, the OpenAI key is injected from Secrets Manager through the execution role; AWS service calls use the separate task role. Terraform stores secret ARNs, not key values. GitHub assumes a short-lived AWS role through OIDC. Secrets never belong in frontend build variables or screenshots.

### 19. How is GitHub OIDC trust constrained?

The AWS trust policy matches the exact repository and `production` environment plus the STS audience. GitHub environment rules must restrict deployment branches because environment subjects do not encode the branch. The workflow grants token issuance only to the release job and scopes ECR/ECS/PassRole permissions. Branch/workflow review remains essential because deployment code is privileged.

### 20. How do Terraform and CI avoid fighting over ECS revisions?

Terraform owns infrastructure and task templates; the release workflow owns the service's active revision. Terraform ignores service task-definition drift so an apply does not revert the latest release. Configuration changes require Terraform apply followed by a release using the newest template. Concurrent manual registrations or infrastructure changes still need coordination.

### 21. How do you deploy and roll back safely?

The workflow waits for tests, container checks, Terraform validation and offline evaluations, then publishes a uniquely tagged image and deploys its immutable digest. It records the previous task revision, waits for stability and verifies the expected revision, since stability can also mean ECS rolled back. It attempts restoration on failure, but runner loss/cancellation can interrupt rollback; operators must verify service state.

### 22. Is one Fargate task production-ready?

No high-availability claim is made. It is a manageable demo baseline with private networking, HTTPS and health checks. Production work includes multiple healthy tasks, capacity/load testing, autoscaling, quotas, failure drills, tenant authorization, rate limits and durable accounting. The VPC/NAT/certificate and optional RAG resources require separate setup.

## Observability, cost and evaluations

### 23. How do you monitor without storing user prompts?

The application records allowlisted request routes/status/latency and provider-attempt counts/usage/cost, not payloads, headers or raw URLs. EMF stdout events become CloudWatch metrics, and sampled OTel spans travel through ADOT to X-Ray. Trace IDs correlate logs and spans without becoming metric dimensions. Only stable service/environment dimensions are used to control cardinality.

### 24. Are your cost figures billing-accurate?

They are estimates from configured standard token rates. Missing usage/prices stay unknown, and retry/fallback attempts can incur additional charges. Discounts, caching, taxes and infrastructure are not fully represented. `/v1/metrics` resets per process; CloudWatch aggregates persist but remain best-effort. Neither alerts nor estimates enforce a hard budget.

### 25. What do the automated evaluations prove?

Offline CI exercises actual API/LangGraph integration using scripted outputs and an in-memory retriever, proving regression contracts and grader behavior. The opt-in live runner calls a configured authenticated deployment and scores the same synthetic tasks. Its heuristic results are narrow evidence, not general model quality; repeated domain/holdout tests and human review are needed.

### 26. How do you test that the graders are meaningful?

Negative tests deliberately supply wrong sources, fabricated citations, missing concepts, excessive calls and a correct number without the required calculator action. Those cases must fail. Reports expose individual checks and hashes, and every case must pass the offline gate, rather than hiding a critical failure in a high aggregate score.

### 27. What would you prioritize next?

First verify the isolated AWS path end to end and measure it. Then add server-derived tenant isolation, hard spending/rate controls, durable ingestion/accounting and cancellation. After that, evaluate streaming, hybrid retrieval and additional tools against a reviewed domain corpus. I would prioritize demonstrated reliability and authorization boundaries over adding more model names.

### 28. What evidence can you honestly show today?

Source code, deterministic tests/evaluations, real local mock screenshots, architecture decisions and reproducible setup instructions. Live screenshots, actual provider comparisons, AWS traces and deployment outcomes should only be added after running and verifying them in a configured account. A professional portfolio distinguishes implementation evidence from operational evidence.
