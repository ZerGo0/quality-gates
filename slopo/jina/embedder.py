from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from functools import cached_property
from pathlib import Path

import mlx.core as mx
from tokenizers import Tokenizer

from jina.encoder import Encoder, load_encoder
from jina.model_files import EMBEDDING_DIMENSIONS
from jina.tokenizer import load_tokenizer
from runner.errors import RunError


INSTRUCTION = "Find an equivalent code snippet given the following code snippet:\n"
MAX_BATCH_TOKENS = 2048
MAX_CACHED_BYTES = 512 * 1024 * 1024
WIDTH_MULTIPLE = 32
PADDING_TOKEN = 0


def _padded_width(length: int) -> int:
    return math.ceil(length / WIDTH_MULTIPLE) * WIDTH_MULTIPLE


def plan_batches(lengths: Sequence[int]) -> Iterator[list[int]]:
    batch: list[int] = []
    for index in sorted(range(len(lengths)), key=lengths.__getitem__):
        if batch and _padded_width(lengths[index]) * (len(batch) + 1) > MAX_BATCH_TOKENS:
            yield batch
            batch = []
        batch.append(index)
    if batch:
        yield batch


def encode_batch(encoder: Encoder, sequences: Sequence[list[int]]) -> list[list[float]]:
    width = _padded_width(max(map(len, sequences)))
    tokens = mx.array(
        [tokens + [PADDING_TOKEN] * (width - len(tokens)) for tokens in sequences]
    )
    last_tokens = mx.array([len(tokens) - 1 for tokens in sequences])
    hidden = encoder(tokens)[mx.arange(len(sequences)), last_tokens]
    vectors = hidden[:, :EMBEDDING_DIMENSIONS].astype(mx.float32)
    vectors = vectors / mx.linalg.norm(vectors, axis=1, keepdims=True)
    if not mx.isfinite(vectors).all().item():
        raise RunError("The embedding model returned an invalid vector.")
    return vectors.tolist()


class Embedder:
    def __init__(self, model_directory: Path) -> None:
        self._model_directory = model_directory
        mx.set_cache_limit(MAX_CACHED_BYTES)

    @cached_property
    def _encoder(self) -> Encoder:
        return load_encoder(self._model_directory)

    @cached_property
    def _tokenizer(self) -> Tokenizer:
        return load_tokenizer(self._model_directory)

    def embed(self, bodies: Sequence[str]) -> list[list[float]]:
        encodings = self._tokenizer.encode_batch([INSTRUCTION + body for body in bodies])
        sequences = [encoding.ids for encoding in encodings]
        vectors: dict[int, list[float]] = {}
        for batch in plan_batches([len(sequence) for sequence in sequences]):
            embedded = encode_batch(self._encoder, [sequences[index] for index in batch])
            vectors.update(zip(batch, embedded, strict=True))
        return [vectors[index] for index in range(len(bodies))]
