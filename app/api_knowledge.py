"""
Knowledge base API endpoints.

Handles:
- Uploading documents (PDF, DOCX, TXT)
- Ingesting them into the RAG vector store
"""

import shutil
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException
from loguru import logger

from app.config import KNOWLEDGE_DIR
from app.rag import process_and_store_document

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])

@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    """
    Upload a document (PDF, DOCX, TXT) to the knowledge base.
    The document will be chunked and embedded in ChromaDB.
    """
    allowed_extensions = {".pdf", ".docx", ".txt", ".md", ".csv"}
    
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")
        
    ext = Path(file.filename).suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}"
        )
        
    # Save file to local storage first
    file_path = KNOWLEDGE_DIR / file.filename
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        logger.error(f"Failed to save uploaded file {file.filename}: {e}")
        raise HTTPException(status_code=500, detail="Failed to save file")
        
    # Ingest into RAG
    try:
        chunks_stored = process_and_store_document(file_path, file.filename)
        return {
            "status": "success",
            "filename": file.filename,
            "chunks_stored": chunks_stored,
            "message": f"Successfully ingested {file.filename} into knowledge base."
        }
    except Exception as e:
        logger.error(f"Failed to process document {file.filename}: {e}")
        # Clean up failed file
        if file_path.exists():
            file_path.unlink()
        raise HTTPException(status_code=500, detail=str(e))
