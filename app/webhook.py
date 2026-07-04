"""
WhatsApp webhook endpoints.

Handles:
- GET /webhook  — Meta verification handshake
- POST /webhook — Incoming message processing

Security:
- HMAC-SHA256 signature validation on every POST
- Message deduplication via in-memory cache (prevents double-processing on Meta retries)

Processing:
- Returns 200 OK immediately (Meta requirement)
- Offloads actual processing to BackgroundTasks
- Background task invokes the LangGraph ReAct agent and sends AI response back
"""

import hmac
import hashlib
import time
from collections import OrderedDict
from typing import Optional

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Header
from loguru import logger

from app.config import get_settings
from app.models import WhatsAppWebhookPayload
from app import whatsapp


router = APIRouter(tags=["Webhook"])


# ============================================
# Message Deduplication
# ============================================
# Meta may deliver the same webhook event multiple times.
# We track processed message IDs to skip duplicates.

_processed: OrderedDict[str, float] = OrderedDict()
_MAX_CACHE = 1000
_TTL_SECONDS = 300  # 5 minutes


def _is_duplicate(message_id: str) -> bool:
    """Check if we already processed this message. If not, mark it."""
    now = time.time()

    # Evict expired entries
    while _processed:
        oldest_key = next(iter(_processed))
        if _processed[oldest_key] < now - _TTL_SECONDS:
            _processed.popitem(last=False)
        else:
            break

    if message_id in _processed:
        return True

    _processed[message_id] = now

    # Cap cache size
    while len(_processed) > _MAX_CACHE:
        _processed.popitem(last=False)

    return False


# ============================================
# Signature Validation
# ============================================

def _validate_signature(payload: bytes, signature: str | None) -> bool:
    """
    Validate the X-Hub-Signature-256 header using HMAC-SHA256.
    Uses constant-time comparison to prevent timing attacks.
    """
    settings = get_settings()

    # Skip validation if app_secret not configured (development only)
    if not settings.whatsapp_app_secret:
        logger.warning("WHATSAPP_APP_SECRET not set — skipping signature validation")
        return True

    if not signature:
        return False

    expected = hmac.new(
        settings.whatsapp_app_secret.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(f"sha256={expected}", signature)


# ============================================
# Webhook Verification (GET)
# ============================================

@router.get("/webhook")
async def verify_webhook(request: Request):
    """
    Meta webhook verification handshake.

    When you register the webhook URL in Meta's dashboard, Meta sends a GET request
    with hub.verify_token. We compare it to our stored token and return hub.challenge.
    """
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    settings = get_settings()

    if mode == "subscribe" and token == settings.whatsapp_verify_token:
        logger.info("Webhook verified successfully")
        return int(challenge)

    logger.warning(f"Webhook verification failed: mode={mode}, token={token}")
    raise HTTPException(status_code=403, detail="Verification failed")


# ============================================
# Webhook Receiver (POST)
# ============================================

@router.post("/webhook")
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: Optional[str] = Header(None),
):
    """
    Receive incoming WhatsApp messages from Meta.

    Flow:
    1. Validate HMAC signature
    2. Parse payload
    3. Return 200 OK immediately
    4. Process messages in background
    """
    # Read raw body for signature validation
    body = await request.body()

    # Validate signature
    if not _validate_signature(body, x_hub_signature_256):
        logger.warning("Invalid webhook signature — rejecting request")
        raise HTTPException(status_code=403, detail="Invalid signature")

    # Parse payload
    try:
        payload = WhatsAppWebhookPayload.model_validate_json(body)
    except Exception as e:
        logger.error(f"Failed to parse webhook payload: {e}")
        return {"status": "ok"}  # Still return 200 to stop Meta retries

    # Extract messages and process in background
    messages = payload.get_messages()
    for contact, message in messages:
        if _is_duplicate(message.id):
            logger.debug(f"Skipping duplicate message: {message.id}")
            continue

        print("\n--------------------------------")
        logger.info("Webhook received")
        logger.info(f"Message parsed: type={message.type}, body={message.body[:100] if message.body else '(no text)'}")

        # Process in background (returns 200 immediately)
        logger.info("Background task started")
        background_tasks.add_task(_process_message, contact.profile.name, message.from_, message)

    return {"status": "ok"}


# ============================================
# Background Message Processing
# ============================================

async def _process_message(sender_name: str, sender_phone: str, message) -> None:
    """
    Process a single incoming message.
    Passes the text to the LangGraph ReAct agent and sends the AI's response back via WhatsApp.
    """
    try:
        # Mark as read (blue ticks)
        logger.info("Marking message as read")
        await whatsapp.mark_as_read(message.id)

        # Get message text
        text = message.body
        if not text:
            await whatsapp.send_text(
                sender_phone,
                "I can only process text messages right now."
            )
            return

        # Import locally to avoid circular dependencies if any
        from app.graph import process_conversation
        
        # 1. Run LangGraph ReAct agent
        logger.info("Calling process_conversation()")
        ai_response_text = await process_conversation(sender_phone, text)
        
        # 2. Send final response back to user
        logger.info(f"Final AI response:\n{ai_response_text}")
        await whatsapp.send_text(sender_phone, ai_response_text)

    except Exception as e:
        logger.exception("Exception occurred during _process_message")
        await whatsapp.send_text(sender_phone, "Sorry, I encountered an internal error. Please try again later.")
