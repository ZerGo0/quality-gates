import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jina.model_files import supports_model  # noqa: E402


@unittest.skipUnless(supports_model(), "needs an Apple Silicon Mac")
class EmbedderTests(unittest.TestCase):
    def test_batches_similar_lengths_within_the_token_limit(self) -> None:
        from jina.embedder import plan_batches

        batches = list(plan_batches([1000, 10, 5000, 20, 1000]))

        self.assertEqual(batches, [[1, 3], [0, 4], [2]])

    def test_padding_does_not_change_a_vector(self) -> None:
        import mlx.core as mx

        from jina.embedder import encode_batch
        from jina.encoder import Encoder, EncoderConfig

        mx.random.seed(0)
        encoder = Encoder(
            EncoderConfig(
                hidden_size=32,
                intermediate_size=64,
                num_attention_heads=4,
                num_hidden_layers=2,
                num_key_value_heads=2,
                rms_norm_eps=1e-6,
                rope_theta=10_000.0,
                vocab_size=64,
            )
        )
        short = [3, 5, 7]
        long = list(range(1, 60))

        alone = encode_batch(encoder, [short])[0]
        padded = encode_batch(encoder, [short, long])[0]

        for expected, actual in zip(alone, padded, strict=True):
            self.assertAlmostEqual(expected, actual, places=4)

    def test_compressed_weights_stay_close_to_the_source(self) -> None:
        import mlx.core as mx

        from jina.model_files import SOURCE_WEIGHTS_FILE
        from jina.weights import compress_weights, load_weights

        mx.random.seed(0)
        source = {
            "layer.weight": mx.random.uniform(-1, 1, (8, 128)),
            "layer.bias": mx.random.uniform(-1, 1, (8,)),
        }
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            mx.save_safetensors(str(directory / SOURCE_WEIGHTS_FILE), source)

            compress_weights(directory)
            loaded = dict(load_weights(directory))
            mx.eval(loaded)

            self.assertFalse((directory / SOURCE_WEIGHTS_FILE).exists())

        self.assertEqual(loaded.keys(), source.keys())
        for name, weight in source.items():
            self.assertTrue(mx.allclose(loaded[name], weight, atol=0.01).item(), name)


if __name__ == "__main__":
    unittest.main()
