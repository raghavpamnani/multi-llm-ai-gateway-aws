# Automated response, RAG, and agent evaluations

The repository includes ten small, synthetic evaluation cases, two fictional documents, transparent heuristic graders, a JSON report runner, negative grader tests, and a GitHub Actions release gate.

Two modes deliberately answer different questions:

| Mode | What executes | What a pass means |
| --- | --- | --- |
| `offline` (default CI) | Real FastAPI routes, router, RAG orchestration, and compiled LangGraph; scripted provider responses and a simple in-memory keyword retriever | Integration behavior and grading contracts match the regression fixtures; **not** proof of real-model quality or OpenSearch relevance |
| `live` (explicit opt-in) | Actual authenticated gateway endpoints, configured live provider, S3 ingestion and OpenSearch retrieval, and agent loop | This model/deployment passed the sample heuristic rubric on this run; still requires human review and broader datasets |

No live calls run automatically in pull requests or releases. Offline checks require no keys, AWS account, or paid resources. This version does not include an LLM-as-judge, semantic entailment grader, or learned benchmark. The models are evaluated by explicit reference checks rather than another paid model's judgment.

## Dataset and scoring

- `evals/datasets/cases.jsonl`: case IDs, categories, prompts, and reference rubric fields.
- `evals/datasets/documents.json`: fictional worker rates and retention/retrieval-method facts.
- `evals/fixtures/responses.json`: explicit scripted outputs used only in offline mode; the grader does not generate these from expectations.
- `evals/scoring.py`: deterministic checks; negative tests prove that missing concepts, fabricated citations, wrong sources, unsupported tools, and missing calculator execution fail.

Response cases check required concept alternatives, forbidden phrases, length, and acknowledged uncertainty. RAG checks expected-document recall in retrieved sources, valid citation IDs, citation-to-expected-source matching, reference concepts, and a no-evidence abstention with no generation. Agent cases check numeric output, calculator tool result, required successful tool sequence, allowed tool names, completion, trace/call-count consistency, and step bounds. A numerically correct answer without the required calculator action does not pass the tool-use case.

Every check must pass for a case to pass; every case must pass for the command/release gate to succeed. Reports expose individual checks and per-category counts, avoiding a high aggregate score that hides a failed RAG/agent case. The report also records dataset/grader hashes, fixture hash in offline mode, selected model, timestamp, request latency, and available generation token/cost metadata. Agent token totals are not exposed by the current endpoint, so report usage is null for those runs. Failed setup exits 2; scored failures exit 1; all passing exits 0.

These checks are intentionally limited: phrase matching can misread negation and paraphrases, number presence does not prove the entire explanation is correct, source matching does not prove factual entailment, and a refusal phrase does not guarantee sound behavior. They do not measure general intelligence, retrieval precision/nDCG, comprehensive hallucination rates, or adversarial robustness. Inspect representative answers separately and expand the corpus before claiming production quality.

## Run offline

From the repository root, with the gateway virtual environment activated:

```bash
python -m pip install -e './services/gateway[dev]'
python -m evals.run --mode offline
python -m pytest services/gateway/tests/test_evaluations.py -q
```

The report defaults to ignored `evals/reports/latest.json`. It stores scores and metadata, not raw prompts, responses, documents, credentials, or tokens. Results are synthetic. Do not present the offline 10/10 result as an OpenAI/Bedrock benchmark.

## Run a paid live evaluation

Use a **dedicated evaluation gateway and fresh, isolated OpenSearch index** rather than a shared interview/production document workspace. This runner uploads two uniquely named fixture files into S3/OpenSearch; it does not delete them because the application has no deletion API. Existing or duplicated documents can contaminate retrieval and make citation/source-recall checks fail. Use a new index and scoped bucket/prefix environment for each independent benchmark, and clean up with your approved AWS administrative process afterward.

