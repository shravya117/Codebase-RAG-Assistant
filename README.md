# Codebase RAG Assistant

A Streamlit + FastAPI application that lets you paste a GitHub repository URL (or just describe an idea) and then ask natural-language questions about the code. The backend performs retrieval-augmented generation (RAG) over the repo and uses Groq-hosted LLMs to answer with grounded explanations and file references.

## Key Features

- **Idea → Repo discovery**: Describe the project you need and the backend searches GitHub, ranks the results with Groq, and returns the most relevant repositories.
- **Automated ingestion**: Clones the selected repo, filters noisy directories/lockfiles, chunks source files, and builds a FAISS vector store using SentenceTransformers embeddings.
- **Question answering**: Retrieves top-matching code snippets and prompts the LLM to produce an explanation referencing the actual files.
- **Resilient GitHub search**: Caches query responses and applies retry/backoff logic to reduce rate-limit errors.

## Architecture Overview

```
Streamlit UI ───────> FastAPI backend
     │                    │
     │   /load_repo       │
     │   /ask             │──► RAG pipeline
     ▼                    │
User requests         Repo ingestion
```

Main components:

- `ui.py`: Streamlit chat interface that handles idea prompts, repo loading, and answer rendering.
- `backend.py`: FastAPI service with `/load_repo`, `/ask`, and `/find_repo` endpoints.
- `github_search.py`: Talks to GitHub Search API with caching/backoff.
- `repo_selector.py`: Prompts Groq to rank candidate repos for an idea.
- `chunk_code.py`: Walks the repo, excludes noisy folders/files, and chunks source text.
- `vector_store.py`: Encodes chunks with `paraphrase-MiniLM-L3-v2` and builds a FAISS index.
- `rag.py`: Retrieves relevant chunks and formats prompts for the LLM.
- `llm.py`: Groq client wrapper (loads credentials from `.env`/environment variables and rotates across model fallbacks).

## End-to-End Workflow

1. **User action**: Paste a GitHub URL or describe a project idea in the Streamlit chat.
2. **Idea search (optional)**: If no URL is provided, `/find_repo` calls `search_repositories()` which hits GitHub, then `select_repository()` which asks Groq to pick the best repo and provide alternates.
3. **Repo ingestion**: `/load_repo` clones the repo, reads supported files, chunks them, and builds a FAISS index stored in-memory.
4. **Question answering**: `/ask` encodes the question, retrieves top chunks, and calls Groq with those snippets for a grounded explanation. Sources are returned alongside the answer.

## Setup

1. **Clone & install**
   ```bash
   git clone <repo>
   cd Codebase-assistant
   python -m venv .venv
   .venv\Scripts\activate      # or source .venv/bin/activate on macOS/Linux
   pip install -r requirements.txt
   ```
2. **Environment variables**
   - Copy `.env.example` to `.env` and fill in your secrets:
     ```
     GROQ_API_KEY=sk_your_groq_token
     GITHUB_TOKEN=ghp_your_github_pat   # optional but recommended to avoid rate limits
     ```
   - The backend uses `python-dotenv` to load `.env`, so you can keep secrets out of the repo.
3. **Run services**

   ```bash
   # Terminal 1
   uvicorn backend:app --reload

   # Terminal 2
   streamlit run ui.py
   ```

4. Open http://localhost:8501 and start chatting.

## Usage Tips

- Paste a GitHub URL directly to load a specific repo.
- Type something like "find me a repo for restaurant management" to trigger the idea search + recommendation flow.
- After the "Repository indexed successfully" message, ask follow-up questions (“explain the architecture”, “where is authentication handled?”) and the model will cite matching files.

## Troubleshooting

- **`Missing GROQ_API_KEY` error**: Ensure `.env` contains `GROQ_API_KEY` or set it in your shell before launching `uvicorn`/`streamlit`.
- **GitHub 403 rate limit**: Set `GITHUB_TOKEN` and restart the backend; authenticated requests get a 5,000/hr quota.
- **`ModuleNotFoundError: dotenv`**: Run `pip install -r requirements.txt` inside the virtual environment.
- **Backend unreachable**: Confirm `uvicorn` is running on `127.0.0.1:8000` and restart if it crashed during cloning.
