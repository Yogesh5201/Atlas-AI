from pydriller import Repository
import os


class HistoricalAnalyzer:
    @staticmethod
    def analyze_evolution(repo_path: str, max_commits: int = 10):
        """Analyzes recent commits to determine architecture/complexity evolution."""
        if not os.path.exists(repo_path) or not os.path.exists(os.path.join(repo_path, ".git")):
            return {"error": "Valid local git repository not found at path."}

        evolution_data = []
        try:
            for commit in Repository(repo_path, order="reverse").traverse_commits():
                modified_files = [m.filename for m in commit.modified_files]
                lines_added = sum(m.added_lines for m in commit.modified_files)
                lines_deleted = sum(m.deleted_lines for m in commit.modified_files)
                net_churn = lines_added - lines_deleted
                if lines_added + lines_deleted > 200 or len(modified_files) > 8:
                    trend = f"High Churn (+{lines_added}/-{lines_deleted})"
                elif net_churn > 0:
                    trend = f"Expanding (+{lines_added}/-{lines_deleted})"
                elif net_churn < 0:
                    trend = f"Refactoring (+{lines_added}/-{lines_deleted})"
                else:
                    trend = f"Stable (+{lines_added}/-{lines_deleted})"

                evolution_data.append({
                    "commit_hash": commit.hash,
                    "author": commit.author.name,
                    "date": commit.committer_date.isoformat(),
                    "msg": commit.msg,
                    "files_changed_count": len(modified_files),
                    "files": modified_files[:5],
                    "lines_added": lines_added,
                    "lines_deleted": lines_deleted,
                    "complexity_trend": trend,
                })
                if len(evolution_data) >= max_commits:
                    break
        except Exception as e:
            return {"error": str(e)}

        return evolution_data
