"""SQLite draft/review/task persistence. Unique proposal_id prevents duplicates."""
import json
import os
from pathlib import Path
import sqlite3
import uuid
from datetime import datetime, timezone

def db_path() -> Path:
    return Path(os.environ.get("PRESALE_DB", str(Path(__file__).with_name("data") / "presale.sqlite3")))

def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS proposals(
      id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending'
      CHECK(status IN ('pending','approved','rejected')), reviewer TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS tasks(
      id TEXT PRIMARY KEY, proposal_id TEXT UNIQUE NOT NULL REFERENCES proposals(id),
      payload TEXT NOT NULL, created_at TEXT NOT NULL);
    """)
    return conn

def now():
    return datetime.now(timezone.utc).isoformat()

def save_draft(payload: dict) -> str:
    proposal_id = uuid.uuid4().hex
    with connect() as db:
        db.execute("INSERT INTO proposals(id,payload,created_at) VALUES(?,?,?)",
                   (proposal_id, json.dumps(payload, ensure_ascii=False), now()))
    return proposal_id

def get_draft(proposal_id: str) -> dict:
    with connect() as db:
        row = db.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
        if not row:
            raise KeyError("Черновик не найден")
        return {"proposal_id": row["id"], "status": row["status"], "reviewer": row["reviewer"], **json.loads(row["payload"])}

def review(proposal_id: str, approved: bool, reviewer: str) -> dict:
    new = "approved" if approved else "rejected"
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status,reviewer FROM proposals WHERE id=?", (proposal_id,)).fetchone()
        if not row:
            raise KeyError("Черновик не найден")
        if row["status"] == "pending":
            db.execute("UPDATE proposals SET status=?, reviewer=? WHERE id=?", (new, reviewer, proposal_id))
        elif row["status"] != new:
            raise ValueError("Решение уже зафиксировано; создайте новый черновик.")
    return get_draft(proposal_id)

def create_task(proposal_id: str) -> dict:
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
        if not row:
            raise KeyError("Черновик не найден")
        if row["status"] != "approved":
            raise ValueError("Требуется явное согласование человеком.")
        old = db.execute("SELECT payload FROM tasks WHERE proposal_id=?", (proposal_id,)).fetchone()
        if old:
            return {"created": False, "task": json.loads(old["payload"])}
        proposal = json.loads(row["payload"])
        task = {"id": "DLV-" + uuid.uuid4().hex[:8].upper(), "proposal_id": proposal_id,
                "title": f"Подготовить пилот для {proposal['request']['company']}",
                "priority": "P1", "reviewer": row["reviewer"],
                "requirements": proposal["content"]["requirements"],
                "risks": proposal["content"]["risks"],
                "status": "ready_for_planning", "created_at": now()}
        db.execute("INSERT INTO tasks VALUES(?,?,?,?)", (task["id"], proposal_id, json.dumps(task, ensure_ascii=False), task["created_at"]))
        return {"created": True, "task": task}

