"""The Chroma database of the index, with MiniLM running locally (Chroma's own ONNX build).

The first use downloads the model (about 80 MB); after that nothing leaves the machine.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.api import ClientAPI
from chromadb.config import Settings
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

from .. import settings

HANDBOOK = "handbook"
SOLUTIONS = "solutions"


class Unavailable(Exception):
    """The index could not be searched or written, so nothing is known. The text says why."""


@lru_cache(maxsize=1)
def embedder() -> ONNXMiniLM_L6_V2:
    return ONNXMiniLM_L6_V2()


def embed(texts: list[str]) -> list:
    return list(embedder()(texts))


def client() -> ClientAPI:
    path = settings.knowledge_path()
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))


def built() -> bool:
    return (Path(settings.knowledge_path()) / "chroma.sqlite3").is_file()


def collection(name: str):
    """One of the two collections of a built index; we always bring the vectors ourselves."""
    if not built():
        raise Unavailable("the index is not built")
    try:
        return client().get_collection(name, embedding_function=None)
    except Exception as error:
        raise Unavailable("the index is not built or can not be read") from error
