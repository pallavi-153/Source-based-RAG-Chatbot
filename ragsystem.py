# -*- coding: utf-8 -*-
"""
RAG Assistant — Core Query Engine
===================================
Handles question answering with conversation memory, source citations,
and greeting/closing detection. Uses DocumentIngestor for retrieval and
the pluggable LLM provider for generation.

Usage:
    from ragsystem import RAGAssistant
    assistant = RAGAssistant()
    result = assistant.ask("What is Python?", session_id="abc123")
    # result = {"answer": "...", "sources": [...]}
"""

import os
import re
from collections import defaultdict

from dotenv import load_dotenv
from langchain_core.prompts import PromptTemplate

from ingest import DocumentIngestor
from llm_provider import create_llm

load_dotenv()

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MAX_HISTORY_TURNS = int(os.environ.get("MAX_HISTORY_TURNS", 5))
RETRIEVAL_K = int(os.environ.get("RETRIEVAL_K", 5))


# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------
RAG_PROMPT = PromptTemplate(
    template="""\
You are a helpful technical assistant called DocuQuery AI. Answer questions \
using ONLY the provided context from the user's uploaded documents.

Rules:
1. Be concise and direct. Start with the answer immediately.
2. When referencing specific information, mention the source document name.
3. Use HTML formatting for structure: <ul>, <li>, <strong>, <em>.
4. Do NOT use markdown formatting (no **, no -, no #). Use only plain text and HTML tags.
5. If the context does not contain enough information to answer, clearly state \
what you found and what is missing. Do NOT make up information.
6. Keep responses focused — aim for 3-5 key points maximum.
7. For follow-up questions, use the conversation history for context continuity.

Conversation History:
{history}

Context from uploaded documents:
{context}

Question: {question}

Answer:""",
    input_variables=["history", "context", "question"],
)


# ---------------------------------------------------------------------------
# Greeting / closing detection
# ---------------------------------------------------------------------------
GREETING_PATTERN = re.compile(
    r"^\s*(hi|hello|hey|howdy|good\s*(morning|afternoon|evening)|yo|sup|what'?s\s*up)\s*[!?.]*\s*$",
    re.IGNORECASE,
)
GREETING_RESPONSE = (
    "Hello! I'm DocuQuery AI — your source-based assistant. "
    "Upload a PDF, DOCX, or add a URL, then ask me anything about your documents!"
)

CLOSING_PATTERN = re.compile(
    r"^\s*(thanks|thank\s*you|ok|okay|got\s*it|good|great|nice|bye|goodbye|done)\s*[!?.]*\s*$",
    re.IGNORECASE,
)
CLOSING_RESPONSE = "Glad I could help! Feel free to ask more questions anytime."


