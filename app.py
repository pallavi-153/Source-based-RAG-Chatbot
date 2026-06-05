# -*- coding: utf-8 -*-
"""
DocuQuery AI — Flask Application
==================================
Web server exposing the RAG Assistant via REST API endpoints.

Routes:
    GET  /              → Serve the chat UI
    POST /chat          → Chat with the assistant (session-aware)
    POST /upload        → Upload PDF or DOCX files for ingestion
    POST /ingest-url    → Ingest content from a URL
    GET  /sources       → List all ingested sources
    POST /clear-history → Clear conversation history for a session
    POST /clear-sources → Delete all ingested documents and index

Run:
    python app.py
"""

import os
import sys

from flask import Flask, render_template, request, jsonify
from werkzeug.utils import secure_filename

from ragsystem import RAGAssistant

# ---------------------------------------------------------------------------
# Fix Windows console encoding
# ---------------------------------------------------------------------------
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

# ---------------------------------------------------------------------------
# Flask setup
# ---------------------------------------------------------------------------
app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB limit

ALLOWED_EXTENSIONS = {"pdf", "docx"}

# ---------------------------------------------------------------------------
# Initialize the RAG Assistant (loads embeddings + LLM on startup)
# ---------------------------------------------------------------------------
assistant = RAGAssistant()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def allowed_file(filename: str) -> bool:
    """Check if a filename has an allowed extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    """Serve the main chat UI."""
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    """
    Chat endpoint with session-aware conversation history.

    Request JSON:
        { "message": str, "session_id": str (optional) }

    Response JSON:
        { "answer": str, "sources": [...] }
    """
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    session_id = data.get("session_id", "default")

    if not message:
        return jsonify({"answer": "Please enter a question.", "sources": []}), 400

    result = assistant.ask(message, session_id)
    return jsonify(result)


@app.route("/upload", methods=["POST"])
def upload_file():
    """
    Upload a PDF or DOCX file for ingestion.

    Request: multipart/form-data with "file" field.

    Response JSON:
        { "status": "ok", "source": {...}, "chunks_created": int }
        or { "status": "error", "error": str }
    """
    if "file" not in request.files:
        return jsonify({"status": "error", "error": "No file provided."}), 400

    file = request.files["file"]

    if not file.filename:
        return jsonify({"status": "error", "error": "No file selected."}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "status": "error",
            "error": f"Unsupported file type. Please upload a PDF or DOCX file.",
        }), 400

    filename = secure_filename(file.filename)
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)

    try:
        file.save(filepath)
        result = assistant.ingestor.ingest_file(filepath, filename)
        return jsonify(result)
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


@app.route("/ingest-url", methods=["POST"])
def ingest_url():
    """
    Ingest content from a URL.

    Request JSON:
        { "url": str }

    Response JSON:
        { "status": "ok", "source": {...}, "chunks_created": int }
        or { "status": "error", "error": str }
    """
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()

    if not url:
        return jsonify({"status": "error", "error": "No URL provided."}), 400

    # Basic URL validation
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    result = assistant.ingestor.ingest_url(url)
    return jsonify(result)


@app.route("/sources", methods=["GET"])
def get_sources():
    """
    List all ingested sources.

    Response JSON:
        { "sources": [...] }
    """
    return jsonify({"sources": assistant.ingestor.get_sources_summary()})


@app.route("/clear-history", methods=["POST"])
def clear_history():
    """
    Clear conversation history for a session.

    Request JSON:
        { "session_id": str }
    """
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id", "default")
    assistant.clear_history(session_id)
    return jsonify({"status": "ok"})


@app.route("/clear-sources", methods=["POST"])
def clear_sources():
    """
    Delete all ingested documents and rebuild empty index.
    Also clears all conversation history since the context is gone.
    """
    assistant.ingestor.clear_all()
    return jsonify({"status": "ok"})


@app.route("/delete-source", methods=["POST"])
def delete_source():
    """
    Delete a single ingested source.
    Request JSON:
        { "source_type": str, "source_identifier": str }
    """
    data = request.get_json(silent=True) or {}
    source_type = data.get("source_type", "").strip().lower()
    source_identifier = data.get("source_identifier", "").strip()

    if not source_type or not source_identifier:
        return jsonify({"status": "error", "error": "Invalid request parameters."}), 400

    try:
        success = assistant.ingestor.delete_source(source_type, source_identifier)
        if success:
            return jsonify({"status": "ok"})
        else:
            return jsonify({"status": "error", "error": "Source not found."}), 404
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=5000)