"""Timestamped, metadata-backed backups for Drarchy files and directories."""

from __future__ import annotations

import logging
import os
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from drarchy_core.exceptions import BackupError, DrarchyError
from drarchy_core.files import FileManager
from drarchy_core.paths import PathManager

LOGGER = logging.getLogger(__name__)
_SAFE_LABEL = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True, slots=True)
class BackupRecord:
    """Metadata describing one restorable backup."""

    path: Path
    source: Path
    created_at: datetime
    kind: str


class BackupManager:
    """Create, enumerate, and restore timestamped backups."""

    def __init__(self, paths: PathManager, file_manager: FileManager | None = None) -> None:
        self.paths = paths
        self.files = file_manager or FileManager()

    def create_backup(self, source: str | Path, *, label: str | None = None) -> BackupRecord:
        """Create a self-describing backup without dereferencing links."""

        source_path = Path(source)
        if not source_path.exists() and not source_path.is_symlink():
            raise BackupError(f"Cannot back up missing path: {source_path}")

        created_at = datetime.now(UTC)
        timestamp = created_at.strftime("%Y%m%dT%H%M%S.%fZ")
        safe_label = _SAFE_LABEL.sub("-", label or source_path.name).strip("-.") or "backup"
        backup_name = f"{timestamp}-{safe_label}-{uuid4().hex[:8]}"
        root = self.paths.backups_dir
        final_path = root / backup_name
        staging_path = root / f".{backup_name}.tmp"
        kind = self._kind(source_path)

        try:
            root.mkdir(parents=True, exist_ok=True)
            staging_path.mkdir()
            self._copy_path(source_path, staging_path / "payload")
            self.files.write_json(
                staging_path / "metadata.json",
                {
                    "schema_version": 1,
                    "source": str(source_path.absolute()),
                    "created_at": created_at.isoformat(),
                    "kind": kind,
                },
                mode=0o600,
            )
            os.replace(staging_path, final_path)
        except (OSError, DrarchyError) as error:
            # FileManager errors are part of the public Drarchy exception tree;
            # all failures are normalized here for a stable backup API.
            if staging_path.exists():
                shutil.rmtree(staging_path, ignore_errors=True)
            raise BackupError(f"Could not back up {source_path}: {error}") from error

        LOGGER.info("Created backup %s from %s", final_path, source_path)
        return BackupRecord(final_path, source_path.absolute(), created_at, kind)

    def list_backups(self) -> list[BackupRecord]:
        """Return valid backups ordered from newest to oldest."""

        root = self.paths.backups_dir
        if not root.is_dir():
            return []

        records: list[BackupRecord] = []
        for candidate in root.iterdir():
            if not candidate.is_dir() or candidate.name.startswith("."):
                continue
            try:
                records.append(self._read_record(candidate))
            except BackupError as error:
                LOGGER.warning("Ignoring invalid backup %s: %s", candidate, error)
        return sorted(records, key=lambda record: record.created_at, reverse=True)

    def restore_backup(
        self,
        backup: BackupRecord | str | Path,
        *,
        destination: str | Path | None = None,
        overwrite: bool = False,
    ) -> Path:
        """Restore a backup, optionally to a different destination.

        Existing destinations are refused unless ``overwrite=True``. When an
        overwrite is requested, the old destination is retained until the new
        payload has been put in place, allowing rollback on failure.
        """

        record = backup if isinstance(backup, BackupRecord) else self._read_record(Path(backup))
        destination_path = Path(destination) if destination is not None else record.source
        if destination_path.absolute() == Path("/"):
            raise BackupError("Refusing to restore a backup over the filesystem root")
        exists = destination_path.exists() or destination_path.is_symlink()
        if exists and not overwrite:
            raise BackupError(f"Restore destination already exists: {destination_path}")

        payload = record.path / "payload"
        if not payload.exists() and not payload.is_symlink():
            raise BackupError(f"Backup payload is missing: {payload}")

        destination_path.parent.mkdir(parents=True, exist_ok=True)
        token = uuid4().hex
        temporary = destination_path.parent / f".{destination_path.name}.restore-{token}"
        previous = destination_path.parent / f".{destination_path.name}.previous-{token}"
        try:
            self._copy_path(payload, temporary)
            if exists:
                os.replace(destination_path, previous)
            os.replace(temporary, destination_path)
            if previous.exists() or previous.is_symlink():
                self._remove_path(previous)
        except OSError as error:
            if temporary.exists() or temporary.is_symlink():
                self._remove_path(temporary)
            if previous.exists() or previous.is_symlink():
                if destination_path.exists() or destination_path.is_symlink():
                    self._remove_path(destination_path)
                os.replace(previous, destination_path)
            raise BackupError(
                f"Could not restore {record.path} to {destination_path}: {error}"
            ) from error

        LOGGER.info("Restored backup %s to %s", record.path, destination_path)
        return destination_path

    def _read_record(self, path: Path) -> BackupRecord:
        try:
            metadata = self.files.read_json(path / "metadata.json")
            if metadata.get("schema_version") != 1:
                raise ValueError("unsupported metadata schema")
            kind = metadata["kind"]
            if kind not in {"file", "directory", "symlink"}:
                raise ValueError(f"invalid backup kind {kind!r}")
            return BackupRecord(
                path=path,
                source=Path(metadata["source"]),
                created_at=datetime.fromisoformat(metadata["created_at"]),
                kind=kind,
            )
        except (KeyError, TypeError, ValueError, DrarchyError) as error:
            raise BackupError(f"Invalid backup metadata in {path}: {error}") from error

    @staticmethod
    def _kind(path: Path) -> str:
        if path.is_symlink():
            return "symlink"
        if path.is_dir():
            return "directory"
        if path.is_file():
            return "file"
        raise BackupError(f"Unsupported backup source type: {path}")

    @staticmethod
    def _copy_path(source: Path, destination: Path) -> None:
        if source.is_symlink():
            destination.symlink_to(os.readlink(source), target_is_directory=source.is_dir())
        elif source.is_dir():
            shutil.copytree(source, destination, symlinks=True)
        elif source.is_file():
            shutil.copy2(source, destination)
        else:
            raise BackupError(f"Unsupported path type: {source}")

    @staticmethod
    def _remove_path(path: Path) -> None:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
