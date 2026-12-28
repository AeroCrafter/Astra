"""A loopback UI with a per-user session secret. No external API or telemetry."""

from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import threading
import uuid

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.datastructures import UploadFile
import uvicorn
import psutil

from memory import (
    setup,
    connect,
    sync,
    counts,
    search,
    profile,
    training_set,
    approve,
    now,
    finish_archive,
    transfer,
    remember,
    forget_local,
)
import intake
from documents import DOCUMENTS, MAX_BYTES
from storage import scan
import preferences
import intent
from continuity import read_report
from archive import clean
from models import APP, ROOT, RUNTIME, LLM, inventory
from worker import loop, loads, JOBS, WAKE, CANCEL, STOP, ACTIVE
from media import IMAGES, AUDIO, VIDEOS, NOTES

PORT = int(os.environ.get("ASTRA_PORT", "39227"))
HOST = f"127.0.0.1:{PORT}"
WEB = APP / "web"
TOKEN_PATH = RUNTIME / "session.key"
TOKEN = ""
SYNC = threading.Lock()


def refresh():
    if SYNC.acquire(blocking=False):
        try:
            sync()
        finally:
            SYNC.release()


def auto_sync():
    while not STOP.is_set():
        try:
            refresh()
        except Exception as error:
            print("Sync:", type(error).__name__, flush=True)
        STOP.wait(180)


@asynccontextmanager
async def lifespan(app):
    global TOKEN
    setup()
    intake.expire()
    if not TOKEN_PATH.exists():
        TOKEN_PATH.write_text(secrets.token_urlsafe(40))
    TOKEN_PATH.chmod(0o600)
    TOKEN = TOKEN_PATH.read_text().strip()
    JOBS.mkdir(parents=True, exist_ok=True)
    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    threading.Thread(target=auto_sync, daemon=True).start()
    yield
    STOP.set()
    WAKE.set()
    thread.join(10)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def secure(req: Request, next_handler):
    if req.headers.get("host") != HOST or req.headers.get("origin", f"http://{HOST}") != f"http://{HOST}":
        return Response(status_code=403)
    if req.method == "POST" and req.headers.get("x-astra") != "local":
        return Response(status_code=403)
    allowed = ("/", "/app.js", "/app.css", "/favicon.ico", "/health", "/session")
    if req.url.path not in allowed and (
        not TOKEN or not secrets.compare_digest(req.cookies.get("astra", ""), TOKEN)
    ):
        return Response(status_code=401)
    r = await next_handler(req)
    r.headers["Cache-Control"] = "private, no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; media-src 'self' blob:; base-uri 'none'; form-action 'none'; connect-src 'self'"
    )
    return r


@app.post("/session")
async def login(req: Request):
    token = (await req.json()).get("key")
    if (
        not isinstance(token, str)
        or not token.isascii()
        or not TOKEN
        or not secrets.compare_digest(token, TOKEN)
    ):
        raise HTTPException(401)
    r = JSONResponse({"ok": True})
    r.set_cookie("astra", TOKEN, httponly=True, samesite="strict")
    return r


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.get("/health")
def health():
    return {"application": "astra-local", "ready": bool(TOKEN)}


@app.get("/")
@app.get("/app.js")
@app.get("/app.css")
def static(req: Request):
    return FileResponse(WEB / (req.url.path[1:] or "index.html"))


THEMES = ("system", "dark", "light", "glass")


def appearance():
    try:
        choice = (RUNTIME / "appearance").read_text().strip()
    except (OSError, ValueError):
        return "system"
    return choice if choice in THEMES else "system"


@app.post("/api/appearance")
async def set_appearance(req: Request):
    data = await req.json()
    choice = data.get("theme") if isinstance(data, dict) else None
    if choice not in THEMES:
        raise HTTPException(400, "Unknown appearance")
    tmp = RUNTIME / ("appearance-" + uuid.uuid4().hex)
    tmp.write_text(choice)
    tmp.replace(RUNTIME / "appearance")
    return {"theme": choice}


