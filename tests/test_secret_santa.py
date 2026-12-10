import itertools
import logging
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from _pytest.monkeypatch import MonkeyPatch
from pytest_lazy_fixtures import lf
from pytest_mock import MockerFixture

from secret_santa import __version__
from secret_santa.const import TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER
from secret_santa.model.participant import Participant
from secret_santa.secret_santa_module import SecretSanta, load_env
from secret_santa.util import misc
from tests.helpers import assert_valid_draw

if TYPE_CHECKING:
    from tests.fakes import FakeMessagingService


@pytest.fixture
def invalid_test_env_file(tests_directory: Path) -> Path:
    return tests_directory / "data" / "invalid_example.env"


@pytest.fixture
def participant_john_jd_doe() -> Participant:
    return Participant(full_name="John Doe", phone_number="+1234567890", nickname="J.D.")


@pytest.fixture
def participant_howard() -> Participant:
    return Participant(full_name="Howard", phone_number="+1234509876")


@pytest.fixture
def default_secret_santa_instance(
    test_participants_file_path: Path,
    fake_messaging_service: FakeMessagingService,
) -> SecretSanta:
    return SecretSanta(
        participants_json_path=test_participants_file_path,
        dry_run=False,
        messaging_client=fake_messaging_service,
    )


def test_version() -> None:
    assert __version__ == "0.1.0"


def test_load_env_with_env_file(monkeypatch: MonkeyPatch, test_env_file_path: Path) -> None:
    load_env(test_env_file_path)
    assert os.getenv(TWILIO_ACCOUNT_SID) == "DummyTwilioAccountSIDValue", (
        f"The environment variable {TWILIO_ACCOUNT_SID} value loaded does not match the expected value."
    )
    assert os.getenv(TWILIO_AUTH_TOKEN) == "DummyTwilioAuthToken", (
        f"The environment variable {TWILIO_AUTH_TOKEN} value loaded does not match the expected value."
    )
    assert os.getenv(TWILIO_NUMBER) == "+1234567890", (
        f"The environment variable {TWILIO_NUMBER} value loaded does not match the expected value."
    )
    monkeypatch.delenv(TWILIO_ACCOUNT_SID, raising=False)
    monkeypatch.delenv(TWILIO_AUTH_TOKEN, raising=False)
    monkeypatch.delenv(TWILIO_NUMBER, raising=False)


def test_load_invalid_env_file(invalid_test_env_file: Path) -> None:
    with pytest.raises(SystemExit) as exception_info:
        load_env(invalid_test_env_file)
    assert (
        "One or more of the environment variables needed "
        "(['TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'TWILIO_NUMBER']) has not been passed."
        in str(exception_info.value)
    ), "The exception raised does not match the exception expected."


@pytest.mark.parametrize(
    ("override_system", "system_values", "expected"),
    [
        (
            True,
            [
                (TWILIO_ACCOUNT_SID, "DummyValue"),
                (TWILIO_AUTH_TOKEN, "DummyToken"),
                (TWILIO_NUMBER, "+0987654321"),
            ],
            [
                (TWILIO_ACCOUNT_SID, "DummyTwilioAccountSIDValue"),
                (TWILIO_AUTH_TOKEN, "DummyTwilioAuthToken"),
                (TWILIO_NUMBER, "+1234567890"),
            ],
        ),
        (
            False,
            [
                (TWILIO_ACCOUNT_SID, "DummyValue"),
                (TWILIO_AUTH_TOKEN, "DummyToken"),
                (TWILIO_NUMBER, "+0987654321"),
            ],
            [
                (TWILIO_ACCOUNT_SID, "DummyValue"),
                (TWILIO_AUTH_TOKEN, "DummyToken"),
                (TWILIO_NUMBER, "+0987654321"),
            ],
        ),
    ],
)
def test_env_file_value_override_existing(
    monkeypatch: MonkeyPatch,
    test_env_file_path: Path,
    override_system: bool,
    system_values: list[tuple[str, str]],
    expected: list[tuple[str, str]],
) -> None:
    for env_key, env_value in system_values:
        monkeypatch.setenv(env_key, env_value)
    load_env(dotenv_path=test_env_file_path, override_system=override_system)
    for expected_env_key, expected_env_value in expected:
        assert os.getenv(expected_env_key) == expected_env_value, (
            f"The environment variable {expected_env_key} value loaded does not match the expected value."
        )


def test_load_env_without_env_file_no_env() -> None:
    with pytest.raises(SystemExit) as exception_info:
        load_env()
    assert (
        "One or more of the environment variables needed "
        "(['TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'TWILIO_NUMBER']) has not been passed."
        in str(exception_info.value)
    ), "The exception raised does not match the exception expected."


@pytest.mark.usefixtures("twilio_credentials")
def test_load_env_without_env_file_with_predefined_env() -> None:
    load_env()
    assert os.getenv(TWILIO_ACCOUNT_SID) == "DummyTwilioAccountSIDValue"
    assert os.getenv(TWILIO_AUTH_TOKEN) == "DummyTwilioAuthToken"
    assert os.getenv(TWILIO_NUMBER) == "+1234567890"


def test_load_env_reads_env_file_at_project_root(test_env_file_path: Path, sandbox_directory: Path) -> None:
    shutil.copyfile(test_env_file_path, sandbox_directory / ".env")
    load_env()
    assert os.getenv(TWILIO_ACCOUNT_SID) == "DummyTwilioAccountSIDValue"
    assert os.getenv(TWILIO_AUTH_TOKEN) == "DummyTwilioAuthToken"
    assert os.getenv(TWILIO_NUMBER) == "+1234567890"


