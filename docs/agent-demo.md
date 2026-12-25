# LangGraph interview demo

The Agent tab uses a compiled LangGraph StateGraph. On each turn, a live model chooses one validated JSON action: `retrieve_documents`, `calculator`, or `final`. The server executes only allowlisted tools, feeds their results back into graph state, and uses conditional edges to loop or stop. This is model-directed tool use rather than a fixed retrieval chain. The operational trace shows actions and tool results, not model analysis.

```mermaid
flowchart LR
    Start --> Decide[Model selects validated action]
    Decide -->|retrieval or calculator| Tool[Execute allowlisted tool]
    Tool --> Decide
    Decide -->|final or stop condition| End
```

## Setup

Install updated dependencies with `python -m pip install -e './services/gateway[dev]'` in the activated virtual environment. Configure a live model using [provider setup](live-providers.md), then restart the gateway with `python -m uvicorn gateway.main:app --env-file .env --reload --host 127.0.0.1 --port 8000`. Run the React app as described in the README. The selected model must reliably follow JSON instructions; this implementation does not use provider-native tool-calling protocols.

For document questions, configure S3/OpenSearch using [RAG setup](rag-setup.md). Calculator-only questions do not require RAG. LangGraph itself needs no extra AWS service, account, or API key. LangSmith is not required or configured by the app; if separately enabled in your environment, review what tracing exports.

## Five-minute walkthrough

1. Open **Documents** and upload [`examples/interview-rates.txt`](../examples/interview-rates.txt). Wait for search visibility.
2. Open **Agent**, select a live model, and ask: **Find the worker daily price and support fee in the interview rates document. Calculate the total for 3 workers over 30 days including support. Cite the document and state the calculation.**
3. The intended path is retrieval → calculator → final answer. The model may choose different steps; demonstrate the actual trace rather than promising a fixed sequence. Expected arithmetic is `12 * 3 * 30 + 90 = 1170` USD. These are fictional rates, not AWS prices.
4. Show the execution trace, calculator output, source excerpt, model/tool call counts, and known cost estimate. Explain how tool observations inform the next model action and how LangGraph conditional edges control execution.
5. Explain failure handling: invalid actions stop the run; tool errors become sanitized observations so the model can recover; provider errors stop the run. Server-enforced limits prevent indefinite loops.

Without AWS retrieval setup, ask: **Use the calculator to compute (12 * 3 * 30) + 90, then explain the result.**

## API

```bash
curl http://127.0.0.1:8000/v1/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"question":"Use the calculator to compute (12 * 3 * 30) + 90","model":"openai/YOUR_MODEL","max_tool_calls":4}'
```

`model: "auto"` uses existing live-model routing. No cross-provider fallback is enabled for agent turns, so model calls also bound provider attempts. Status values include `completed`, `step_limit`, `time_limit`, `invalid_action`, and `provider_error`. Partial runs return a trace without a fabricated final answer.

## Bounds and limitations

- At most four tool calls and five model calls, including final synthesis. Each model turn goes through existing cost accounting and may incur charges. Known cost totals sum successful turns; failed turns can incur unknown charges. These limits are not hard spending caps.
- Tools are document retrieval (keyword query up to 500 characters) and arithmetic (numbers, parentheses, +, -, *, /). Expression size and numeric magnitude are bounded. No shell, arbitrary Python evaluation, external writes, or deployment tools are exposed.
- A cooperative 120-second deadline is checked before steps; recursion limit is 12. In-flight SDK calls are not forcibly cancelled. The browser waits up to 180 seconds. These are not strict runtime guarantees.
- At most four source chunks are retained and deduplicated. Citation IDs are checked, but factual support is not verified automatically. The UI warns about missing/invalid citations. Review source evidence and calculator arguments.
- Documents are untrusted input. Prompt instructions reduce but do not eliminate prompt injection, incorrect calculations, or unsupported claims. Source excerpts and tool observations are sent to the selected provider.
- Runs have no persistent checkpoints, conversation memory, or resumable execution. This remains a shared localhost demo; production requires authentication, tenant-scoped retrieval, tool authorization, durable accounting, cancellation, and representative evaluations.

## Validation

Run `python -m pytest services/gateway/tests -q`, then `npm test` and `npm run build` in `apps/web` using Node 22.22.2+. Tests execute the actual compiled LangGraph with injected provider/retrieval doubles. They cover retrieval → calculation → answer, tool errors, unsupported actions, step limits, calculator restrictions, and UI trace rendering. Tests make no paid calls and do not verify live AWS account access.
