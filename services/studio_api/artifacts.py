"""Artifact storage boundary with an opaque local filesystem adapter."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class StoredArtifact:
    key: str
    content_hash: str
    size_bytes: int


class ArtifactStore(Protocol):
    def put(self, content: bytes) -> StoredArtifact: ...
    def get(self, key: str) -> bytes: ...


class LocalArtifactStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, content: bytes):
        digest = sha256(content).hexdigest()
        key = f"{uuid4()}.artifact"
        (self.root / key).write_bytes(content)
        return StoredArtifact(key, digest, len(content))

    def get(self, key: str):
        if Path(key).name != key:
            raise ValueError("Invalid artifact key")
        return (self.root / key).read_bytes()
