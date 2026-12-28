"""Portable subset of the Second Brain schema and local snapshot writer."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from models import ROOT

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "second_brain.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return db


def stats(db):
    return {
        table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("preferences", "experiences", "projects", "documents", "conversations", "messages")
    }


def export_context(db, path):
    def rows(query):
        return [dict(r) for r in db.execute(query)]

    data = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "profile": dict(db.execute("SELECT key,value FROM profile ORDER BY key")),
        "preferences": rows(
            "SELECT key,category,preference,details FROM preferences ORDER BY category,key,id"
        ),
        "projects": rows("SELECT name,path,summary,status,tags FROM projects ORDER BY name COLLATE NOCASE"),
        "recent_experiences": rows(
            "SELECT title,summary,details,started_at,ended_at,tags FROM experiences "
            "ORDER BY COALESCE(started_at,created_at) DESC LIMIT 50"
        ),
        "recent_conversations": rows(
            "SELECT source,title,started_at,ended_at FROM conversations "
            "ORDER BY COALESCE(started_at,'') DESC LIMIT 20"
        ),
        "statistics": stats(db),
        "retrieval": {"database": "data/second_brain.db"},
        "privacy": "Local personal data. Review before sharing.",
    }
    # Preserve compatibility with an existing standalone archive without importing its code.
    if (ROOT / "scripts" / "brain.py").is_file():
        data["retrieval"].update(
            search_command='python3 scripts/brain.py search "QUERY"',
            refresh_command="python3 scripts/brain.py context",
        )
    if (ROOT / "AGENT_INSTRUCTIONS.txt").is_file():
        data["retrieval"]["instructions"] = "AGENT_INSTRUCTIONS.txt"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
