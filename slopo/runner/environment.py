from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import NoReturn

from jina.model_files import is_installed, supports_model
from runner.errors import RunError, SkipRun
from runner.paths import Paths


def warn_and_skip(reason: str) -> NoReturn:
    raise SkipRun(f"WARN: Slopo skipped: {reason} Run quality-gates setup to opt in.")


def bootstrap(paths: Paths) -> None:
    if not paths.config.is_file():
        raise RunError(f"No Slopo config found at {paths.config}.")
    if not os.access(paths.venv_python, os.X_OK):
        warn_and_skip("the Slopo environment is absent.")

    expected_prefix = paths.venv_python.parent.parent.resolve()
    if Path(sys.prefix).resolve() != expected_prefix:
        os.execv(
            paths.venv_python,
            [str(paths.venv_python), str(paths.slopo_project / "run.py"), *sys.argv[1:]],
        )


def validate_setup(paths: Paths) -> None:
    if not supports_model():
        raise SkipRun("WARN: Slopo skipped: it needs an Apple Silicon Mac.")
    if not is_installed(paths.model_directory):
        warn_and_skip("the embedding model is absent.")
    if not paths.dependency_lock.is_file():
        raise RunError("The locked SlopO dependency file is absent.")
