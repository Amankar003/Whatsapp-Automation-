"""
JSON-based simple file memory for users.
Uses a sliding window to keep context manageable.

Stores data in data/memory/<phone_number>.json
"""

import json
from pathlib import Path
from typing import List

from loguru import logger
from langchain_core.messages import BaseMessage, messages_from_dict, messages_to_dict

from app.config import MEMORY_DIR, get_settings


def _get_memory_path(phone: str) -> Path:
    """Get the JSON file path for a given phone number."""
    # Ensure phone number is safe for filenames
    safe_phone = "".join(c for c in phone if c.isdigit() or c == "+")
    return MEMORY_DIR / f"{safe_phone}.json"


def load_memory(phone: str) -> List[BaseMessage]:
    """Load the conversation history for a user as LangChain message objects."""
    path = _get_memory_path(phone)
    if not path.exists():
        return []
        
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            msgs = messages_from_dict(data)
            logger.info(f"Loaded {len(msgs)} messages from memory for {phone}")
            return msgs
    except Exception as e:
        logger.error(f"Failed to load memory for {phone}: {e}")
        return []


def save_memory(phone: str, messages: List[BaseMessage]) -> None:
    """
    Save the conversation history, applying a sliding window 
    to keep only the last N messages.
    """
    settings = get_settings()
    window_size = settings.memory_window_size
    
    # Trim to window size (always keep the system prompt if we were storing it here, 
    # but we usually pass the system prompt dynamically in the graph, so we just trim 
    # the end of the history)
    if len(messages) > window_size:
        # Keep the most recent `window_size` messages
        messages = messages[-window_size:]
        
    path = _get_memory_path(phone)
    try:
        data = messages_to_dict(messages)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to save memory for {phone}: {e}")


def clear_memory(phone: str) -> None:
    """Delete a user's conversation history."""
    path = _get_memory_path(phone)
    if path.exists():
        try:
            path.unlink()
            logger.info(f"Cleared memory for {phone}")
        except Exception as e:
            logger.error(f"Failed to clear memory for {phone}: {e}")
