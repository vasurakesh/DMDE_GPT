"""The configuration that the model gateway needs, built from the registry."""

import hashlib
import json

from .models import RegisteredModel


def build_gateway_config() -> dict:
    from .models import ModelProvider

    providers = [
        {"id": str(p.pk), "name": p.name, "kind": p.kind, "base_url": p.base_url}
        for p in ModelProvider.objects.filter(is_enabled=True).order_by("pk")
    ]
    models = [
        {
            "id": str(m.pk),
            "provider_id": str(m.provider_id),
            "engine_name": m.engine_name,
            "role": m.role,
            "context_tokens": m.context_tokens,
            "max_output_tokens": m.max_output_tokens,
            "max_parallel": m.max_parallel,
            "temperature": m.temperature,
            "reasoning": m.reasoning,
        }
        for m in RegisteredModel.objects.filter(is_active=True, provider__is_enabled=True).order_by(
            "pk"
        )
    ]
    body = {"providers": providers, "models": models}
    version = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
    return {"version": version, **body}
