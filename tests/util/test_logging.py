import logging as python_logging

import pytest

from secret_santa.util import logging
from secret_santa.util.logging import LoggingLevel


@pytest.mark.parametrize("logger_name", [None, "SecretSanta", "TwilioMessagingService"])
def test_get_logger(logger_name: str) -> None:
    logger = logging.get_logger(name=logger_name)
    assert logger.name == ("root" if logger_name is None else logger_name), (
        "The name of the logger provided does not match the expected logger name."
    )


def test_get_logger_attaches_handlers_passed() -> None:
    handler = python_logging.NullHandler()
    logger = logging.get_logger(name="HandlersPassed", handlers=[handler], add_common_handler=False)
    assert logger.handlers == [handler], "Only the handlers passed should be attached to the logger."


@pytest.mark.parametrize(
    ("logging_level", "expected_number"),
    [
        (LoggingLevel.critical, python_logging.CRITICAL),
        (LoggingLevel.error, python_logging.ERROR),
        (LoggingLevel.warning, python_logging.WARNING),
        (LoggingLevel.info, python_logging.INFO),
        (LoggingLevel.debug, python_logging.DEBUG),
    ],
)
def test_logging_level_to_number(logging_level: LoggingLevel, expected_number: int) -> None:
    assert logging.logging_level_to_number(logging_level) == expected_number, (
        "The logging level was not converted to the expected number."
    )
