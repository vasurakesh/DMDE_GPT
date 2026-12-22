import asyncio
import os

import httpx
import structlog

from .adapters import ADAPTERS, Adapter, same_model
from .queue import ModelQueue
from .schemas import GatewayConfig, ModelConfig, ModelStatus, ProviderStatus, Status

log = structlog.get_logger(__name__)
PROBE_SECONDS = 10
MAX_WAITING = int(os.environ.get("GATEWAY_MAX_WAITING", "200"))


class GatewayState:
    """The current configuration, the queues and what is known about each engine.

    The configuration is held in memory. The chat worker sends it again after a restart.
    """

    def __init__(self):
        self.client = httpx.AsyncClient(
            # A long prompt can take minutes before the first token, but silence has a limit.
            timeout=httpx.Timeout(600, connect=5, pool=None),
            limits=httpx.Limits(max_connections=None, max_keepalive_connections=50),
            trust_env=False,
        )
        self.version: str | None = None
        self.models: dict[str, ModelConfig] = {}
        self.adapters: dict[str, Adapter] = {}
        self.queues: dict[str, ModelQueue] = {}
        self.health: dict[str, ProviderStatus] = {}

    async def apply(self, config: GatewayConfig):
        self.adapters = {p.id: ADAPTERS[p.kind](p, self.client) for p in config.providers}
        self.models = {m.id: m for m in config.models}
        for model in config.models:
            if model.id in self.queues:
                self.queues[model.id].set_limit(model.max_parallel)
            else:
                self.queues[model.id] = ModelQueue(model.max_parallel, MAX_WAITING)
        self.health = {p.id: ProviderStatus(id=p.id, name=p.name) for p in config.providers}
        self.version = config.version
        await self.probe_all()
        log.info("config_applied", version=config.version, models=len(config.models))

    async def probe_all(self):
        await asyncio.gather(*(self._probe(pid, a) for pid, a in list(self.adapters.items())))

    async def _probe(self, provider_id: str, adapter: Adapter):
        old = self.health[provider_id]
        new = ProviderStatus(id=old.id, name=old.name)
        try:
            result = await adapter.probe()
        except (httpx.HTTPError, ValueError, KeyError) as error:
            new.error = "The engine does not respond"
            if old.healthy:
                log.warning("engine_unhealthy", provider=old.name, error=repr(error))
        else:
            new.healthy, new.error = True, ""
            new.installed, new.loaded = result.installed, result.loaded
        # The configuration may have changed while the probe was waiting.
        if self.adapters.get(provider_id) is adapter:
            self.health[provider_id] = new

    async def probe_forever(self):
        while True:
            await asyncio.sleep(PROBE_SECONDS)
            try:
                await self.probe_all()
            except Exception:
                log.exception("probe_failed")

    def is_available(self, model: ModelConfig) -> bool:
        health = self.health.get(model.provider_id)
        return bool(
            health
            and health.healthy
            and any(same_model(name, model.engine_name) for name in health.installed)
        )

    def status(self) -> Status:
        return Status(
            config_version=self.version,
            providers=list(self.health.values()),
            models=[
                ModelStatus(
                    id=m.id,
                    available=self.is_available(m),
                    running=self.queues[m.id].running,
                    queued=self.queues[m.id].waiting,
                )
                for m in self.models.values()
            ],
        )
