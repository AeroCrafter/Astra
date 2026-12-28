"""Only completed tasks' reproducible intermediates are eligible for removal."""

import json
from pathlib import Path
import re
import stat

from models import RUNTIME


CACHE = re.compile(
    r"(?:(?:Cut|Shot)-\d+\.(?:mp4|ready)|(?:Carry|Window|Speaker|Voice-cut|normalized)-\d+\.mp4"
    r"|Isolated-\d+\.wav|Anchor-\d+\.png|(?:edit|dialogue)\.txt|joined\.mp4|Live\.wav)"
)
LOGS = {"engine.log", "stream.txt", "result.json"}


def scan(db, root=RUNTIME, clean="", thread=""):
    counts = dict(cache=0, logs=0, files=0, removed=0, active=0, cleared=0, skipped=0)
    query = "SELECT id,state,files,attachments FROM astra_jobs"
    rows = (
        db.execute(query + " WHERE thread=?", (thread,))
        if thread
        else db.execute(query)
    )
    for key, state, files, inputs in rows:
        if not re.fullmatch("[a-f0-9]{32}", key):
            continue
        directory = root / "jobs" / key
        if directory.is_symlink() or not directory.is_dir():
            continue
        outputs = json.loads(files)
        safe = state == "done" and all(
            Path(n).name == n
            and (directory / n).is_file()
            and not (directory / n).is_symlink()
            for n in outputs
        )
        keep = set(outputs + json.loads(inputs))
        counts["active"] += int(state in ("running", "queued"))
        for f in directory.iterdir():
            try:
                info = f.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                category = "files"
                if safe and f.name not in keep and info.st_nlink == 1:
                    if f.name in LOGS:
                        category = "logs"
                    elif "Astra.mp4" in keep and CACHE.fullmatch(f.name):
                        category = "cache"
                if clean == category and category in ("cache", "logs"):
                    f.unlink()
                    counts["cleared"] += info.st_size
                else:
                    counts[category] += info.st_size
            except OSError:
                counts["skipped"] += 1
    recovery = root / "removed"
    if not thread and not recovery.is_symlink():
        for f in recovery.glob("*/*/*"):
            try:
                if not any(d.is_symlink() for d in (f.parent, f.parent.parent)):
                    info = f.lstat()
                    if stat.S_ISREG(info.st_mode):
                        counts["removed"] += info.st_size
            except OSError:
                counts["skipped"] += 1
    return counts
