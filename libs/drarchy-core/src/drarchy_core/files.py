"""Safe file operations shared by Drarchy services."""

from __future__ import annotations

import codecs
import fcntl
import json
import logging
import os
import shutil
import stat
import tempfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit import TOMLDocument

from drarchy_core.exceptions import (
    AtomicWriteError,
    FileCommitError,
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
            if not source.is_file():
                raise OSError("expected a regular file")
            with source.open(encoding=encoding, newline="") as handle:
                return handle.read()
        except (OSError, UnicodeError, LookupError) as error:
            raise FileReadError(f"Could not read text file {source}: {error}") from error

    def read_json(self, path: str | Path) -> Any:
        """Read and decode a UTF-8 JSON file."""

        source = Path(path)
        try:
            return json.loads(self.read_text(source))
        except (json.JSONDecodeError, RecursionError) as error:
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

        with self._locked_destination(Path(path), follow_symlinks=follow_symlinks) as destination:
            return self._write_text_locked(destination, content, encoding=encoding, mode=mode)

    def _write_text_locked(
        self,
        destination: Path,
        content: str,
        *,
        encoding: str = "utf-8",
        mode: int | None = None,
        before_publish: Callable[[], None] | None = None,
    ) -> Path:
        """Publish a complete file while the caller holds its destination lock."""
        temporary: Path | None = None
        try:
            existing_mode = self._existing_mode(destination)
            codecs.lookup(encoding)
            descriptor, name = tempfile.mkstemp(
                prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
            )
            temporary = Path(name)
            with os.fdopen(descriptor, "w", encoding=encoding, newline="") as handle:
                permissions = mode if mode is not None else existing_mode
                if permissions is not None:
                    os.fchmod(handle.fileno(), permissions)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            self._existing_mode(destination)
            if before_publish is not None:
                before_publish()
            os.replace(temporary, destination)
        except (OSError, UnicodeError, LookupError) as error:
            raise AtomicWriteError(f"Could not atomically write {destination}: {error}") from error
        finally:
            if temporary is not None:
                self._cleanup(temporary)
        self._sync_publication(destination)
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

        try:
            content = json.dumps(data, indent=indent, ensure_ascii=False) + "\n"
        except (TypeError, ValueError, RecursionError) as error:
            raise FileOperationError(f"Could not serialize JSON for {path}: {error}") from error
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
        except (TypeError, ValueError, RecursionError, tomlkit.exceptions.TOMLKitError) as error:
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
        with self._locked_destination(Path(destination)) as target:
            staging: Path | None = None
            try:
                existing_mode = self._existing_mode(target)
                if existing_mode is not None and not overwrite:
                    raise FileExistsError(f"Destination already exists: {target}")
                staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=target.parent))
                temporary = staging / "payload"
                if source_path.is_symlink() and not follow_symlinks:
                    temporary.symlink_to(os.readlink(source_path))
                else:
                    if not source_path.is_file():
                        raise OSError(f"Source is missing or is not a regular file: {source_path}")
                    shutil.copy2(source_path, temporary)
                    with temporary.open("rb") as handle:
                        os.fsync(handle.fileno())
                self._existing_mode(target)
                if overwrite:
                    os.replace(temporary, target)
                else:
                    os.link(temporary, target, follow_symlinks=False)
            except OSError as error:
                raise FileOperationError(
                    f"Could not copy {source_path} to {target}: {error}"
                ) from error
            finally:
                if staging is not None:
                    self._cleanup(staging)
            self._sync_publication(target)
            return target

    @staticmethod
    def _write_destination(path: Path, follow_symlinks: bool, allow_leaf_symlink: bool) -> Path:
        path = path.absolute()
        parent = path.parent.resolve()
        if parent != Path(os.path.abspath(path.parent)) and not follow_symlinks:
            raise UnsafePathError(f"Refusing to write through a linked directory: {path}")
        if path.is_symlink() and not allow_leaf_symlink:
            if follow_symlinks:
                try:
                    return path.resolve(strict=True)
                except (OSError, RuntimeError) as error:
                    raise UnsafePathError(f"Cannot follow symbolic link {path}: {error}") from error
            raise UnsafePathError(f"Refusing to replace symbolic link {path}")
        return parent / path.name

    @staticmethod
    def _existing_mode(path: Path) -> int | None:
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(mode):
            raise UnsafePathError(f"Refusing to replace symbolic link {path}")
        if not stat.S_ISREG(mode):
            raise FileOperationError(f"Expected a regular destination file: {path}")
        return stat.S_IMODE(mode)

    @staticmethod
    def _cleanup(path: Path) -> None:
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        except OSError as error:
            LOGGER.warning("Could not clean up temporary path %s: %s", path, error)

    @staticmethod
    def _sync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _sync_publication(self, destination: Path) -> None:
        try:
            self._sync_directory(destination.parent)
        except OSError as error:
            raise FileCommitError(destination) from error

    @contextmanager
    def _locked_destination(
        self,
        path: Path,
        *,
        follow_symlinks: bool = False,
        allow_leaf_symlink: bool = False,
    ) -> Iterator[Path]:
        """Lock the resolved destination for a whole read-modify-write operation."""
        try:
            destination = self._write_destination(path, follow_symlinks, allow_leaf_symlink)
            destination.parent.mkdir(parents=True, exist_ok=True)
            lock_path = destination.with_name(f".{destination.name}.lock")
            descriptor = os.open(
                lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
            )
        except (OSError, RuntimeError) as error:
            raise AtomicWriteError(f"Could not open write lock for {path}: {error}") from error
        try:
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    raise OSError("lock must be a regular file")
                fcntl.flock(descriptor, fcntl.LOCK_EX)
                current = self._write_destination(path, follow_symlinks, allow_leaf_symlink)
                if current != destination:
                    raise UnsafePathError(f"Destination changed while acquiring the lock: {path}")
            except (OSError, RuntimeError) as error:
                raise AtomicWriteError(
                    f"Could not acquire write lock for {path}: {error}"
                ) from error
            yield destination
        finally:
            try:
                os.close(descriptor)
            except OSError as error:
                LOGGER.warning("Could not close the lock for %s: %s", destination, error)