@app.get("/api/home")
def home():
    with connect() as db:
        threads = [
            dict(r)
            for r in db.execute("""SELECT t.*,(SELECT source FROM astra_handoff h WHERE h.thread=t.id) AS origin,(select state from astra_jobs where thread=t.id order by created desc limit 1) as state
                                                FROM astra_threads t WHERE NOT EXISTS (SELECT 1 FROM astra_archived a WHERE a.thread=t.id)
                                                ORDER BY touched DESC""")
        ]
        archived = db.execute("SELECT count(*) FROM astra_archived").fetchone()[0]
        sizes = counts(db)
        waiting = db.execute(
            "SELECT count(*) FROM astra_jobs WHERE state IN ('running','queued')"
        ).fetchone()[0]
        name = db.execute("select value from profile where key='name'").fetchone()
    last = RUNTIME / "sync.json"
    try:
        report = json.loads(last.read_text())
    except (OSError, ValueError):
        report = {}
    return dict(
        name=name[0] if name else "",
        theme=appearance(),
        threads=threads,
        archived=archived,
        memory=sizes,
        extensions=sorted(intake.TYPES),
        sync=report,
        refreshing=SYNC.locked(),
        queue=waiting,
        models=inventory(),
        director=LLM.is_dir(),
        choreographer=(RUNTIME / "training/dance-v1/adapter/enabled").exists(),
        ram=round(psutil.virtual_memory().total / 1024**3),
        free=round(shutil.disk_usage(RUNTIME).free / 1e9),
    )


def identifier(x):
    if not isinstance(x, str) or not re.fullmatch("[0-9a-f]{32}", x):
        raise HTTPException(400, "Invalid id")
    return x


def must_job(db, key):
    r = db.execute("select * from astra_jobs where id=?", (identifier(key),)).fetchone()
    if not r:
        raise HTTPException(404)
    return loads(r)


def stage_progress(phase, log):
    """Show the two actual diffusion passes, then decoding. Never present 100% before muxing."""
    if phase.startswith("Animating shot") or phase == "Generating sound":
        passes = re.findall(r"Denoising:\s*(\d+)%[|][^|]*[|]\s*\d+/(\d+)", log)
        if not passes:
            return phase, None
        pct, steps = map(int, passes[-1])
        if steps in (1, 2, 3):
            if pct == 100:
                return "Decoding video and sound", None
            return phase + " · Detail pass", pct
        return phase + " · Motion pass", pct
    if phase.startswith("Creating frame"):
        matches = re.findall(r"\b(\d{1,3})%\|", log)
        return phase, int(matches[-1]) if matches else None
    return phase, None


@app.get("/api/thread/{thread}")
def thread(thread: str):
    with connect() as db:
        jobs = [
            loads(r)
            for r in db.execute(
                """select j.*, exists(select 1 from astra_training a where a.key=j.id) as approved
                                      from astra_jobs j where thread=? order by created""",
                (identifier(thread),),
            )
        ]
        for j in jobs:
            if j["state"] == "done" and j["plan"].get("dance"):
                j["joins"] = read_report(JOBS / j["id"])
            if j["state"] == "running":
                p = JOBS / j["id"] / "stream.txt"
                if p.is_file() and j["phase"] == "Thinking":
                    j["preview"] = p.read_text(errors="ignore")
                log = JOBS / j["id"] / "engine.log"
                if log.is_file():
                    with log.open("rb") as f:
                        f.seek(max(log.stat().st_size - 1500, 0))
                        tail = f.read().decode(errors="ignore")
                        if j["phase"] in tail:
                            tail = tail.rsplit(j["phase"], 1)[-1]
                        j["phase"], j["progress"] = stage_progress(j["phase"], tail)
        return jobs


def validate_media(path):
    with path.open("rb") as file:
        prefix = file.read(16)
    if path.suffix in DOCUMENTS:
        if path.stat().st_size > MAX_BYTES:
            raise HTTPException(400, "Documents must be under 32 MB.")
        if not prefix.startswith(b"%PDF" if path.suffix == ".pdf" else b"PK"):
            raise HTTPException(400, "File content does not match its document type.")
    elif path.suffix in NOTES:
        from archive import clean

        if path.stat().st_size > 2 * 1024**2:
            raise HTTPException(400, "Use a text file under 2 MB.")
        text = path.read_text(errors="ignore")
        if "[redacted]" in clean(text) and "[redacted]" not in text:
            raise HTTPException(
                400,
                "The file appears to contain private credentials. Remove them and try again.",
            )
    if path.suffix in IMAGES:
        from PIL import Image

        try:
            with Image.open(path) as im:
                if im.width * im.height > 38000000:
                    raise ValueError()
                im.verify()
        except Exception:
            raise HTTPException(400, "Invalid or very large image.")
    elif path.suffix in AUDIO | VIDEOS:
        if not (
            prefix[4:8] in [b"ftyp", b"moov", b"wide", b"mdat"]
            or prefix.startswith((b"RIFF", b"FORM", b"ID3", b"fLaC", b"\xff", b"\x1aE\xdf\xa3"))
        ):
            raise HTTPException(400, "Unsupported media header.")


