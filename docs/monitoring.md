# CloudWatch and OpenTelemetry monitoring

The gateway emits two complementary telemetry streams:

- **CloudWatch metrics:** one-line Embedded Metric Format (EMF) JSON on stdout, collected by the existing ECS `awslogs` driver. CloudWatch extracts metrics into namespace `AIGateway`. Metrics do not require an OTLP collector or `cloudwatch:PutMetricData` permission.
- **OpenTelemetry traces:** manually instrumented API, provider-attempt, RAG upload, and retrieval spans. The Python SDK uses X-Ray-compatible trace IDs and sends OTLP/HTTP to an ADOT sidecar on task-local port 4318. The sidecar exports to AWS X-Ray, viewable from CloudWatch/X-Ray trace tooling.

The collector image defaults to the versioned ADOT `v0.52.0` release. You can override `collector_image` with a verified image digest for stronger immutability. This implementation uses the collector's `awsxray` exporter; it does not enable Application Signals, Transaction Search, Container Insights, browser telemetry, or a second OTel metrics export path. EMF is the only application metric publishing path, avoiding duplicate counts.

References: [CloudWatch EMF](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format.html), [OpenTelemetry Python instrumentation](https://opentelemetry.io/docs/languages/python/instrumentation/), and [AWS X-Ray migration/collector guidance](https://docs.aws.amazon.com/xray/latest/devguide/xray-sdk-migration.html).

## What is tracked

| Signal | Definition |
| --- | --- |
| Requests, ServerErrors, ClientErrors | One event per `/v1` request; 5xx and 4xx counted separately, including authentication rejections |
| RequestLatencyMs | Processing time until response headers, excluding full client network/transfer time; static pages and health probes excluded |
| ModelAttempts, ModelErrors | Every attempted provider call, including intermediate fallback failures and agent turns |
| ModelLatencyMs | Provider attempt duration |
| InputTokens, OutputTokens, TotalTokens | Provider-reported usage when available; mock whitespace units excluded |
| KnownEstimatedCostUSD | Known per-attempt estimates from configured token rates, including failed attempts with observed usage |
| UnknownCostAttempts | Attempts without observed/priced usage; zero emitted cost does not imply a free call |
| FallbackAttempts | Actual alternate-provider attempts, not merely enabled fallback |

Costs use `MODEL_PRICING_JSON`; missing pricing means unknown cost. Standard token-rate estimates omit provider-specific discounts, caching, taxes, infrastructure, and other charges. Reconcile against provider billing. Model timeouts can incur costs without returning usage.

Only `Service` and `Environment` are metric dimensions. Provider, route, method, status and outcome are log properties, avoiding per-request/per-model metric cardinality. Traces contain allowlisted operation/status/provider/usage/cost attributes. No prompts, answers, document text/names, user IDs, authorization headers, tokens, query strings, raw URLs, or exception messages are added. Exception tracebacks are not attached to spans. Do not separately enable SDK/HTTP debug logging, LangSmith, or auto-instrumentation that captures payloads without reviewing its data policy.

EMF events include a trace ID when a span context exists; only sampled traces are exported. Trace IDs are log properties, never metric dimensions. In Logs Insights, filter by trace ID to correlate request and provider events, then locate the sampled trace in X-Ray. Incoming external trace headers are not consumed by this manual instrumentation. Metrics are unsampled; the default trace sample rate is 10%.

## AWS and Terraform setup

1. Existing [ECS deployment prerequisites](deployment.md) still apply. The gateway container already has permission to publish its CloudWatch log stream through the execution role.
2. Your infrastructure administrator needs permission to manage CloudWatch dashboards/alarms, SNS topics/subscriptions/policies, and the additional task-role policy. The CI image-release role does not manage these resources. The updated Terraform adds a task-local ADOT sidecar, a task-role policy for `xray:PutTraceSegments` and `xray:PutTelemetryRecords` (these actions use wildcard resources), one CloudWatch dashboard, seven alarms, and an SNS alert topic. No AWS access keys are added. Review these changes and collector egress before applying.
3. Private tasks need outbound HTTPS to the X-Ray service in addition to existing ECR/Logs/provider connectivity. Use NAT or suitable AWS VPC endpoints. Pulling the public ADOT image also needs public-registry connectivity; private ECR endpoints alone do not cover public ECR. Alternatively mirror an approved collector image to private ECR and override `collector_image`. The collector OTLP receiver binds only to `127.0.0.1`; no new security-group inbound port is opened.
4. Optionally set `alert_email` to your chosen recipient in ignored Terraform variables. This address appears in Terraform state. Terraform requests an SNS email subscription; **confirm the subscription email** before notifications can arrive. You can attach another approved subscriber to the output `alerts_topic_arn` instead.
5. Set sensible thresholds for your workload and budget:

```hcl
alert_email                = "you@example.com"
request_latency_alarm_ms   = 5000
hourly_cost_alarm_usd      = 1
hourly_token_alarm         = 100000
trace_sample_rate          = 0.1
```

6. Review/apply Terraform, then run the ECS release workflow. Terraform's service-revision ignore rule means applying alone does not deploy updated instrumentation/configuration to an existing service. CI uses the latest task template, preserving the collector and monitoring configuration.
7. Open the `dashboard_url` Terraform output and check `/ecs/YOUR_APP_NAME` in CloudWatch Logs. App streams use `gateway/...`; collector streams use `collector/...`. Find traces in CloudWatch/X-Ray for service name `YOUR_APP_NAME` and the deployment Region. Read-only monitoring users need appropriate CloudWatch, Logs Insights, SNS subscription-view, and X-Ray read access.

The sidecar is nonessential: its failure does not stop the application. EMF metrics continue independently through stdout. Trace loss, exporter failures, and shutdown buffering are possible; inspect collector and SDK export-error logs if traces are missing. No dedicated telemetry-exporter heartbeat alarm is included yet. Memory/CPU sizing remains a demo starting point; load-test the shared 1-GB/0.5-vCPU task before production.

## Dashboard and alarms

Dashboard panels cover request traffic/errors, p95 request/model latency, input/output tokens, known estimated USD, attempts/failures/fallback/unknown costs, ECS CPU/memory, healthy ALB targets, and sanitized recent errors.

Default alarms notify the SNS topic on ALARM and OK transitions:

- Five server errors in five minutes.
- Five model errors in five minutes (even if fallback later succeeds).
- Known estimated cost at or above the configured threshold in an aligned one-hour period.
- Total reported tokens at or above the configured threshold in an aligned one-hour period.
- At least one unknown-cost attempt in 15 minutes.
- Request p95 above threshold in two of three five-minute periods; low-sample percentile evaluation is ignored.
- Fewer than one healthy ALB target for three consecutive minutes.

These are operational alerts, not hard budgets or guaranteed timely notifications. Application metrics treat missing data as not breaching; missing target-health data is breaching. Low-traffic interviews may not produce enough samples to exercise p95 alerts. No traffic or missing EMF extraction can leave application alarms quiet. Cost/token hourly alarms are period aggregates, not rolling spend or daily/monthly caps. Add AWS Budgets/provider account limits separately.

## Interview demo

1. Sign in, send a mock chat and a configured live-model request, then show increased request/attempt counts and provider usage on the dashboard. EMF extraction and dashboard refresh can take several minutes.
2. Configure real model prices, run comparison or an agent, and show how each model attempt contributes usage/cost independently. Missing prices should increment UnknownCostAttempts rather than claim zero cost.
3. Set `trace_sample_rate=1` temporarily, apply/release, and run a document question. Show an API span with child RAG retrieval and model-attempt spans. Reset sampling after the demo to control trace volume/cost.
4. Show the tests that simulate failures instead of deliberately causing paid outages. To test notification delivery, use a clearly announced temporary alarm test in the CloudWatch console, then restore it and confirm recovery. Do not disable services or exhaust model quotas merely to demonstrate alerts.

Example Logs Insights queries:

```text
fields @timestamp, route, status, RequestLatencyMs, trace_id
| filter event = "http_request"
| sort @timestamp desc
| limit 30
```

```text
filter event = "model_attempt"
| stats sum(InputTokens) as input_tokens, sum(OutputTokens) as output_tokens,
        sum(KnownEstimatedCostUSD) as known_usd, sum(UnknownCostAttempts) as unknown_attempts
  by provider, bin(5m)
```

## Local checks and limitations

Set `TELEMETRY_ENABLED=true` in ignored `.env` to inspect EMF on local stdout. For exported traces, supply an OTLP/HTTP endpoint ending in `/v1/traces`; without one, no traces are exported. Metrics still work. Keep `OTEL_SERVICE_NAME` and `DEPLOYMENT_ENVIRONMENT` stable and free of sensitive identifiers. Local metrics are not in CloudWatch unless those logs are shipped there.

Tests use an in-memory OTel exporter and captured EMF sink. They verify attempt counts, fallback, known/unknown costs, token semantics, auth failures, and absence of payloads/credentials. The full backend suite and Terraform validation do not prove live CloudWatch extraction, ADOT image startup, SNS confirmation/delivery, or X-Ray export; verify those after your AWS deployment. Docker remains unavailable in the authoring environment; CI provides the container check.

Metrics derived from logs persist across task restarts in CloudWatch, unlike `/v1/metrics` process-local counters. They are still best-effort: logging/export losses, incomplete usage, and configuration changes prevent use as a billing ledger. Unexpected API exceptions return a sanitized 500 and error metrics; diagnostic payloads are deliberately omitted. Investigate with controlled reproduction and approved debugging rather than enabling prompt logging.

Custom metrics, logs/queries, dashboards, alarms, SNS, X-Ray and collector resource usage can incur charges. Review pricing and retention. Destroying the service Terraform root removes its dashboard, alarms, SNS topic/subscription, collector task template and log group; this deletes logs. CloudWatch metric history and X-Ray trace retention follow AWS behavior and may remain after resource teardown. Remove optional alert subscribers and review account billing after cleanup; do not delete shared monitoring infrastructure.
