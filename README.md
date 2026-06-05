# DocuQuery AI

**A Source-Based RAG (Retrieval-Augmented Generation) Assistant**

Upload PDFs, DOCX files, or provide URLs — DocuQuery AI ingests your sources, builds a searchable knowledge base, and answers questions grounded exclusively in your documents with proper source citations.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0+-green?logo=flask&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-0.3+-orange)
![FAISS](https://img.shields.io/badge/FAISS-Vector_Store-purple)

---

## Features

- **Multi-Source Ingestion** — Upload PDFs, DOCX files, or paste URLs. The system extracts, chunks, and indexes content automatically.
- **Source Citations** — Every answer includes collapsible source cards showing the originating document, page number, and a content snippet.
- **Conversation Memory** — Follow-up questions work naturally with session-based conversation history.
- **Dual LLM Support** — Choose between OpenRouter (free-tier models) and Google Gemini as your LLM backend.
- **Document Metadata Preservation** — Each chunk retains its source file, page number, URL, and document title through the entire pipeline.
- **Dark / Light Theme** — Toggle between themes with preference persistence.
- **Real-Time Feedback** — Toast notifications, upload progress, and typing indicators.

---

## Architecture

```
┌───────────────────────────────────────────────────────┐
│                  Flask App (app.py)                    │
│  /chat   /upload   /ingest-url   /sources   /clear    │
└──────┬────────────────┬────────────────────┬──────────┘
       │                │                    │
       ▼                ▼                    ▼
┌─────────────┐  ┌──────────────┐  ┌────────────────────┐
│  RAG Core   │  │  Ingestion   │  │   LLM Provider     │
│ragsystem.py │  │  ingest.py   │  │  llm_provider.py   │
│             │  │  PDF / DOCX  │  │ OpenRouter | Gemini │
│ - Retrieval │  │  URL (web)   │  └────────────────────┘
│ - History   │  │  - Parse     │
│ - Citations │  │  - Chunk     │
│ - Prompting │  │  - Embed     │
└─────────────┘  └──────────────┘

┌───────────────────────────────────────────────────────┐
│            FAISS Vector Store (faiss_index/)           │
│  Chunks with metadata: source_file, title, page,      │
│  source_type (pdf / docx / url), source_url            │
└───────────────────────────────────────────────────────┘
```

---

## Tech Stack

| Layer        | Technology                          |
|-------------|--------------------------------------|
| Frontend    | HTML5, CSS3, Vanilla JavaScript      |
| Backend     | Flask (Python)                       |
| RAG         | LangChain                           |
| Embeddings  | HuggingFace `all-MiniLM-L6-v2`      |
| Vector Store| FAISS (Facebook AI Similarity Search)|
| LLM         | OpenRouter (free) or Google Gemini   |
| PDF Parsing | PyPDF2                               |
| DOCX Parsing| python-docx                          |
| URL Scraping| trafilatura + BeautifulSoup          |

---

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/yourusername/docuquery-ai.git
cd docuquery-ai
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and add your API key:

```env
# Option A: OpenRouter (default, has free-tier models)
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=your-key-here

# Option B: Google Gemini
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key-here
```

### 4. Run the application

```bash
python app.py
```

Open **http://localhost:5000** in your browser.

### 5. Start querying

1. **Upload** a PDF or DOCX file using the upload button
2. **Or add** a URL by pasting it into the URL input
3. **Ask questions** — the assistant answers using only your documents
4. **View sources** — expand the citation cards below each answer

---

## Project Structure

```
docuquery-ai/
├── app.py              # Flask web server and API routes
├── ragsystem.py        # RAG engine with conversation memory
├── ingest.py           # Document ingestion pipeline (PDF/DOCX/URL)
├── llm_provider.py     # Pluggable LLM factory (OpenRouter/Gemini)
├── requirements.txt    # Python dependencies
├── .env.example        # Environment variable template
├── .gitignore
├── README.md
├── templates/
│   └── index.html      # Chat UI template
├── static/
│   ├── style.css       # Styles with dark/light themes
│   └── script.js       # Frontend logic
├── uploads/            # Temporary file storage (gitignored)
└── faiss_index/        # Vector store data (gitignored, built at runtime)
```

---

## Configuration

All configuration is via environment variables (`.env` file):

| Variable         | Default            | Description                           |
|------------------|--------------------|---------------------------------------|
| `LLM_PROVIDER`   | `openrouter`       | LLM backend: `openrouter` or `gemini` |
| `OPENROUTER_API_KEY` | —             | API key for OpenRouter                |
| `GEMINI_API_KEY` | —                  | API key for Google Gemini             |
| `CHUNK_SIZE`     | `1500`             | Text chunk size (characters)          |
| `CHUNK_OVERLAP`  | `200`              | Overlap between chunks                |
| `RETRIEVAL_K`    | `5`                | Number of chunks retrieved per query  |
| `EMBEDDING_MODEL`| `all-MiniLM-L6-v2` | HuggingFace embedding model          |

---

## How It Works

1. **Ingestion**: When you upload a document or provide a URL, the system:
   - Extracts text (per-page for PDFs, per-paragraph for DOCX, main content for URLs)
   - Splits text into overlapping chunks
   - Generates vector embeddings using a local sentence-transformer model
   - Stores embeddings in a FAISS index with full source metadata

2. **Querying**: When you ask a question:
   - The question is embedded and searched against the FAISS index
   - Top-k most relevant chunks are retrieved
   - Conversation history is included for context continuity
   - The LLM generates an answer grounded in the retrieved context
   - Source citations are extracted and deduplicated

3. **Citations**: Each answer includes expandable source cards showing:
   - Document title and type (PDF / DOCX / URL)
   - Page number (for PDFs)
   - A snippet of the matching content
   - Direct link (for URLs)

---

## License

This project is open source and available under the [MIT License](LICENSE).
