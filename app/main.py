"""
FastAPI application entry point.

Architecture decisions:
- Lifespan context manager handles startup/shutdown (modern FastAPI pattern).
- Startup: validate config, create data dirs, log status.
- Health endpoint here (simple, doesn't need its own file).
- Routers imported and included here.
- Loguru replaces stdlib logging for better formatting and less boilerplate.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger
import sys

from app.config import get_settings, get_business_config, ensure_data_dirs
from app.models import HealthResponse
from app.webhook import router as webhook_router
from app.api_knowledge import router as knowledge_router
from app import whatsapp
from app import rag


# ============================================
# Logging Setup
# ============================================

def setup_logging() -> None:
    """Configure loguru with appropriate level and format."""
    settings = get_settings()
    
    # Remove default handler and add custom one
    logger.remove()
    logger.add(
        sys.stdout,
        level=settings.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        colorize=True,
    )


# ============================================
# Application Lifespan
# ============================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup and shutdown logic.
    
    Startup:
    1. Configure logging
    2. Validate settings (fails fast if misconfigured)
    3. Create data directories
    4. Load and validate business config
    5. Log readiness status
    """
    # --- Startup ---
    setup_logging()
    
    settings = get_settings()
    ensure_data_dirs()
    
    # Load business config (validates JSON exists and is parseable)
    try:
        business = get_business_config()
        logger.info(f"Business config loaded: {business['name']} ({business['type']})")
    except FileNotFoundError as e:
        logger.error(f"Business config missing: {e}")
        raise

    # Initialize WhatsApp HTTP client
    await whatsapp.init_client()
    
    # Initialize RAG vector store
    rag.init_chroma()

    # Log configuration status
    logger.info(f"Environment: {settings.app_env}")
    logger.info(f"WhatsApp configured: {bool(settings.whatsapp_api_token)}")
    logger.info(f"Groq configured: {bool(settings.groq_api_key)}")
    logger.info(f"Google Sheets configured: {bool(settings.google_sheets_spreadsheet_id)}")
    logger.info(f"LLM model: {settings.groq_model}")
    logger.info(f"Memory window: {settings.memory_window_size} messages")
    logger.info("Application started successfully")
    
    yield
    
    # --- Shutdown ---
    await whatsapp.close_client()
    logger.info("Application shutting down...")


# ============================================
# FastAPI App
# ============================================

app = FastAPI(
    title="Gym AI WhatsApp Assistant",
    description="Production-ready WhatsApp AI Assistant for service businesses",
    version="1.0.0",
    lifespan=lifespan,
)

# Register routers
app.include_router(webhook_router)
app.include_router(knowledge_router)


# ============================================
# Health Check
# ============================================

@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check() -> HealthResponse:
    """
    Health check endpoint.
    Returns service status and configuration summary.
    Used by Docker, load balancers, and monitoring systems.
    """
    settings = get_settings()
    business = get_business_config()
    
    return HealthResponse(
        status="ok",
        environment=settings.app_env,
        business_name=business["name"],
        whatsapp_configured=bool(settings.whatsapp_api_token),
        groq_configured=bool(settings.groq_api_key),
        sheets_configured=bool(settings.google_sheets_spreadsheet_id),
    )


# ============================================
# Root
# ============================================

@app.get("/", tags=["System"])
async def root():
    """Root endpoint — simple service identifier."""
    business = get_business_config()
    return {
        "service": "WhatsApp AI Assistant",
        "business": business["name"],
        "status": "running",
    }
