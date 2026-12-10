"""Regression tests of the command line, run through the installed console script as a user would run it.

They only rely on the arguments passed, the exit code, the output and the messages handed to Twilio's API, for them to
keep guarding the behaviour whichever way the command line and what is behind it are built.
"""

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from secret_santa.const import ENCODING, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER
from secret_santa.secret_santa_module import SecretSanta
from tests.fakes import SentMessage
from tests.helpers import CliResult, RunCli, assert_valid_draw

if TYPE_CHECKING:
    from secret_santa.model.participant import Participant

RUN_OPTIONS = [
    "--participants-path",
    "--env-path",
    "--show-arrangement",
    "--hide-arrangement",
    "--logging-level",
    "--dry-run",
    "--no-dry-run",
]
LOGGING_LEVELS = ["critical", "error", "warning", "info", "debug"]
ARRANGEMENT_LINE = re.compile(r"(\S+) -> (\S+)\s*$")


@pytest.fixture
def run_game(run_cli: RunCli, test_participants_file_path: Path, test_env_file_path: Path) -> RunCli:
    """Run the game with the example participants and credentials, and whichever arguments are passed on top."""

    def run(*args: str | Path) -> CliResult:
        return run_cli(
            "run", "--participants-path", test_participants_file_path, "--env-path", test_env_file_path, *args
        )

    return run


def shown_arrangement(result: CliResult) -> list[tuple[str, str]]:
    matches = [ARRANGEMENT_LINE.search(line) for line in result.output.splitlines()]
    return [(match[1], match[2]) for match in matches if match]


def test_help_lists_run_command(run_cli: RunCli) -> None:
    result = run_cli("--help")

    assert result.exit_code == 0
    assert re.search(r"^\W*run\s", result.stdout, flags=re.MULTILINE), (
        f"The `run` command should be listed in the help:\n{result.stdout}"
    )


def test_no_arguments_shows_usage(run_cli: RunCli) -> None:
    result = run_cli()

    assert "Usage" in result.output, f"The usage should be shown when no arguments are passed:\n{result.output}"


def test_unknown_command_fails(run_cli: RunCli) -> None:
    result = run_cli("not-a-command")

    assert result.exit_code != 0


def test_run_help_lists_options(run_cli: RunCli) -> None:
    result = run_cli("run", "--help")

    assert result.exit_code == 0
    missing_options = [option for option in RUN_OPTIONS if option not in result.stdout]
    assert not missing_options, f"The options {missing_options} are missing from the help:\n{result.stdout}"


def test_run_sends_each_participant_a_message(
    run_game: RunCli,
    twilio_outbox: list[SentMessage],
    participants_in_participants_file: list[Participant],
) -> None:
    result = run_game()

    assert result.exit_code == 0, result.output
    assert_valid_draw(twilio_outbox, participants_in_participants_file)


def test_run_sends_messages_as_secret_santa(run_game: RunCli, twilio_outbox: list[SentMessage]) -> None:
    result = run_game()

    assert result.exit_code == 0, result.output
    assert {message.sender for message in twilio_outbox} == {"SecretSanta"}, (
        "The messages should be sent with 'SecretSanta' as the sender ID."
    )


def test_run_with_no_dry_run_sends_messages(
    run_game: RunCli,
    twilio_outbox: list[SentMessage],
    participants_in_participants_file: list[Participant],
) -> None:
    result = run_game("--no-dry-run")

    assert result.exit_code == 0, result.output
    assert_valid_draw(twilio_outbox, participants_in_participants_file)


@pytest.mark.usefixtures("twilio_credentials")
def test_run_with_credentials_from_environment(
    run_cli: RunCli,
    twilio_outbox: list[SentMessage],
    test_participants_file_path: Path,
    participants_in_participants_file: list[Participant],
) -> None:
    result = run_cli("run", "--participants-path", test_participants_file_path)

    assert result.exit_code == 0, result.output
    assert_valid_draw(twilio_outbox, participants_in_participants_file)


def test_run_without_credentials_fails(
    run_cli: RunCli,
    twilio_outbox: list[SentMessage],
    test_participants_file_path: Path,
) -> None:
    result = run_cli("run", "--participants-path", test_participants_file_path)

    assert result.exit_code != 0
    for name in (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER):
        assert name in result.stderr, f"The error should name the {name} environment variable:\n{result.stderr}"
    assert twilio_outbox == [], "No message should be sent without credentials."


