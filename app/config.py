"""
Application settings and configuration loaders.

Architecture decisions:
- pydantic-settings loads env vars with validation and type coercion.
- Business config and media registry are loaded once from JSON files at startup.
- All config is accessed via module-level singletons (simple, no DI needed).
- JSON chosen over YAML: zero extra dependency, native Python support.
"""

import json
from pathlib import Path
from functools import lru_cache
from typing import Any

from pydantic_settings import BaseSettings
from pydantic import Field


# ============================================
# Paths
# ============================================

# Project root: two levels up from this file (app/config.py → project root)
PROJECT_ROOT = Path(__file__).parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
CHROMA_DIR = DATA_DIR / "chroma"
MEMORY_DIR = DATA_DIR / "memory"


# ============================================
# Environment Settings
# ============================================

class Settings(BaseSettings):
    """All environment variables in one place. Validated at startup."""

    # WhatsApp Cloud API
    whatsapp_api_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""

    # Groq API
    groq_api_key: str = ""

    # Google Gemini (Required for Embeddings)
    google_api_key: str = ""

    # Google Sheets
    google_sheets_credentials_file: str = "credentials/service_account.json"
    google_sheets_spreadsheet_id: str = ""

    # Application
    app_env: str = "development"
    log_level: str = "INFO"
    memory_window_size: int = Field(default=20, description="Number of recent message pairs to send to LLM")

    # LLM
    groq_model: str = "llama-3.3-70b-versatile"
    embedding_model: str = "models/text-embedding-004"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """Returns cached settings instance. Called once, reused everywhere."""
    return Settings()


# ============================================
# Business Configuration
# ============================================

def _load_json(filepath: Path) -> dict[str, Any]:
    """Load a JSON file and return its contents as a dict."""
    if not filepath.exists():
        raise FileNotFoundError(f"Configuration file not found: {filepath}")
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache()
def get_business_config() -> dict[str, Any]:
    """
    Load business configuration from config/business.json.
    Cached after first call — config doesn't change at runtime.
    
    Returns the 'business' key from the JSON file, containing:
    name, type, plans, trainers, offers, FAQs, contact info, etc.
    """
    data = _load_json(CONFIG_DIR / "business.json")
    return data["business"]


@lru_cache()
def get_media_config() -> dict[str, Any]:
    """
    Load media registry from config/media.json.
    Cached after first call.
    
    Returns the 'media' key containing categorized media assets:
    gym_photos, trainer_photos, documents, videos, banners, transformations.
    """
    data = _load_json(CONFIG_DIR / "media.json")
    return data["media"]


# ============================================
# Data Directory Setup
# ============================================

def ensure_data_dirs() -> None:
    """Create runtime data directories if they don't exist."""
    for dir_path in [KNOWLEDGE_DIR, CHROMA_DIR, MEMORY_DIR]:
        dir_path.mkdir(parents=True, exist_ok=True)
