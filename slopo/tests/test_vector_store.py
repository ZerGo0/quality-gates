import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jina.model_files import EMBEDDING_DIMENSIONS  # noqa: E402
from runner.errors import RunError  # noqa: E402
from runner.vector_store import (  # noqa: E402
    FLOAT32_BYTES,
    restore_vectors,
    save_vectors,
)


VECTOR = b"v" * EMBEDDING_DIMENSIONS * FLOAT32_BYTES


class VectorStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.root = Path(temporary_directory.name)
        self.store = self.root / "vectors.db"

    def test_restores_only_vectors_of_existing_code(self) -> None:
        save_vectors(self.store, self._database(embedded=["kept", "gone"]))
        database = self._database(units=["kept", "new"])

        self.assertEqual(restore_vectors(self.store, database), 1)
        self.assertEqual(restore_vectors(self.store, database), 0)
        self.assertEqual(self._embeddings(database), {"kept": VECTOR})

    def test_keeps_a_vector_after_its_code_disappears(self) -> None:
        save_vectors(self.store, self._database(embedded=["branch"]))
        save_vectors(self.store, self._database(embedded=["main"]))

        database = self._database(units=["branch"])

        self.assertEqual(restore_vectors(self.store, database), 1)

    def test_drops_vectors_that_are_unused_for_a_long_time(self) -> None:
        save_vectors(self.store, self._database(embedded=["old", "used"]))
        self._change_store("UPDATE vectors SET last_used = '2000-01-01'")

        save_vectors(self.store, self._database(embedded=["used"]))

        self.assertEqual(
            restore_vectors(self.store, self._database(units=["old", "used"])), 1
        )

    def test_ignores_vectors_of_another_model_or_size(self) -> None:
        save_vectors(self.store, self._database(embedded=["model", "size"]))
        self._change_store("UPDATE vectors SET model = 'x' WHERE body_hash = 'model'")
        self._change_store("UPDATE vectors SET embedding = x'00' WHERE body_hash = 'size'")

        database = self._database(units=["model", "size"])

        self.assertEqual(restore_vectors(self.store, database), 0)

    def test_reports_a_damaged_store(self) -> None:
        self.store.write_bytes(b"not sqlite" * 100)

        with self.assertRaisesRegex(RunError, "vector store failed"):
            restore_vectors(self.store, self._database(units=["unit"]))

    def _database(
        self, *, units: list[str] | None = None, embedded: list[str] | None = None
    ) -> Path:
        path = self.root / f"database-{len(list(self.root.iterdir()))}.db"
        connection = sqlite3.connect(path)
        with connection:
            connection.execute("CREATE TABLE code_units (body_hash TEXT)")
            connection.execute(
                "CREATE TABLE embeddings (body_hash TEXT PRIMARY KEY, embedding BLOB)"
            )
            connection.executemany(
                "INSERT INTO code_units VALUES (?)", [(unit,) for unit in units or []]
            )
            connection.executemany(
                "INSERT INTO embeddings VALUES (?, ?)",
                [(unit, VECTOR) for unit in embedded or []],
            )
        connection.close()
        return path

    def _embeddings(self, database: Path) -> dict[str, bytes]:
        connection = sqlite3.connect(database)
        try:
            return dict(connection.execute("SELECT * FROM embeddings"))
        finally:
            connection.close()

    def _change_store(self, statement: str) -> None:
        connection = sqlite3.connect(self.store)
        with connection:
            connection.execute(statement)
        connection.close()


if __name__ == "__main__":
    unittest.main()
