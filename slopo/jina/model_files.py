from __future__ import annotations

import os
import platform
import sys
from pathlib import Path


REPOSITORY = "jinaai/jina-code-embeddings-0.5b"
REVISION = "4db235132dafbe56a8b9c5f59b59795ecf58a4a7"
EMBEDDING_MODEL = f"{REPOSITORY}@{REVISION}"
EMBEDDING_DIMENSIONS = 256
CONFIG_FILE = "config.json"
SOURCE_WEIGHTS_FILE = "model.safetensors"
WEIGHTS_FILE = "model-8bit.safetensors"
VOCABULARY_FILE = "vocab.json"
MERGES_FILE = "merges.txt"
DOWNLOADED_FILES = (CONFIG_FILE, SOURCE_WEIGHTS_FILE, VOCABULARY_FILE, MERGES_FILE)
REQUIRED_FILES = (CONFIG_FILE, WEIGHTS_FILE, VOCABULARY_FILE, MERGES_FILE)


def supports_model() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def model_directory() -> Path:
    cache_home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return cache_home / "quality-gates" / "models" / REPOSITORY / REVISION


def is_installed(directory: Path) -> bool:
    return all((directory / name).is_file() for name in REQUIRED_FILES)