def test_run_without_participants_path_fails(
    run_cli: RunCli,
    twilio_outbox: list[SentMessage],
    test_env_file_path: Path,
) -> None:
    result = run_cli("run", "--env-path", test_env_file_path)

    assert result.exit_code != 0
    assert "--participants-path" in result.stderr, f"The error should name the missing option:\n{result.stderr}"
    assert twilio_outbox == [], "No message should be sent without participants."


@pytest.mark.parametrize(
    "participants_file_content",
    [
        pytest.param(None, id="missing file"),
        pytest.param("not a JSON", id="invalid JSON"),
        pytest.param(
            json.dumps(
                [
                    {"full_name": "John Doe", "phone_number": "+1234567890"},
                    {"full_name": "Jane Doe", "phone_number": "+0987654321"},
                ],
            ),
            id="too few participants",
        ),
    ],
)
def test_run_with_unusable_participants_file_fails(
    run_cli: RunCli,
    twilio_outbox: list[SentMessage],
    test_env_file_path: Path,
    sandbox_directory: Path,
    participants_file_content: str | None,
) -> None:
    participants_file_path = sandbox_directory / "unusable_participants.json"
    if participants_file_content is not None:
        participants_file_path.write_text(participants_file_content, encoding=ENCODING)

    result = run_cli("run", "--participants-path", participants_file_path, "--env-path", test_env_file_path)

    assert result.exit_code != 0
    assert twilio_outbox == [], "No message should be sent with an unusable participants file."


def test_dry_run_sends_nothing(run_game: RunCli, twilio_outbox: list[SentMessage]) -> None:
    result = run_game("--dry-run")

    assert result.exit_code == 0, result.output
    assert twilio_outbox == [], "No message should be sent in a dry run."


@pytest.mark.parametrize("arguments", [[], ["--hide-arrangement"]], ids=["by default", "--hide-arrangement"])
def test_arrangement_is_hidden(run_game: RunCli, twilio_outbox: list[SentMessage], arguments: list[str]) -> None:
    result = run_game(*arguments)

    assert result.exit_code == 0, result.output
    assert twilio_outbox, "The messages should be sent for the arrangement to be worth hiding."
    assert shown_arrangement(result) == [], f"The arrangement should not be shown:\n{result.output}"


def test_show_arrangement_shows_what_is_sent(
    run_game: RunCli,
    twilio_outbox: list[SentMessage],
    participants_in_participants_file: list[Participant],
) -> None:
    result = run_game("--show-arrangement")

    assert result.exit_code == 0, result.output
    participant_by_name = {
        SecretSanta.get_participant_message_name(participant): participant
        for participant in participants_in_participants_file
    }
    expected_messages = [
        SentMessage(
            to=participant_by_name[giver].phone_number,
            body=SecretSanta.get_secret_santa_message(participant_by_name[giver], participant_by_name[recipient]),
        )
        for giver, recipient in shown_arrangement(result)
    ]
    sent_messages = [SentMessage(to=message.to, body=message.body) for message in twilio_outbox]
    assert expected_messages == sent_messages, f"The arrangement shown should be the one sent:\n{result.output}"
    assert_valid_draw(twilio_outbox, participants_in_participants_file)


def test_show_arrangement_in_dry_run_sends_nothing(
    run_game: RunCli,
    twilio_outbox: list[SentMessage],
    participants_in_participants_file: list[Participant],
) -> None:
    result = run_game("--dry-run", "--show-arrangement")

    assert result.exit_code == 0, result.output
    assert len(shown_arrangement(result)) == len(participants_in_participants_file), (
        f"The whole arrangement should be shown:\n{result.output}"
    )
    assert twilio_outbox == [], "No message should be sent in a dry run."


@pytest.mark.parametrize("logging_level", [*LOGGING_LEVELS, *(level.upper() for level in LOGGING_LEVELS)])
def test_run_accepts_logging_level(run_game: RunCli, logging_level: str) -> None:
    result = run_game("--dry-run", "--logging-level", logging_level)

    assert result.exit_code == 0, result.output


def test_run_with_unknown_logging_level_fails(run_game: RunCli, twilio_outbox: list[SentMessage]) -> None:
    result = run_game("--logging-level", "not-a-level")

    assert result.exit_code != 0
    assert "--logging-level" in result.stderr, f"The error should name the invalid option:\n{result.stderr}"
    assert twilio_outbox == [], "No message should be sent with an invalid option."
