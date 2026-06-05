# -*- coding: utf-8 -*-
"""
Document Ingestion Pipeline
============================
Handles ingestion of PDF, DOCX, and URL sources into a FAISS vector store.
Each document is chunked individually with full metadata preserved so that
source citations can trace every chunk back to its origin file/URL and page.

Usage:
    from ingest import DocumentIngestor
    ingestor = DocumentIngestor()
    ingestor.ingest_pdf("path/to/file.pdf", "report.pdf")
    ingestor.ingest_url("https://example.com/article")
    retriever = ingestor.get_retriever(k=5)
"""

import os
import re
import json
import shutil
from datetime import datetime, timezone

from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document

load_dotenv()

# ---------------------------------------------------------------------------
# Defaults (overridable via env)
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_INDEX_PATH = os.path.join(BASE_DIR, "faiss_index")
DEFAULT_SOURCES_FILE = os.path.join(BASE_DIR, "faiss_index", "sources.json")
DEFAULT_CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", 1500))
DEFAULT_CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", 200))
DEFAULT_EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
DEFAULT_RETRIEVAL_K = int(os.environ.get("RETRIEVAL_K", 5))


class DocumentIngestor:
    """Manages document ingestion and FAISS index lifecycle."""

    def __init__(
        self,
        index_path: str = DEFAULT_INDEX_PATH,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    ):
        self.index_path = index_path
        self.sources_file = os.path.join(index_path, "sources.json")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        print(f"[Ingestor] Loading embedding model: {embedding_model} ...")
        self.embeddings = HuggingFaceEmbeddings(model_name=embedding_model)
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        self.vector_store = None
        self.sources: list[dict] = []

        self._load_existing()

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def _load_existing(self):
        """Load existing FAISS index and sources list from disk."""
        if os.path.exists(self.sources_file):
            try:
                with open(self.sources_file, "r", encoding="utf-8") as f:
                    self.sources = json.load(f)
                print(f"[Ingestor] Loaded {len(self.sources)} source(s)")
            except Exception:
                self.sources = []
        else:
            self.sources = []

        # Load FAISS index only if we actually have sources
        if self.sources and os.path.exists(os.path.join(self.index_path, "index.faiss")):
            try:
                self.vector_store = FAISS.load_local(
                    self.index_path,
                    self.embeddings,
                    allow_dangerous_deserialization=True,
                )
                print(f"[Ingestor] Loaded existing index from {self.index_path}")
            except Exception as e:
                print(f"[Ingestor] Could not load index: {e}")
                self.vector_store = None
        else:
            self.vector_store = None

    def _save_sources(self):
        """Persist sources metadata to disk."""
        os.makedirs(self.index_path, exist_ok=True)
        with open(self.sources_file, "w", encoding="utf-8") as f:
            json.dump(self.sources, f, indent=2)

    def _add_to_index(self, chunks: list[Document]):
        """Add document chunks to the FAISS index (create or merge)."""
        if not chunks:
            return

        if self.vector_store is None:
            self.vector_store = FAISS.from_documents(chunks, self.embeddings)
        else:
            new_store = FAISS.from_documents(chunks, self.embeddings)
            self.vector_store.merge_from(new_store)

        self.vector_store.save_local(self.index_path)

    # ------------------------------------------------------------------
    # PDF Ingestion
    # ------------------------------------------------------------------
    def ingest_pdf(self, file_path: str, original_filename: str) -> dict:
        """
        Extract text from a PDF file, chunk with page-level metadata.

        Returns:
            dict with status, source metadata, and chunks_created count.
        """
        from PyPDF2 import PdfReader

        try:
            reader = PdfReader(file_path)
            title = os.path.splitext(original_filename)[0]
            all_chunks = []

            for page_num, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                text = text.strip()
                if not text:
                    continue

                metadata = {
                    "source_type": "pdf",
                    "source_file": original_filename,
                    "title": title,
                    "page": page_num,
                    "total_pages": len(reader.pages),
                    "ingested_at": datetime.now(timezone.utc).isoformat(),
                }

                page_chunks = self.splitter.create_documents(
                    [text], metadatas=[metadata]
                )
                # Update each chunk's metadata (splitter duplicates the dict)
                for chunk in page_chunks:
                    chunk.metadata = {**metadata}

                all_chunks.extend(page_chunks)

            if not all_chunks:
                return {
                    "status": "error",
                    "error": "No text could be extracted from the PDF.",
                }

            self._add_to_index(all_chunks)

            source_info = {
                "title": title,
                "source_type": "pdf",
                "source_file": original_filename,
                "pages": len(reader.pages),
                "chunks_created": len(all_chunks),
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }
            self.sources.append(source_info)
            self._save_sources()

            print(f"[Ingestor] PDF '{original_filename}': {len(all_chunks)} chunks from {len(reader.pages)} pages")
            return {"status": "ok", "source": source_info, "chunks_created": len(all_chunks)}

        except Exception as e:
            print(f"[Ingestor] PDF error: {e}")
            return {"status": "error", "error": str(e)}

    # ------------------------------------------------------------------
    # DOCX Ingestion
    # ------------------------------------------------------------------
    def ingest_docx(self, file_path: str, original_filename: str) -> dict:
        """
        Extract text from a DOCX file, chunk with document-level metadata.

        Returns:
            dict with status, source metadata, and chunks_created count.
        """
        import docx

        try:
            doc = docx.Document(file_path)
            title = os.path.splitext(original_filename)[0]

            # Extract all paragraph text
            paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            full_text = "\n\n".join(paragraphs)

            if not full_text.strip():
                return {
                    "status": "error",
                    "error": "No text could be extracted from the DOCX file.",
                }

            metadata = {
                "source_type": "docx",
                "source_file": original_filename,
                "title": title,
                "paragraphs": len(paragraphs),
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }

            all_chunks = self.splitter.create_documents(
                [full_text], metadatas=[metadata]
            )
            for chunk in all_chunks:
                chunk.metadata = {**metadata}

            self._add_to_index(all_chunks)

            source_info = {
                "title": title,
                "source_type": "docx",
                "source_file": original_filename,
                "paragraphs": len(paragraphs),
                "chunks_created": len(all_chunks),
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }
            self.sources.append(source_info)
            self._save_sources()

            print(f"[Ingestor] DOCX '{original_filename}': {len(all_chunks)} chunks from {len(paragraphs)} paragraphs")
            return {"status": "ok", "source": source_info, "chunks_created": len(all_chunks)}

        except Exception as e:
            print(f"[Ingestor] DOCX error: {e}")
            return {"status": "error", "error": str(e)}

    # ------------------------------------------------------------------
    # URL Ingestion
    # ------------------------------------------------------------------
    def ingest_url(self, url: str) -> dict:
        """
        Fetch and extract clean text content from a URL.

        Uses trafilatura for high-quality main content extraction with
        a BeautifulSoup fallback.

        Returns:
            dict with status, source metadata, and chunks_created count.
        """
        try:
            page_title, text = self._extract_url_content(url)

            if not text or not text.strip():
                return {
                    "status": "error",
                    "error": "No meaningful text could be extracted from the URL.",
                }

            title = page_title or self._title_from_url(url)
            metadata = {
                "source_type": "url",
                "source_url": url,
                "title": title,
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }

            all_chunks = self.splitter.create_documents(
                [text], metadatas=[metadata]
            )
            for chunk in all_chunks:
                chunk.metadata = {**metadata}

            self._add_to_index(all_chunks)

            source_info = {
                "title": title,
                "source_type": "url",
                "source_url": url,
                "chunks_created": len(all_chunks),
                "ingested_at": datetime.now(timezone.utc).isoformat(),
            }
            self.sources.append(source_info)
            self._save_sources()

            print(f"[Ingestor] URL '{url}': {len(all_chunks)} chunks")
            return {"status": "ok", "source": source_info, "chunks_created": len(all_chunks)}

        except Exception as e:
            print(f"[Ingestor] URL error: {e}")
            return {"status": "error", "error": str(e)}

    def _extract_url_content(self, url: str) -> tuple[str, str]:
        """
        Extract title and main text from a URL.
        Primary: trafilatura. Fallback: requests + BeautifulSoup.

        Returns:
            (page_title, main_text)
        """
        # Try trafilatura first (better at extracting article content)
        try:
            import trafilatura

            downloaded = trafilatura.fetch_url(url)
            if downloaded:
                text = trafilatura.extract(
                    downloaded,
                    include_comments=False,
                    include_tables=True,
                    favor_recall=True,
                )
                # Extract title separately
                metadata = trafilatura.extract(
                    downloaded,
                    output_format="json",
                    include_comments=False,
                )
                title = ""
                if metadata:
                    try:
                        meta_dict = json.loads(metadata)
                        title = meta_dict.get("title", "")
                    except (json.JSONDecodeError, TypeError):
                        pass

                if text and text.strip():
                    return (title, text)
        except ImportError:
            print("[Ingestor] trafilatura not installed, using BeautifulSoup fallback")
        except Exception as e:
            print(f"[Ingestor] trafilatura failed, falling back to BS4: {e}")

        # Fallback: requests + BeautifulSoup
        import requests
        from bs4 import BeautifulSoup

        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; DocuQueryAI/1.0)"
        }
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        # Extract title
        title = ""
        if soup.title and soup.title.string:
            title = soup.title.string.strip()

        # Remove script, style, nav, footer elements
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()

        # Get text from main content areas
        main = soup.find("main") or soup.find("article") or soup.find("body")
        text = main.get_text(separator="\n", strip=True) if main else ""

        # Clean up excessive whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)

        return (title, text)

    def _title_from_url(self, url: str) -> str:
        """Generate a readable title from a URL."""
        from urllib.parse import urlparse
        parsed = urlparse(url)
        path = parsed.path.rstrip("/")
        if path:
            # Use the last path segment
            segment = path.split("/")[-1]
            # Replace hyphens/underscores with spaces and title-case
            segment = re.sub(r"[-_]", " ", segment)
            segment = re.sub(r"\.\w+$", "", segment)  # remove file extension
            return segment.title() or parsed.netloc
        return parsed.netloc

    # ------------------------------------------------------------------
    # Unified file ingestion entry point
    # ------------------------------------------------------------------
    def ingest_file(self, file_path: str, original_filename: str) -> dict:
        """Route a file to the correct ingestor based on extension."""
        ext = os.path.splitext(original_filename)[1].lower()
        if ext == ".pdf":
            return self.ingest_pdf(file_path, original_filename)
        elif ext == ".docx":
            return self.ingest_docx(file_path, original_filename)
        else:
            return {"status": "error", "error": f"Unsupported file type: {ext}"}

    # ------------------------------------------------------------------
    # Retriever
    # ------------------------------------------------------------------
    def get_retriever(self, k: int = None):
        """Return a FAISS retriever configured with k results."""
        if self.vector_store is None:
            return None
        if k is None:
            k = DEFAULT_RETRIEVAL_K
        return self.vector_store.as_retriever(
            search_type="similarity",
            search_kwargs={"k": k},
        )

    # ------------------------------------------------------------------
    # Source management
    # ------------------------------------------------------------------
    def get_sources_summary(self) -> list[dict]:
        """Return the list of all ingested sources."""
        return list(self.sources)

    def has_sources(self) -> bool:
        """Check if any sources have been ingested."""
        return len(self.sources) > 0

    def clear_all(self):
        """Delete the vector store and reset all sources."""
        self.vector_store = None
        self.sources = []

        # Failsafe: Write empty sources array to disk first so that even if folder delete fails,
        # the sources metadata is cleared.
        try:
            self._save_sources()
        except Exception as e:
            print(f"[Ingestor] Could not overwrite sources file: {e}")

        # Try to delete individual files in the index directory
        if os.path.exists(self.index_path):
            for filename in os.listdir(self.index_path):
                file_path = os.path.join(self.index_path, filename)
                try:
                    if os.path.isfile(file_path) or os.path.islink(file_path):
                        os.unlink(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path, ignore_errors=True)
                except Exception as e:
                    print(f"[Ingestor] Could not delete {file_path}: {e}")

            # Try deleting the directory itself
            try:
                os.rmdir(self.index_path)
            except Exception as e:
                print(f"[Ingestor] Could not delete directory {self.index_path}: {e}")

        print("[Ingestor] All sources and index cleared.")

    def delete_source(self, source_type: str, source_identifier: str) -> bool:
        """
        Delete a single source from the vector store and source metadata list.
        source_type: "pdf" | "docx" | "url"
        source_identifier: filename for pdf/docx, or url string for url.
        """
        if self.vector_store is None:
            return False

        # Find docstore IDs that match the source metadata
        ids_to_delete = []
        for doc_id, doc in self.vector_store.docstore._dict.items():
            meta = doc.metadata
            if source_type == "url":
                if meta.get("source_url") == source_identifier:
                    ids_to_delete.append(doc_id)
            else:
                if meta.get("source_file") == source_identifier:
                    ids_to_delete.append(doc_id)

        if not ids_to_delete:
            print(f"[Ingestor] No documents found to delete for {source_type}: {source_identifier}")
            return False

        print(f"[Ingestor] Deleting {len(ids_to_delete)} document chunks for {source_type}: {source_identifier}")
        
        # Delete from FAISS
        try:
            self.vector_store.delete(ids_to_delete)
        except Exception as e:
            print(f"[Ingestor] Error deleting from FAISS index: {e}")
            return False

        # If vector store is now completely empty, clear it out
        if not self.vector_store.docstore._dict:
            self.vector_store = None
            if os.path.exists(self.index_path):
                # Try to clean up files
                for f in ["index.faiss", "index.pkl"]:
                    fpath = os.path.join(self.index_path, f)
                    if os.path.exists(fpath):
                        try:
                            os.unlink(fpath)
                        except Exception:
                            pass
        else:
            # Save updated index back to disk
            self.vector_store.save_local(self.index_path)

        # Remove from sources list
        self.sources = [
            src for src in self.sources
            if not (
                (source_type == "url" and src.get("source_url") == source_identifier) or
                (source_type != "url" and src.get("source_file") == source_identifier)
            )
        ]
        
        # Save updated sources list
        self._save_sources()
        print(f"[Ingestor] Successfully deleted source {source_identifier}")
        return True
