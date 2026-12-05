"""Safe file operations shared by Drarchy services."""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import tomlkit
from tomlkit import TOMLDocument

from drarchy_core.exceptions import (
    AtomicWriteError,
    FileOperationError,
    FileReadError,
    UnsafePathError,
)

LOGGER = logging.getLogger(__name__)


class FileManager:
    """Read and atomically write common configuration file formats."""

    def read_text(self, path: str | Path, *, encoding: str = "utf-8") -> str:
        """Read a text file and wrap OS/decode failures in a stable exception."""

        source = Path(path)
        try:
            return source.read_text(encoding=encoding)
        except (OSError, UnicodeError) as error:
            raise FileReadError(f"Could not read text file {source}: {error}") from error

    def read_json(self, path: str | Path) -> Any:
        """Read and decode a UTF-8 JSON file."""

        source = Path(path)
        try:
            return json.loads(self.read_text(source))
        except json.JSONDecodeError as error:
            raise FileReadError(f"Invalid JSON in {source}: {error}") from error

    def read_toml(self, path: str | Path) -> TOMLDocument:
        """Read TOML while retaining comments and formatting metadata."""

        source = Path(path)
        try:
            return tomlkit.parse(self.read_text(source))
        except tomlkit.exceptions.ParseError as error:
            raise FileReadError(f"Invalid TOML in {source}: {error}") from error

    def atomic_write_text(
        self,
        path: str | Path,
        content: str,
        *,
        encoding: str = "utf-8",
        mode: int | None = None,
        follow_symlinks: bool = False,
    ) -> Path:
        """Write text with a same-directory temporary file and atomic replace.

        Symbolic-link destinations are rejected by default because replacing a
        link would silently destroy it. Passing ``follow_symlinks=True`` writes
        atomically to the resolved target while preserving the link itself.
        A sidecar advisory lock serializes cooperating writers.
        """

        destination = self._write_destination(Path(path), follow_symlinks)
        destination.parent.mkdir(parents=True, exist_ok=True)

        with self._exclusive_lock(destination):
            destination = self._write_destination(Path(path), follow_symlinks)
            existing_mode = self._existing_mode(destination)
            temporary: Path | None = None
            try:
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
                )
                temporary = Path(temporary_name)
                with os.fdopen(descriptor, "w", encoding=encoding, newline="") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                if mode is not None or existing_mode is not None:
                    temporary.chmod(mode if mode is not None else existing_mode)
                os.replace(temporary, destination)
                self._sync_directory(destination.parent)
            except (OSError, UnicodeError) as error:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
                raise AtomicWriteError(
                    f"Could not atomically write {destination}: {error}"
                ) from error

        LOGGER.debug("Atomically wrote %s", destination)
        return destination

    def write_json(
        self,
        path: str | Path,
        data: Any,
        *,
        indent: int = 2,
        mode: int | None = None,
        follow_symlinks: bool = False,
    ) -> Path:
        """Serialize JSON and write it atomically."""

        content = json.dumps(data, indent=indent, ensure_ascii=False) + "\n"
        return self.atomic_write_text(path, content, mode=mode, follow_symlinks=follow_symlinks)

    def write_toml(
        self,
        path: str | Path,
        document: TOMLDocument | Mapping[str, Any],
        *,
        mode: int | None = None,
        follow_symlinks: bool = False,
    ) -> Path:
        """Serialize TOML and write it atomically."""

        try:
            content = tomlkit.dumps(document)
        except (TypeError, ValueError) as error:
            raise FileOperationError(f"Could not serialize TOML for {path}: {error}") from error
        return self.atomic_write_text(path, content, mode=mode, follow_symlinks=follow_symlinks)

    def copy_file(
        self,
        source: str | Path,
        destination: str | Path,
        *,
        follow_symlinks: bool = True,
        overwrite: bool = False,
    ) -> Path:
        """Copy a regular file through a temporary destination.

        Existing symbolic-link destinations are never replaced. Source links
        can either be followed or reproduced as links.
        """

        source_path = Path(source)
        destination_path = Path(destination)
        if not source_path.exists() and not source_path.is_symlink():
            raise FileOperationError(f"Source file does not exist: {source_path}")
        if source_path.is_dir():
            raise FileOperationError(f"Source is a directory, not a file: {source_path}")
        if destination_path.is_symlink():
            raise UnsafePathError(f"Refusing to replace symbolic link {destination_path}")
        if destination_path.exists() and not overwrite:
            raise FileOperationError(f"Destination already exists: {destination_path}")

        destination_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination_path.parent / f".{destination_path.name}.{uuid4().hex}.tmp"
        try:
            if source_path.is_symlink() and not follow_symlinks:
                temporary.symlink_to(os.readlink(source_path))
            else:
                shutil.copy2(source_path, temporary, follow_symlinks=follow_symlinks)
            os.replace(temporary, destination_path)
            self._sync_directory(destination_path.parent)
        except OSError as error:
            temporary.unlink(missing_ok=True)
            raise FileOperationError(
                f"Could not copy {source_path} to {destination_path}: {error}"
            ) from error
        return destination_path

    @staticmethod
    def _write_destination(path: Path, follow_symlinks: bool) -> Path:
        if path.is_symlink():
            if not follow_symlinks:
                raise UnsafePathError(f"Refusing to replace symbolic link {path}")
            try:
                return path.resolve(strict=True)
            except OSError as error:
                raise UnsafePathError(f"Cannot follow symbolic link {path}: {error}") from error
        return path

    @staticmethod
    def _existing_mode(path: Path) -> int | None:
        try:
            return path.stat().st_mode & 0o7777
        except FileNotFoundError:
            return None
        except OSError as error:
            raise AtomicWriteError(f"Could not inspect destination {path}: {error}") from error

    @staticmethod
    def _sync_directory(path: Path) -> None:
        try:
            descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        except OSError:
            return
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    @contextmanager
    def _exclusive_lock(self, destination: Path) -> Iterator[None]:
        lock_path = destination.with_name(f".{destination.name}.lock")
        try:
            lock_handle = lock_path.open("a+b")
        except OSError as error:
            raise AtomicWriteError(f"Could not open write lock {lock_path}: {error}") from error

        try:
            try:
                import fcntl

                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
            except ImportError:
                LOGGER.debug("Advisory file locking is unavailable on this platform")
            yield
        finally:
            try:
                import fcntl

                fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
            except ImportError:
                pass
            lock_handle.close()
