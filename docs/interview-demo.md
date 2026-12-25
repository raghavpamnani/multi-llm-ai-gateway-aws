# Interview walkthrough

Use this guide to demonstrate what actually runs. The project has two paths: a credential-free local demo and a configured live/AWS demo. Never present mock responses, scripted evaluation scores, or source-code diagrams as proof of a deployed platform or model benchmark.

## Prepare before the interview

- Choose a short path and rehearse it. Keep the repository, architecture guide and terminal ready; avoid provisioning infrastructure during the interview.
- Check Python 3.11+ and Node 22.22.2+. Install dependencies in advance. Reserve ports 8000 and 5173.
- Use only the fictional example document. Hide credentials, shell history with tokens, account identifiers and cloud billing details from screen sharing.
- For live mode, verify credentials, Cognito accounts/groups, Region/model access, TLS/DNS, RAG index visibility, allowed ALB IP, prices and budget alerts beforehand. Have the local path ready if an external dependency fails.
- Re-run tests and record actual results. Do not promise response latency, accuracy, uptime or cloud cost savings that you have not measured.

## Five-minute local path: no AWS or API keys

**0:00–0:40 — Explain the problem.**

Suggested opening: “This project puts a consistent API and UI in front of multiple model providers. Around model calls it adds explicit routing, failure handling, usage estimates, document retrieval, bounded tools, identity and operational telemetry. I’ll demonstrate the local request flow first and distinguish the AWS integrations from what is running here.”

**0:40–2:00 — Show a real request.**

From the repository root, create/activate the environment and install dependencies as in the README. Start an explicit mock-only gateway:

```bash
AUTH_ENABLED=false RAG_ENABLED=false TELEMETRY_ENABLED=false \
OPENAI_MODELS= BEDROCK_MODELS= \
python -m uvicorn gateway.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd apps/web
npm ci
npm run dev
```

Open the local URL. Select `mock-echo` and send: **“Explain how a unified AI gateway standardizes provider requests.”** Show the echo, request ID, whitespace usage, zero cost, and observed local latency. State that this is not real inference or a provider performance measurement. Change output limit to a small value and show `finish_reason=length`.

**2:00–3:00 — Explain adapters and failure recovery.**

Open `services/gateway/src/gateway/providers.py` and `routing.py`. Point to the common contract, allowlisted configured model IDs, disabled SDK retries, and one optional cross-provider fallback. Explain that auth/validation errors do not justify a second paid call, and timeout usage can remain unknown. Show the actual offline failure tests:

```bash
python -m pytest services/gateway/tests/test_routing.py -q
```

Auto/live comparison cannot be demonstrated with only one mock model. Show their implementation/tests or the configured live path rather than inventing another available provider.

**3:00–4:00 — Demonstrate evaluation discipline.**

```bash
python -m evals.run --mode offline
```

Open `evals/reports/latest.json`. Show per-case checks for response concepts, expected RAG sources and agent tool sequence. Explain that the API/LangGraph code executes, but provider outputs are scripted and the retriever is an in-memory test double. Show a negative grader test for fabricated `[99]` citations or correct arithmetic without tool execution.

**4:00–5:00 — Connect code to cloud design.**

Open [architecture diagrams](architecture.md). Explain HTTPS ALB → private Fargate task, server-side provider credentials, Cognito tokens, OIDC deployment, and EMF/OTel monitoring. Finish with one concrete limitation and next step: shared administrator documents need tenant isolation and spending controls before admitting untrusted users.

## Longer live path: 12–15 minutes

Only use this path after completing the linked setup guides and rehearsing with actual resources. Each model/agent invocation can incur charges.

| Time | Action | Evidence to show |
| --- | --- | --- |
| 0–2 min | Sign in through Cognito | PKCE redirect and authenticated app; no tokens/passwords on screen |
| 2–4 min | Select one configured OpenAI model and one Bedrock model in Compare | Same prompt/output budget; independent responses, usage and latency |
| 4–6 min | Use Auto routing and configured prices | Actual selected model, policy and known estimate; mention heuristic limits |
| 6–8 min | Upload `examples/interview-rates.txt` and ask about rates | S3/OpenSearch flow, numbered citation and exact source excerpt |
| 8–11 min | Ask the agent to retrieve rates and calculate 3 workers × 30 days + support | Actual retrieval/calculator trace, expected fictional result 1170 USD, call bounds |
| 11–13 min | Show dashboard and a sampled trace | Actual CloudWatch requests/tokens/unknown charges and OTel span hierarchy |
| 13–15 min | Show release workflow and evaluation report | Actual Actions outcome and mode-labeled report, not an assumed successful deployment |

Suggested shared comparison prompt: **“Explain why an AI gateway might use more than one provider, in three concise points.”** Do not turn a single timing result into a benchmark; network, model load, tokenizers and output lengths differ.

Suggested RAG question: **“What are the fictional worker daily price and support fee? Cite the document.”** Wait for OpenSearch visibility after upload. No matching passages should return without generation. Inspect the excerpt before claiming the answer is supported.

Suggested agent question: **“Retrieve the worker rate and support fee from the interview document. Use the calculator to compute the total for 3 workers over 30 days including support, then cite your source.”** Intended result: `12 * 3 * 30 + 90 = 1170`. Show the trace that actually occurred; the model can choose a different path or fail JSON instructions.

Fallback demonstration: prefer the routing unit tests. Do not deliberately revoke production credentials, exhaust quota, or break an AWS service for a live failure demo. The checkbox permits fallback; it does not guarantee that the selected call will fail or switch.

## Troubleshooting without losing the narrative

| Symptom | Check / response |
| --- | --- |
| Cannot reach gateway | Ensure port 8000 is listening and Vite proxy is active; use API health endpoint |
| Cognito callback rejected | Exact origin/trailing slash, `app_url`, local callback list and port; use a fresh sign-in |
| API 401 / 403 | Token expiry/scope/client; admin group needed for shared documents/agents/global metrics; reauthenticate after group changes |
| Bedrock/OpenAI error | Model ID, Region, account access, credentials and quota; switch to local demo if unresolved |
| Uploaded file not retrieved | Eventual index visibility, relevant keyword terms, correct index and data-access policy |
| Agent stops early | Inspect stop status and operational trace; simplify question; do not claim a completed task |
| CloudWatch graph empty | New task revision, log stream/EMF extraction delay, dimension names, sampling and collector logs |
| Live evaluation fails | Read individual checks; verify isolated corpus/access before blaming the model; do not edit references merely to force a pass |

## Closing and follow-up

A defensible closing: “The implementation demonstrates the integration and control points. Before calling it production-ready, I would validate the AWS path under load, add tenant-scoped retrieval and hard budget/rate controls, and evaluate against a reviewed domain corpus.”

After a paid demo, remove temporary users/callbacks as appropriate, unset short-lived evaluation tokens, review charges, and follow the [cleanup runbook](deployment.md#costs-and-cleanup). Add live screenshots/results only after verifying them and removing sensitive information.