def enqueue(task, prompt, thread, attachments):
    stamp = now()
    with connect() as db:
        if thread:
            if not db.execute("select 1 from astra_threads where id=?", (identifier(thread),)).fetchone():
                raise HTTPException(404, "Unknown conversation")
        else:
            thread = uuid.uuid4().hex
            db.execute(
                "INSERT INTO astra_threads VALUES(?,?,?,?)",
                (thread, " ".join(prompt.split())[:48], stamp, stamp),
            )
        db.execute("DELETE FROM astra_archived WHERE thread=?", (thread,))
        db.execute("UPDATE astra_threads SET touched=? WHERE id=?", (stamp, thread))
        db.execute(
            """INSERT INTO astra_jobs(id,thread,prompt,attachments,state,phase,created,updated)
                      VALUES(?,?,?,?,'queued','Queued',?,?)""",
            (task, thread, prompt, json.dumps(attachments), stamp, stamp),
        )
        finish_archive(db, thread)
    WAKE.set()
    return dict(thread=thread, id=task)


@app.get("/api/intake/{token}")
def preview_attachment(token: str):
    return Response(intake.thumbnail(token), media_type="image/png")


@app.post("/api/intake/{token}/discard")
def discard_attachment(token: str):
    intake.discard(token)
    return {"ok": True}


@app.post("/api/send")
async def send(req: Request):
    if int(req.headers.get("content-length", 0)) > 1024**3:
        raise HTTPException(413, "Attachments must be under 1 GB.")
    task = uuid.uuid4().hex
    folder = JOBS / task
    folder.mkdir(mode=0o700)
    try:
        async with req.form(max_files=10, max_fields=30, max_part_size=65536) as form:
            prompt = str(form.get("prompt") or "").strip()
            if not 1 <= len(prompt) <= 14000:
                raise HTTPException(400, "Enter a message of up to 14,000 characters.")
            thread = str(form.get("thread") or "")
            files = []
            consumed = []
            total = 0
            for kind, f in form.multi_items():
                if kind not in {"files", "assets", "staged"}:
                    continue
                if len(files) >= 10:
                    raise HTTPException(400, "Up to 10 attachments per message.")
                if kind == "files" and isinstance(f, UploadFile):
                    ext = intake.extension(f.filename)
                    dest = folder / f"Input-{len(files) + 1:02}{ext}"
                    with dest.open("xb") as out:
                        while chunk := await f.read(2**20):
                            if total + out.tell() + len(chunk) > intake.LIMIT:
                                raise HTTPException(413, "Attachments must be under 1 GB in total.")
                            out.write(chunk)
                elif kind == "staged" and isinstance(f, str):
                    src = intake.staged(f)
                    dest = folder / f"Input-{len(files) + 1:02}{src.suffix.lower()}"
                    intake.link(src, dest)
                    consumed.append(f)
                elif kind == "assets" and isinstance(f, str):
                    origin, _, name = f.partition("/")
                    with connect() as db:
                        previous = must_job(db, origin)
                    if (
                        previous["thread"] != thread
                        or name not in previous["files"] + previous["attachments"]
                        or Path(name).name != name
                    ):
                        raise HTTPException(403)
                    dest = folder / f"Input-{len(files) + 1:02}{intake.extension(name)}"
                    intake.link(JOBS / origin / name, dest)
                else:
                    raise HTTPException(400, "Invalid attachment.")
                total += dest.stat().st_size
                if total > intake.LIMIT:
                    raise HTTPException(413, "Attachments must be under 1 GB in total.")
                validate_media(dest)
                files.append(dest.name)
            result = enqueue(task, prompt, thread, files)
            for token in consumed:
                intake.discard(token)
            return result
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


@app.post("/api/task/{key}/{op}")
def manage(key: str, op: str):
    with connect() as db:
        j = must_job(db, key)
        if op == "stop":
            if j["state"] in ("queued", "running"):
                CANCEL.add(key)
                if j["state"] == "queued":
                    db.execute(
                        "UPDATE astra_jobs SET state='cancelled',phase='Stopped' WHERE id=?",
                        (key,),
                    )
        elif op in ("approve", "revoke") and j["state"] == "done" and j["plan"].get("action") == "chat":
            approve(db, key, op == "approve")
        elif op == "retry" and j["state"] in ("error", "cancelled", "interrupted") and key != ACTIVE["id"]:
            CANCEL.discard(key)
            db.execute(
                "UPDATE astra_jobs SET state='queued',phase='Queued',reply='',events='[]',updated=? WHERE id=?",
                (now(), key),
            )
        elif op == "reveal":
            subprocess.Popen(["/usr/bin/open", str(JOBS / key)])
        else:
            raise HTTPException(409)
    WAKE.set()
    return {"ok": True}


