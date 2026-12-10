import re
import sys
import traceback
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from importlib.metadata import entry_points
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from secret_santa.secret_santa_module import SecretSanta

if TYPE_CHECKING:
    from secret_santa.model.participant import Participant
    from tests.fakes import SentMessage

ANSI_STYLE = re.compile(r"\x1b\[[0-9;]*m")


class NetworkAccessError(RuntimeError):
    """Raised when a test tries to reach the network."""


@dataclass(frozen=True)
class CliResult:
    exit_code: int
    stdout: str
    stderr: str

    @property
    def output(self) -> str:
        return self.stdout + self.stderr


class RunCli(Protocol):
    def __call__(self, *args: str | Path) -> CliResult: ...


def load_console_script(name: str) -> Callable[[], object]:
    """Load what the installed ``name`` command runs, so the tests go through the same door as the user."""
    scripts = list(entry_points(group="console_scripts", name=name))
    if len(scripts) != 1:
        script_not_installed = f"Expected one installed '{name}' console script, found {len(scripts)}. Run `uv sync`."
        raise RuntimeError(script_not_installed)
    script: Callable[[], object] = scripts[0].load()
    return script


def exit_code_of(console_script: Callable[[], object]) -> int:
    """Call the console script and translate the outcome to an exit code the way the interpreter would."""
    try:
        outcome = console_script()
    except SystemExit as system_exit:
        outcome = system_exit.code
    except Exception:  # noqa: BLE001 - an uncaught exception ends the process with a traceback and exit code 1
        traceback.print_exc()
        return 1
    if outcome is None:
        return 0
    if isinstance(outcome, int):
        return outcome
    sys.stderr.write(f"{outcome}\n")
    return 1


def strip_styling(text: str) -> str:
    return ANSI_STYLE.sub("", text)


def assert_valid_draw(messages: Iterable[SentMessage], participants: Sequence[Participant]) -> None:
    """Assert the messages tell every participant, exactly once, to gift a different participant.

    Every participant must also be the one receiving a gift exactly once.
    """
    by_phone_number = {participant.phone_number: participant for participant in participants}
    givers: list[Participant] = []
    recipients: list[Participant] = []
    for message in messages:
        giver = by_phone_number[message.to]
        matching_recipients = [
            candidate
            for candidate in participants
            if SecretSanta.get_secret_santa_message(giver, candidate) == message.body
        ]
        assert len(matching_recipients) == 1, f"The message does not name exactly one participant: {message.body!r}"
        givers.append(giver)
        recipients.extend(matching_recipients)

    assert sorted(giver.phone_number for giver in givers) == sorted(by_phone_number), (
        "Every participant should be sent exactly one message."
    )
    assert sorted(recipient.phone_number for recipient in recipients) == sorted(by_phone_number), (
        "Every participant should receive a gift from exactly one participant."
    )
    assert all(giver != recipient for giver, recipient in zip(givers, recipients, strict=True)), (
        "No participant should be their own Secret Santa."
    )
