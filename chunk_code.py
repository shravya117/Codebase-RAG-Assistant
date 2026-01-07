import os

SUPPORTED_EXT = (
    ".py",
    ".js",
    ".ts",
    ".java",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cs",
    ".go",
    ".rs",
    ".kt",
    ".swift",
    ".rb",
    ".php",
    ".html",
    ".css",
    ".scss",
    ".sass",
    ".json",
    ".xml",
    ".dart",
    ".sh",
    ".bash",
    ".zsh",
    "Dockerfile",
    ".dockerignore",
    ".yml",
    ".yaml",
    ".env",
    ".ini",
    ".toml",
    ".md",
    ".txt",
)

EXCLUDED_DIRS = {"node_modules", ".git", "venv", "__pycache__", "build", "dist"}
EXCLUDED_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Pipfile.lock",
    "Cargo.lock",
    "composer.lock",
    "Gemfile.lock",
}


def load_code_files(repo_path):
    documents = []

    for root, _, files in os.walk(repo_path):
        normalized_root = os.path.normpath(root)
        parts = set(normalized_root.split(os.sep))
        if EXCLUDED_DIRS & parts:
            continue

        for file in files:
            if file in EXCLUDED_FILES:
                continue

            if file.endswith(SUPPORTED_EXT):
                path = os.path.join(root, file)
                try:
                    with open(path, "r", errors="ignore") as f:
                        code = f.read()
                except (OSError, UnicodeDecodeError):
                    continue

                documents.append({
                    "content": code,
                    "metadata": {"file": path}
                })
    return documents
def chunk_code(documents, chunk_size=500):
    chunks = []

    for doc in documents:
        text = doc["content"]
        for i in range(0, len(text), chunk_size):
            chunk = text[i:i+chunk_size]
            chunks.append({
                "content": chunk,
                "metadata": doc["metadata"]
            })
    return chunks
