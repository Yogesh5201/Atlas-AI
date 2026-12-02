import sqlite3
import os
import json
from datetime import datetime
import threading

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data/jobs.sqlite"))

class JobStore:
    def __init__(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        with self.lock:
            with self.conn:
                self.conn.execute("""
                    CREATE TABLE IF NOT EXISTS jobs (
                        job_id TEXT PRIMARY KEY,
                        repository_id TEXT,
                        status TEXT,
                        stage TEXT,
                        progress INTEGER,
                        files_processed INTEGER,
                        total_files INTEGER,
                        message TEXT,
                        error TEXT,
                        created_at TEXT,
                        started_at TEXT,
                        completed_at TEXT
                    )
                """)

    def create_job(self, job_id: str, repo_id: str):
        now = datetime.utcnow().isoformat()
        with self.lock:
            with self.conn:
                self.conn.execute("""
                    INSERT INTO jobs (job_id, repository_id, status, stage, progress, files_processed, total_files, message, error, created_at, started_at, completed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (job_id, repo_id, 'pending', 'pending', 0, 0, 0, 'Job created', None, now, None, None))
                
    def update_job(self, job_id: str, **kwargs):
        allowed_keys = ['status', 'stage', 'progress', 'files_processed', 'total_files', 'message', 'error', 'started_at', 'completed_at']
        updates = []
        values = []
        for k, v in kwargs.items():
            if k in allowed_keys:
                updates.append(f"{k} = ?")
                values.append(v)
                
        if not updates:
            return
            
        values.append(job_id)
        query = f"UPDATE jobs SET {', '.join(updates)} WHERE job_id = ?"
        with self.lock:
            with self.conn:
                self.conn.execute(query, values)

    def get_job(self, job_id: str):
        with self.lock:
            cursor = self.conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            return None

job_store = JobStore()
