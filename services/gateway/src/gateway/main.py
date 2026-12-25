"""Unified text gateway with opt-in live providers."""
from typing import Literal, Protocol
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=100000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = "mock-echo"
    routing_policy: Literal["balanced", "lowest_cost"] = "balanced"
    allow_fallback: bool = False
    messages: list[Message] = Field(min_length=1, max_length=100)
    max_output_tokens: int = Field(default=256, ge=1, le=4096)

    @model_validator(mode="after")
    def validate_messages(self):
        if not any(m.role == "user" and m.content.strip() for m in self.messages):
            raise ValueError("At least one nonblank user message is required")
        if any(len(m.content) > 16000 for m in self.messages):
            raise ValueError("Individual messages exceed 16000 characters")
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
    measurement: Literal["mock_whitespace_units", "provider_tokens"] = "mock_whitespace_units"


class ChatResponse(BaseModel):
    request_id: str
    provider: str = "mock"
    model: str
    message: Message
    finish_reason: Literal["stop", "length"]
    usage: Usage
    estimated_cost_usd: float | None = 0.0
    routing: dict | None = None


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


def create_app(provider: Provider | None = None, rag_store=None, auth=None) -> FastAPI:
    from .auth import Cognito, install
    auth = auth if auth is not None else Cognito()
    from .providers import configured_registry
    from .routing import Router
    from .telemetry import Telemetry, install as install_telemetry
    from contextlib import asynccontextmanager
    telemetry = Telemetry()
    @asynccontextmanager
    async def lifespan(app):
        yield
        telemetry.shutdown()
    adapter = Router(provider if provider is not None else configured_registry(), telemetry=telemetry)
    app = FastAPI(lifespan=lifespan, title="Multi-LLM AI Gateway", version="0.1.0",
                  description="Unified text API. Live providers require explicit server configuration.",
                  docs_url=None if auth.enabled else "/docs", redoc_url=None if auth.enabled else "/redoc",
                  openapi_url=None if auth.enabled else "/openapi.json")
    install(app, auth)
    install_telemetry(app, telemetry)

    from .rag import routes, configured_store
    store = rag_store if rag_store is not None else configured_store()
    from .telemetry import ObservedStore
    store = ObservedStore(store, telemetry) if store is not None else None
    app.include_router(routes(adapter, store))
    from .agent import routes as agent_routes
    app.include_router(agent_routes(adapter, store))

    @app.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready", "check": "configuration only; does not probe providers"}

    @app.get("/v1/models", response_model=list[ModelInfo])
    def models():
        return adapter.models()

    @app.get("/v1/metrics")
    def metrics():
        return adapter.metrics()

    @app.post("/v1/chat", response_model=ChatResponse)
    def chat(request: ChatRequest):
        return adapter.chat(request)

    import os
    from fastapi.staticfiles import StaticFiles
    if os.getenv("WEB_DIST"):
        app.mount("/", StaticFiles(directory=os.environ["WEB_DIST"], html=True), name="web")
    return app


app = create_app()
