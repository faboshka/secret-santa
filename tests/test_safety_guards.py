"""The guards in ``conftest.py`` are what keeps the tests from sending real messages, so they are tested as well."""

import os
import socket
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

import pytest

from secret_santa.secret_santa_module import load_env
from secret_santa.twilio_messaging_service import TwilioMessagingService
from secret_santa.util import path
from tests.conftest import CREDENTIAL_VARIABLES
from tests.helpers import NetworkAccessError


@pytest.fixture(scope="module", autouse=True)
def _credentials_exported_by_the_developer() -> Iterator[None]:
    # In place before each test's own environment is set up, like credentials exported in the developer's shell
    with mock.patch.dict(os.environ, dict.fromkeys(CREDENTIAL_VARIABLES, "RealLookingValue")):
        yield


def test_network_access_is_blocked() -> None:
    with pytest.raises(NetworkAccessError):
        socket.create_connection(("192.0.2.1", 443), timeout=1)


@pytest.mark.usefixtures("twilio_credentials")
def test_unmocked_send_does_not_reach_twilio() -> None:
    twilio_messaging_service = TwilioMessagingService()
    with pytest.raises(NetworkAccessError):
        twilio_messaging_service.send_message("Hello there :)", "+0123456789", dry_run=False)


def test_exported_credentials_are_not_visible_to_tests() -> None:
    visible = [name for name in CREDENTIAL_VARIABLES if name in os.environ]
    assert not visible, f"The credentials exported in the environment should be hidden from the tests: {visible}"


def test_exported_credentials_are_not_used() -> None:
    with pytest.raises(SystemExit):
        load_env()


def test_working_directory_and_project_root_are_sandboxed(
    sandbox_directory: Path,
    project_root_directory: Path,
) -> None:
    assert Path.cwd().resolve() == sandbox_directory.resolve(), "The tests should run in a sandbox directory."
    assert path.get_project_root() == sandbox_directory, "The project root should point to the sandbox directory."
    assert sandbox_directory.resolve() != project_root_directory.resolve()
    assert not list(sandbox_directory.iterdir()), "The sandbox directory should start empty."
