"""Local opt-in history sources and deterministic configuration. No cloud sync."""

import json
import os
import uuid
from pathlib import Path

from models import RUNTIME

CLIENTS = (
    "Codex",
    "Claude Code",
    "Gemini CLI",
    "LM Studio",
    "DeepSeek",
    "WorkBuddy",
    "Grok",
    "Aider",
    "Ollaman",
    "OpenCode",
)


def load():
    path = RUNTIME / "local-settings.json"
    if path.exists():
        raw = json.loads(path.read_text())
        if not isinstance(raw, dict):
            raise ValueError("Local settings must be an object.")
        return raw
    return {}


def set_sources(names):
    if not isinstance(names, list) or not all(isinstance(n, str) and n in CLIENTS for n in names):
        raise ValueError("Select only supported clients.")
    data = load()
    data["clients"] = [c for c in CLIENTS if c in names]
    temporary = RUNTIME / ("settings-" + uuid.uuid4().hex)
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temporary.chmod(0o600)
    temporary.replace(RUNTIME / "local-settings.json")
    return data["clients"]


def sources():
    selection = load().get("clients", [])
    return [name for name in CLIENTS if name in selection] if isinstance(selection, list) else []


def projects():
    for root in load().get("projects", []):
        if not isinstance(root, dict) or not isinstance(root.get("path"), str):
            continue
        path = Path(os.path.expanduser(root["path"]))
        if not path.is_absolute() or not path.is_dir() or path.is_symlink():
            continue
        if root.get("depth") == 2:
            yield from (
                p for p in path.glob("*/*") if not p.parent.name.startswith(".") and not p.parent.is_symlink()
            )
        else:
            yield from path.iterdir()
