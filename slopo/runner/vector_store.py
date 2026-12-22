from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from jina.model_files import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL
from runner.errors import RunError


MAX_UNUSED_DAYS = 30
FLOAT32_BYTES = 4


@contextmanager
def _open_store(store: Path, database: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(database)
    try:
        connection.execute("ATTACH DATABASE ? AS store", (str(store),))
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS store.vectors (
                model TEXT NOT NULL,
                body_hash TEXT NOT NULL,
                embedding BLOB NOT NULL,
                last_used TEXT NOT NULL,
                PRIMARY KEY (model, body_hash)
            )
            """
        )
        with connection:
            yield connection
    except sqlite3.Error as error:
        raise RunError(f"The SlopO vector store failed: {store}: {error}") from error
    finally:
        connection.close()


def restore_vectors(store: Path, database: Path) -> int:
    with _open_store(store, database) as connection:
        return connection.execute(
            """
            INSERT INTO main.embeddings (body_hash, embedding)
            SELECT body_hash, embedding FROM store.vectors
            WHERE model = ? AND length(embedding) = ?
                AND body_hash IN (SELECT body_hash FROM main.code_units)
                AND body_hash NOT IN (SELECT body_hash FROM main.embeddings)
            """,
            (EMBEDDING_MODEL, EMBEDDING_DIMENSIONS * FLOAT32_BYTES),
        ).rowcount


def save_vectors(store: Path, database: Path) -> None:
    with _open_store(store, database) as connection:
        connection.execute(
            """
            INSERT INTO store.vectors (model, body_hash, embedding, last_used)
            SELECT ?, body_hash, embedding, date('now') FROM main.embeddings WHERE true
            ON CONFLICT (model, body_hash) DO UPDATE SET last_used = excluded.last_used
            WHERE last_used < excluded.last_used
            """,
            (EMBEDDING_MODEL,),
        )
        connection.execute(
            "DELETE FROM store.vectors WHERE last_used < date('now', ?)",
            (f"-{MAX_UNUSED_DAYS} days",),
        )
