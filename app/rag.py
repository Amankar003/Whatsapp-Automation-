"""
RAG Engine (Retrieval-Augmented Generation).

Handles:
- Document ingestion (PDF, DOCX, TXT)
- Text chunking (simple overlapping chunker to avoid heavy langchain-text-splitters)
- Embedding and storing in ChromaDB (using native Google embedding function)
- Semantic search (retrieval)
"""

import os
from pathlib import Path
from typing import List

import chromadb
from chromadb.utils import embedding_functions
from loguru import logger
from pypdf import PdfReader
from docx import Document

from app.config import get_settings, CHROMA_DIR


# ============================================
# State
# ============================================

_chroma_client: chromadb.PersistentClient | None = None
_collection: chromadb.Collection | None = None


# ============================================
# Initialization
# ============================================

def init_chroma() -> None:
    """Initialize ChromaDB PersistentClient and the knowledge collection."""
    global _chroma_client, _collection
    settings = get_settings()

    if not settings.google_api_key:
        logger.warning("GOOGLE_API_KEY not set. RAG engine will not function properly.")
        return

    try:
        # The native chromadb google_ef is currently broken due to a dependency issue
        # with ClientOptions and headers. We will wrap the stable LangChain one instead.
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from chromadb import Documents, EmbeddingFunction, Embeddings

        class LangchainEmbeddingWrapper(EmbeddingFunction):
            def __init__(self, model):
                self.model = model
            def __call__(self, input: Documents) -> Embeddings:
                return self.model.embed_documents(input)

        lc_embeddings = GoogleGenerativeAIEmbeddings(
            model="models/text-embedding-004",
            google_api_key=settings.google_api_key
        )
        google_ef = LangchainEmbeddingWrapper(lc_embeddings)

        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _collection = _chroma_client.get_or_create_collection(
            name="knowledge_base",
            embedding_function=google_ef
        )
        logger.info(f"ChromaDB initialized. Documents in collection: {_collection.count()}")
    except Exception as e:
        logger.error(f"Failed to initialize ChromaDB: {e}")


def _get_collection() -> chromadb.Collection:
    """Get the active ChromaDB collection. Raises if not initialized."""
    if _collection is None:
        raise RuntimeError("ChromaDB not initialized. Call init_chroma() first.")
    return _collection


# ============================================
# Text Processing
# ============================================

def _chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
    """
    A simple overlapping text chunker.
    Keeps dependencies low by avoiding langchain's text splitters for simple use cases.
    """
    words = text.split()
    chunks = []
    
    # If text is small enough, return as one chunk
    if len(text) <= chunk_size:
        return [text]
        
    i = 0
    while i < len(words):
        # Build a chunk of roughly chunk_size characters
        chunk_words = []
        current_len = 0
        while i < len(words) and current_len < chunk_size:
            chunk_words.append(words[i])
            current_len += len(words[i]) + 1  # +1 for space
            i += 1
            
        chunks.append(" ".join(chunk_words))
        
        # Step back to create overlap (if we're not at the end)
        if i < len(words):
            # Step back by roughly `overlap` characters
            backtrack_len = 0
            while i > 0 and backtrack_len < overlap:
                i -= 1
                backtrack_len += len(words[i]) + 1

    return chunks


# ============================================
# Document Ingestion
# ============================================

def ingest_pdf(file_path: Path) -> str:
    """Extract text from a PDF file."""
    reader = PdfReader(str(file_path))
    text = ""
    for page in reader.pages:
        extracted = page.extract_text()
        if extracted:
            text += extracted + "\n"
    return text


def ingest_docx(file_path: Path) -> str:
    """Extract text from a DOCX file."""
    doc = Document(str(file_path))
    return "\n".join([para.text for para in doc.paragraphs])


def ingest_txt(file_path: Path) -> str:
    """Extract text from a TXT file."""
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


def process_and_store_document(file_path: Path, filename: str) -> int:
    """
    Process a document, chunk it, and store in ChromaDB.
    Returns the number of chunks stored.
    """
    logger.info(f"Ingesting document: {filename}")
    
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        text = ingest_pdf(file_path)
    elif ext == ".docx":
        text = ingest_docx(file_path)
    elif ext in [".txt", ".md", ".csv"]:
        text = ingest_txt(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")
        
    if not text.strip():
        logger.warning(f"No text extracted from {filename}")
        return 0
        
    chunks = _chunk_text(text)
    
    collection = _get_collection()
    
    ids = [f"{filename}_chunk_{i}" for i in range(len(chunks))]
    metadatas = [{"source": filename, "chunk": i} for i in range(len(chunks))]
    
    # Store in ChromaDB
    collection.upsert(
        documents=chunks,
        metadatas=metadatas,
        ids=ids
    )
    
    logger.info(f"Successfully stored {len(chunks)} chunks for {filename}")
    return len(chunks)


# ============================================
# Retrieval / Search
# ============================================

def search_knowledge(query: str, n_results: int = 3) -> List[dict]:
    """
    Search the knowledge base for relevant context.
    Returns a list of dicts with 'content' and 'source'.
    """
    try:
        collection = _get_collection()
        results = collection.query(
            query_texts=[query],
            n_results=n_results
        )
        
        formatted_results = []
        if results["documents"] and results["documents"][0]:
            for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
                formatted_results.append({
                    "content": doc,
                    "source": meta.get("source", "unknown")
                })
        return formatted_results
    except Exception as e:
        logger.error(f"Search failed: {e}")
        return []
