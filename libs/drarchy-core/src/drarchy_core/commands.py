"""Controlled subprocess execution without implicit shells or privileges."""

from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from drarchy_core.exceptions import (
    CommandDecodeError,
    CommandError,
    CommandExecutionError,
    CommandTimeoutError,
)

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Captured result of a completed command."""

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    duration_seconds: float

    @property
    def succeeded(self) -> bool:
        """Return whether the command exited successfully."""

        return self.returncode == 0


class CommandRunner:
    """Run argument lists with output capture, timeouts, and logging."""

    def run(
        self,
        args: Sequence[str | os.PathLike[str]],
        *,
        timeout: float | None = None,
        cwd: str | Path | None = None,
        env: Mapping[str, str] | None = None,
        check: bool = False,
    ) -> CommandResult:
        """Execute a command directly, never through ``shell=True``."""

        if isinstance(args, (str, bytes)) or not args:
            raise ValueError("args must be a non-empty sequence, not a shell string")
        normalized = tuple(os.fspath(argument) for argument in args)
        if not normalized[0]:
            raise ValueError("the program name must not be empty")

        command_env = None
        if env is not None:
            command_env = os.environ.copy()
            command_env.update(env)

        LOGGER.debug("Starting subprocess")
        started = monotonic()
        try:
            completed = subprocess.run(
                normalized,
                cwd=cwd,
                env=command_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=timeout,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            LOGGER.warning("Subprocess timed out")
            raise CommandTimeoutError(normalized, timeout) from None
        except UnicodeDecodeError:
            raise CommandDecodeError("Could not decode subprocess output as UTF-8") from None
        except OSError as error:
            raise CommandError(f"Could not start subprocess (OS error {error.errno})") from None
        except ValueError:
            raise CommandError("Could not start subprocess with the supplied arguments") from None

        result = CommandResult(
            args=normalized,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            duration_seconds=monotonic() - started,
        )
        LOGGER.log(
            logging.DEBUG if result.succeeded else logging.WARNING,
            "Subprocess exited with status %d",
            result.returncode,
        )
        if check and not result.succeeded:
            raise CommandExecutionError(result)
        return result
