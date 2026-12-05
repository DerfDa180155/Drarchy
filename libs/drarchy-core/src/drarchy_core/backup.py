"""Timestamped, metadata-backed backups for Drarchy files and directories."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import stat
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from drarchy_core.exceptions import BackupCommitError, BackupError, DrarchyError
from drarchy_core.files import FileManager
from drarchy_core.paths import PathManager

LOGGER = logging.getLogger(__name__)
_SAFE_LABEL = re.compile(r"[^A-Za-z0-9._-]+")
_KINDS = {"file", "directory", "symlink"}
_RESTORE_MARKER = "drarchy-restore-v1\n"


@dataclass(frozen=True, slots=True)
class BackupRecord:
    """Metadata describing one restorable backup."""

    path: Path
    source: Path
    created_at: datetime
    kind: str


@dataclass(frozen=True, slots=True)
class BackupRetention:
    """Limit successful backups by count per source and optionally by age."""

    keep_last: int | None = None
    max_age: timedelta | None = None

    def __post_init__(self) -> None:
        if self.keep_last is not None and (type(self.keep_last) is not int or self.keep_last < 1):
            raise ValueError("keep_last must be a positive integer")
        if self.max_age is not None and self.max_age <= timedelta(0):
            raise ValueError("max_age must be positive")


class BackupManager:
    """Create, enumerate, and restore timestamped backups."""

    def __init__(
        self,
        paths: PathManager,
        file_manager: FileManager | None = None,
        *,
        retention: BackupRetention | None = None,
    ) -> None:
        self.paths = paths
        self.files = file_manager or FileManager()
        self.retention = retention

    def create_backup(self, source: str | Path, *, label: str | None = None) -> BackupRecord:
        """Create a self-describing backup without dereferencing links."""

        source_path = Path(source)
        root = self.paths.backups_dir
        created_at = datetime.now(UTC)
        timestamp = created_at.strftime("%Y%m%dT%H%M%S.%fZ")
        safe_label = _SAFE_LABEL.sub("-", label or source_path.name).strip("-.") or "backup"
        backup_name = f"{timestamp}-{safe_label}-{uuid4().hex[:8]}"
        final_path = root / backup_name
        staging_path = root / f".{backup_name}.tmp"

        try:
            kind = self._kind(source_path)
            if kind == "directory" and root.resolve().is_relative_to(source_path.resolve()):
                raise BackupError(
                    f"Backup destination is inside the source directory: {source_path}"
                )
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with self.files._locked_destination(root / "index"):
                staging_path.mkdir(mode=0o700)
                try:
                    payload = staging_path / "payload"
                    self._copy_path(source_path, payload)
                    if self._kind(payload) != kind:
                        raise BackupError(f"Backup source changed type: {source_path}")
                    self.files.write_json(
                        staging_path / "metadata.json",
                        {
                            "schema_version": 1,
                            "source": str(source_path.absolute()),
                            "created_at": created_at.isoformat(),
                            "kind": kind,
                            "sha256": self._checksum(payload),
                        },
                        mode=0o600,
                    )
                    os.replace(staging_path, final_path)
                finally:
                    self.files._cleanup(staging_path)
                if self.retention is not None:
                    self._prune_after_backup(final_path)
        except (OSError, DrarchyError) as error:
            raise BackupError(f"Could not back up {source_path}: {error}") from error

        LOGGER.info("Created backup %s from %s", final_path, source_path)
        return BackupRecord(final_path, source_path.absolute(), created_at, kind)

    def list_backups(self) -> list[BackupRecord]:
        """Return valid backups ordered from newest to oldest."""

        root = self.paths.backups_dir
        records: list[BackupRecord] = []
        try:
            candidates = list(root.iterdir())
        except FileNotFoundError:
            return []
        except OSError as error:
            raise BackupError(f"Could not list backups in {root}: {error}") from error
        for candidate in candidates:
            if candidate.name.startswith(".") or not candidate.is_dir() or candidate.is_symlink():
                continue
            try:
                records.append(self._read_record(candidate))
            except BackupError as error:
                LOGGER.warning("Ignoring invalid backup %s: %s", candidate, error)
        return sorted(records, key=lambda record: record.created_at, reverse=True)

    def prune_backups(self) -> list[Path]:
        """Apply the configured retention policy and return deleted backup paths."""
        if self.retention is None:
            return []
        root = self.paths.backups_dir
        if not root.exists():
            return []
        try:
            with self.files._locked_destination(root / "index"):
                return self._prune(self.retention)
        except (OSError, DrarchyError) as error:
            raise BackupError(f"Could not prune backups: {error}") from error

    def _prune_after_backup(self, keep: Path) -> None:
        if self.retention is not None:
            try:
                self._prune(self.retention, keep=keep)
            except (OSError, DrarchyError) as error:
                LOGGER.warning("Backup created but retention cleanup failed: %s", error)

    def _prune(self, retention: BackupRetention, *, keep: Path | None = None) -> list[Path]:
        now = datetime.now(UTC)
        counts: dict[Path, int] = {}
        deleted: list[Path] = []
        for record in self.list_backups():
            count = counts.get(record.source, 0) + 1
            counts[record.source] = count
            too_many = retention.keep_last is not None and count > retention.keep_last
            too_old = retention.max_age is not None and now - record.created_at > retention.max_age
            if record.path != keep and (too_many or too_old):
                shutil.rmtree(record.path)
                deleted.append(record.path)
        return deleted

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

        backup_path = backup.path if isinstance(backup, BackupRecord) else Path(backup)
        record = self._read_record(backup_path, verify_payload=False)
        destination_path = Path(destination) if destination is not None else record.source
        try:
            target = self._check_restore_destination(destination_path, backup_path)
            # Lock destinations before the backup index, as settings saves do.
            with (
                self.files._locked_destination(target, allow_leaf_symlink=True) as locked,
                self.files._locked_destination(self.paths.backups_dir / "index"),
            ):
                self._recover_locked(locked)
                current = self._read_record(backup_path)
                if destination is None and current.source != record.source:
                    raise BackupError("Backup metadata changed during restore")
                self._restore_locked(current.path / "payload", locked, overwrite)
        except BackupError:
            raise
        except (OSError, DrarchyError) as error:
            raise BackupError(
                f"Could not restore {backup_path} to {destination_path}: {error}"
            ) from error

        LOGGER.info("Restored backup %s to %s", record.path, destination_path)
        return destination_path

    def recover_restore(self, destination: str | Path) -> bool:
        """Recover the previous target or clean up a completed interrupted restore."""
        try:
            target = self._check_restore_destination(Path(destination), self.paths.backups_dir)
            with self.files._locked_destination(target, allow_leaf_symlink=True) as locked:
                return self._recover_locked(locked)
        except (OSError, DrarchyError) as error:
            raise BackupError(f"Could not recover restore at {destination}: {error}") from error

    def _check_restore_destination(self, path: Path, backup: Path) -> Path:
        target = self.files._write_destination(path, False, True)
        for protected in (self.paths.backups_dir.resolve(), backup.resolve()):
            if target.is_relative_to(protected) or protected.is_relative_to(target):
                raise BackupError(f"Restore would overlap the backup directory: {target}")
        return target

    def _restore_locked(self, payload: Path, target: Path, overwrite: bool) -> None:
        exists = os.path.lexists(target)
        if exists and not overwrite:
            raise BackupError(f"Restore destination already exists: {target}")
        if exists:
            self._kind(target)
        journal = self._journal(target)
        journal.mkdir(mode=0o700)
        previous = journal / "previous"
        temporary = journal / "payload"
        try:
            (journal / "marker").write_text(_RESTORE_MARKER, encoding="utf-8")
            self._copy_path(payload, temporary)
            if self._checksum(temporary) != self._checksum(payload):
                raise BackupError("Backup payload changed while staging the restore")
            if exists:
                os.replace(target, previous)
                self.files._sync_directory(journal)
                self.files._sync_directory(target.parent)
            if temporary.is_dir() and not temporary.is_symlink():
                if os.path.lexists(target):
                    raise BackupError(f"Restore destination appeared during restore: {target}")
                os.rename(temporary, target)
            else:
                os.link(temporary, target, follow_symlinks=False)
        except (OSError, BackupError) as error:
            try:
                self._recover_locked(target)
            except (OSError, BackupError) as recovery_error:
                raise BackupError(f"Restore failed. Recovery data is in {journal}: {error}") from (
                    recovery_error
                )
            raise
        try:
            self.files._sync_directory(target.parent)
        except OSError as error:
            raise BackupCommitError(
                f"Restored {target}, but synchronization failed: {error}"
            ) from error
        self._cleanup_restore(journal)

    @staticmethod
    def _journal(target: Path) -> Path:
        return target.with_name(f".{target.name}.drarchy-restore")

    def _recover_locked(self, target: Path) -> bool:
        journal = self._journal(target)
        if not os.path.lexists(journal):
            return False
        if journal.is_symlink() or not journal.is_dir():
            raise BackupError(f"Invalid restore journal: {journal}")
        marker = journal / "marker"
        if marker.is_symlink() or not marker.is_file():
            if not any(journal.iterdir()):
                journal.rmdir()
                return True
            raise BackupError(f"Missing restore journal marker: {journal}")
        try:
            marker_text = marker.read_text(encoding="utf-8")
        except UnicodeError as error:
            raise BackupError(f"Invalid restore journal marker: {journal}") from error
        if marker_text != _RESTORE_MARKER:
            raise BackupError(f"Invalid restore journal marker: {journal}")
        previous = journal / "previous"
        if os.path.lexists(previous):
            staged = journal / "payload"
            if not os.path.lexists(target):
                os.replace(previous, target)
                self.files._sync_directory(target.parent)
            elif os.path.lexists(staged) and not os.path.samestat(staged.lstat(), target.lstat()):
                raise BackupError(
                    f"Restore destination changed externally. Previous data is in {previous}"
                )
        self._cleanup_restore(journal)
        if journal.exists():
            raise BackupError(f"Restore journal still needs cleanup: {journal}")
        return True

    @staticmethod
    def _cleanup_restore(journal: Path) -> None:
        try:
            # Keep the marker until all other entries have been removed.
            for entry in ("payload", "previous"):
                path = journal / entry
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
            (journal / "marker").unlink(missing_ok=True)
            journal.rmdir()
        except OSError as error:
            LOGGER.warning("Could not clean up restore journal %s: %s", journal, error)

    def _read_record(self, path: Path, *, verify_payload: bool = True) -> BackupRecord:
        try:
            metadata_file = path / "metadata.json"
            if path.is_symlink() or metadata_file.is_symlink():
                raise ValueError("backup and metadata paths must not be symbolic links")
            metadata = self.files.read_json(metadata_file)
            if not isinstance(metadata, dict):
                raise ValueError("metadata must be a JSON object")
            version = metadata.get("schema_version")
            if type(version) is not int or version != 1:
                raise ValueError("unsupported metadata schema")
            kind = metadata["kind"]
            if not isinstance(kind, str) or kind not in _KINDS:
                raise ValueError(f"invalid backup kind {kind!r}")
            source = Path(metadata["source"])
            if not source.is_absolute() or "\0" in str(source):
                raise ValueError("source must be an absolute path")
            created_at = datetime.fromisoformat(metadata["created_at"])
            if created_at.tzinfo is None:
                raise ValueError("timestamp must include a time zone")
            checksum = metadata.get("sha256")
            if "sha256" in metadata and (
                not isinstance(checksum, str) or not re.fullmatch(r"[a-f0-9]{64}", checksum)
            ):
                raise ValueError("invalid payload checksum")
            if verify_payload:
                payload = path / "payload"
                if self._kind(payload) != kind:
                    raise ValueError("payload type does not match backup metadata")
                if checksum is not None and self._checksum(payload) != checksum:
                    raise ValueError("payload checksum does not match backup metadata")
            return BackupRecord(
                path=path,
                source=source,
                created_at=created_at.astimezone(UTC),
                kind=kind,
            )
        except (KeyError, TypeError, ValueError, OverflowError, OSError, DrarchyError) as error:
            raise BackupError(f"Invalid backup at {path}: {error}") from error

    @staticmethod
    def _kind(path: Path) -> str:
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            return "symlink"
        if stat.S_ISDIR(mode):
            return "directory"
        if stat.S_ISREG(mode):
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

    @classmethod
    def _checksum(cls, path: Path) -> str:
        """Hash a payload and its structure without dereferencing links."""
        kind = cls._kind(path)
        digest = hashlib.sha256(kind.encode("ascii"))
        if kind == "symlink":
            digest.update(os.fsencode(os.readlink(path)))
        elif kind == "file":
            with path.open("rb") as handle:
                hashlib.file_digest(handle, lambda: digest)
        else:
            for child in sorted(path.iterdir()):
                name = os.fsencode(child.name)
                digest.update(len(name).to_bytes(8, "big"))
                digest.update(name)
                digest.update(bytes.fromhex(cls._checksum(child)))
        return digest.hexdigest()
