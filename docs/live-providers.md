# Live provider setup

This milestone implements text-only OpenAI Responses and Amazon Bedrock Converse adapters. It is a local portfolio application, not yet an enterprise deployment: authentication, durable budgets, production rate limits, streaming, SageMaker remains a future milestone. See the agent demo guide for bounded LangGraph tools. Comparison, routing, and document RAG now have dedicated guides.

## Server setup

From the repository root:

```bash
source .venv/bin/activate
python -m pip install -e './services/gateway[dev]'
cp .env.example .env
```

Edit `.env` locally. Do not paste keys in chat, commit them, or place them in frontend variables. Load it explicitly when starting the gateway:

```bash
python -m uvicorn gateway.main:app --env-file .env --reload --host 127.0.0.1 --port 8000
```

Restart any older running gateway process first. In another terminal, run `cd apps/web && npm ci && npm run dev` using Node 22.22.2 or newer. Select a live model in the dropdown. Changing models starts a new conversation. Model discovery reflects configuration, not a successful upstream access probe.

## OpenAI

1. Create an API project and API key through the [OpenAI developer platform](https://platform.openai.com/api-keys). Configure API billing/credits and project access; a ChatGPT subscription is separate from API billing.
2. Put the key in `OPENAI_API_KEY` in your ignored `.env`.
3. Set `OPENAI_MODELS` to a comma-separated list of Responses-compatible model IDs available to that project. Use exact IDs from the [model catalog](https://developers.openai.com/api/docs/models); do not add the `openai/` prefix in the environment variable.
4. Restart the gateway. The UI displays each configured model as `openai/<model-id>`.

The adapter sends message history with `store=False`, a bounded output budget, a 25-second SDK timeout, and no automatic retries. This app handles text only and does not preserve reasoning/tool output items for advanced workflows. Use ordinary text conversations. Model-specific minimum output budgets and context restrictions still apply.

Reference: [Responses text generation](https://developers.openai.com/api/docs/guides/text).

## Amazon Bedrock

1. Use an AWS account with billing enabled. Choose an AWS Region and a model or inference profile available there. Test account access in the Bedrock console first. Marketplace subscriptions and some providers may have additional activation requirements; Anthropic may require use-case information.
2. For local development, use short-lived AWS credentials, preferably IAM Identity Center:

```bash
aws configure sso --profile interview-demo
aws sso login --profile interview-demo
aws sts get-caller-identity --profile interview-demo
```

3. Set `AWS_PROFILE=interview-demo` and `AWS_REGION=us-east-1` in `.env` (adjust for your account). Set `BEDROCK_MODELS` to the exact Converse-compatible IDs or inference profile IDs/ARNs you can invoke. Example from the AWS Nova documentation: `us.amazon.nova-lite-v1:0`; verify regional/profile access before using it. Do not add `bedrock/` in this setting.
4. Give the runtime identity `bedrock:InvokeModel` permission scoped to the selected foundation-model resources. Inference profiles require permissions for the profile and underlying destination model resources; cross-region profiles can route outside the source region. Ask your AWS administrator to scope these to your chosen profile. Activation/subscription permissions belong to the setup identity, not the application runtime.
5. Restart the gateway; the dropdown lists `bedrock/<configured-id>`.

No OpenAI key is needed for Bedrock. Boto3 uses its standard AWS credential chain. On ECS, use the task IAM role and omit `AWS_PROFILE`; do not embed AWS access keys in images. Do not use the AWS root account. This adapter uses standard IAM credentials rather than requiring a Bedrock API key.

References: [model access](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html), [inference prerequisites](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-prereq.html), [Nova Converse example](https://docs.aws.amazon.com/nova/latest/userguide/using-converse-api.html).

## Which model families are supported?

| Route | Implemented integration | Model configuration |
| --- | --- | --- |
| `mock-echo` | Deterministic mock | Always available; no inference |
| `openai/<id>` | OpenAI Responses API | Enable compatible GPT text models available to your API project |
| `bedrock/<id>` | Bedrock Converse | Enable compatible Amazon Nova, Anthropic Claude, Meta Llama, or other supported text models/profiles available to your account and region |

The Bedrock adapter is shared across compatible families; each specific model still needs an access and compatibility check. Models requiring native InvokeModel APIs are not supported by this adapter. GPT-OSS availability and protocol support must be checked for the chosen hosting service; it is not assumed to be served by the direct OpenAI API. Direct Anthropic and SageMaker custom-endpoint adapters are not implemented. Proprietary model weights cannot simply be deployed on SageMaker.

## Demo and troubleshooting

`GET /v1/models` lists the server allowlist. `POST /v1/chat` uses the exact prefixed ID. Unlisted models return 404 without calling a provider. Missing OpenAI keys fail startup when OpenAI models are enabled. Upstream errors are sanitized; rate limits map to 429, SDK timeouts to 504, and provider/configuration failures to 502. Provider-specific details are not exposed to the browser. Check account quota, model ID, region, credentials, and access when troubleshooting.

Live responses report provider token counts; `estimated_cost_usd` is null because pricing is not configured. API calls cost money, including some unsuccessful or timed-out generations. SDK timeouts are not spending caps and the app has no hard budget enforcement yet. Set provider account spending alerts/limits where available, keep output small, and keep this unauthenticated app bound to localhost. Do not expose a paid gateway publicly before adding authentication and rate/budget controls.

Tests use injected SDK doubles and make no paid calls. Real account access has to be verified after you configure credentials locally; no live success is implied by the passing offline tests.
