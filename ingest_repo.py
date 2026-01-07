import git
import os
import uuid

import git
import os
import uuid
import shutil

def clone_repo(repo_url, base_dir="/tmp/repos"):
    repo_id = str(uuid.uuid4())
    repo_path = os.path.join(base_dir, repo_id)

    # Ensure base dir exists
    os.makedirs(base_dir, exist_ok=True)

    # Safety: remove folder if it somehow exists
    if os.path.exists(repo_path):
        shutil.rmtree(repo_path)

    git.Repo.clone_from(repo_url, repo_path)
    return repo_path

