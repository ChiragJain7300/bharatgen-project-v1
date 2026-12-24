"""Cache-first Patram 1.5 client with SHA-256 disk replay keyed by image_bytes + prompt_version."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Protocol

import yaml

DEFAULT_PROMPTS_PATH = Path(__file__).resolve().parents[2] / "config" / "prompts.yaml"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache" / "raw"


def load_prompts_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or DEFAULT_PROMPTS_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def cache_key(image_bytes: bytes, prompt_version: str) -> str:
    """Compute deterministic SHA-256 cache key from raw image bytes and prompt version ID."""
    h = hashlib.sha256()
    h.update(image_bytes)
    h.update(b"::")
    h.update(prompt_version.encode("utf-8"))
    return h.hexdigest()


class PatramBackend(Protocol):
    def generate(self, image_bytes: bytes, prompt_version: str, prompt_text: str) -> str:
        ...


class CacheMissError(FileNotFoundError):
    """Raised when offline cache replay is requested for an uncached (image, prompt_version) pair."""


class DiskCacheClient:
    """Persists and replays raw Patram 1.5 outputs in data/cache/raw/<sha256>.txt."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        *,
        backend: PatramBackend | None = None,
        live: bool = False,
    ) -> None:
        self.cache_dir = cache_dir or DEFAULT_CACHE_DIR
        self.backend = backend
        self.live = live
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, image_bytes: bytes, prompt_version: str) -> Path:
        return self.cache_dir / f"{cache_key(image_bytes, prompt_version)}.txt"

    def put(self, image_bytes: bytes, prompt_version: str, response_text: str) -> Path:
        out_path = self.path_for(image_bytes, prompt_version)
        out_path.write_text(response_text, encoding="utf-8")
        return out_path

    def call(self, image_bytes: bytes, prompt_version: str, prompt_text: str) -> str:
        path = self.path_for(image_bytes, prompt_version)
        if path.exists():
            return path.read_text(encoding="utf-8")
        if not self.live or self.backend is None:
            raise CacheMissError(
                f"Cache miss for prompt_version={prompt_version!r} at {path}. "
                "Populate the cache or run with --live and a GPU backend."
            )
        response = self.backend.generate(image_bytes, prompt_version, prompt_text)
        self.put(image_bytes, prompt_version, response)
        return response
