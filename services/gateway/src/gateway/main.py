"""Local demo API. No credentials, network calls, or real inference."""
from typing import Literal, Protocol
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=16000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = "mock-echo"
    messages: list[Message] = Field(min_length=1, max_length=100)
    max_output_tokens: int = Field(default=256, ge=1, le=4096)

    @model_validator(mode="after")
    def validate_messages(self):
        if not any(m.role == "user" and m.content.strip() for m in self.messages):
            raise ValueError("At least one nonblank user message is required")
        if sum(len(m.content) for m in self.messages) > 32000:
            raise ValueError("Total message content exceeds 32000 characters")
        return self


class ModelInfo(BaseModel):
    id: str
    provider: str = "mock"
    description: str


class Usage(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    measurement: Literal["mock_whitespace_units"] = "mock_whitespace_units"


class ChatResponse(BaseModel):
    request_id: str
    provider: str = "mock"
    model: str
    message: Message
    finish_reason: Literal["stop", "length"]
    usage: Usage
    estimated_cost_usd: float = 0.0


class Provider(Protocol):
    def models(self) -> list[ModelInfo]: ...
    def chat(self, request: ChatRequest) -> ChatResponse: ...


class MockProvider:
    def models(self) -> list[ModelInfo]:
        return [ModelInfo(id="mock-echo", description="Deterministic echo; no real AI inference")]

    def chat(self, request: ChatRequest) -> ChatResponse:
        if request.model not in {model.id for model in self.models()}:
            raise HTTPException(status_code=404, detail={"code": "model_not_found", "message": "Unknown model"})
        latest = next(m.content for m in reversed(request.messages) if m.role == "user")
        words = f"Mock response: {latest}".split()
        output = words[:request.max_output_tokens]
        inputs = sum(len(m.content.split()) for m in request.messages)
        return ChatResponse(
            request_id=str(uuid4()), model=request.model,
            message=Message(role="assistant", content=" ".join(output)),
            finish_reason="length" if len(words) > len(output) else "stop",
            usage=Usage(input_tokens=inputs, output_tokens=len(output), total_tokens=inputs + len(output)),
        )


def create_app(provider: Provider | None = None) -> FastAPI:
    adapter = provider if provider is not None else MockProvider()
    app = FastAPI(title="Multi-LLM AI Gateway", version="0.1.0",
                  description="Mock-only portfolio demo. Usage counts whitespace units, not model tokens.")

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready", "provider": "mock"}

    @app.get("/v1/models", response_model=list[ModelInfo])
    def models():
        return adapter.models()

    @app.post("/v1/chat", response_model=ChatResponse)
    def chat(request: ChatRequest):
        return adapter.chat(request)

    return app


app = create_app()
