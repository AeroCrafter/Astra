"""Astra keeps one canonical Second Brain. Client files are never copied or changed."""

from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from datetime import datetime, timezone
import uuid

from archive import clean, gather
from models import ROOT, RUNTIME

import brain
import preferences

SCHEMA = """
CREATE TABLE IF NOT EXISTS astra_cursor (key TEXT PRIMARY KEY, version TEXT);
CREATE TABLE IF NOT EXISTS astra_link (
  origin TEXT PRIMARY KEY, cid INTEGER UNIQUE REFERENCES conversations(id) ON DELETE CASCADE,
  cwd TEXT, hidden INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS astra_handoff (
  thread TEXT PRIMARY KEY REFERENCES astra_threads(id) ON DELETE CASCADE,
  source TEXT NOT NULL, title TEXT NOT NULL, recent TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS astra_training (
  key TEXT PRIMARY KEY, prompt TEXT, answer TEXT, approved TEXT);
CREATE TABLE IF NOT EXISTS astra_threads (
  id TEXT PRIMARY KEY, title TEXT, created TEXT, touched TEXT);
CREATE TABLE IF NOT EXISTS astra_archived (
  thread TEXT PRIMARY KEY REFERENCES astra_threads(id) ON DELETE CASCADE, archived_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS astra_jobs (
  id TEXT PRIMARY KEY, thread TEXT REFERENCES astra_threads(id) ON DELETE CASCADE,
  prompt TEXT, attachments TEXT, state TEXT, phase TEXT, created TEXT, updated TEXT,
  reply TEXT DEFAULT '', files TEXT DEFAULT '[]', plan TEXT DEFAULT '{}', events TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS astra_jobs_by_thread ON astra_jobs(thread,created);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    with closing(sqlite3.connect(brain.DB_PATH, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db


def setup():
    os.umask(0o077)
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(brain.connect()) as db:
        db.executescript(SCHEMA)
        db.execute("PRAGMA journal_mode=WAL")
    brain.DB_PATH.chmod(0o600)


def snapshot(db):
    tmp = ROOT / f".context-{uuid.uuid4().hex}.tmp"
    brain.export_context(db, tmp)
    tmp.replace(ROOT / "context.json")


def update_projects(db):
    updated = 0
    for path in preferences.projects():
        if path.name.startswith((".", "00 ")) or not path.is_dir() or path.is_symlink():
            continue
        existing = db.execute("SELECT id,summary FROM projects WHERE path=?", (str(path),)).fetchone()
        if not existing and path.parent != ROOT.parent:
            gone = db.execute("SELECT id,path,summary FROM projects WHERE name=?", (path.name,)).fetchone()
            if gone and gone["path"] and not Path(gone["path"]).exists():
                db.execute(
                    "UPDATE projects SET path=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(path), gone[0])
                )
                updated += 1
                existing = gone
        if existing and existing["summary"]:
            continue
        text = ""
        doc = path / "README.md"
        if doc.is_file() and not doc.is_symlink() and doc.resolve().is_relative_to(path):
            with doc.open(errors="ignore") as f:
                lines = f.read(4096).splitlines()
            for line in lines:
                if len(line.strip()) >= 18 and not line.strip().startswith(
                    ("#", "|", "-", "!", "<", "[", ">", "`", "http", "*")
                ):
                    text = clean(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line))[:220]
                    break
        if not existing:
            db.execute(
                "INSERT INTO projects (name,path,summary,status) VALUES(?,?,?,'existing')",
                (path.name, str(path), text),
            )
        elif text:
            db.execute(
                "UPDATE projects SET summary=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (text, existing[0])
            )
        else:
            continue
        updated += 1
    if updated:
        db.execute("DELETE FROM search_index WHERE kind='project'")
        db.execute("INSERT INTO search_index SELECT * FROM knowledge_items WHERE kind='project'")
    return updated


def store_conversation(db, item):
    if not item:
        return 0
    source, external, title, msgs, cwd = item
    key = source + "/" + external
    row = db.execute("SELECT cid,hidden FROM astra_link WHERE origin=?", (key,)).fetchone()
    if row and row["hidden"]:
        return 0
    first = next((x[2] for x in msgs if x[2]), None)
    last = next((x[2] for x in reversed(msgs) if x[2]), first)
    digest = hashlib.sha256(json.dumps([key, title, msgs], ensure_ascii=False).encode()).hexdigest()
    if row:
        cid = row[0]
        old = db.execute("SELECT source_id,source_sha256 FROM conversations WHERE id=?", (cid,)).fetchone()
        if old[1] == digest:
            return 0
        # Keep earlier data when an actively written file is incomplete.
        if (
            len(msgs)
            < db.execute("SELECT count(*) FROM messages WHERE conversation_id=?", (cid,)).fetchone()[0]
        ):
            return 0
        db.execute(
            "DELETE FROM search_index WHERE kind='message' AND record_id IN (SELECT CAST(id AS TEXT) FROM messages WHERE conversation_id=?)",
            (cid,),
        )
        db.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        db.execute("UPDATE sources SET sha256=?,imported_at=? WHERE id=?", (digest, now(), old[0]))
        db.execute(
            "UPDATE conversations SET source_sha256=?,title=?,started_at=?,ended_at=? WHERE id=?",
            (digest, title, first, last, cid),
        )
    else:
        sid = db.execute(
            """INSERT INTO sources(sha256,kind,original_path,stored_path)
          VALUES(?,'conversation',?,'sqlite:messages')""",
            (digest, "local:" + key),
        ).lastrowid
        cid = db.execute(
            """INSERT INTO conversations(source_id,source,external_id,title,started_at,ended_at,source_sha256)
          VALUES(?,?,?,?,?,?,?)""",
            (sid, source, external, title, first, last, digest),
        ).lastrowid
        db.execute("INSERT INTO astra_link(origin,cid,cwd) VALUES(?,?,?)", (key, cid, cwd))
    db.executemany(
        "INSERT INTO messages(conversation_id,role,content,created_at,sequence) VALUES(?,?,?,?,?)",
        [(cid, role, body, date, n) for n, (role, body, date) in enumerate(msgs)],
    )
    db.execute(
        """INSERT INTO search_index SELECT 'message',cast(id as text),?,role||': '||content
                    FROM messages WHERE conversation_id=?""",
        (title, cid),
    )
    return 1


def sync():
    errors = []
    changed = 0
    with (RUNTIME / "sync.lock").open("w") as lock, connect() as db:
        fcntl.flock(lock, fcntl.LOCK_EX)
        known = dict(db.execute("SELECT key,version FROM astra_cursor"))
        with db:
            projects = update_projects(db)
        for key, ver, items in gather(known, ROOT / "inbox/conversations", errors, preferences.sources()):
            with db:
                for item in items:
                    changed += store_conversation(db, item)
                db.execute("INSERT OR REPLACE INTO astra_cursor VALUES(?,?)", (key, ver))
        if projects or changed:
            snapshot(db)
    result = dict(updated=changed, projects=projects, errors=errors, time=now())
    (RUNTIME / "sync.json").write_text(json.dumps(result))
    return result


def counts(db):
    return dict(
        **brain.stats(db),
        providers=dict(
            db.execute("""SELECT source,count(*) FROM conversations GROUP BY source ORDER BY count(*) DESC""")
        ),
        approved=db.execute("SELECT count(*) FROM astra_training").fetchone()[0],
    )


def search(db, query, limit=10):
    term = query.strip()[:160]
    if not term:
        return []
    if len(term) > 2:
        try:
            results = db.execute(
                """SELECT kind,record_id AS id,title,snippet(search_index,3,'','','…',50) AS text
              FROM search_index WHERE search_index MATCH ? ORDER BY rank LIMIT ?""",
                ('"' + term.replace('"', '""') + '"', limit),
            ).fetchall()
            if results:
                return [dict(r) for r in results]
        except sqlite3.OperationalError:
            pass
    return [
        dict(r)
        for r in db.execute(
            """SELECT kind,record_id AS id,title,
           substr(body,max(instr(lower(body),lower(?))-65,1),245) AS text FROM knowledge_items
           WHERE instr(lower(body),lower(?))>0 OR instr(lower(title),lower(?))>0 LIMIT ?""",
            (term, term, term, limit),
        )
    ]


def profile(db, portable=False):
    projects = []
    for p in db.execute("select name,path,summary from projects order by name"):
        active = bool(p["path"] and Path(p["path"]).exists())
        projects.append({"name": p["name"], "summary": p["summary"][:125], "available": active})
    return {
        "profile": dict(db.execute("SELECT key,value FROM profile")),
        "preferences": [r[0] for r in db.execute("SELECT preference FROM preferences")],
        "projects": projects,
        "experiences": [
            r[0] for r in db.execute("select summary from experiences order by created_at desc limit 10")
        ],
    }


def forget_local(db, thread):
    """Drop an Astra transcript, its FTS entries and approvals. Files can be moved to Trash separately."""
    if db.execute(
        "SELECT count(*) FROM astra_jobs WHERE thread=? AND state IN ('queued','running')", (thread,)
    ).fetchone()[0]:
        raise ValueError("Stop the running task first.")
    row = db.execute(
        """select c.id,c.source_id from conversations c join astra_link a
                      on c.id=a.cid where a.origin=? and c.source='Astra' """,
        ("Astra/" + thread,),
    ).fetchone()
    jobs = [r[0] for r in db.execute("select id from astra_jobs where thread=?", (thread,))]
    if row:
        db.execute(
            "DELETE FROM search_index WHERE kind='message' AND record_id IN (SELECT CAST(id AS TEXT) FROM messages WHERE conversation_id=?)",
            (row[0],),
        )
        db.execute("DELETE FROM sources WHERE id=?", (row[1],))
    db.execute(
        "delete from astra_training where key in (select id from astra_jobs where thread=?)", (thread,)
    )
    db.execute("delete from astra_threads where id=?", (thread,))
    snapshot(db)
    return jobs


def recall(db, text):
    card = profile(db)
    names = []
    for p in card["projects"]:
        name = p["name"].lower()
        if (
            name in text.lower()
            or (" " in name and len(name.split()[0]) >= 4 and name.rsplit(" ", 1)[0] in text.lower())
            or name.replace("_", " ") in text.lower()
        ):
            names.append(p["name"])
    terms = list(dict.fromkeys(names + re.findall(r"[A-Za-z0-9_-]{3,}|[\u4e00-\u9fff]{2,6}", text)))
    notes = []
    for term in terms[:5]:
        for hit in search(db, term, 4):
            if hit["kind"] == "message":
                r = db.execute(
                    """select role,content,source,created_at from messages m join conversations c
                     on m.conversation_id=c.id where m.id=?""",
                    (hit["id"],),
                ).fetchone()
                if not r or r["role"] != "user" or r["content"] == text or len(r["content"]) > 1200:
                    continue
                snippet = [r["source"], str(r["created_at"])[:10], r["content"][:220]]
                if snippet not in notes:
                    notes.append(snippet)
    if not names and not re.search(
        "项目|偏好|我是谁|知道我|记得|project|about me|之前|上次|我的", text, re.I
    ):
        card.pop("projects")
    elif names:
        card["projects"] = [p for p in card["projects"] if p["name"] in names]
    else:
        card["projects"] = [p["name"] for p in card["projects"] if p["available"]]
    if re.search("上次|之前|最近|last time|recent", text, re.I):
        for r in db.execute(
            """SELECT c.source,m.created_at,m.content FROM messages m
                       JOIN conversations c ON c.id=m.conversation_id WHERE role='user'
                       AND length(m.content) BETWEEN 8 AND 600 AND m.content!=?
                       ORDER BY m.created_at DESC LIMIT 4""",
            (text,),
        ):
            snip = [r[0], str(r[1])[:10], r[2][:220]]
            if snip not in notes:
                notes.append(snip)
    card["possible_past_requests"] = notes[:4]
    return card


def transfer(db, cid):
    record = db.execute(
        "SELECT source,title FROM conversations WHERE id=? AND source!='Astra'", (cid,)
    ).fetchone()
    if not record:
        raise ValueError("Conversation unavailable")
    recent = [
        dict(m)
        for m in db.execute(
            """SELECT role,substr(content,1,1500) AS content FROM messages
        WHERE conversation_id=? AND role IN ('user','assistant') ORDER BY sequence DESC LIMIT 8""",
            (cid,),
        )
    ][::-1]
    thread = uuid.uuid4().hex
    stamp = now()
    db.execute("INSERT INTO astra_threads VALUES(?,?,?,?)", (thread, record[1], stamp, stamp))
    db.execute(
        "INSERT INTO astra_handoff VALUES(?,?,?,?)",
        (thread, record[0], record[1], json.dumps(recent, ensure_ascii=False)),
    )
    return thread


def remember(db, note):
    note = clean(note)
    if not 1 <= len(note) <= 400 or "[redacted]" in note:
        raise ValueError("Use a short preference without credentials.")
    if not db.execute("select 1 from preferences where preference=?", (note,)).fetchone():
        key = "astra." + uuid.uuid4().hex
        n = db.execute(
            "insert into preferences(key,category,preference,source) values(?,'personal',?,'user')",
            (key, note),
        ).lastrowid
        db.execute(
            "insert into search_index select * from knowledge_items where kind='preference' and record_id=?",
            (str(n),),
        )
        snapshot(db)


def finish_archive(db, thread):
    msgs = []
    for j in db.execute("SELECT * FROM astra_jobs WHERE thread=? ORDER BY created", (thread,)):
        msgs.append(("user", clean(j["prompt"]), j["created"]))
        if j["state"] == "done":
            msgs.append(("assistant", clean(j["reply"]), j["updated"]))
    if msgs:
        store_conversation(db, ("Astra", thread, msgs[0][1][:60], msgs, ""))
        snapshot(db)


def approve(db, job, enable):
    if enable:
        row = db.execute("SELECT prompt,reply FROM astra_jobs WHERE state='done' AND id=?", (job,)).fetchone()
        if not row or not row[1]:
            raise ValueError("No answer.")
        db.execute(
            "INSERT OR REPLACE INTO astra_training VALUES(?,?,?,?)",
            (job, clean(row[0]), clean(row[1]), now()),
        )
    else:
        db.execute("DELETE FROM astra_training WHERE key=?", (job,))


def training_set(db):
    return "".join(
        json.dumps(
            {"messages": [{"role": "user", "content": p}, {"role": "assistant", "content": a}]},
            ensure_ascii=False,
        )
        + "\n"
        for p, a in db.execute("SELECT prompt,answer FROM astra_training ORDER BY approved")
    )


if __name__ == "__main__":
    setup()
    print(sync(), flush=True)
    with connect() as db:
        print(counts(db))
