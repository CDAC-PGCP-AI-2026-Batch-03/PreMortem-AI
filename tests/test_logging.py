"""Tests for centralized application logging."""

import logging
import os
import subprocess
import sys

import pytest

from app.core.logging import get_logger


def run_logging_script(script: str, log_level: str) -> str:
    """Execute logging in an isolated Python process."""

    environment = os.environ.copy()

    for key in list(environment):
        if key.lower() == "log_level":
            environment.pop(key)

    environment["LOG_LEVEL"] = log_level

    result = subprocess.run(
        [sys.executable, "-c", script],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )

    return result.stdout


def test_get_logger_returns_named_logger():
    """Verify that a named logger is returned."""

    logger = get_logger("premortem.test")

    assert isinstance(logger, logging.Logger)
    assert logger.name == "premortem.test"


def test_get_logger_reuses_existing_logger():
    """Verify repeated calls return the same named logger."""

    first = get_logger("premortem.test")
    second = get_logger("premortem.test")

    assert first is second


@pytest.mark.parametrize(
    ("log_level", "expected_messages", "hidden_messages"),
    [
        ("DEBUG", ["debug-test", "info-test", "error-test"], []),
        ("INFO", ["info-test", "error-test"], ["debug-test"]),
        ("ERROR", ["error-test"], ["debug-test", "info-test"]),
    ],
)
def test_logging_level_filtering(
    log_level,
    expected_messages,
    hidden_messages,
):
    """Verify messages are filtered by the configured severity."""

    script = """
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger("premortem.test")

logger.debug("debug-test")
logger.info("info-test")
logger.error("error-test")
"""

    output = run_logging_script(script, log_level)

    for message in expected_messages:
        assert message in output

    for message in hidden_messages:
        assert message not in output


def test_logging_format():
    """Verify that logs contain severity, module and message."""

    script = """
from app.core.logging import configure_logging, get_logger

configure_logging()
logger = get_logger("premortem.test")
logger.info("format-test")
"""

    output = run_logging_script(script, "INFO")

    assert "INFO" in output
    assert "premortem.test" in output
    assert "format-test" in output
    assert " | " in output


def test_logging_does_not_duplicate_messages():
    """Verify repeated configuration does not duplicate logs."""

    script = """
from app.core.logging import configure_logging, get_logger

configure_logging()
configure_logging()

logger = get_logger("premortem.test")
logger.info("unique-message")
"""

    output = run_logging_script(script, "INFO")

    assert output.count("unique-message") == 1


def test_uvicorn_logging_does_not_duplicate_messages():
    """Verify Uvicorn loggers do not duplicate messages."""

    script = """
from app.core.logging import configure_logging, get_logger

configure_logging()

logger = get_logger("uvicorn.error")
logger.error("uvicorn-test-message")
"""

    output = run_logging_script(script, "INFO")

    assert output.count("uvicorn-test-message") == 1
