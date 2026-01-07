import streamlit as st
import requests
from requests.exceptions import RequestException
import re
from pathlib import Path

BACKEND_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Codebase RAG Assistant", layout="wide")

st.title("💬 Codebase RAG Assistant")
st.caption("Paste a GitHub repository URL, then ask questions about the code")

# Session state
if "messages" not in st.session_state:
    st.session_state.messages = []

if "repo_loaded" not in st.session_state:
    st.session_state.repo_loaded = False

if "active_repo" not in st.session_state:
    st.session_state.active_repo = None

if "repo_info" not in st.session_state:
    st.session_state.repo_info = None


def safe_post(endpoint, params=None):
    params = params or {}
    try:
        return requests.post(f"{BACKEND_URL}{endpoint}", params=params)
    except RequestException:
        return None


def load_repository(repo_url=None, idea=None, repo_hint=None, show_spinner=True):
    if not repo_url and not idea:
        return False, "👋 Please paste a **GitHub repository URL** first.", None

    if show_spinner:
        st.markdown("🔄 **Cloning and indexing repository...**")

    params = {}
    if repo_url:
        params["repo_url"] = repo_url
    if idea:
        params["idea"] = idea

    response = safe_post("/load_repo", params)

    if response and response.status_code == 200:
        data = response.json()
        selected_repo = (
            data.get("repo")
            or ((data.get("recommended_repo") or {}).get("selected"))
            or repo_hint
        )

        st.session_state.repo_loaded = True
        st.session_state.active_repo = (selected_repo or {}).get("html_url") or repo_url
        if selected_repo:
            st.session_state.repo_info = selected_repo

        return True, data.get("status", "✅ Repository indexed successfully."), selected_repo

    if response is None:
        return False, "❌ Unable to reach the backend while cloning the repository.", None

    detail = response.text or "❌ Failed to load repository."
    return False, detail, None


def wants_repository_search(text):
    if not text:
        return False
    return bool(re.search(r"(search|find).+repo", text, re.IGNORECASE))


def find_repo_for_idea(idea_text):
    if not idea_text:
        return None, "👋 Please describe the idea so I can search for a repository."

    response = safe_post("/find_repo", {"idea": idea_text})

    if response and response.status_code == 200:
        return response.json(), None

    if response is None:
        return None, "❌ Unable to reach the backend while searching for repositories."

    try:
        detail = response.json().get("detail")
    except Exception:
        detail = None

    return None, detail or "❌ Failed to find a repository for that idea."


def format_repo_recommendations(recommendation):
    if not recommendation:
        return ""

    repos = recommendation.get("recommendations") or []
    if not repos:
        selected = recommendation.get("selected")
        repos = [selected] if selected else []

    if not repos:
        return ""

    lines = ["🔍 Recommended repositories (top matches):"]
    for idx, repo in enumerate(repos[:3], start=1):
        if not repo:
            continue
        name = repo.get("full_name") or repo.get("html_url") or "Unknown repository"
        desc = repo.get("description") or "No description provided."
        language = repo.get("language") or "Unknown language"
        stars = repo.get("stargazers_count")
        star_label = f" | ⭐ {stars}" if isinstance(stars, int) else ""
        url = repo.get("html_url", "")

        lines.append(
            f"{idx}. **{name}** ({language}{star_label})\n   {desc}\n   URL: {url}"
        )

    reason = recommendation.get("reason")
    if reason:
        lines.append(f"Reason: {reason}")

    return "\n\n".join(lines)


def extract_github_url(text):
    match = re.search(r"https?://github\.com/[^\s]+", text)
    return match.group(0) if match else None


def remove_url_from_prompt(text, url):
    if not url:
        return text.strip()
    return text.replace(url, "", 1).strip(" \n-:,")


def format_source_path(path):
    if not path:
        return "Unknown file"

    try:
        return str(Path(path).relative_to(Path.cwd()))
    except ValueError:
        return path


def render_sources(sources):
    if not sources:
        return

    st.markdown("**Top matching files**")
    for chunk in sources[:3]:
        file_path = format_source_path(chunk.get("metadata", {}).get("file"))
        st.markdown(f"- {file_path}")
        snippet = chunk.get("content", "").strip()
        if snippet:
            st.code(snippet[:400], language="text")


# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


# Chat input
user_input = st.chat_input("Paste GitHub repo URL or ask a question...")

if user_input:
    # User message
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        repo_url = extract_github_url(user_input)
        pending_question = remove_url_from_prompt(user_input, repo_url)
        reply_parts = []
        sources = []
        selected_repo_hint = None

        force_new_repo = wants_repository_search(user_input)

        # Reset when a new repo is provided
        if repo_url and repo_url != st.session_state.get("active_repo"):
            st.session_state.repo_loaded = False

        if force_new_repo:
            st.session_state.repo_loaded = False
            st.session_state.active_repo = None

        # Idea-driven discovery when no repo URL is present
        should_search_by_idea = (force_new_repo or not st.session_state.repo_loaded) and not repo_url

        if should_search_by_idea:
            idea_text = pending_question or user_input
            recommendation, error_message = find_repo_for_idea(idea_text)

            if error_message:
                reply_parts.append(error_message)
            else:
                recommendations = recommendation.get("recommendations") or []
                selected_repo = recommendations[0] if recommendations else recommendation.get("selected")
                selected_repo_hint = selected_repo
                repo_url = (selected_repo or {}).get("html_url")
                st.session_state.repo_info = selected_repo

                summary = format_repo_recommendations(recommendation)
                if summary:
                    reply_parts.append(summary)

                if idea_text:
                    pending_question = (
                        f"Explain how {selected_repo.get('full_name', 'this repository')} "
                        f"supports this idea: {idea_text}."
                        if selected_repo
                        else idea_text
                    )

        # Load repository if needed
        if repo_url and not st.session_state.repo_loaded:
            success, message, _ = load_repository(
                repo_url=repo_url,
                repo_hint=selected_repo_hint or st.session_state.repo_info,
            )
            if message:
                reply_parts.append(message)
            if not success:
                pending_question = ""

        # Ask question once repository is ready
        should_query = bool(pending_question) or not repo_url

        if st.session_state.repo_loaded and should_query:
            question_payload = pending_question if pending_question else user_input

            response = safe_post("/ask", {"question": question_payload})

            if response and response.status_code == 200:
                data = response.json()
                answer_text = data.get("answer", "No answer returned.")
                sources = data.get("sources", [])
                if not st.session_state.repo_info:
                    st.session_state.repo_info = data.get("repo")

                needs_reload = (
                    answer_text.strip().lower() == "no repository loaded yet."
                    and st.session_state.active_repo
                )

                if needs_reload:
                    st.session_state.repo_loaded = False
                    reply_parts.append("⚠️ Backend restarted. Reloading repository...")
                    reload_success, reload_message, _ = load_repository(
                        repo_url=st.session_state.active_repo,
                        repo_hint=st.session_state.repo_info,
                        show_spinner=False,
                    )

                    if reload_message:
                        reply_parts.append(reload_message)

                    if reload_success:
                        retry_response = safe_post("/ask", {"question": question_payload})

                        if retry_response and retry_response.status_code == 200:
                            data = retry_response.json()
                            answer_text = data.get("answer", "No answer returned.")
                            sources = data.get("sources", [])
                            if data.get("repo"):
                                st.session_state.repo_info = data.get("repo")
                        elif retry_response is None:
                            answer_text = None
                            reply_parts.append("❌ Unable to reach the backend while running the search.")
                        else:
                            answer_text = None
                            reply_parts.append("❌ Error while querying the backend.")

                if answer_text:
                    reply_parts.append(answer_text)
            elif response is None:
                reply_parts.append("❌ Unable to reach the backend while running the search.")
            else:
                reply_parts.append("❌ Error while querying the backend.")
        elif st.session_state.repo_loaded and not should_query:
            reply_parts.append("✅ Repository indexed successfully. Ask me anything about the code.")

        if not reply_parts:
            reply_parts.append("👋 Please paste a **GitHub repository URL** first.")

        reply = "\n\n".join(part for part in reply_parts if part)

        st.markdown(reply)
        render_sources(sources)
        st.session_state.messages.append({"role": "assistant", "content": reply})
