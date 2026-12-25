# Architecture and design decisions

This document describes the implemented code and Terraform deployment topology. The source tree does not establish that AWS resources have been provisioned or that any account/model combination has been verified. See individual setup guides before running live features.

## Runtime and trust boundaries

```mermaid
flowchart TB
    User[Browser user] -->|Code + PKCE| Cognito[Cognito Hosted UI]
    User -->|HTTPS + access token| ALB[ALB: restricted IPv4 ingress]
    subgraph AWS[AWS account / existing VPC]
      subgraph Public[Public subnets in two AZs]
        ALB
      end
      subgraph Private[Private subnets: one Fargate task]
        API[Non-root FastAPI + compiled React assets]
        Collector[ADOT collector: localhost OTLP]
      end
      ALB -->|HTTP port 8000; ALB security group only| API
      Secrets[Secrets Manager] -->|Execution role injects key| API
      API -->|Task role| Bedrock[Bedrock runtime]
      API -->|Task role| S3[S3 originals]
      API -->|SigV4 + data policy| Search[OpenSearch Serverless SEARCH]
      API -->|EMF stdout / awslogs| Logs[CloudWatch logs and metrics]
      API -->|OTLP/HTTP| Collector
      Collector -->|Task role| XRay[X-Ray]
      Logs --> Dashboard[Dashboard + alarms]
      Dashboard --> SNS[SNS subscribers]
    end
    API -->|Outbound HTTPS| OpenAI[OpenAI Responses API]
```

The existing VPC must provide outbound connectivity. S3/OpenSearch, certificate, DNS, network infrastructure and secrets are separate prerequisites; service Terraform does not create them. Cognito, ECS, ALB, roles, logs and monitoring are managed in the service root. Private OpenSearch endpoints require VPC connectivity; public ADOT image pulls need egress or a private mirror.

Authentication protects `/v1` server-side. Public assets and `/auth/config` contain no secrets. JWTs require RS256 signature, issuer, expiry, client ID, access-token type and scope. Shared document/agent/global metrics endpoints also require the `admins` group. There is no per-user document isolation. API docs are disabled when auth is enabled.

## Unified chat and failure handling

```mermaid
sequenceDiagram
    participant UI as React
    participant API as FastAPI
    participant Router as Policy router
    participant Primary as Selected provider
    participant Backup as Alternate provider
    UI->>API: POST /v1/chat + Bearer token
    API->>API: Verify Cognito claims and validate request
    API->>Router: Explicit model or auto policy
    Router->>Primary: Normalized text request
    alt Successful response
      Primary-->>Router: Text + usage
    else Transient failure and fallback explicitly allowed
      Primary-->>Router: Rate limit / timeout / unavailability
      Router->>Backup: One cross-provider attempt
      Backup-->>Router: Text + usage or error
    end
    Router->>Router: Account for each attempt and preserve unknown charges
    Router-->>API: Selected model, attempts and known estimates
    API-->>UI: Response or sanitized failure
```

`balanced` is configured preference, not adaptive load balancing. `lowest_cost` ranks priced models using an input-byte heuristic plus maximum output tokens, not a true tokenizer or hard budget. Fallback uses configured provider preference and can be unpriced. Authentication/validation/content-filter failures do not trigger another paid call. Streaming is not implemented, so no partially streamed text is replaced. Comparison sends two independent explicit calls with fallback off.

## Document ingestion and RAG

```mermaid
flowchart LR
    File[UTF-8 .txt / .md] --> Validate[Validate filename and size]
    Validate --> S3[S3 original with generated ID]
    S3 --> Chunk[1600-character chunks / 200 overlap]
    Chunk --> Index[One OpenSearch document with nested chunks]
    Question[Question] --> BM25[BM25 keyword retrieval]
    Index --> BM25
    BM25 --> Evidence[Up to four source passages]
    Evidence -->|No matches| Abstain[Return without model call]
    Evidence -->|Matches| Model[Live model through router]
    Model --> Check[Check numbered citation IDs]
    Check --> UI[Answer + inspectable excerpts + warning]
```

