"""
Pydantic models for the application.

Architecture decisions:
- All models in one file (keeps things simple).
- WhatsApp webhook models match Meta's payload structure.
- Models used for: webhook parsing and API responses.
"""

from typing import Any, Optional
from pydantic import BaseModel, Field


# ============================================
# WhatsApp Webhook Models (Meta's Payload)
# ============================================

class WhatsAppProfile(BaseModel):
    """Sender's WhatsApp profile."""
    name: str


class WhatsAppContact(BaseModel):
    """Contact info from webhook payload."""
    profile: WhatsAppProfile
    wa_id: str


class WhatsAppText(BaseModel):
    """Text message content."""
    body: str


class WhatsAppMedia(BaseModel):
    """Media message content (image, video, document, audio)."""
    id: str
    mime_type: str = ""
    sha256: str = ""
    caption: Optional[str] = None
    filename: Optional[str] = None


class WhatsAppMessage(BaseModel):
    """
    A single message from the webhook payload.
    Covers text, image, video, document, and audio message types.
    """
    from_: str = Field(alias="from")
    id: str
    timestamp: str
    type: str  # text, image, video, document, audio, location, etc.
    text: Optional[WhatsAppText] = None
    image: Optional[WhatsAppMedia] = None
    video: Optional[WhatsAppMedia] = None
    document: Optional[WhatsAppMedia] = None
    audio: Optional[WhatsAppMedia] = None

    class Config:
        populate_by_name = True

    @property
    def body(self) -> str:
        """Extract text content regardless of message type."""
        if self.type == "text" and self.text:
            return self.text.body
        if self.type == "image" and self.image and self.image.caption:
            return self.image.caption
        return ""


class WhatsAppMetadata(BaseModel):
    """Metadata about the receiving phone number."""
    display_phone_number: str
    phone_number_id: str


class WhatsAppValue(BaseModel):
    """Value object inside a webhook change entry."""
    messaging_product: str
    metadata: WhatsAppMetadata
    contacts: list[WhatsAppContact] = []
    messages: list[WhatsAppMessage] = []


class WhatsAppChange(BaseModel):
    """A single change entry in the webhook payload."""
    value: WhatsAppValue
    field: str


class WhatsAppEntry(BaseModel):
    """Top-level entry in the webhook payload."""
    id: str
    changes: list[WhatsAppChange]


class WhatsAppWebhookPayload(BaseModel):
    """
    Complete webhook payload from Meta WhatsApp Cloud API.
    
    Structure:
    {
        "object": "whatsapp_business_account",
        "entry": [{
            "changes": [{
                "value": {
                    "messages": [{ ... }],
                    "contacts": [{ ... }]
                }
            }]
        }]
    }
    """
    object: str
    entry: list[WhatsAppEntry]

    def get_messages(self) -> list[tuple[WhatsAppContact, WhatsAppMessage]]:
        """
        Extract all (contact, message) pairs from the payload.
        Returns a list of tuples for easy iteration.
        """
        results = []
        for entry in self.entry:
            for change in entry.changes:
                contacts = {c.wa_id: c for c in change.value.contacts}
                for msg in change.value.messages:
                    contact = contacts.get(msg.from_)
                    if contact:
                        results.append((contact, msg))
        return results


# ============================================
# API Response Models
# ============================================

class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "ok"
    environment: str = ""
    business_name: str = ""
    whatsapp_configured: bool = False
    groq_configured: bool = False
    sheets_configured: bool = False
