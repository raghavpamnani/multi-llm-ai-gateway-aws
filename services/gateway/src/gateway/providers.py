"""Opt-in live adapters. Credentials stay in the server environment."""
import os
from uuid import uuid4

from fastapi import HTTPException



def failure(code: str, status: int = 502):
    return HTTPException(status_code=status, detail={"code": code, "message": "Provider request failed. Check server credentials, model access, region, and quota."})


def response(request, provider, text, inputs, outputs, reason):
    from .main import ChatResponse, Message, Usage
    if not text.strip():
        error = failure("empty_provider_response")
        error.detail["usage"] = Usage(input_tokens=inputs, output_tokens=outputs, total_tokens=inputs + outputs, measurement="provider_tokens").model_dump()
        raise error
    return ChatResponse(request_id=str(uuid4()), provider=provider, model=request.model,
        message=Message(role="assistant", content=text), finish_reason=reason,
        usage=Usage(input_tokens=inputs, output_tokens=outputs, total_tokens=inputs + outputs,
                    measurement="provider_tokens"), estimated_cost_usd=None)


class OpenAIProvider:
    def __init__(self, models, client=None):
        self.allowed = models
        if client is None:
            from openai import OpenAI
            client = OpenAI(timeout=25, max_retries=0)
        self.client = client

    def models(self):
        from .main import ModelInfo
        return [ModelInfo(id=f"openai/{m}", provider="openai", description="OpenAI Responses API · paid inference") for m in self.allowed]

    def chat(self, request):
        from openai import APIError, APITimeoutError, RateLimitError, AuthenticationError
        try:
            result = self.client.responses.create(model=request.model.removeprefix("openai/"),
                input=[m.model_dump() for m in request.messages],
                max_output_tokens=request.max_output_tokens, store=False)
        except APITimeoutError:
            raise failure("provider_timeout", 504) from None
        except RateLimitError:
            raise failure("provider_rate_limited", 429) from None
        except AuthenticationError:
            raise failure("provider_authentication", 502) from None
        except APIError as exc:
            raise failure("provider_unavailable" if getattr(exc, "status_code", 0) in {500, 502, 503, 504} else "provider_error") from None
        if result.status not in {"completed", "incomplete"} or result.usage is None:
            raise failure("unsupported_provider_response")
        reason = "stop"
        if result.status == "incomplete":
            if getattr(result.incomplete_details, "reason", None) != "max_output_tokens":
                raise failure("incomplete_provider_response")
            reason = "length"
        return response(request, "openai", result.output_text, result.usage.input_tokens,
                        result.usage.output_tokens, reason)


class BedrockProvider:
    def __init__(self, models, client=None):
        self.allowed = models
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"),
                config=Config(connect_timeout=5, read_timeout=25, retries={"total_max_attempts": 1}))
        self.client = client

    def models(self):
        from .main import ModelInfo
        return [ModelInfo(id=f"bedrock/{m}", provider="bedrock", description="Amazon Bedrock Converse · paid inference") for m in self.allowed]

    def chat(self, request):
        from botocore.exceptions import BotoCoreError, ClientError, ReadTimeoutError
        system = [{"text": m.content} for m in request.messages if m.role == "system"]
        messages = [{"role": m.role, "content": [{"text": m.content}]} for m in request.messages if m.role != "system"]
        try:
            result = self.client.converse(modelId=request.model.removeprefix("bedrock/"),
                messages=messages, inferenceConfig={"maxTokens": request.max_output_tokens},
                **({"system": system} if system else {}))
        except ReadTimeoutError:
            raise failure("provider_timeout", 504) from None
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code in {"ServiceUnavailableException", "InternalServerException", "ModelNotReadyException"}:
                raise failure("provider_unavailable", 503) from None
            raise failure("provider_rate_limited" if code == "ThrottlingException" else "provider_error",
                          429 if code == "ThrottlingException" else 502) from None
        except BotoCoreError:
            raise failure("provider_configuration") from None
        reason = result.get("stopReason")
        if reason not in {"end_turn", "stop_sequence", "max_tokens"}:
            raise failure("unsupported_provider_response")
        text = "".join(block.get("text", "") for block in result["output"]["message"]["content"])
        return response(request, "bedrock", text, result["usage"]["inputTokens"],
                        result["usage"]["outputTokens"], "length" if reason == "max_tokens" else "stop")


class Registry:
    def __init__(self, providers):
        self.providers = providers

    def models(self):
        return [model for provider in self.providers for model in provider.models()]

    def chat(self, request):
        for provider in self.providers:
            if request.model in {m.id for m in provider.models()}:
                return provider.chat(request)
        raise HTTPException(status_code=404, detail={"code": "model_not_found", "message": "Model is not enabled"})


def configured_registry():
    from .main import MockProvider
    providers = [MockProvider()]
    def ids(name):
        return list(dict.fromkeys(value.strip() for value in os.getenv(name, "").split(",") if value.strip()))
    openai_models = ids("OPENAI_MODELS")
    bedrock_models = ids("BEDROCK_MODELS")
    if openai_models:
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_MODELS requires OPENAI_API_KEY")
        providers.append(OpenAIProvider(openai_models))
    if bedrock_models:
        providers.append(BedrockProvider(bedrock_models))
    return Registry(providers)
