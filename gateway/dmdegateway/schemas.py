"""The gateway's internal API. Nothing here names a particular engine's format."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class ProviderConfig(BaseModel):
    id: str
    name: str
    kind: Literal["ollama", "vllm", "llamacpp"]
    base_url: str


class ModelConfig(BaseModel):
    id: str
    provider_id: str
    engine_name: str
    role: Literal["chat", "embedding", "reranking"] = "chat"
    context_tokens: int
    max_output_tokens: int
    max_parallel: int
    temperature: float
    reasoning: dict[str, bool | str] = {}


class GatewayConfig(BaseModel):
    version: str
    providers: list[ProviderConfig]
    models: list[ModelConfig]


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class GenerateRequest(BaseModel):
    model_id: str
    user_id: str
    messages: Annotated[list[ChatMessage], Field(min_length=1)]
    reasoning_level: Literal["fast", "balanced", "deep", "maximum"] | None = None
    # For answers that should stay close to a text. A model set lower than this stays there.
    max_temperature: Annotated[float, Field(ge=0, le=2)] | None = None
    # The engine may then write nothing but JSON of this shape.
    json_schema: dict | None = None
    priority: Literal["interactive", "agent", "batch"] = "interactive"


class EmbedRequest(BaseModel):
    model_id: str
    user_id: str
    texts: Annotated[list[str], Field(min_length=1, max_length=256)]
    priority: Literal["interactive", "agent", "batch"] = "interactive"


class EmbedResult(BaseModel):
    vectors: list[list[float]]


class RerankRequest(BaseModel):
    model_id: str
    user_id: str
    query: str
    documents: Annotated[list[str], Field(min_length=1, max_length=256)]
    priority: Literal["interactive", "agent", "batch"] = "interactive"


class RerankResult(BaseModel):
    """One score from 0 to 1 for each document, in the order they were sent."""

    scores: list[float]


class ProviderStatus(BaseModel):
    id: str
    name: str
    healthy: bool = False
    error: str = "Not checked yet"
    installed: list[str] = []
    loaded: list[dict] = []


class ModelStatus(BaseModel):
    id: str
    available: bool
    running: int
    queued: int


class Status(BaseModel):
    config_version: str | None
    providers: list[ProviderStatus]
    models: list[ModelStatus]
