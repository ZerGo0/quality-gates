from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn

from jina.model_files import CONFIG_FILE
from jina.weights import load_weights


@dataclass(frozen=True)
class EncoderConfig:
    hidden_size: int
    intermediate_size: int
    num_attention_heads: int
    num_hidden_layers: int
    num_key_value_heads: int
    rms_norm_eps: float
    rope_theta: float
    vocab_size: int


class Attention(nn.Module):
    def __init__(self, config: EncoderConfig) -> None:
        super().__init__()
        self.head_size = config.hidden_size // config.num_attention_heads
        key_value_size = config.num_key_value_heads * self.head_size
        self.q_proj = nn.Linear(config.hidden_size, config.hidden_size)
        self.k_proj = nn.Linear(config.hidden_size, key_value_size)
        self.v_proj = nn.Linear(config.hidden_size, key_value_size)
        self.o_proj = nn.Linear(config.hidden_size, config.hidden_size, bias=False)
        self.rope = nn.RoPE(self.head_size, base=config.rope_theta)

    def _split_heads(self, values: mx.array) -> mx.array:
        batch, length, _ = values.shape
        return values.reshape(batch, length, -1, self.head_size).transpose(0, 2, 1, 3)

    def __call__(self, hidden: mx.array) -> mx.array:
        attended = mx.fast.scaled_dot_product_attention(
            self.rope(self._split_heads(self.q_proj(hidden))),
            self.rope(self._split_heads(self.k_proj(hidden))),
            self._split_heads(self.v_proj(hidden)),
            scale=self.head_size**-0.5,
            mask="causal",
        )
        return self.o_proj(attended.transpose(0, 2, 1, 3).reshape(hidden.shape))


class FeedForward(nn.Module):
    def __init__(self, config: EncoderConfig) -> None:
        super().__init__()
        sizes = (config.hidden_size, config.intermediate_size)
        self.gate_proj = nn.Linear(*sizes, bias=False)
        self.up_proj = nn.Linear(*sizes, bias=False)
        self.down_proj = nn.Linear(*reversed(sizes), bias=False)

    def __call__(self, hidden: mx.array) -> mx.array:
        return self.down_proj(nn.silu(self.gate_proj(hidden)) * self.up_proj(hidden))


class Layer(nn.Module):
    def __init__(self, config: EncoderConfig) -> None:
        super().__init__()
        self.self_attn = Attention(config)
        self.mlp = FeedForward(config)
        self.input_layernorm = nn.RMSNorm(config.hidden_size, config.rms_norm_eps)
        self.post_attention_layernorm = nn.RMSNorm(
            config.hidden_size, config.rms_norm_eps
        )

    def __call__(self, hidden: mx.array) -> mx.array:
        hidden = hidden + self.self_attn(self.input_layernorm(hidden))
        return hidden + self.mlp(self.post_attention_layernorm(hidden))


class Encoder(nn.Module):
    def __init__(self, config: EncoderConfig) -> None:
        super().__init__()
        self.embed_tokens = nn.Embedding(config.vocab_size, config.hidden_size)
        self.layers = [Layer(config) for _ in range(config.num_hidden_layers)]
        self.norm = nn.RMSNorm(config.hidden_size, config.rms_norm_eps)

    def __call__(self, tokens: mx.array) -> mx.array:
        hidden = self.embed_tokens(tokens)
        for layer in self.layers:
            hidden = layer(hidden)
        return self.norm(hidden)


def load_encoder(directory: Path) -> Encoder:
    values = json.loads((directory / CONFIG_FILE).read_text(encoding="utf-8"))
    config = EncoderConfig(**{field.name: values[field.name] for field in fields(EncoderConfig)})
    encoder = Encoder(config)
    encoder.load_weights(load_weights(directory))
    return encoder
