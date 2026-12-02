import os
import shutil
import stat
from git import Repo
import uuid
from typing import Tuple

CLONE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/cloned_repos"))


def _handle_remove_readonly(func, path, exc):
    """Clear read-only bits on Windows (common inside .git/objects/pack) and retry."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


class GitService:
    @staticmethod
    def clone_repository(url: str, repo_id: str = None) -> Tuple[str, str]:
        """
        Clones a remote repository (or copies/uses an existing local path) into CLONE_DIR.
        Returns (repo_id, absolute_path).
        """
        clean_url = url.strip().rstrip("/\\")
        repo_id = repo_id or str(uuid.uuid4())
        repo_path = os.path.join(CLONE_DIR, repo_id)

        if not os.path.exists(CLONE_DIR):
            os.makedirs(CLONE_DIR, exist_ok=True)

        # If caller passed an already-cloned local path inside CLONE_DIR, reuse it directly
        if os.path.isdir(clean_url):
            abs_src = os.path.abspath(clean_url)
            if os.path.abspath(repo_path) == abs_src:
                return repo_id, abs_src
            GitService.cleanup_repository(repo_id)
            shutil.copytree(abs_src, repo_path, ignore_dangling_symlinks=True)
            return repo_id, repo_path

        # Clean up existing clone if it exists
        GitService.cleanup_repository(repo_id)

        print(f"Cloning {clean_url} into {repo_path}...")
        try:
            repo = Repo.clone_from(clean_url, repo_path, depth=50)  # depth 50 to allow PyDriller to show history

            # Check if empty
            if not repo.heads:
                raise Exception("Repository is empty.")

            return repo_id, repo_path
        except Exception as e:
            GitService.cleanup_repository(repo_id)
            raise Exception(f"Failed to clone repository: {str(e)}")

    @staticmethod
    def cleanup_repository(repo_id: str):
        repo_path = os.path.join(CLONE_DIR, repo_id)
        if os.path.exists(repo_path):
            shutil.rmtree(repo_path, onerror=_handle_remove_readonly)
