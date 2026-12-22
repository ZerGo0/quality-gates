from __future__ import annotations

from pathlib import Path

import mlx.core as mx

from jina.model_files import SOURCE_WEIGHTS_FILE, WEIGHTS_FILE


STORED_BITS = 8
GROUP_SIZE = 64
MATRIX_DIMENSIONS = 2
SCALES_SUFFIX = ".scales"
BIASES_SUFFIX = ".biases"
PARTIAL_WEIGHTS_FILE = "partial.safetensors"


def compress_weights(directory: Path) -> None:
    source = directory / SOURCE_WEIGHTS_FILE
    partial = directory / PARTIAL_WEIGHTS_FILE
    stored: dict[str, mx.array] = {}
    for name, weight in mx.load(str(source)).items():
        weight = weight.astype(mx.float16)
        if weight.ndim == MATRIX_DIMENSIONS:
            weight, scales, biases = mx.quantize(
                weight, group_size=GROUP_SIZE, bits=STORED_BITS
            )
            stored[name + SCALES_SUFFIX] = scales
            stored[name + BIASES_SUFFIX] = biases
        stored[name] = weight
    mx.save_safetensors(str(partial), stored)
    partial.replace(directory / WEIGHTS_FILE)
    source.unlink()


def load_weights(directory: Path) -> list[tuple[str, mx.array]]:
    stored = mx.load(str(directory / WEIGHTS_FILE))
    weights: list[tuple[str, mx.array]] = []
    for name, weight in stored.items():
        if name.endswith((SCALES_SUFFIX, BIASES_SUFFIX)):
            continue
        scales = stored.get(name + SCALES_SUFFIX)
        if scales is not None:
            weight = mx.dequantize(
                weight,
                scales,
                stored[name + BIASES_SUFFIX],
                group_size=GROUP_SIZE,
                bits=STORED_BITS,
            )
        weights.append((name, weight.astype(mx.float16)))
    return weights
