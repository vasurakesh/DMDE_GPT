"""The search index. The rest of the code knows only VectorStore, never Qdrant itself."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx
from django.conf import settings


class VectorStoreError(Exception):
    pass


@dataclass
class Point:
    id: str  # The id of the chunk.
    vector: list[float]
    payload: dict


@dataclass
class Scope:
    """What a search may touch. There is no way to search without naming who is asking."""

    principals: list[str]
    libraries: list[str] | None = None  # None for every library the principals can read.
    documents: list[str] | None = None

    def __post_init__(self):
        if not self.principals:
            raise ValueError("A search needs to know who is asking.")


class VectorStore(ABC):
    @abstractmethod
    def ensure(self, index: str, size: int): ...

    @abstractmethod
    def add(self, index: str, points: list[Point]): ...

    @abstractmethod
    def search(self, index: str, vector: list[float], text: str, scope: Scope, limit: int):
        """The ids of the best chunks, by meaning and by keyword together."""

    @abstractmethod
    def update_document(self, index: str, document: str, acl: list[str], current: str | None): ...

    @abstractmethod
    def remove(self, index: str, *, document: str | None = None, version: str | None = None): ...

    @abstractmethod
    def drop(self, index: str): ...

    @abstractmethod
    def count(self, index: str) -> int: ...

    @abstractmethod
    def healthy(self) -> bool: ...


def _match(key: str, value) -> dict:
    kind = "any" if isinstance(value, list) else "value"
    return {"key": key, "match": {kind: value}}


class QdrantStore(VectorStore):
    def __init__(self, url: str, key: str):
        headers = {"api-key": key} if key else {}
        self.http = httpx.Client(base_url=url, headers=headers, timeout=60, trust_env=False)

    def _call(self, method: str, path: str, body: dict | None = None, *, missing_ok=False):
        try:
            response = self.http.request(method, path, json=body)
        except httpx.HTTPError as error:
            raise VectorStoreError("The search index does not respond.") from error
        if response.status_code == 404 and missing_ok:
            return None
        if response.status_code >= 400:
            raise VectorStoreError(f"Qdrant answered {response.status_code}: {response.text[:300]}")
        return response.json()["result"]

    def ensure(self, index, size):
        if self._call("GET", f"/collections/{index}/exists")["exists"]:
            return
        self._call(
            "PUT",
            f"/collections/{index}",
            {"vectors": {"dense": {"size": size, "distance": "Cosine", "on_disk": True}}},
        )
        # The multilingual tokenizer also splits text without spaces, such as Chinese.
        text = {
            "type": "text",
            "tokenizer": "multilingual",
            "lowercase": True,
            "scoring": {"type": "bm25"},
        }
        fields = dict.fromkeys(("acl", "library", "document", "version"), "keyword")
        for name, schema in ({"text": text, "current": "bool"} | fields).items():
            path = f"/collections/{index}/index?wait=true"
            self._call("PUT", path, {"field_name": name, "field_schema": schema})

    def add(self, index, points):
        rows = [{"id": p.id, "vector": {"dense": p.vector}, "payload": p.payload} for p in points]
        self._call("PUT", f"/collections/{index}/points?wait=true", {"points": rows})

    def search(self, index, vector, text, scope, limit):
        must = [_match("acl", scope.principals), _match("current", True)]
        chosen = [
            _match(name, values)
            for name, values in (("library", scope.libraries), ("document", scope.documents))
            if values is not None
        ]
        if chosen:
            must.append({"should": chosen})
        # The filter is part of both searches, so what the person cannot read is no candidate.
        body = {
            "prefetch": [
                {"query": vector, "using": "dense", "limit": limit * 2, "filter": {"must": must}},
                {
                    "query": {"text": text},
                    "using": "text",
                    "limit": limit * 2,
                    "filter": {"must": must},
                },
            ],
            "query": {"fusion": "rrf"},
            "limit": limit,
        }
        found = self._call("POST", f"/collections/{index}/points/query", body, missing_ok=True)
        return [str(point["id"]) for point in found["points"]] if found else []

    def update_document(self, index, document, acl, current):
        """Bring who may read a document, and which version counts, up to date."""
        path = f"/collections/{index}/points/payload?wait=true"
        mine = _match("document", document)
        body = {"payload": {"acl": acl, "current": False}, "filter": {"must": [mine]}}
        if current:
            body["filter"]["must_not"] = [_match("version", current)]
        self._call("POST", path, body, missing_ok=True)
        if current:
            body = {
                "payload": {"acl": acl, "current": True},
                "filter": {"must": [mine, _match("version", current)]},
            }
            self._call("POST", path, body, missing_ok=True)

    def remove(self, index, *, document=None, version=None):
        must = [_match(k, v) for k, v in (("document", document), ("version", version)) if v]
        if not must:
            raise ValueError("Say what to remove.")
        path = f"/collections/{index}/points/delete?wait=true"
        self._call("POST", path, {"filter": {"must": must}}, missing_ok=True)

    def drop(self, index):
        self._call("DELETE", f"/collections/{index}", missing_ok=True)

    def count(self, index):
        path = f"/collections/{index}/points/count"
        found = self._call("POST", path, {"exact": True}, missing_ok=True)
        return found["count"] if found else 0

    def healthy(self):
        try:
            return self.http.get("/collections", timeout=3).status_code == 200
        except httpx.HTTPError:
            return False

    # --- backup

    def snapshot(self, index: str, target: Path):
        name = self._call("POST", f"/collections/{index}/snapshots")["name"]
        path = f"/collections/{index}/snapshots/{name}"
        try:
            with self.http.stream("GET", path) as response, target.open("wb") as file:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    file.write(chunk)
        finally:
            self._call("DELETE", path)

    def restore(self, index: str, source: Path):
        with source.open("rb") as file:
            response = self.http.post(
                f"/collections/{index}/snapshots/upload?priority=snapshot",
                files={"snapshot": file},
                timeout=3600,
            )
        if response.status_code >= 400:
            raise VectorStoreError(f"Qdrant answered {response.status_code}: {response.text[:300]}")


@lru_cache(maxsize=1)
def store() -> VectorStore:
    return QdrantStore(settings.QDRANT_URL, settings.QDRANT_API_KEY)


def index_name(model) -> str:
    """One index for each embedding model, because vectors of two models cannot be compared."""
    return f"chunks_{model.pk.hex}"


def remove_everywhere(models: Iterable, **which):
    for model in models:
        store().remove(index_name(model), **which)
