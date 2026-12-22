from __future__ import annotations

from contextlib import chdir
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from jina.model_files import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL
from runner.console import emit
from runner.errors import RunError
from runner.paths import Paths
from runner.vector_store import restore_vectors, save_vectors

if TYPE_CHECKING:
    from jina.embedder import Embedder


UNITS_PER_SAVE = 256
CHARACTERS_PER_SAVE = 200_000


def load_config(
    paths: Paths, working_directory: Path, database: Path, report_dir: Path
):
    from slopo.config import load_config

    with chdir(working_directory):
        config = load_config(paths.config)
    return replace(
        config,
        db_file=database,
        report_dir=report_dir,
        ignore_file=paths.ignore_file,
        embedding_model=EMBEDDING_MODEL,
        embedding_dimensions=EMBEDDING_DIMENSIONS,
        embedding_batch_size=UNITS_PER_SAVE,
        embedding_batch_chars=CHARACTERS_PER_SAVE,
    )


def validate_current_config(config: object) -> None:
    if not config.source_dir.is_dir():
        raise RunError(f"SlopO source directory is missing: {config.source_dir}")


def index(config: object) -> None:
    from slopo.db import create_db, open_db
    from slopo.indexing.command import run_index

    connection = open_db(config) if config.db_file.exists() else create_db(config)
    try:
        run_index(connection, config, print)
    finally:
        connection.close()


def embed(config: object, vector_store: Path, embedder: Embedder) -> None:
    from slopo.db import open_db
    from slopo.embedding.db import (
        count_unembedded_units,
        load_next_batch,
        save_embeddings,
    )
    from slopo.embedding.models import EmbeddedUnit

    emit(f"Reused embeddings: {restore_vectors(vector_store, config.db_file)}")
    embedded = 0
    connection = open_db(config)
    try:
        missing_count = count_unembedded_units(connection)
        if missing_count == 0:
            emit("No new code units to embed.")
        while units := load_next_batch(
            connection, config.embedding_batch_size, config.embedding_batch_chars
        ):
            vectors = embedder.embed([unit.body for unit in units])
            with connection:
                save_embeddings(
                    connection,
                    [
                        EmbeddedUnit(unit.body_hash, vector)
                        for unit, vector in zip(units, vectors, strict=True)
                    ],
                )
            embedded += len(units)
            emit(f"Embedded {embedded}/{missing_count} code units...")
    finally:
        connection.close()
    save_vectors(vector_store, config.db_file)


def analyze(config: object) -> None:
    from slopo.db import open_db
    from slopo.embedding.db import count_unembedded_units
    from slopo.result.analysis.command import run_analyze
    from slopo.result.report.filesystem import write_analyze_report

    connection = open_db(config)
    try:
        if count_unembedded_units(connection) > 0:
            raise RunError(
                "Some code units have no embeddings after embedding completed."
            )
        result = run_analyze(connection, config, print)
        if result is not None:
            write_analyze_report(result.clusters, result.units, config.report_dir)
            emit(f"Report written to {config.report_dir} directory.")
    finally:
        connection.close()


def clear_reports(report_dir: Path) -> None:
    from changed_files_gate import clear_generated_reports

    clear_generated_reports(report_dir)


def refresh_report(config: object, report_dir: Path) -> None:
    clear_reports(report_dir)
    analyze(config)
