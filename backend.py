from fastapi import FastAPI, HTTPException
from ingest_repo import clone_repo
from chunk_code import load_code_files, chunk_code
from vector_store import build_faiss
from rag import answer_question
from github_search import search_repositories, GitHubSearchError
from repo_selector import select_repository

app = FastAPI(title="Codebase RAG Backend")

VECTOR_DATA = {}


def recommend_repository(idea: str):
    if not idea or not idea.strip():
        raise HTTPException(status_code=400, detail="An idea or description is required.")

    try:
        candidates = search_repositories(idea, per_page=5)
    except GitHubSearchError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    if not candidates:
        raise HTTPException(status_code=404, detail="No repositories matched the provided idea.")

    return select_repository(idea, candidates)


@app.get("/")
def health():
    return {"status": "Backend running"}


@app.post("/load_repo")
def load_repo(repo_url: str | None = None, idea: str | None = None):
    """
    Clones and indexes a GitHub repository, optionally searching by idea first.
    """
    recommendation = None

    if not repo_url:
        if not idea:
            raise HTTPException(status_code=400, detail="Provide either repo_url or idea.")
        recommendation = recommend_repository(idea)
        repo_url = recommendation["selected"].get("html_url")

    if not repo_url:
        raise HTTPException(status_code=400, detail="Unable to determine repository URL.")

    repo_path = clone_repo(repo_url)

    docs = load_code_files(repo_path)
    chunks = chunk_code(docs)

    index, texts, meta = build_faiss(chunks)

    repo_info = recommendation["selected"] if recommendation else {"html_url": repo_url}

    VECTOR_DATA["index"] = index
    VECTOR_DATA["texts"] = texts
    VECTOR_DATA["meta"] = meta
    VECTOR_DATA["repo"] = repo_info

    response = {
        "status": "Repository indexed successfully",
        "files_indexed": len(chunks),
        "repo": repo_info,
    }

    if recommendation:
        response["recommended_repo"] = recommendation

    return response


@app.post("/find_repo")
def find_repo(idea: str):
    """Return a recommended repository for a free-form idea."""
    recommendation = recommend_repository(idea)
    return recommendation


@app.post("/ask")
def ask(question: str):
    """
    Answer questions based on indexed repository
    """
    if not VECTOR_DATA:
        return {"answer": "No repository loaded yet."}

    answer, sources = answer_question(
        question,
        VECTOR_DATA["index"],
        VECTOR_DATA["texts"],
        VECTOR_DATA["meta"],
        
    )

    return {
        "answer": answer,
        "sources": sources,
        "repo": VECTOR_DATA.get("repo"),
    }
