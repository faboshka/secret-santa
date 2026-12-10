from dataclasses import dataclass

from secret_santa.messaging_service import MessageResponse, MessageStatus


@dataclass(frozen=True)
class SentMessage:
    to: str
    body: str
    sender: str | None = None


class FakeMessagingService:
    """A messaging service which keeps the messages in memory instead of sending them."""

    def __init__(self) -> None:
        self.sent: list[SentMessage] = []
        self.dry_runs: list[SentMessage] = []

    def send_message(self, body: str, to: str, *, dry_run: bool) -> MessageResponse:
        message = SentMessage(to=to, body=body)
        if dry_run:
            self.dry_runs.append(message)
            return MessageResponse(status=MessageStatus.not_sent)
        self.sent.append(message)
        return MessageResponse(status=MessageStatus.queued)
