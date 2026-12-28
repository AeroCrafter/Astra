"""Offline model inventory. Network is used only by the explicit installer."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

APP = Path(__file__).resolve().parent


def data_root():
    override = os.environ.get("ASTRA_HOME")
    marker = APP / ".astra-home"
    if override:
        return Path(override).expanduser().resolve()
    if marker.is_file():
        return (APP / Path(marker.read_text().strip()).expanduser()).resolve()
    return Path.home() / "Library/Application Support/Astra"


ROOT = data_root()
RUNTIME = ROOT / "runtime"
MODELS = RUNTIME / "models"
WEIGHTS = json.loads((APP / "models.json").read_text())
STUDIO = Path.home() / ".lmstudio/models/mlx-community/Qwen3.6-27B-4bit"
LLM = (
    Path(os.environ.get("ASTRA_LLM") or (STUDIO if (STUDIO / "config.json").is_file() else MODELS / "chat"))
    .expanduser()
    .resolve()
)
BLOCK = 16 * 1024**2


def valid(path, item, verify=False):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != item["bytes"]:
        return False
    if not verify:
        return True
    with path.open("rb") as stream:
        if len(item["digest"]) == 64:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        else:  # Git blob IDs for the small non-LFS files in the pinned repo
            actual = hashlib.sha1(f"blob {item['bytes']}\0".encode() + stream.read()).hexdigest()
    return actual == item["digest"]


def inventory():
    result = {}
    for entry in WEIGHTS:
        path = MODELS / entry["name"]
        name = entry["name"].split("/")[0]
        stats = result.setdefault(name, dict(total=0, loaded=0, ready=True))
        stats["total"] += entry["bytes"]
        if valid(path, entry):
            stats["loaded"] += entry["bytes"]
        else:
            stats["ready"] = False
            partial = 0
            for f in path.parent.glob(path.name + ".part*"):
                try:
                    partial += f.stat().st_size
                except FileNotFoundError:
                    pass
            stats["loaded"] += min(entry["bytes"], partial)
    return result


def part_request(task):
    entry, start, end, dest = task
    size = end - start + 1
    if dest.exists() and dest.stat().st_size == size:
        return
    tmp = dest.with_name(dest.name + ".tmp")
    for i in range(60):
        offset = dest.stat().st_size if dest.exists() else 0
        if offset == size:
            return
        if offset > size:
            dest.unlink()
            offset = 0
        cmd = [
            "curl",
            "-q",
            "-fsL",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "--connect-timeout",
            "12",
            "--max-time",
            "240",
            "--speed-limit",
            "8192",
            "--speed-time",
            "25",
            "--output",
            str(tmp),
            "-w",
            "%{http_code}",
        ]
        if size < entry["bytes"] or offset:
            cmd.extend(["--range", f"{start + offset}-{end}"])
        r = subprocess.run([*cmd, entry["url"]], capture_output=True)
        if tmp.exists() and (
            r.stdout == b"206" or (size == entry["bytes"] and not offset and r.stdout == b"200")
        ):
            if tmp.stat().st_size <= size - offset:
                with dest.open("ab") as out, tmp.open("rb") as chunk:
                    shutil.copyfileobj(chunk, out)
                tmp.unlink()
                if dest.stat().st_size == size:
                    return
        tmp.unlink(missing_ok=True)
        if i in (3, 9, 29):
            print("重试", dest.name, i + 1, r.stdout, r.returncode, flush=True)
        time.sleep(min(20, i + 1) + random.random())
    raise OSError(dest)


def install(workers, items):
    MODELS.mkdir(parents=True, exist_ok=True)
    lock = (MODELS / ".install.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    need = sum(i["bytes"] for i in items if not valid(MODELS / i["name"], i))
    if shutil.disk_usage(MODELS).free < need + 6 * 1024**3:
        sys.exit("可用空间不足，需留出至少 6 GB 空闲空间")
    with ThreadPoolExecutor(workers) as pool:
        for item in items:
            path = MODELS / item["name"]
            if valid(path, item, True):
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_name(path.name + ".part")
            for attempt in range(3):
                start = partial.stat().st_size if partial.exists() else 0
                chunks = []
                for a in range(start, item["bytes"], BLOCK):
                    b = min(a + BLOCK, item["bytes"])
                    chunks.append((item, a, b - 1, path.with_name(path.name + f".part.{a}")))
                print(time.strftime("%H:%M:%S"), "加载", item["name"], start, item["bytes"], flush=True)
                list(pool.map(part_request, chunks))
                with partial.open("ab") as out:
                    for _, _, _, chunk in chunks:
                        with chunk.open("rb") as stream:
                            shutil.copyfileobj(stream, out, 2**20)
                        out.flush()
                        chunk.unlink()
                if valid(partial, item, True):
                    partial.replace(path)
                    break
                print("校验失败，重新加载", item["name"], flush=True)
                partial.unlink()
            else:
                raise ValueError(path)
    print("所有权重均已校验", flush=True)


def selected(groups):
    items = WEIGHTS + json.loads((APP / "chat-model.json").read_text())
    valid_groups = {i["name"].split("/")[0] for i in items}
    if groups is None:
        groups = valid_groups - {"chat"}
    if not set(groups) <= valid_groups:
        raise ValueError("Select chat, image, tts, video, gemma or music.")
    return [it for it in items if it["name"].split("/")[0] in groups]


if __name__ == "__main__":
    import argparse

    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    items = selected(args.only)
    if args.install:
        if "chat" in (args.only or []) and LLM != MODELS / "chat" and (LLM / "config.json").is_file():
            items = [x for x in items if not x["name"].startswith("chat/")]
            print("Using existing local chat model.")
        install(max(1, min(16, int(os.getenv("ASTRA_DOWNLOADS", "6")))), items)
    if args.verify:
        bad = [
            i["name"]
            for i in items
            if not valid(
                (LLM / i["name"].split("/", 1)[1] if i["name"].startswith("chat/") else MODELS / i["name"]),
                i,
                True,
            )
        ]
        print("Verification failures", bad)
        sys.exit(bool(bad))
    if not args.install and not args.verify:
        print(inventory())
