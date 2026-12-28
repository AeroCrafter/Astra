"""Read only visible messages from local AI clients. Never touch their auth stores."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from contextlib import closing
import zstandard

HOME = Path.home()
BLOCK = re.compile(
    r"-----BEGIN [^-]*PRIVATE KEY-----[\s\S]*?(?:-----END [^-]*PRIVATE KEY-----|\Z)|data:[^,\s]+;base64,[\w+/=]+",
    re.I,
)
TOKEN = re.compile(r"""(?ix)
 (?:sk-(?:proj-)?|gh[pousr]_|github_pat_|hf_|xox[baprs]-|AKIA|AIza|glpat-|sk_live_|rk_live_|pk_live_|eyJ)[a-z\d_.+/=-]{12,}
 |(?:https?|ssh)://[^\s/@:]+:[^\s/@]+@[^\s]+
 |(?:[a-z\d_\-]*(?:token|api[_-]?key|access[_-]?key|secret|password|passwd|passphrase|credentials|authorization|cookie|私钥|密钥|密码|验证码|口令|令牌)["']?\s*(?:是|为|等于|[:：=]|\s)\s*["']?(?:bearer\s+)?[^\s,"'，。；]{3,})
 |\bbearer\s+[^\s"'\x60]+|\b[a-z\d+/=_-]{50,}\b
""")
ROLES = {
    "user": "user",
    "human": "user",
    "用户": "user",
    "assistant": "assistant",
    "ai": "assistant",
    "bot": "assistant",
    "助手": "assistant",
    "model": "assistant",
    "gemini": "assistant",
}


def clean(text):
    if not isinstance(text, str):
        return ""
    return TOKEN.sub("[redacted]", BLOCK.sub("[redacted]", text)).replace("\x00", "").strip()


def stamp(value):
    if isinstance(value, (int, float)):
        if value > 10**11:
            value /= 1000
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return str(value) if value else None


def extract(value):
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        return ""
    out = []
    for p in value:
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, dict) and p.get("type", "text") in {"text", "input_text", "output_text"}:
            out.append(p.get("text") or "")
    return "\n".join(out)


def message(role, value, when=None):
    role = ROLES.get(str(role).lower())
    body = extract(value).strip()
    if (
        not role
        or not body
        or body.startswith(
            (
                "<environment_context>",
                "# AGENTS.md instructions",
                "<turn_aborted>",
                "<subagent_notification>",
                "<system-reminder>",
                "The following is a summary of",
                "<local-command-",
            )
        )
    ):
        return None
    if body.startswith("<send_user_message"):
        body = re.sub(r"</?send_user_message[^>]*>", "", body).strip()
    body = re.sub(r"<oai-mem-citation>[\s\S]*?</oai-mem-citation>", "", body)
    body = re.sub(r"(?is)<think>.*?(?:</think>|$)", "", body)
    body = clean(body)
    if body:
        return role, body, stamp(when)


def conversation(src, key, rows, title="", cwd=""):
    msgs = [m for m in rows if m]
    if not any(m[0] == "user" for m in msgs):
        return None
    subject = clean(title) or next(m[1] for m in msgs if m[0] == "user")
    return (src, str(key), " ".join(subject.split())[:88], msgs, str(cwd or ""))


def readonly(path):
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=4)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    return db


def codex(known):
    state = HOME / ".codex/state_5.sqlite"
    history = HOME / ".codex/thread_history_1.sqlite"
    if not (state.is_file() and history.is_file()):
        return
    with closing(readonly(state)) as index, closing(readonly(history)) as db:
        rev = dict(db.execute("select thread_id,items_revision from thread_history_projection_state"))
        for t in index.execute(
            "SELECT id,title,cwd FROM threads WHERE source NOT LIKE '%subagent%' AND source!='exec'"
        ):
            key = "codex/" + t["id"]
            version = rev.get(t["id"])
            if version and known.get(key) == version:
                continue
            msgs = []
            for row in db.execute(
                """SELECT item_json,created_at_ms,item_type FROM thread_items
                WHERE thread_id=? AND item_type IN ('userMessage','agentMessage') ORDER BY rollout_ordinal""",
                (t["id"],),
            ):
                o = json.loads(row[0])
                if row[2] == "userMessage":
                    msgs.append(message("user", o.get("content"), row[1]))
                elif o.get("phase") in ("final_answer", None):
                    msgs.append(message("assistant", o.get("text"), row[1]))
            yield key, version, [conversation("Codex", t["id"], msgs, t["title"], t["cwd"])]


def opencode(known):
    path = HOME / ".local/share/opencode/opencode.db"
    if not path.is_file():
        return
    with closing(readonly(path)) as db:
        for t in db.execute("select id,title,directory,time_updated from session_v2 where parent_id is null"):
            key = "opencode/" + t["id"]
            ver = str(t["time_updated"])
            if ver == known.get(key):
                continue
            msgs = []
            for r in db.execute(
                "select * from session_message where session_id=? and type in ('user','assistant') order by seq",
                (t["id"],),
            ):
                d = json.loads(r["data"])
                body = (
                    d.get("text")
                    or d.get("content")
                    or [
                        json.loads(v[0])
                        for v in db.execute(
                            "select data from session_part where message_id=? and type='text' order by ordinal",
                            (r["id"],),
                        )
                    ]
                )
                msgs.append(message(r["type"], body, r["time_created"]))
            yield key, ver, [conversation("OpenCode", t["id"], msgs, t["title"], t["directory"])]


def ollaman(known):
    path = HOME / "Library/Application Support/com.jaeger.ollaman.app/chat.db"
    if not path.is_file():
        return
    with closing(readonly(path)) as db:
        for t in db.execute(
            "select id,title,updated_at,messages from agent_sessions join agent_session_messages on id=session_id"
        ):
            key = "ollaman/" + t["id"]
            if str(t["updated_at"]) == known.get(key):
                continue
            msgs = [
                message(m.get("role"), m.get("content"), t["updated_at"]) for m in json.loads(t["messages"])
            ]
            yield key, str(t["updated_at"]), [conversation("Ollaman", t["id"], msgs, t["title"])]


def lines(p):
    with p.open("rb") as f:
        stream = zstandard.open(f, mode="rt", encoding="utf-8") if p.suffix == ".zstd" else f
        for line in stream:
            if line.strip():
                yield json.loads(line)


def client(src, p):
    msgs = []
    title = cwd = ""
    ident = p.stem
    if src == "LM Studio":
        doc = json.loads(p.read_text())
        title = doc.get("name")
        for m in doc.get("messages", []):
            vs = m.get("versions", [])
            if not vs:
                continue
            v = vs[m.get("currentlySelected", 0)]
            body = v.get("content") or [
                block
                for s in v.get("steps", [])
                if s.get("type") == "contentBlock"
                and (s.get("style") or {}).get("type") not in {"thinking", "reasoning"}
                for block in s.get("content", [])
            ]
            msgs.append(message(v.get("role"), body, v.get("createdAt", doc.get("createdAt"))))
    elif src == "Gemini CLI":
        doc = json.loads(p.read_text())
        for m in doc.get("messages", []):
            msgs.append(message(m.get("type"), m.get("content"), m.get("timestamp")))
    elif src == "Aider":
        for text in re.split(r"(?m)^#### ", p.read_text(errors="replace"))[1:]:
            prompt, _, reply = text.partition("\n")
            msgs.extend(
                [
                    message("user", prompt),
                    message("assistant", re.sub(r"(?m)^(?:> |# aider chat started).*$", "", reply)),
                ]
            )
    else:
        for d in lines(p):
            t = d.get("type")
            when = d.get("timestamp", d.get("time"))
            if src == "DeepSeek":
                info = d.get("data", {})
                if t == "session":
                    if d.get("delegationDepth") or d.get("parentSession"):
                        return []
                    ident, cwd = d["id"], d.get("cwd")
                elif t == "user/message" and info.get("source", {}).get("kind") == "user":
                    msgs.append(message("user", info["content"], when))
                elif t == "assistant/message":
                    msgs.append(message("assistant", info["message"]["content"], when))
            elif src == "Grok" and t in ("user", "assistant"):
                ident = p.parent.name
                msgs.append(message(t, d.get("content"), when))
            elif src == "WorkBuddy" and t == "message":
                cwd = d.get("cwd")
                msgs.append(message(d.get("role"), d.get("content"), when))
            elif (
                src == "Claude Code"
                and t in ("user", "assistant")
                and not d.get("isSidechain")
                and not d.get("isMeta")
            ):
                cwd = d.get("cwd")
                msgs.append(message(t, d.get("message", {}).get("content"), when))
    return [conversation(src, ident, msgs, title, cwd)]


def exports(p):
    if p.suffix in (".txt", ".md"):
        pieces = re.split(
            r"(?im)^(human|user|assistant|ai|用户|助手)\s*[:：]\s*", p.read_text(encoding="utf-8-sig")
        )
        msgs = [message(k, v) for k, v in zip(pieces[1::2], pieces[2::2])]
        if not any(msgs):
            raise ValueError("role headings required")
        return [conversation("Text", p.name, msgs, p.stem)]
    data = list(lines(p)) if p.suffix == ".jsonl" else json.loads(p.read_text(encoding="utf-8-sig"))
    items = data if isinstance(data, list) else [data]
    if items and "role" in items[0]:
        items = [{"messages": items}]
    result = []
    for n, item in enumerate(items):
        ident = item.get("id") or item.get("conversation_id") or item.get("uuid") or f"{p.name}/{n}"
        title = item.get("title") or item.get("name")
        msgs = []
        if "mapping" in item:
            src = "ChatGPT"
            tree = item["mapping"]
            node = item.get("current_node")
            chain = []
            seen = set()
            while node and node in tree and node not in seen:
                seen.add(node)
                chain.append(tree[node])
                node = tree[node].get("parent")
            for entry in reversed(chain) if chain else tree.values():
                m = entry.get("message") or {}
                body = m.get("content") or {}
                if (
                    m.get("recipient", "all") != "all"
                    or (m.get("metadata") or {}).get("is_visually_hidden_from_conversation")
                    or body.get("content_type", "text") not in ("text", "multimodal_text")
                ):
                    continue
                msgs.append(
                    message((m.get("author") or {}).get("role"), body.get("parts"), m.get("create_time"))
                )
        elif "chat_messages" in item:
            src = "Claude"
            for m in item["chat_messages"]:
                msgs.append(message(m.get("sender"), m.get("text") or m.get("content"), m.get("created_at")))
        elif "messages" in item:
            src = "Import"
            for m in item["messages"]:
                msgs.append(message(m.get("role"), m.get("content") or m.get("text"), m.get("created_at")))
        else:
            raise ValueError("unknown export format")
        result.append(conversation(src, ident, msgs, title))
    return result


def gather(known, inbox, errors, clients=()):
    for source, reader in (("Codex", codex), ("OpenCode", opencode), ("Ollaman", ollaman)):
        if source not in clients:
            continue
        try:
            yield from reader(known)
        except Exception as e:
            errors.append([reader.__name__, type(e).__name__])
    for src, base, pattern in [
        ("LM Studio", HOME / ".lmstudio/conversations", "*.json"),
        ("Claude Code", HOME / ".claude/projects", "*/*.jsonl"),
        ("Gemini CLI", HOME / ".gemini/tmp", "*/chats/session-*.json"),
        ("Grok", HOME / ".grok/sessions", "*/*/chat_history.jsonl"),
        ("WorkBuddy", HOME / ".workbuddy/projects", "*/*.jsonl"),
        ("DeepSeek", HOME / ".dsh/sessions", "*/*/session.v4.jsonl.zstd"),
        ("Aider", HOME, ".aider.chat.history.md"),
        ("Inbox", inbox, "**/*"),
    ]:
        if src != "Inbox" and src not in clients:
            continue
        for p in base.glob(pattern):
            if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(base.resolve()):
                continue
            if src == "Inbox" and (
                p.name.startswith(".")
                or p.suffix not in (".txt", ".md", ".json", ".jsonl")
                or re.search("secret|credentials|token|auth|password|private", p.name, re.I)
            ):
                continue
            try:
                s = p.stat()
                ver = f"{s.st_size}-{s.st_mtime_ns}"
                key = src + "/" + hashlib.sha256(str(p).encode()).hexdigest()
                if known.get(key) != ver:
                    yield key, ver, (exports(p) if src == "Inbox" else client(src, p))
            except Exception as e:
                errors.append([src, type(e).__name__])