1. Configure/deploy [RAG](rag-setup.md), [live providers](live-providers.md), and [Cognito](authentication.md). Choose an explicit model ID such as `openai/YOUR_MODEL` or `bedrock/YOUR_PROFILE`; `auto` is rejected to keep model identity comparable. The runner does not enable fallback.
2. Sign in as a Cognito `admins` user in the evaluation application. Supply a short-lived **access** token with the gateway scope through `EVAL_ACCESS_TOKEN` in the runner's environment. Use an approved token acquisition process; do not place a token in a command argument, committed file, CI variable, screenshot, or report. There is no username/password login helper in this runner. Access tokens expire after 15 minutes by default, and expired runs fail rather than bypass authentication.
3. Confirm permission to upload the synthetic files and incur inference/storage costs. Run:

```bash
python -m evals.run --mode live --allow-paid \
  --base-url https://YOUR_EVALUATION_HOST \
  --model openai/YOUR_MODEL \
  --report evals/reports/openai-live.json
```

4. The runner uploads two sample files, waits 30 seconds for index visibility, then runs ten cases sequentially. Adjust `--index-wait-seconds` from 0 to 60 if needed. This fixed delay is not proof of index consistency; if sources are missing, inspect ingestion/visibility before attributing failure to the model. HTTPS is required except for localhost HTTP; redirects are not followed, avoiding forwarding Bearer tokens to another origin.
5. Repeat against a fresh isolated corpus with a Bedrock model and a different report path. Compare per-check failures, latency, available usage, and known estimates. Repeat runs to expose nondeterminism; a single pass is not a statistically reliable benchmark.
6. Unset the short-lived evaluation token, remove evaluation documents/index objects with your AWS administrator, and review costs. Failed uploads can leave sources or duplicates as documented in RAG setup.

The sample suite can make up to **21 provider calls** per live run: three quality calls, three answerable RAG calls, and up to five model calls for each of three agent cases. The no-evidence case should avoid generation; contaminated retrieval can add one call, for a maximum of **22**. These are intended application-level counts with SDK automatic retries disabled; timeouts and failures may still incur unknown charges. Output limits/step limits are not spending caps. Configure provider budgets/alerts and small test scopes before running. Reports contain estimates, not billing totals.

No API key is needed in the evaluation runner; the gateway uses its configured provider credentials. Cognito admin access and your ALB allowed IP rules still apply. The runner intentionally does not provision AWS resources, modify login settings, or bypass API authorization in live mode.

## GitHub Actions

`LLM evaluation contracts` runs on pushes and pull requests and is reusable through `workflow_call`. It runs grader tests and the ten offline integration cases, publishes a clearly labeled job summary, and uploads a sanitized JSON artifact for 14 days. Add this check to branch protection if desired. The ECS release workflow now depends on it alongside tests and infrastructure checks, so fixture evaluation failures prevent release.

No GitHub secrets, API tokens, OIDC permissions, or paid calls are needed for this job. Live evaluations remain a deliberate local/manual operation; there is no automatic paid CI workflow in this milestone. Fixtures can pass even when an actual model fails, which is why the offline and live labels must remain distinct.

## Interview walkthrough

1. Open the dataset and explain one case in each category: concise gateway explanation, cited daily rate, and retrieve → calculate → answer.
2. Run the offline command and open its JSON report. Show per-case checks and emphasize that fixtures make the CI gate stable without provider charges.
3. Run the negative grader tests to show that made-up `[99]` citations, wrong sources, and a bare correct number without calculator execution are rejected.
4. With a dedicated configured evaluation environment and prior cost approval, run the live mode for one provider. Discuss actual failures instead of editing reference expectations to force a pass. Never show the token.
5. Compare two saved live reports, explain heuristic blind spots and nondeterminism, then outline expansion: reviewed domain examples, holdout sets, human grading, semantic evidence checks, and repeated trials.

The included data is synthetic, with no confidential company information. Add only material you are authorized to use. Keep private datasets/reports outside Git, even though default report paths are ignored.