# ---------------------------------------------------------------------------
# RAG Assistant class
# ---------------------------------------------------------------------------
class RAGAssistant:
    """
    Main RAG engine with conversation memory and source citations.
    """

    def __init__(self):
        print("=" * 60)
        print("  DocuQuery AI — Initializing")
        print("=" * 60)

        # Document ingestion and retrieval
        self.ingestor = DocumentIngestor()

        # LLM
        self.llm = create_llm()
        if self.llm is None:
            print("[WARNING] No LLM available. Responses will be fallback text.")

        # Conversation history: session_id -> list of {"role": ..., "content": ...}
        self.conversations: dict[str, list[dict]] = defaultdict(list)

        print("=" * 60)
        print("  DocuQuery AI — Ready")
        print("=" * 60)

    # ------------------------------------------------------------------
    # Main query entry point
    # ------------------------------------------------------------------
    def ask(self, question: str, session_id: str = "default") -> dict:
        """
        Answer a question using the RAG pipeline.

        Args:
            question:   The user's question.
            session_id: Session identifier for conversation history.

        Returns:
            {
                "answer": str,
                "sources": [
                    {
                        "title": str,
                        "source_type": "pdf" | "docx" | "url",
                        "source_file": str | None,
                        "source_url": str | None,
                        "page": int | None,
                        "snippet": str,
                    },
                    ...
                ]
            }
        """
        question = question.strip()
        if not question:
            return {"answer": "Please enter a question.", "sources": []}

        # --- Greeting detection ---
        if GREETING_PATTERN.match(question):
            return {"answer": GREETING_RESPONSE, "sources": []}

        # --- Closing detection ---
        if CLOSING_PATTERN.match(question):
            return {"answer": CLOSING_RESPONSE, "sources": []}

        # --- Check if LLM is available ---
        if self.llm is None:
            return {
                "answer": (
                    "I'm sorry, the AI service is temporarily unavailable. "
                    "Please check your API key configuration and try again."
                ),
                "sources": [],
            }

        # --- Check if any sources are ingested ---
        if self.ingestor.vector_store is None:
            return {
                "answer": (
                    "No documents have been uploaded yet. Please upload a PDF, "
                    "DOCX file, or add a URL to get started."
                ),
                "sources": [],
            }

        try:
            # 1. Retrieve relevant chunks with relevance scores
            # FAISS returns (doc, score) where score is L2 distance — lower = more similar
            scored_docs = self.ingestor.vector_store.similarity_search_with_score(
                question, k=RETRIEVAL_K
            )

            # Filter out very low-relevance chunks (L2 distance > 1.5 is typically off-topic)
            RELEVANCE_THRESHOLD = 1.5
            relevant_docs = [(doc, score) for doc, score in scored_docs if score <= RELEVANCE_THRESHOLD]

            # If all chunks are too distant, fall back to top results anyway
            if not relevant_docs:
                relevant_docs = scored_docs[:2]

            retrieved_docs = [doc for doc, _ in relevant_docs]

            # 2. Build context text
            context_text = "\n\n".join(
                f"[Source: {doc.metadata.get('title', 'Unknown')}]\n{doc.page_content}"
                for doc in retrieved_docs
            )

            if not context_text.strip():
                return {
                    "answer": (
                        "I couldn't find relevant information in the uploaded documents. "
                        "Try rephrasing your question or uploading additional sources."
                    ),
                    "sources": [],
                }

            # 3. Build conversation history text
            history_text = self._build_history_text(session_id)

            # 4. Build the prompt
            final_prompt = RAG_PROMPT.invoke({
                "history": history_text,
                "context": context_text,
                "question": question,
            })

            # 5. Query the LLM
            response = self.llm.invoke(final_prompt)
            answer = response.content

            # 6. Extract and deduplicate sources (only from relevant chunks)
            sources = self._extract_sources(relevant_docs)

            # 7. Update conversation history
            self.conversations[session_id].append(
                {"role": "user", "content": question}
            )
            self.conversations[session_id].append(
                {"role": "assistant", "content": answer}
            )

            # Trim history if too long
            max_messages = MAX_HISTORY_TURNS * 2
            if len(self.conversations[session_id]) > max_messages:
                self.conversations[session_id] = self.conversations[session_id][
                    -max_messages:
                ]

            return {"answer": answer, "sources": sources}

        except Exception as e:
            print(f"[RAG] Error in ask(): {e}")
            return {
                "answer": (
                    "I'm sorry, something went wrong while processing your question. "
                    "Please try again in a moment."
                ),
                "sources": [],
            }

    # ------------------------------------------------------------------
    # Conversation history
    # ------------------------------------------------------------------
    def _build_history_text(self, session_id: str) -> str:
        """Format recent conversation turns for prompt injection."""
        history = self.conversations.get(session_id, [])
        if not history:
            return "(No previous conversation)"

        # Take last N turns
        recent = history[-(MAX_HISTORY_TURNS * 2):]
        lines = []
        for msg in recent:
            role = "User" if msg["role"] == "user" else "Assistant"
            # Truncate long messages in history to save tokens
            content = msg["content"][:300]
            lines.append(f"{role}: {content}")

        return "\n".join(lines)

    def clear_history(self, session_id: str):
        """Clear conversation history for a session."""
        if session_id in self.conversations:
            del self.conversations[session_id]
            print(f"[RAG] Cleared history for session: {session_id}")

    # ------------------------------------------------------------------
    # Source citation extraction
    # ------------------------------------------------------------------
    def _extract_sources(self, scored_docs) -> list[dict]:
        """
        Extract source citations from retrieved (doc, score) tuples.

        Strategy:
        - Sort all chunks by relevance (lowest L2 distance first).
        - For each UNIQUE source (file or URL), keep only the SINGLE most
          relevant chunk. This means PDFs cite only the one most relevant page,
          and URLs cite only the one most relevant excerpt — not every chunk
          that happened to be retrieved.
        - Dedup key is source_file (for docs) or source_url (for URLs).
          Page number is intentionally NOT part of the key so that multiple
          pages from the same PDF collapse into the single best page.
        """
        seen_sources: set = set()  # tracks unique source files / URLs
        sources = []

        # Sort by score ascending (most relevant chunk first)
        sorted_docs = sorted(scored_docs, key=lambda x: x[1])

        for doc, score in sorted_docs:
            meta = doc.metadata
            source_type = meta.get("source_type", "unknown")
            title = meta.get("title", "Unknown Document")

            # Dedup key = unique source identifier (NOT including page)
            # so we keep only the best page per PDF / best excerpt per URL
            if source_type == "url":
                dedup_key = meta.get("source_url", "")
            else:
                # pdf or docx — unique by filename
                dedup_key = meta.get("source_file", "")

            if dedup_key in seen_sources:
                # Already have a better (more relevant) chunk from this source — skip
                continue
            seen_sources.add(dedup_key)

            # For URLs, expose a longer excerpt so the UI can show the specific lines
            snippet_len = 350 if source_type == "url" else 200

            source_entry = {
                "title": title,
                "source_type": source_type,
                "source_file": meta.get("source_file"),
                "source_url": meta.get("source_url"),
                "page": meta.get("page"),          # the exact page used (PDFs only)
                "snippet": doc.page_content[:snippet_len].strip(),
            }
            sources.append(source_entry)

        return sources