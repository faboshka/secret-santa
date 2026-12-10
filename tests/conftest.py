import logging
import os
import socket
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn
from unittest import mock

import pytest
from _pytest.fixtures import FixtureRequest

from secret_santa.const import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER
from secret_santa.model.participant import Participant
from tests.fakes import FakeMessagingService, SentMessage
from tests.helpers import CliResult, NetworkAccessError, RunCli, exit_code_of, load_console_script, strip_styling

CONSOLE_SCRIPT = "secret_santa"
CREDENTIAL_VARIABLES = (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER)


# Safety guards: no test may reach the network, the developer's credentials or the developer's own files.


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_args: object, **_kwargs: object) -> NoReturn:
        network_blocked = "Tests must not use the network. Use a fake messaging service or the 'twilio_outbox' fixture."
        raise NetworkAccessError(network_blocked)

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


@pytest.fixture(autouse=True)
def _isolated_environment() -> Iterator[None]:
    # Loading a .env file writes straight to os.environ, so the whole environment is put back after each test.
    with mock.patch.dict(os.environ):
        for name in CREDENTIAL_VARIABLES:
            os.environ.pop(name, None)
        yield


@pytest.fixture(autouse=True)
def sandbox_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty directory standing in for both the working directory and the project root.

    The real ones may hold the developer's own ``.env`` and ``participants.json``, which the code looks for by default.
    """
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("secret_santa.util.path.get_project_root", lambda: tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def _isolated_logging() -> Iterator[None]:
    # The code adds a handler on every logger retrieval and sets the level on the root logger, both of which would
    # otherwise pile up from one test to the next. The root logger's handlers are left alone as pytest owns them.
    def loggers() -> list[logging.Logger]:
        return [logger for logger in logging.root.manager.loggerDict.values() if isinstance(logger, logging.Logger)]

    root_level = logging.root.level
    before = {logger: (logger.level, list(logger.handlers)) for logger in loggers()}
    yield
    logging.root.setLevel(root_level)
    for logger in loggers():
        level, handlers = before.get(logger, (logging.NOTSET, []))
        logger.setLevel(level)
        logger.handlers[:] = handlers


# Directories and data files.


@pytest.fixture(autouse=True)
def tests_directory() -> Path:
    return Path(__file__).parent


@pytest.fixture(autouse=True)
def project_root_directory() -> Path:
    return Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def test_root_directory(request: FixtureRequest) -> Path:
    return Path(request.config.rootdir)  # type: ignore[attr-defined]


@pytest.fixture
def test_env_file_path(tests_directory: Path) -> Path:
    return tests_directory / "data" / "example.env"


@pytest.fixture
def test_participants_file_path(tests_directory: Path) -> Path:
    return tests_directory / "data" / "participants_example.json"


@pytest.fixture
def participant_john_johnny_doe() -> Participant:
    return Participant(full_name="John Doe", phone_number="+1234567890", nickname="Johnny")


@pytest.fixture
def participant_jane_doe() -> Participant:
    return Participant(full_name="Jane Doe", phone_number="+0987654321")


@pytest.fixture
def participant_richard_rich_roe() -> Participant:
    return Participant(full_name="Richard Roe", phone_number="+1234509876", nickname="Rich")


@pytest.fixture
def participants_in_participants_file(
    participant_john_johnny_doe: Participant,
    participant_jane_doe: Participant,
    participant_richard_rich_roe: Participant,
) -> list[Participant]:
    return [
        participant_john_johnny_doe,
        participant_jane_doe,
        participant_richard_rich_roe,
    ]


# Messaging stand-ins.


@pytest.fixture
def twilio_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TWILIO_ACCOUNT_SID, "DummyTwilioAccountSIDValue")
    monkeypatch.setenv(TWILIO_AUTH_TOKEN, "DummyTwilioAuthToken")
    monkeypatch.setenv(TWILIO_NUMBER, "+1234567890")


@pytest.fixture
def fake_messaging_service() -> FakeMessagingService:
    return FakeMessagingService()


@pytest.fixture
def twilio_outbox(monkeypatch: pytest.MonkeyPatch) -> list[SentMessage]:
    """The messages handed to Twilio's API, which records them here instead of sending them."""
    outbox: list[SentMessage] = []

    def create(_self: object, *, to: str, from_: str, body: str) -> SimpleNamespace:
        outbox.append(SentMessage(to=to, body=body, sender=from_))
        return SimpleNamespace(status="queued")

    monkeypatch.setattr("twilio.rest.api.v2010.account.message.MessageList.create", create)
    return outbox


# The command line.


@pytest.fixture
def run_cli(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> RunCli:
    """Run the installed console script in this process, with the arguments passed, as a user would.

    Nothing here depends on the framework the command line is built with.
    """
    console_script = load_console_script(CONSOLE_SCRIPT)
    # A wide terminal, for the output not to be wrapped, and no colors. The terminal must not be declared a dumb one:
    # where a terminal is assumed, as on GitHub Actions, the width of a dumb one is fixed at 80 columns.
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("TERM", raising=False)
    # The startup delay is not worth waiting for
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)

    def run(*args: str | Path) -> CliResult:
        monkeypatch.setattr(sys, "argv", [CONSOLE_SCRIPT, *(str(arg) for arg in args)])
        capsys.readouterr()
        exit_code = exit_code_of(console_script)
        captured = capsys.readouterr()
        return CliResult(exit_code=exit_code, stdout=strip_styling(captured.out), stderr=strip_styling(captured.err))

    return run
