"""
WhatsApp Cloud API client.

Handles all outgoing communication with WhatsApp:
- Send text messages
- Send media (images, videos, documents)
- Mark messages as read

Uses a shared httpx.AsyncClient for connection pooling.
"""

import httpx
from loguru import logger

from app.config import get_settings


# ============================================
# Constants
# ============================================

GRAPH_API_URL = "https://graph.facebook.com/v21.0"

# Shared async HTTP client (initialized at startup, closed at shutdown)
_client: httpx.AsyncClient | None = None


# ============================================
# Client Lifecycle
# ============================================

async def init_client() -> None:
    """Initialize the shared httpx client. Called during app startup."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=30.0)
        logger.info("WhatsApp HTTP client initialized")


async def close_client() -> None:
    """Close the shared httpx client. Called during app shutdown."""
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()
        _client = None
        logger.info("WhatsApp HTTP client closed")


def _get_client() -> httpx.AsyncClient:
    """Get the shared client. Raises if not initialized."""
    if _client is None or _client.is_closed:
        raise RuntimeError("WhatsApp client not initialized. Call init_client() first.")
    return _client


def _headers() -> dict[str, str]:
    """Authorization headers for WhatsApp Cloud API."""
    settings = get_settings()
    return {
        "Authorization": f"Bearer {settings.whatsapp_api_token}",
        "Content-Type": "application/json",
    }


def _messages_url() -> str:
    """Messages endpoint URL."""
    settings = get_settings()
    return f"{GRAPH_API_URL}/{settings.whatsapp_phone_number_id}/messages"


# ============================================
# Send Text
# ============================================

async def send_text(to: str, body: str) -> dict | None:
    """
    Send a text message to a WhatsApp user.

    Args:
        to: Recipient phone number (with country code, no +)
        body: Message text content

    Returns:
        API response dict, or None on failure.
    """
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": body},
    }
    return await _send_request(payload, f"text to {to}")


# ============================================
# Send Media (image, video, document)
# ============================================

async def send_image(to: str, url: str = "", media_id: str = "", caption: str = "") -> dict | None:
    """Send an image via URL or pre-uploaded media_id."""
    media_obj: dict = {}
    if media_id:
        media_obj["id"] = media_id
    elif url:
        media_obj["link"] = url
    else:
        logger.error("send_image requires either url or media_id")
        return None
    if caption:
        media_obj["caption"] = caption

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "image",
        "image": media_obj,
    }
    return await _send_request(payload, f"image to {to}")


async def send_video(to: str, url: str = "", media_id: str = "", caption: str = "") -> dict | None:
    """Send a video via URL or pre-uploaded media_id."""
    media_obj: dict = {}
    if media_id:
        media_obj["id"] = media_id
    elif url:
        media_obj["link"] = url
    else:
        logger.error("send_video requires either url or media_id")
        return None
    if caption:
        media_obj["caption"] = caption

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "video",
        "video": media_obj,
    }
    return await _send_request(payload, f"video to {to}")


async def send_document(
    to: str, url: str = "", media_id: str = "", caption: str = "", filename: str = ""
) -> dict | None:
    """Send a document (PDF, etc.) via URL or pre-uploaded media_id."""
    media_obj: dict = {}
    if media_id:
        media_obj["id"] = media_id
    elif url:
        media_obj["link"] = url
    else:
        logger.error("send_document requires either url or media_id")
        return None
    if caption:
        media_obj["caption"] = caption
    if filename:
        media_obj["filename"] = filename

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "document",
        "document": media_obj,
    }
    return await _send_request(payload, f"document to {to}")


# ============================================
# Mark as Read
# ============================================

async def mark_as_read(message_id: str) -> dict | None:
    """
    Mark a message as read (sends blue ticks).
    Call this after receiving a user message.
    """
    payload = {
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
    }
    return await _send_request(payload, f"mark_read {message_id}", log_success=False)


# ============================================
# Internal Helper
# ============================================

async def _send_request(payload: dict, description: str, log_success: bool = True) -> dict | None:
    """
    Send a request to the WhatsApp Messages API.
    Handles errors gracefully — logs and returns None on failure.
    """
    try:
        client = _get_client()
        logger.info(f"Calling whatsapp.send_request: {description}")
        import json
        logger.debug(f"Outgoing Meta payload: {json.dumps(payload)}")

        response = await client.post(_messages_url(), json=payload, headers=_headers())
        
        logger.info(f"Meta API status: {response.status_code}")
        logger.info(f"Meta API body: {response.text}")
        
        response.raise_for_status()
        result = response.json()
        if log_success:
            logger.info("Message delivered")
        return result
    except httpx.HTTPStatusError as e:
        logger.error(f"WhatsApp API error ({description}): {e.response.status_code} - {e.response.text}")
        logger.exception("Full traceback for HTTP error:")
        return None
    except Exception as e:
        logger.exception(f"WhatsApp send failed ({description}) with full traceback:")
        return None