Retrieval uses a SEARCH collection and lexical matching, not vector embeddings. Indexing one document makes its chunks visible together; it does not make S3 and OpenSearch a cross-service transaction. Indexing failures may retain S3 objects or leave uncertain indexing outcomes. Retry can create duplicates. Search visibility is eventually consistent. Citations identify evidence passages; ID validation does not establish factual entailment. Documents are untrusted data, and prompt injection remains a risk.

## Bounded agent graph

```mermaid
flowchart LR
    Start --> Decide[Model emits validated action JSON]
    Decide -->|retrieve_documents| Retrieve[Read document passages]
    Decide -->|calculator| Calculate[Bounded arithmetic parser]
    Retrieve --> Observe[Append tool observation and retained sources]
    Calculate --> Observe
    Observe --> Decide
    Decide -->|final| Answer[Final answer / citations]
    Decide -->|Invalid action, provider failure or limits| Stop[Partial trace and stop status]
```

LangGraph controls state and conditional transitions. The model chooses actions, but the server owns the tool allowlist and limits. At most four tools and five model turns run, with no agent fallback. A cooperative deadline and graph recursion limit prevent unbounded cycles, but do not forcibly cancel in-flight SDK calls. The calculator accepts arithmetic AST nodes only; it never evaluates arbitrary Python. There are no write/deployment/shell tools, checkpoints, or persistent agent memory.

## Release and evidence flow

```mermaid
flowchart LR
    PR[Pull request / push] --> Tests[Backend + frontend tests]
    PR --> Infra[Docker smoke + Terraform validation]
    PR --> Evals[Offline evaluation contracts]
    Tests --> Gate[All release prerequisites pass]
    Infra --> Gate
    Evals --> Gate
    Gate -->|Main and CD_ENABLED| Approval[Protected production environment]
    Approval --> OIDC[GitHub OIDC short-lived AWS role]
    OIDC --> ECR[Build and push unique image tag]
    ECR --> Digest[Resolve immutable digest]
    Digest --> Revision[Render and register task revision]
    Revision --> ECS[Update service and verify revision]
    ECS -->|Unsuccessful rollout| Rollback[Attempt previous revision]
```

Terraform owns infrastructure and task templates. CI owns the service revision; `ignore_changes` prevents Terraform from reverting releases. Configuration changes need a reviewed Terraform apply followed by a release. This workflow does not apply Terraform. OIDC trust is exact repository + `production` environment; GitHub environment rules enforce the branch boundary. Offline evaluations use scripted doubles; live evaluations are explicitly paid/manual and need an isolated corpus.

## Tradeoffs and next steps

| Decision | Benefit | Limit / next step |
| --- | --- | --- |
| One app image with static assets | Same-origin API; simple demo deployment | Independent frontend/CDN scaling deferred |
| Provider interface | Reuses routing and accounting across adapters | Model-specific compatibility still requires validation |
| Private tasks + restricted ALB | Smaller network exposure | Existing NAT/endpoints and certificate setup required |
| Shared administrator RAG | Explicit authorization boundary without pretending tenant isolation | Server-derived tenant ACLs/index isolation needed for multi-user documents |
| Standard token rates | Transparent, inspectable estimates | Not a billing ledger or spending enforcement |
| EMF metrics + sampled OTel traces | Durable aggregates with trace correlation | Best-effort delivery, sampling and unknown usage remain |
| Scripted CI evaluations | Reproducible regression gate without paid calls | Needs broader live/domain evaluation and human review |
| Single Fargate task | Simple portfolio deployment | No autoscaling or high availability claim |

Operational guides: [deployment](deployment.md), [authentication](authentication.md), [monitoring](monitoring.md), [evaluations](evaluations.md).
