"""Tests for controlled subprocess execution."""

from __future__ import annotations

import sys

import pytest

from drarchy_core.commands import CommandRunner
from drarchy_core.exceptions import CommandDecodeError, CommandExecutionError, CommandTimeoutError


def test_captures_stdout_stderr_and_exit_code() -> None:
    result = CommandRunner().run(
        [
            sys.executable,
            "-c",
            "import sys; print('out'); print('err', file=sys.stderr); raise SystemExit(3)",
        ]
    )

    assert result.returncode == 3
    assert result.stdout == "out\n"
    assert result.stderr == "err\n"
    assert result.succeeded is False


def test_check_raises_with_result() -> None:
    with pytest.raises(CommandExecutionError) as caught:
        CommandRunner().run([sys.executable, "-c", "raise SystemExit(4)"], check=True)

    assert caught.value.result.returncode == 4


def test_timeout_raises() -> None:
    with pytest.raises(CommandTimeoutError):
        CommandRunner().run([sys.executable, "-c", "import time; time.sleep(2)"], timeout=0.05)


def test_shell_string_is_rejected() -> None:
    with pytest.raises(ValueError, match="shell string"):
        CommandRunner().run("echo unsafe")


def test_empty_argument_after_program_is_valid() -> None:
    result = CommandRunner().run([sys.executable, "-c", "import sys; print(repr(sys.argv[1]))", ""])
    assert result.stdout == "''\n"


def test_output_decode_error_has_public_error_type() -> None:
    with pytest.raises(CommandDecodeError, match="decode"):
        CommandRunner().run([sys.executable, "-c", "import os; os.write(1, bytes([255]))"])


def test_arguments_are_not_logged_on_failure(caplog) -> None:
    caplog.set_level("DEBUG")
    secret = "sample-secret-for-test"
    with pytest.raises(CommandExecutionError) as caught:
        CommandRunner().run([sys.executable, "-c", "raise SystemExit(2)", secret], check=True)
    assert secret not in caplog.text
    assert secret not in str(caught.value)
    assert caught.value.result.args[-1] == secret
