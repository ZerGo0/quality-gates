#!/usr/bin/env python3
from __future__ import annotations

import sys

from jina.model_files import (
    DOWNLOADED_FILES,
    REPOSITORY,
    REVISION,
    is_installed,
    model_directory,
    supports_model,
)


def main() -> int:
    if not supports_model():
        print("SlopO setup failed: it needs an Apple Silicon Mac.", file=sys.stderr)
        return 1

    from huggingface_hub import snapshot_download

    from jina.embedder import Embedder
    from jina.weights import compress_weights

    directory = model_directory()
    if not is_installed(directory):
        snapshot_download(
            REPOSITORY,
            revision=REVISION,
            allow_patterns=list(DOWNLOADED_FILES),
            local_dir=directory,
        )
        compress_weights(directory)
    Embedder(directory).embed(["validation"])
    print(f"SlopO is ready. Model: {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
