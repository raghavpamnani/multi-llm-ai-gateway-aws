# Routing, fallback, and cost demo

The gateway now wraps provider adapters in a deterministic policy router. Existing explicit model requests retain their behavior. Comparison requests remain explicit, with fallback disabled, so the comparison never silently substitutes a different model.

## Configure routing and pricing

In your ignored `.env`, set exact enabled prefixed IDs in preference order:

```dotenv
ROUTING_MODEL_ORDER=openai/YOUR_MODEL,bedrock/YOUR_PROFILE
MODEL_PRICING_JSON={"openai/YOUR_MODEL":{"input":1.0,"output":2.0},"bedrock/YOUR_PROFILE":{"input":0.5,"output":1.0}}
```

These prices are **illustrative demo numbers, not current provider prices**. Replace them with the USD per million input/output token rates for your models, region, and inference tier. Restart the gateway after changes. Rates must be finite and nonnegative. Missing prices yield unknown estimates, never a fabricated zero. Mock inference remains zero cost.

- `model: "auto", routing_policy: "balanced"`: uses configured preference, then enabled live-model order. This is a deterministic preference policy, not measured load balancing or a learned quality predictor.
- `model: "auto", routing_policy: "lowest_cost"`: ranks priced live models by estimated input plus maximum output cost. Input UTF-8 byte length is a conservative ranking heuristic, not tokenization or a spending guarantee. Unpriced models are excluded from the primary selection for this policy.
- Explicit model IDs bypass automatic primary selection.
- `allow_fallback: true`: opts into one fallback to the first enabled model from a different provider in configured order. The fallback can be unpriced and is chosen for availability, not the lowest-cost policy. This can send prompts to another provider and incur an additional charge.
- Fallback defaults to **false** for backward compatibility and explicit user control. Enable the checkbox in the UI for the interview demo.

The shared text contract is the capability boundary: configure only compatible text models. Routing does not infer quality, context windows, or model-specific parameter compatibility. No live route ever falls back to Mock Echo.

## Example

```bash
curl http://127.0.0.1:8000/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"model":"auto","routing_policy":"lowest_cost","allow_fallback":true,"messages":[{"role":"user","content":"Explain ECS Fargate in two sentences"}],"max_output_tokens":256}'
curl http://127.0.0.1:8000/v1/metrics
```

In the UI, select **Auto · intelligent routing**, choose a policy, and enable fallback. The response includes the selected model and policy, whether fallback occurred, per-attempt latency/usage/cost/error codes, the sum of known estimated costs, and whether the cost estimate is complete. Use **Refresh cost tracking** to inspect aggregate requests, attempts, known cost, and unknown-cost attempts.

## Failure behavior

Only rate limiting, timeouts, and explicitly classified upstream unavailability trigger fallback. Authentication, access, validation, content filtering, and unsupported responses stop immediately. There are at most two sequential provider attempts; SDK automatic retries are disabled. No streaming is implemented, so fallback never occurs after output has been streamed. There is no end-to-end cancellation/deadline enforcement yet; SDK timeouts bound individual network operations, not a guaranteed total request duration.

If both attempts fail, the API returns a sanitized `routing_failed` error with attempt details. Unknown usage on a timed-out/failed request does not mean it was free. Observed usage from an empty generated response is retained and priced even though that attempt failed. Other provider failure responses may omit usage, so accounting marks those charges unknown.

## Accounting limits

`estimated_cost_usd` on a successful response is the final attempt's estimate. `routing.known_estimated_cost_usd` sums known estimates across the request; `routing.cost_complete` indicates whether every attempt had an estimate. Token counts come from providers. Standard input/output rates do not capture caching, tier discounts, taxes, or all provider-specific pricing categories; reconcile with provider billing.

`GET /v1/metrics` uses a lock-protected, process-local aggregate with no prompt or completion storage. It resets on restart and differs between workers. It is not a durable billing ledger, tenant budget enforcement, or production financial reporting. Keep this unauthenticated demo on localhost; production requires authenticated tenant-scoped accounting and storage. Automated tests simulate failures rather than deliberately triggering paid outages.