@app.get("/api/archived")
def archived_chats():
    with connect() as db:
        return [
            dict(r)
            for r in db.execute(
                "SELECT t.id,t.title,a.archived_at FROM astra_archived a "
                "JOIN astra_threads t ON t.id=a.thread ORDER BY a.archived_at DESC"
            )
        ]


@app.post("/api/thread/{thread}/{action}")
def archive_chat(thread: str, action: str):
    thread = identifier(thread)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM astra_threads WHERE id=?", (thread,)).fetchone():
            raise HTTPException(404, "Unknown chat.")
        if action == "archive":
            db.execute("INSERT OR REPLACE INTO astra_archived VALUES (?,?)", (thread, now()))
        elif action == "restore":
            db.execute("DELETE FROM astra_archived WHERE thread=?", (thread,))
            db.execute("UPDATE astra_threads SET touched=? WHERE id=?", (now(), thread))
        else:
            raise HTTPException(400, "Unknown action.")
    return {"ok": True}


@app.get("/api/storage")
def storage_info(thread: str = ""):
    with connect() as db:
        return scan(db, RUNTIME, thread=identifier(thread) if thread else "")


@app.post("/api/storage/{category}")
def cleanup(category: str, thread: str = ""):
    if category not in ("cache", "logs"):
        raise HTTPException(400, "Unknown storage category.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        return scan(db, RUNTIME, category, identifier(thread) if thread else "")


@app.post("/api/hide/{thread}")
def remove(thread: str):
    thread = identifier(thread)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            keys = forget_local(db, thread)
        except ValueError as error:
            raise HTTPException(409, str(error))
    # Retain output files for recovery, outside the searchable index.
    for key in keys:
        path = JOBS / identifier(key)
        if path.is_dir():
            archived = RUNTIME / "removed" / thread
            archived.mkdir(parents=True, exist_ok=True)
            path.rename(archived / key)
    return {"ok": True}


@app.get("/api/file/{key}/{name}")
def asset(key: str, name: str, download: bool = False):
    with connect() as db:
        j = must_job(db, key)
    if name not in j["files"] + j["attachments"] or Path(name).name != name:
        raise HTTPException(404)
    p = JOBS / key / name
    if p.is_symlink() or not p.is_file():
        raise HTTPException(404)
    attachment = download or p.suffix in NOTES
    return FileResponse(
        p,
        filename=p.name if attachment else None,
        media_type="application/octet-stream" if attachment else None,
    )


@app.get("/api/search")
def history(q: str = ""):
    with connect() as db:
        return search(db, q, 30)


@app.get("/api/past")
def past(q: str = ""):
    with connect() as db:
        rows = db.execute(
            """SELECT id,title,source,coalesce(ended_at,started_at,'') AS time
                FROM conversations WHERE source!='Astra'
                AND (instr(lower(title),lower(?))>0 OR instr(lower(source),lower(?))>0)
                ORDER BY time DESC LIMIT 200""",
            (q[:160], q[:160]),
        )
        return [dict(r) for r in rows]


@app.post("/api/continue/{cid}")
def resume(cid: int):
    with connect() as db:
        try:
            return {"thread": transfer(db, cid)}
        except ValueError:
            raise HTTPException(404, "Conversation unavailable.")


@app.get("/api/library")
def library():
    result = []
    with connect() as db:
        for j in db.execute(
            "SELECT id,thread,prompt,files,reply,json_extract(plan,'$.continuity'),json_extract(plan,'$.native_motion') FROM astra_jobs WHERE state='done' and files<>'[]' ORDER BY created DESC"
        ):
            result.extend(
                {
                    "key": j[0],
                    "thread": j[1],
                    "title": j[2][:48],
                    "continuous": j[5] == "motion-25",
                    "native": bool(j[6]),
                    "name": f,
                    "detail": j[4][:70] if f.endswith(".mp4") else "",
                    "joins": read_report(JOBS / j[0]) if f.endswith(".mp4") else [],
                }
                for f in json.loads(j[3])
                if not f.startswith("Shot-")
            )
    return result


@app.post("/api/intent")
async def planned_action(req: Request):
    data = await req.json()
    if not isinstance(data, dict) or not isinstance(data.get("prompt"), str):
        raise HTTPException(400)
    files = data.get("files", [])
    if not isinstance(files, list) or len(files) > 10 or not all(isinstance(f, str) for f in files):
        raise HTTPException(400)
    parsed = intent.parse(data["prompt"][:14000], files)
    return {"target": parsed["target"], "summary": intent.summary(parsed)}


@app.get("/api/sources")
def source_settings():
    return {"available": preferences.CLIENTS, "selected": preferences.sources()}


@app.post("/api/sources")
async def update_sources(req: Request):
    body = await req.json()
    try:
        saved = preferences.set_sources(body.get("clients") if isinstance(body, dict) else None)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    threading.Thread(target=refresh, daemon=True).start()
    return {"selected": saved}


@app.get("/api/memory")
def memory():
    with connect() as db:
        return profile(db)


@app.post("/api/remember")
async def note_add(req: Request):
    note = (await req.json()).get("note", "")
    with connect() as db:
        try:
            remember(db, note)
        except ValueError as e:
            raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/import")
async def imported(req: Request):
    from archive import exports

    async with req.form(max_files=1, max_part_size=256 * 1024**2) as form:
        doc = form.get("file")
        suffix = Path(doc.filename).suffix.lower()
        if suffix not in (".json", ".jsonl", ".md", ".txt") or doc.size > 256 * 1024**2:
            raise HTTPException(400, "Select a conversation export in JSON, JSONL, TXT or Markdown.")
        from memory import store_conversation, snapshot
        import hashlib

        ident = hashlib.sha256(doc.filename.encode()).hexdigest()[:20]
        path = RUNTIME / ("import-" + uuid.uuid4().hex + suffix)
        try:
            with path.open("wb") as out:
                while chunk := await doc.read(2**20):
                    out.write(chunk)
            items = exports(path)
            if not any(items):
                raise ValueError()
            with connect() as db:
                count = 0
                for item in items:
                    if item:
                        source, key, title, messages, cwd = item
                        count += store_conversation(
                            db,
                            (
                                source,
                                key.replace(path.name, ident),
                                title.replace(path.stem, "Imported chat"),
                                messages,
                                cwd,
                            ),
                        )
                snapshot(db)
            return {"count": count}
        except (ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(400, "No readable messages found in this export.")
        finally:
            path.unlink(missing_ok=True)


@app.post("/api/sync")
def manual():
    refresh()
    return {"ok": True}


@app.get("/api/portable/{thread}")
def portable(thread: str):
    with connect() as db:
        records = db.execute(
            """SELECT prompt,reply,state,files FROM astra_jobs WHERE thread=? ORDER BY created""",
            (identifier(thread),),
        ).fetchall()
        if not records:
            raise HTTPException(404)
        item = profile(db, True)
        item["messages"] = []
        handoff = db.execute("select recent from astra_handoff where thread=?", (thread,)).fetchone()
        if handoff:
            item["messages"] = json.loads(handoff[0])
        for rec in records:
            item["messages"].append(dict(role="user", content=clean(rec[0])))
            if rec[2] == "done":
                item["messages"].append(
                    dict(
                        role="assistant",
                        content=clean(rec[1]),
                        files=json.loads(rec[3]),
                    )
                )
    return Response(
        json.dumps(item, ensure_ascii=False, indent=2),
        media_type="application/octet-stream",
        headers={"Content-Disposition": 'attachment; filename="Astra-handoff.json"'},
    )


@app.get("/api/export/{kind}")
def export(kind: str):
    with connect() as db:
        if kind == "profile":
            text = json.dumps(profile(db, True), ensure_ascii=False, indent=2)
            name = "Astra-context.json"
        elif kind == "connector":
            text = json.dumps(
                {
                    "mcpServers": {
                        "astra-memory": {
                            "command": str(RUNTIME / "env/core/bin/python"),
                            "args": [str(APP / "bridge.py")],
                            "env": {"ASTRA_HOME": str(ROOT)},
                        }
                    }
                },
                ensure_ascii=False,
                indent=2,
            )
            name = "Astra-local-MCP.json"
        elif kind == "approved":
            text = training_set(db)
            name = "Astra-approved.jsonl"
        else:
            raise HTTPException(404)
    return Response(
        text,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


if __name__ == "__main__":
    os.umask(0o077)
    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False, log_level="warning")
