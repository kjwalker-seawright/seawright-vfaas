import os, sqlite3, json, time
from typing import List, Optional, Dict, Any
from .common.schemas import Job

DB_PATH = os.environ.get("VFASS_DB_PATH", "vfaas.db")

def _conn():
    return sqlite3.connect(DB_PATH)

def ensure_db():
    con = _conn()
    try:
        con.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            payload TEXT NOT NULL
        )
        """)
        con.commit()
    finally:
        con.close()

def save_job(job: Job) -> None:
    con = _conn()
    try:
        payload = job.model_dump_json()
        con.execute(
            "REPLACE INTO jobs(job_id, created_at, payload) VALUES(?,?,?)",
            (job.job_id, time.time(), payload),
        )
        con.commit()
    finally:
        con.close()

def get_job(job_id: str) -> Optional[Job]:
    con = _conn()
    try:
        cur = con.execute("SELECT payload FROM jobs WHERE job_id = ?", (job_id,))
        row = cur.fetchone()
        if not row:
            return None
        data = json.loads(row[0])
        return Job(**data)
    finally:
        con.close()

def list_jobs(limit: int = 50) -> List[Job]:
    con = _conn()
    try:
        cur = con.execute(
            "SELECT payload FROM jobs ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        )
        rows = cur.fetchall()
        return [Job(**json.loads(r[0])) for r in rows]
    finally:
        con.close()
