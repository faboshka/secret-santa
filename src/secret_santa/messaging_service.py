"""Messaging service interface."""

from enum import StrEnum, auto
from typing import Protocol

from attr import dataclass


class MessageStatus(StrEnum):
    """The status of a message, whichever messaging service it was handed to.

    Every messaging service maps the statuses of its own to these.

    Attributes:
        not_sent: The message was not handed to the messaging service, e.g. in a dry run.
        accepted: The messaging service accepted the message, and is yet to queue it.
        queued: The message is waiting to be sent / is being sent by the messaging service.
        sent: The messaging service sent the message, and is yet to know whether it was delivered.
        delivered: The message was delivered to the recipient.
        failed: The message was not, and will not be, delivered to the recipient.
        unknown: The messaging service reported a status which does not map to any of the others.

    """

    not_sent = auto()
    accepted = auto()
    queued = auto()
    sent = auto()
    delivered = auto()
    failed = auto()
    unknown = auto()


@dataclass(kw_only=True)
class MessageResponse:
    """Custom message response class to hold the response of the send message call.

    Attributes:
        status: The status of the send message call.

    """

    status: MessageStatus


class MessagingService(Protocol):
    """The interface every messaging service needs to implement to be used by the Secret Santa game."""

    def send_message(
        self,
        body: str,
        to: str,
        *,
        dry_run: bool,
    ) -> MessageResponse:
        """Send a text message with the string specified in the ``body`` to the recipient specified in ``to``.

        Args:
            body: The message to be sent to the recipient specified in the ``to`` parameter.
            to: The recipient of the message specified in the ``body`` parameter.
            dry_run: If True, the invocation would be a dry run, i.e. the service won't actually send the message.

        Returns:
            A message response instance as a response of the message sent (or not sent in case of a dry run).

        """
        ...
