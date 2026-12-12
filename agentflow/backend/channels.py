"""Channel adapter interface and honest connection-status adapters for external channels."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class InboundMessagePayload:
    """Normalized inbound message envelope produced by a channel adapter."""

    channel: str
    sender_identifier: str
    sender_name: str
    content: str
    external_message_id: str | None = None


@dataclass(frozen=True, slots=True)
class OutboundDeliveryResult:
    """Result of attempting to deliver an outbound reply via a channel adapter."""

    ok: bool
    channel: str
    status: str
    error: str | None = None


class ChannelAdapter(ABC):
    """Abstract contract for customer communication channel integrations."""

    channel_key: str
    display_name: str
    description: str

    @abstractmethod
    def status(self) -> str:
        """Return human-readable connection status (e.g., 'Not connected')."""

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True only when real external transport credentials are active."""

    @abstractmethod
    def status_detail(self) -> str:
        """Explain why the channel is or is not connected."""

    @abstractmethod
    def send_message(
        self,
        *,
        recipient: str,
        content: str,
        conversation_id: str,
    ) -> OutboundDeliveryResult:
        """Attempt outbound delivery through this channel."""

    @abstractmethod
    def normalize_inbound(self, raw_payload: Mapping[str, Any]) -> InboundMessagePayload:
        """Normalize a raw inbound channel payload into a standard envelope."""


class WhatsAppAdapter(ChannelAdapter):
    """WhatsApp Business Cloud API adapter (currently not connected)."""

    channel_key = "whatsapp"
    display_name = "WhatsApp"
    description = "WhatsApp Business Cloud API webhook and outbound messaging."

    def status(self) -> str:
        return "Not connected"

    def is_connected(self) -> bool:
        return False

    def status_detail(self) -> str:
        return "No WhatsApp Business Cloud API credentials or webhook configured."

    def send_message(
        self,
        *,
        recipient: str,
        content: str,
        conversation_id: str,
    ) -> OutboundDeliveryResult:
        return OutboundDeliveryResult(
            ok=False,
            channel=self.channel_key,
            status=self.status(),
            error="WhatsApp adapter is not connected; message cannot be delivered externally.",
        )

    def normalize_inbound(self, raw_payload: Mapping[str, Any]) -> InboundMessagePayload:
        return InboundMessagePayload(
            channel=self.channel_key,
            sender_identifier=str(raw_payload.get("from", "")).strip(),
            sender_name=str(raw_payload.get("profile_name", "WhatsApp User")).strip(),
            content=str(raw_payload.get("body", "")).strip(),
            external_message_id=raw_payload.get("id"),
        )


class EmailChannelAdapter(ChannelAdapter):
    """Inbound/outbound Email support channel adapter (currently not connected)."""

    channel_key = "email"
    display_name = "Email"
    description = "Inbound support mailbox sync (IMAP/webhook) and threaded replies."

    def status(self) -> str:
        return "Not connected"

    def is_connected(self) -> bool:
        return False

    def status_detail(self) -> str:
        return "No inbound support mailbox or email webhook configured."

    def send_message(
        self,
        *,
        recipient: str,
        content: str,
        conversation_id: str,
    ) -> OutboundDeliveryResult:
        return OutboundDeliveryResult(
            ok=False,
            channel=self.channel_key,
            status=self.status(),
            error="Email channel adapter is not connected; replies are stored in the internal inbox only.",
        )

    def normalize_inbound(self, raw_payload: Mapping[str, Any]) -> InboundMessagePayload:
        return InboundMessagePayload(
            channel=self.channel_key,
            sender_identifier=str(raw_payload.get("from_email", "")).strip().lower(),
            sender_name=str(raw_payload.get("from_name", "Email Sender")).strip(),
            content=str(raw_payload.get("text", "")).strip(),
            external_message_id=raw_payload.get("message_id"),
        )


class WebsiteChatAdapter(ChannelAdapter):
    """External Website Chat widget adapter (currently not connected)."""

    channel_key = "website_chat"
    display_name = "Website Chat"
    description = "Embeddable live chat widget webhook for external websites."

    def status(self) -> str:
        return "Not connected"

    def is_connected(self) -> bool:
        return False

    def status_detail(self) -> str:
        return "External website widget endpoint is not connected. Use the built-in Messaging Simulator."

    def send_message(
        self,
        *,
        recipient: str,
        content: str,
        conversation_id: str,
    ) -> OutboundDeliveryResult:
        return OutboundDeliveryResult(
            ok=False,
            channel=self.channel_key,
            status=self.status(),
            error="Website Chat widget is not connected; use the built-in Messaging Simulator.",
        )

    def normalize_inbound(self, raw_payload: Mapping[str, Any]) -> InboundMessagePayload:
        return InboundMessagePayload(
            channel=self.channel_key,
            sender_identifier=str(raw_payload.get("visitor_id", "")).strip(),
            sender_name=str(raw_payload.get("visitor_name", "Website Visitor")).strip(),
            content=str(raw_payload.get("message", "")).strip(),
            external_message_id=raw_payload.get("event_id"),
        )


def get_channel_adapters() -> list[ChannelAdapter]:
    """Return all registered channel adapters in display order."""
    return [
        WhatsAppAdapter(),
        EmailChannelAdapter(),
        WebsiteChatAdapter(),
    ]
