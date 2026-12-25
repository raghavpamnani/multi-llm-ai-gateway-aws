from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from botocore.exceptions import ClientError
from gateway.main import ChatRequest
from gateway.providers import OpenAIProvider, BedrockProvider, Registry, configured_registry


def chat(model):
    return ChatRequest(model=model, messages=[{"role":"system","content":"Be brief"},{"role":"user","content":"Hello"}])


def test_openai_translation():
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(status="completed", output_text="Hello Rahul", usage=SimpleNamespace(input_tokens=5, output_tokens=2))
    provider = OpenAIProvider(["example"], client)
    result = Registry([provider]).chat(chat("openai/example"))
    assert result.message.content == "Hello Rahul"
    assert result.usage.total_tokens == 7
    assert result.usage.measurement == "provider_tokens"
    assert result.estimated_cost_usd is None
    assert client.responses.create.call_args.kwargs["store"] is False
    assert client.responses.create.call_args.kwargs["model"] == "example"


def test_openai_truncated_and_empty():
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(status="incomplete", incomplete_details=SimpleNamespace(reason="max_output_tokens"), output_text="Hello", usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    provider = OpenAIProvider(["example"], client)
    assert provider.chat(chat("openai/example")).finish_reason == "length"
    client.responses.create.return_value.output_text = ""
    with pytest.raises(HTTPException) as error:
        provider.chat(chat("openai/example"))
    assert error.value.status_code == 502


def test_bedrock_translation():
    client = Mock()
    client.converse.return_value = {"output":{"message":{"content":[{"text":"Hello"}]}},"usage":{"inputTokens":4,"outputTokens":1},"stopReason":"max_tokens"}
    result = BedrockProvider(["example"], client).chat(chat("bedrock/example"))
    assert result.finish_reason == "length"
    assert result.usage.total_tokens == 5
    kwargs = client.converse.call_args.kwargs
    assert kwargs["system"] == [{"text":"Be brief"}]
    assert kwargs["messages"] == [{"role":"user","content":[{"text":"Hello"}]}]
    assert kwargs["modelId"] == "example"


def test_bedrock_error_does_not_expose_secrets():
    client = Mock()
    client.converse.side_effect = ClientError({"Error":{"Code":"ThrottlingException","Message":"secret"}}, "Converse")
    with pytest.raises(HTTPException) as error:
        BedrockProvider(["example"], client).chat(chat("bedrock/example"))
    assert error.value.status_code == 429
    assert "secret" not in str(error.value.detail)


def test_registry_blocks_unlisted_models():
    client = Mock()
    with pytest.raises(HTTPException) as error:
        Registry([OpenAIProvider(["example"], client)]).chat(chat("openai/not-allowed"))
    assert error.value.status_code == 404
    client.responses.create.assert_not_called()


def test_default_mock_only(monkeypatch):
    monkeypatch.delenv("OPENAI_MODELS", raising=False)
    monkeypatch.delenv("BEDROCK_MODELS", raising=False)
    assert [m.id for m in configured_registry().models()] == ["mock-echo"]


def test_key_required(monkeypatch):
    monkeypatch.setenv("OPENAI_MODELS", "example")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        configured_registry()


def test_openai_error_sanitized():
    from openai import APIConnectionError
    client = Mock()
    client.responses.create.side_effect = APIConnectionError(request=Mock())
    with pytest.raises(HTTPException) as error:
        OpenAIProvider(["example"], client).chat(chat("openai/example"))
    assert error.value.status_code == 502
    assert error.value.detail["code"] == "provider_error"