@pytest.mark.parametrize(
    ("dry_run", "show_arrangement"),
    itertools.product([False, True], [False, True]),
)
def test_init(
    mocker: MockerFixture,
    test_participants_file_path: Path,
    fake_messaging_service: FakeMessagingService,
    dry_run: bool,
    show_arrangement: bool,
) -> None:
    mocker.patch(
        "secret_santa.secret_santa_module.SecretSanta.load_participants",
        return_value=mocker.MagicMock(),
    )

    secret_santa_obj = SecretSanta(
        participants_json_path=test_participants_file_path,
        show_arrangement=show_arrangement,
        dry_run=dry_run,
        messaging_client=fake_messaging_service,
    )

    assert secret_santa_obj.logger.name == "SecretSanta", "The logger was not initialized with the proper name."
    assert secret_santa_obj.dry_run == dry_run, (
        'The value initialized in the object for "dry_run" does not match the expected value.'
    )
    assert secret_santa_obj.show_arrangement == show_arrangement, (
        'The value initialized in the object for "show_arrangement" does not match the expected value.'
    )
    assert secret_santa_obj.messaging_client is fake_messaging_service, (
        "The messaging client passed was not the one initialized in the object."
    )


def test_init_defaults(
    test_participants_file_path: Path,
    sandbox_directory: Path,
    fake_messaging_service: FakeMessagingService,
    participants_in_participants_file: list[Participant],
) -> None:
    shutil.copyfile(test_participants_file_path, sandbox_directory / "participants.json")

    secret_santa_obj = SecretSanta(dry_run=True, messaging_client=fake_messaging_service)

    assert secret_santa_obj.participants == participants_in_participants_file, (
        "The participants should be loaded from the participants file at the project root by default."
    )
    assert secret_santa_obj.show_arrangement is False, (
        "The default value for show_arrangement does not match the expected value."
    )


def test_load_participants(
    default_secret_santa_instance: SecretSanta,
    test_participants_file_path: Path,
    participants_in_participants_file: list[Participant],
) -> None:
    loaded_participants = default_secret_santa_instance.load_participants(test_participants_file_path)

    assert loaded_participants == participants_in_participants_file, (
        "The list of participants loaded does not match the expected list of participants."
    )


@pytest.mark.parametrize(
    ("participant", "expected_message_name"),
    [
        (lf("participant_john_jd_doe"), "J.D."),
        (lf("participant_jane_doe"), "Jane"),
        (lf("participant_richard_rich_roe"), "Rich"),
        (lf("participant_howard"), "Howard"),
    ],
)
def test_get_participant_message_name(
    default_secret_santa_instance: SecretSanta,
    participant: Participant,
    expected_message_name: str,
) -> None:
    message_name = default_secret_santa_instance.get_participant_message_name(participant)

    assert message_name == expected_message_name, "The message name returned does not match the expected message name."


@pytest.mark.parametrize("execution_number", range(9))
def test_participants_derangement(
    execution_number: int,  # noqa: ARG001
    default_secret_santa_instance: SecretSanta,
) -> None:
    participants_derangement = default_secret_santa_instance.get_participants_derangement()
    assert misc.is_derangement(
        default_secret_santa_instance.participants,
        participants_derangement,
    ), "The output of `get_participants_derangement` is not a derangement as expected."


@pytest.mark.parametrize(
    ("participant", "recipient", "expected_message"),
    [
        (
            lf("participant_john_jd_doe"),
            lf("participant_jane_doe"),
            "Hello J.D.,\nYou'll be Jane's Secret Santa!",
        ),
        (
            lf("participant_howard"),
            lf("participant_richard_rich_roe"),
            "Hello Howard,\nYou'll be Rich's Secret Santa!",
        ),
    ],
)
def test_secret_santa_message(
    default_secret_santa_instance: SecretSanta,
    participant: Participant,
    recipient: Participant,
    expected_message: str,
) -> None:
    message = default_secret_santa_instance.get_secret_santa_message(participant, recipient)
    assert message == expected_message, 'The "Secret Santa" message generated does not match the expected message.'


def test_run(
    default_secret_santa_instance: SecretSanta,
    fake_messaging_service: FakeMessagingService,
) -> None:
    assert default_secret_santa_instance.run() == 0

    assert_valid_draw(fake_messaging_service.sent, default_secret_santa_instance.participants)


def test_dry_run_sends_nothing(
    test_participants_file_path: Path,
    fake_messaging_service: FakeMessagingService,
) -> None:
    secret_santa_obj = SecretSanta(
        participants_json_path=test_participants_file_path,
        dry_run=True,
        messaging_client=fake_messaging_service,
    )

    assert secret_santa_obj.run() == 0

    assert fake_messaging_service.sent == [], "No message should be sent in a dry run."


@pytest.mark.parametrize("show_arrangement", [False, True])
def test_arrangement_is_only_logged_when_asked_for(
    caplog: pytest.LogCaptureFixture,
    test_participants_file_path: Path,
    fake_messaging_service: FakeMessagingService,
    show_arrangement: bool,
) -> None:
    caplog.set_level(logging.INFO)
    secret_santa_obj = SecretSanta(
        participants_json_path=test_participants_file_path,
        show_arrangement=show_arrangement,
        dry_run=True,
        messaging_client=fake_messaging_service,
    )

    secret_santa_obj.run()

    arrangement = [record.getMessage() for record in caplog.records if " -> " in record.getMessage()]
    assert len(arrangement) == (len(secret_santa_obj.participants) if show_arrangement else 0), (
        f"The arrangement should{'' if show_arrangement else ' not'} be logged: {arrangement}"
    )
