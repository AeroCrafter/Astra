"""One-off local acceptance check. Queue a requested continuation only after validating the original."""

import argparse
import json
import os
import subprocess
import time
from urllib import request, parse
from http.cookiejar import CookieJar

from continuity import inspect_joins
from media import FFMPEG, probe, dance_fps
from models import RUNTIME

client = request.build_opener(request.ProxyHandler({}), request.HTTPCookieProcessor(CookieJar()))


def api(endpoint, data=None):
    req = request.Request("http://127.0.0.1:39227/" + endpoint, data, headers={"X-Astra": "local"})
    with client.open(req, timeout=45) as response:
        return json.load(response)


def login():
    for _ in range(45):
        try:
            return api("session", json.dumps({"key": (RUNTIME / "session.key").read_text()}).encode())
        except OSError:
            time.sleep(2)
    raise RuntimeError("Astra is offline.")


def wait_for_job(thread, key):
    last = ""
    for _ in range(2400):
        jobs = api("api/thread/" + thread)
        task = next(t for t in jobs if t["id"] == key)
        if task["phase"] != last:
            last = task["phase"]
            print(time.ctime(), key, last, flush=True)
        if task["state"] == "done":
            return task
        if task["state"] not in ("running", "queued"):
            raise RuntimeError("Job " + task["state"] + "; no automatic retry.")
        time.sleep(5)
    raise TimeoutError("Check the queue in Astra.")


def verify(job):
    plan = job["plan"]
    file = RUNTIME / "jobs" / job["id"] / "Astra.mp4"
    info, length = probe(file, "video")
    expected = plan["seconds"]
    if abs(length - expected) > 0.1 or (not plan["mute"] and "audio" not in info):
        raise RuntimeError("Unexpected streams or length.")
    subprocess.run([FFMPEG, "-v", "error", "-xerror", "-i", file, "-f", "null", "-"], check=True)
    fps = dance_fps(plan)
    count = len(plan["scenes"])
    edges = plan.get("edges") or [round(i * expected * fps / count) for i in range(count + 1)]
    report = inspect_joins(file, [v / fps for v in edges[1:-1]])
    print(
        time.ctime(),
        "Verified",
        job["id"],
        length,
        "seconds",
        info["video"]["nb_frames"],
        "frames",
        report,
        flush=True,
    )
    return len(report) == count - 1 and not any(r["flagged"] for r in report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--thread", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--continue-to", type=int)
    parser.add_argument("--reload-idle", action="store_true")
    args = parser.parse_args()
    login()
    current = wait_for_job(args.thread, args.job)
    ok = verify(current)
    if args.reload_idle:
        while api("api/home")["queue"]:
            time.sleep(5)
        subprocess.run(
            ["/bin/launchctl", "kickstart", "-k", f"gui/{os.getuid()}/local.secondbrain.astra.server"],
            check=True,
        )
        time.sleep(3)
        login()
    if args.continue_to and ok and current["plan"]["seconds"] < args.continue_to <= 120:
        ticket = RUNTIME / "acceptance" / ("continuation-" + args.job + ".json")
        if ticket.is_file():
            follow = json.loads(ticket.read_text())
        elif api("api/thread/" + args.thread)[-1]["id"] == args.job:
            text = f"用同一位 23 岁成年舞者延长到 {args.continue_to} 秒。保持高清竖屏、原服装、原音乐和固定全身机位，接着之前的动作继续跳，保持脸和身形一致。"
            follow = api("api/send", parse.urlencode({"thread": args.thread, "prompt": text}).encode())
            ticket.parent.mkdir(exist_ok=True)
            ticket.write_text(json.dumps(follow))
        else:
            print("The chat has moved on. No new job added.")
            return
        ok = verify(wait_for_job(args.thread, follow["id"]))
    print("Finished." if ok else "Inspect the marked joins in Library.", flush=True)


if __name__ == "__main__":
    main()
