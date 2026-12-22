"""Run one SlopO command at a time using an advisory file lock."""

from __future__ import annotations

import fcntl
import os
import stat
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class LockPathError(ValueError):
    """Raised when a lock path cannot be used safely."""


def _validate_lock_parent(lock_file: Path) -> None:
    parent = lock_file.parent
    try:
        metadata = parent.lstat()
    except FileNotFoundError as error:
        raise LockPathError(f"Lock directory is missing: {parent}") from error
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise LockPathError(f"Lock directory is not a regular directory: {parent}")


def _open_lock_file(lock_file: Path) -> int:
    _validate_lock_parent(lock_file)
    if not lock_file.name:
        raise LockPathError(f"Lock file path is invalid: {lock_file}")

    no_follow = getattr(os, "O_NOFOLLOW", 0)
    flags = os.O_RDWR | no_follow
    try:
        parent_descriptor = os.open(
            lock_file.parent, os.O_RDONLY | os.O_DIRECTORY | no_follow
        )
    except OSError as error:
        raise LockPathError(f"Could not open lock directory: {lock_file.parent}") from error

    try:
        if not stat.S_ISDIR(os.fstat(parent_descriptor).st_mode):
            raise LockPathError(f"Lock directory is not a regular directory: {lock_file.parent}")
        try:
            descriptor = os.open(
                lock_file.name,
                flags | os.O_CREAT | os.O_EXCL,
                0o600,
                dir_fd=parent_descriptor,
            )
        except FileExistsError:
            try:
                descriptor = os.open(lock_file.name, flags, dir_fd=parent_descriptor)
            except OSError as error:
                raise LockPathError(
                    f"Lock file is not a regular file: {lock_file}"
                ) from error
        except OSError as error:
            raise LockPathError(f"Could not create lock file: {lock_file}") from error

        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise LockPathError(f"Lock file is not a regular file: {lock_file}")
            return descriptor
        except BaseException:
            os.close(descriptor)
            raise
    finally:
        os.close(parent_descriptor)


@contextmanager
def exclusive_lock(lock_file: Path) -> Iterator[None]:
    """Hold the exclusive advisory lock at *lock_file*."""
    descriptor = _open_lock_file(lock_file)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            print(
                "SlopO is already running; waiting for it to finish. "
                f"Lock detail: {error}",
                file=sys.stderr,
            )
            fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

