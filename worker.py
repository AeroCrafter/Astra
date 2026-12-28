"""One FIFO lane per machine. No model commands are supplied by prompts."""

import fcntl
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import threading
import time
import traceback

from archive import clean
import intent
from documents import document_text, DOCUMENTS, DocumentError
from dance_brief import is_dance_prompt, duration, protected_age, adult_only
from media import (
    dance_fps,
    AUDIO,
    CORE,
    IMAGES,
    NOTES,
    VIDEOS,
    TaskError,
    deliver,
    probe,
    cut_highlights,
)
from memory import connect, finish_archive, now, recall, remember
from models import APP, RUNTIME, ROOT, LLM

JOBS = RUNTIME / "jobs"
CANCEL = set()
WAKE = threading.Event()
STOP = threading.Event()
ACTIVE = {"id": None}
OFFLINE = dict(
    ASTRA_HOME=str(ROOT),
    ASTRA_LLM=str(LLM),
    HF_HOME=str(RUNTIME / "cache"),
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
    DO_NOT_TRACK="1",
    TOKENIZERS_PARALLELISM="false",
    OMP_NUM_THREADS="4",
    OPENBLAS_NUM_THREADS="2",
    PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
    HOME=str(Path.home()),
    LANG="en_US.UTF-8",
    PYTHONUNBUFFERED="1",
)


class Cancelled(Exception):
    pass


def pressure():
    try:
        return int(
            subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                timeout=5,
            )
        )
    except (ValueError, OSError, subprocess.SubprocessError):
        return 1


def update(job, **changes):
    changes["updated"] = now()
    with connect() as db:
        db.execute(
            "UPDATE astra_jobs SET " + ",".join(k + "=?" for k in changes) + " WHERE id=?",
            (*changes.values(), job),
        )


def loads(row):
    item = dict(row)
    for field in ["files", "events", "attachments", "plan"]:
        item[field] = json.loads(item[field])
    return item


def request_context(job):
    with connect() as db:
        previous = db.execute(
            """SELECT prompt,reply,files,plan FROM astra_jobs
            WHERE thread=? AND state='done' AND created<? ORDER BY created DESC LIMIT 5""",
            (job["thread"], job["created"]),
        ).fetchall()
        memory = recall(db, job["prompt"])
        handoff = db.execute(
            "select source,title,recent from astra_handoff where thread=?",
            (job["thread"],),
        ).fetchone()
        if handoff and len(previous) < 4:
            memory["continued_from"] = {
                "source": handoff[0],
                "title": handoff[1],
                "prior_turns": json.loads(handoff[2]),
            }
    history = []
    for r in reversed(previous):
        history.append(dict(role="user", content=r[0][-1200:]))
        answer = r[1][:1500]
        if json.loads(r[2]):
            answer += "\n" + r[2] + "\n" + r[3][:850]
        history.append(dict(role="assistant", content=answer))
    attachment_text = []
    for name in job["attachments"]:
        path = JOBS / job["id"] / name
        if path.suffix in DOCUMENTS:
            try:
                attachment_text.append(name + "\n" + clean(document_text(path)))
            except DocumentError as exc:
                raise TaskError(str(exc)) from exc
        elif path.suffix in NOTES:
            attachment_text.append(name + "\n" + clean(path.read_bytes()[:32000].decode(errors="replace")))
        elif path.suffix in VIDEOS | AUDIO:
            seconds = probe(path, "video" if path.suffix in VIDEOS else "audio")[1]
            attachment_text.append(f"{name} ({seconds:.2f} seconds)")
        else:
            attachment_text.append(name + " (use as reference image)")
    budget = max(800, 12000 // max(1, len(attachment_text)))
    snippets = [s if len(s) <= budget else s[:budget] + "\n[excerpt only]" for s in attachment_text]
    return dict(
        prompt=job["prompt"],
        context=json.dumps(memory, ensure_ascii=False),
        pictures=[str(JOBS / job["id"] / n) for n in job["attachments"] if Path(n).suffix in IMAGES][:3],
        attachments="\n".join(snippets),
        previous=history,
    )


def quoted(text):
    return re.findall(r'[“「『"]([^”」』"]+)[”」』"]', text)


def quick_plan(job):
    """Literal commands do not need a 27B model to copy the user's words."""
    text = job["prompt"]
    assets = {Path(n).suffix.lower() for n in job["attachments"]}
    req = intent.parse(text, job.get("attachments", []))
    words = quoted(text)
    target = req["target"]
    if target == "chat":
        return None
    if target == "music":
        return dict(action="music", music=text, seconds=req["seconds"] or 15)
    if target in ("talk", "speech") and (req["voice"] or (target == "talk" and req["input_audio"])):
        return intent.enforce(dict(action=target, voice=req["voice"], speaker="Vivian", ratio="9:16"), req)
    if target == "edit" and not re.search(
        r"倍速|倒放|转场|去掉前|从第|秒到|剪掉|reverse|fade|speed", text, re.I
    ):
        if not re.search("添加配乐|换配乐|加音乐|生成配音|生成旁白|自动字幕", text) or assets.intersection(
            AUDIO
        ):
            return intent.enforce(dict(action="edit", seconds=0), req)
    if not assets.intersection(VIDEOS) or assets.intersection(IMAGES | NOTES):
        return None
    if not re.search(r"合并|拼接|连起来|拼起来|静音|merge|join|mute", text, re.I):
        return None
    if re.search(
        r"转场|倍速|倒放|秒到|从第|切掉|去掉前|剪掉|生成旁白|制作旁白|tts|transition|slow|speed|trim|reverse",
        text,
        re.I,
    ):
        return None
    if not assets.intersection(AUDIO) and re.search(r"配音|旁白|加音乐|voice|narrat", text, re.I):
        return None
    plan = {"action": "edit", "seconds": 0}
    duration = re.search(r"(\d+(?:\.\d+)?)\s*(?:秒|s\b)", text, re.I)
    if duration:
        plan["seconds"] = float(duration[1])
    if len(words) == 1 and re.search(r"字幕|写|文字|caption|title", text, re.I):
        plan["caption"] = words[0]
    return plan


def refine(plan, job):
    prompt = job["prompt"]
    if plan.get("action") == "speech" and len(quoted(prompt)) == 1:
        plan["voice"] = quoted(prompt)[0]
    if plan.get("action") in ("image", "video", "edit", "sound"):
        plan["hd"] = bool(re.search(r"高清|精制|高画质|720p|high definition|\bHD\b", prompt, re.IGNORECASE))
        if re.search("竖屏|纵向|9[:：]16|vertical|portrait format", prompt, re.I):
            plan["ratio"] = "9:16"
        elif re.search("横屏|横向|16[:：]9|horizontal|landscape format", prompt, re.I):
            plan["ratio"] = "16:9"
        if re.search("无旁白|不要旁白|不用旁白|不加配音|no (?:voice|narration)", prompt, re.I):
            plan["voice"] = ""
        if re.search("无字幕|不要文字|不加字幕|no (?:text|titles)", prompt, re.I):
            plan["caption"] = ""
        if re.search("无声|静音|去掉声音|silent video|muted video", prompt, re.I):
            plan["mute"] = True
            plan["voice"] = ""
        if plan["action"] in ("video", "sound"):
            match = re.search(
                r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(?:秒|s(?:ec(?:onds?)?)?\b)",
                prompt,
                re.I,
            )
            if match:
                plan["seconds"] = float(match[1])
            if re.search("跳舞|舞蹈|街舞|danc(?:e|ing)", prompt, re.I):
                for scene in plan.get("scenes", []):
                    if not isinstance(scene, dict):
                        continue
                    scene["image"] = (
                        str(scene.get("image") or prompt)
                        + ". An original adult professional dancer, age 23 with clearly mature adult features. Dynamic opening dance pose with weight shifted and knees flexed. A loose full-length shot, dancer centered at 70 percent of the image height, elbows close to the torso, hands well inside the side margins, empty floor below both shoes."
                    )
                    scene["motion"] = (
                        str(scene.get("motion") or prompt)
                        + ". Continuous fluid full body dance in real time, balanced natural foot placement, realistic fabric physics. A fictional adult performer, aged 23 with clearly mature adult features. The arms swing naturally between poses, hands stay inside the frame. The shoulders rebound on every step, both shoes return to the floor."
                    )
            if (
                plan.get("action") == "video"
                and job.get("attachments")
                and any(Path(f).suffix in VIDEOS for f in job["attachments"])
                and re.search("剪辑|合并|拼接|混音|配音|join|merge|trim|edit|mix", prompt, re.I)
            ):
                plan["action"] = "edit"
                if not re.search(r"\d+\s*(?:秒|s\b)", prompt):
                    plan["seconds"] = 0
    return intent.enforce(plan, intent.parse(prompt, job.get("attachments", [])))


class Run:
    def __init__(self, job):
        self.job = job
        self.id = job["id"]
        self.folder = JOBS / self.id
        self.prompt = job["prompt"]
        self.events = []

    def check(self):
        if self.id in CANCEL or STOP.is_set():
            raise Cancelled()

    def status(self, tool, phase):
        self.check()
        if self.events and phase == self.events[-1]["label"]:
            return
        self.events.append(dict(tool=tool, label=phase, at=now()))
        update(self.id, state="running", phase=phase, events=json.dumps(self.events))

    def execute(self, cmd, tool, phase, limit, heavy=True, stdin=None):
        self.check()
        if heavy:
            while pressure() >= 2:
                self.status("macOS", "Waiting for memory")
                for _ in range(10):
                    self.check()
                    time.sleep(0.5)
            if shutil.disk_usage(RUNTIME).free < 6 * 1024**3:
                raise TaskError("Less than 6 GB free. Free up disk space to continue.")
        if phase:
            self.status(tool, phase)
        if Path(cmd[1]).name in ("director.py", "dance_brief.py") and not (LLM / "config.json").exists():
            if not (Path(cmd[1]).name == "director.py" and __import__("director").playback_help(self.prompt)):
                raise TaskError("本机还没有 Qwen 模型。请到 This Mac 查看安装方法。")
        start = time.monotonic()
        with (self.folder / "engine.log").open("a") as log:
            print(now(), tool, phase, file=log, flush=True)
            proc = subprocess.Popen(
                [str(x) for x in cmd],
                cwd=self.folder,
                env={**OFFLINE, "LTX2_COMPUTE_DTYPE": os.getenv("ASTRA_VIDEO_DTYPE", "float16")}
                if tool.startswith("LTX")
                else OFFLINE,
                stdout=log,
                stderr=log,
                stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                if stdin:
                    proc.stdin.write(stdin.encode())
                    proc.stdin.close()
                critical = 0
                while proc.poll() is None:
                    self.check()
                    if time.monotonic() - start > limit:
                        raise TaskError(f"{tool} timed out. The other files are preserved.")
                    if heavy:
                        critical = critical + 1 if pressure() >= 4 else 0
                        if critical >= 5:
                            raise TaskError(
                                "macOS reported critical memory pressure. The model was unloaded."
                            )
                    time.sleep(1)
                if proc.returncode != 0:
                    raise TaskError(f"{tool} failed. See the local engine log in this task folder.")
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                        proc.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
                    except ProcessLookupError:
                        pass

    def publish_partial(self, paths):
        self.check()
        update(self.id, files=json.dumps([f.name for f in paths if f.is_file()]))

    def recover_inputs(self, plan, inputs):
        if inputs:
            return inputs
        action = plan.get("action")
        if action != "edit" and not (
            action in ("image", "video", "talk")
            and (
                plan.get("use_previous") is True
                or plan.get("guided") is True
                or re.search(
                    "刚才|上[一张个条]|之前那|这张|让她|继续|原图|previous|last (?:frame|image|shot)|animate (?:it|this)",
                    self.prompt,
                    re.I,
                )
            )
        ):
            return inputs
        accepted = VIDEOS if action == "edit" else IMAGES
        with connect() as db:
            prev = db.execute(
                """select id,files from astra_jobs where thread=? and state='done'
                          and created<? order by created desc""",
                (self.job["thread"], self.job["created"]),
            )
            for key, names in prev:
                match = next(
                    (JOBS / key / n for n in json.loads(names) if Path(n).suffix in accepted),
                    None,
                )
                if match and match.is_file():
                    self.status("Library", "Using previous " + match.name)
                    return [match]
        return inputs

    def followup(self, inputs):
        if inputs or not re.search(
            r"重新生成.{0,10}(?:秒|舞|视频)|重新拍|重做这条|再来|继续|延长|长一点|短一点|剪短|缩短|剪成|精华|短版|剪个|精简|再做|换[成个]|改成|同一个|同一个人|上一个|刚才|这条|做成|再生成|弄个|来个|[0-9一二三四五六七八九十]+多?秒的?$|more|same|longer|extend",
            self.prompt,
            re.I,
        ):
            return None
        with connect() as db:
            prev = db.execute(
                "SELECT id,plan,prompt FROM astra_jobs WHERE thread=? AND state='done' ORDER BY created DESC LIMIT 1",
                (self.job["thread"],),
            ).fetchone()
        if not prev:
            return None
        plan = json.loads(prev["plan"])
        if not plan.get("dance") or re.search(
            "为什么|如何|怎么|分析|代码|教程|解释|取消|别生成|不生成|加字幕|静音处理|换配乐|剪辑|只要封面",
            self.prompt,
        ):
            return None
        length = duration(self.prompt, plan["seconds"])
        if "短一点" in self.prompt and length == plan["seconds"]:
            length = max(1, min(15, int(length / 2)))
        if re.search("长一点|延长一点|longer", self.prompt) and length == plan["seconds"]:
            length = min(120, max(32, length + 8))
        keep = not re.search(
            "换[个一件身]|换成|另一个人|换衣|换装|换场|换人|服装改|背景改|new outfit|different dancer",
            self.prompt,
            re.I,
        )
        style = {
            "glam": "性感爵士舞",
            "street": "街舞",
            "elegant": "优雅舞蹈",
            "pop": "女团舞",
        }.get(plan.get("style"), "热舞")
        prompt = (
            f"{length}秒高清{style}，{self.prompt}。延续上一次的偏好，新的要求优先。前一次的描述为 "
            + re.sub(
                r"[0-9一二三四五六七八九十]+[来多几]?秒|[半一]分钟",
                "",
                prev["prompt"][:260],
            )
        )
        can_trim = (
            keep
            and 1 <= length < plan["seconds"]
            and re.search(
                "剪短|缩短|精简|精华|剪成|剪个|短版|cut down|shorten|trim to|短一点",
                self.prompt,
                re.I,
            )
        )
        can_extend = (
            keep
            and plan.get("continuity") == "motion-25"
            and plan.get("scenes")
            and plan["seconds"] < length <= 120
            and re.search("延长|续拍|接着拍|接着做|长一点|继续到|extend|longer", self.prompt, re.I)
            and not re.search(
                "重做|重新|横屏|换音乐|换配乐|换动作|从头|改成竖屏|不要原|换风格|重拍|换装|换场|最高精度|换机位",
                self.prompt,
            )
        )
        return (
            prompt,
            length,
            keep,
            prev["id"] if can_trim else None,
            (prev["id"], plan) if can_extend else None,
        )

    def reuse_motion(self, plan, related):
        """Reuse only a prior verified render in the same chat, identified by followup()."""
        if not related[4] or not plan.get("dance"):
            return
        source, old = related[4]
        directory = JOBS / source
        total = plan["seconds"]
        more = total - old["seconds"]
        if more <= 0 or total > 120 or old.get("ratio") != plan.get("ratio"):
            return
        steps = math.ceil(more / 8)
        count = len(old["scenes"])
        if count + steps > 15:
            return
        if plan.get("native_motion") and not old.get("native_motion"):
            return
        fps = dance_fps(old)
        prev = old["seconds"] * fps
        edges = old.get("edges") or [round(i * prev / count) for i in range(count + 1)]
        edges = edges + [round(prev + i * more * fps / steps) for i in range(1, steps + 1)]
        sources = [directory / f"Shot-{i:02}.mp4" for i in range(1, count + 1)]
        if not all(f.is_file() and f.with_suffix(".ready").is_file() for f in sources):
            return
        copied = []
        try:
            for src in sources:
                dest = self.folder / src.name
                shutil.copyfile(src, dest)
                copied.append(dest)
            for f in copied:
                f.with_suffix(".ready").touch()
        except OSError:
            for f in copied:
                f.with_suffix(".ready").unlink(missing_ok=True)
                f.unlink(missing_ok=True)
            return
        if not plan.get("mute"):
            for track in [directory / "Score.wav", *sorted(directory.glob("Input-*"))]:
                if track.suffix.lower() in AUDIO and track.is_file():
                    try:
                        if probe(track, "audio")[1] >= total - 0.06:
                            soundtrack = self.folder / ("Music" + track.suffix.lower())
                            shutil.copyfile(track, soundtrack)
                            plan["reuse_audio"] = True
                            break
                    except (OSError, TaskError):
                        continue
        plan.update(
            scenes=old["scenes"] + plan["scenes"][-steps:],
            edges=edges,
            reused=count,
            hd=old.get("hd", True),
            full_refine=old.get("full_refine", False),
            native_motion=old.get("native_motion", False),
            guided=True,
        )
        self.status("Library", f"Reusing {count} completed shots")

    def run(self):
        inputs = [self.folder / n for n in self.job["attachments"]]
        self.status("Second Brain", "Finding context")
        memo = re.fullmatch(
            r"(?:请(?:帮我)?|帮我)?(?:记住|记一下|remember)(?:\s+|[:：,，]|(?=我(?:的|喜欢|希望)))(.{1,400})",
            self.prompt,
            re.I,
        )
        req = intent.parse(self.prompt, self.job["attachments"])
        related = self.followup(inputs) if req["target"] in ("dance", "video", "edit", "auto") else None
        if related and req["target"] == "edit" and not re.search("精华|highlight", self.prompt, re.I):
            related = None
        if protected_age(self.prompt) and (
            related
            or is_dance_prompt(self.prompt)
            or re.search(
                r"性感|热舞|撩人|擦边|魅惑|妩媚|情趣|诱惑|sexy|sensual|erotic|flirt|seduct",
                self.prompt,
                re.I,
            )
        ):
            plan = adult_only()
        elif memo and not inputs:
            try:
                with connect() as db:
                    remember(db, memo[1])
            except ValueError as exc:
                raise TaskError(str(exc))
            plan = {
                "action": "chat",
                "reply": "已保存到本地偏好。"
                if re.search("[一-龥]", self.prompt)
                else "Saved to local preferences.",
            }
        elif self.job["plan"].get("action"):
            plan = self.job["plan"]
        elif related and related[3] and not (req["ratio"] or req["mute"] or req["caption"] or req["voice"]):
            plan = dict(
                action="highlights",
                source=related[3],
                seconds=related[1],
                dance=True,
                scenes=[],
                hd=True,
                ratio="9:16",
            )
        elif quick := quick_plan(self.job):
            self.status("Astra", "Preparing files")
            plan = refine(quick, self.job)
        elif (related or req["target"] == "dance") and not any(
            p.suffix in VIDEOS | NOTES | DOCUMENTS for p in inputs
        ):
            self.execute(
                [CORE / "python", APP / "dance_brief.py", self.folder],
                "Qwen 3.6 · 27B",
                "Planning choreography",
                600,
                stdin=related[0] if related else self.prompt,
            )
            plan = json.loads((self.folder / "result.json").read_text())
            if plan.get("dance"):
                if req["seconds"] is not None and not related:
                    wanted = req["seconds"]
                    if wanted != plan["seconds"] or req["ratio"] and req["ratio"] != plan["ratio"]:
                        from dance_brief import compose_brief

                        raw = plan.get("brief", {})
                        if not isinstance(raw, dict):
                            raw = {}
                        plan = compose_brief(self.prompt, raw)
                plan = intent.enforce(plan, req)
            if related and plan.get("dance"):
                plan["guided"] = related[2]
                self.reuse_motion(plan, related)
        else:
            packet = request_context(self.job)
            packet["intent"] = req
            self.execute(
                [CORE / "python", APP / "director.py", self.folder],
                "Qwen 3.6 · 27B",
                "Thinking",
                720,
                stdin=json.dumps(packet, ensure_ascii=False),
            )
            plan = refine(json.loads((self.folder / "result.json").read_text()), self.job)
        if plan.get("action") == "video" and not plan.get("dance") and req["target"] == "dance":
            raise TaskError("请单独选择舞蹈生成或已有视频剪辑。")
        plan["summary"] = intent.summary(req)
        update(self.id, plan=json.dumps(plan, ensure_ascii=False))
        paths = []
        if plan["action"] == "chat":
            reply = plan["reply"]
        else:
            inputs = self.recover_inputs(plan, inputs)
            if plan.get("reuse_audio"):
                inputs.extend(p for p in self.folder.glob("Music.*") if p.suffix in AUDIO and p.is_file())
            if plan["action"] == "highlights":
                prev = JOBS / plan["source"]
                paths = cut_highlights(self, prev / "Astra.mp4", plan["seconds"], prev / "Frame-01.png")
            else:
                paths = deliver(self, plan, inputs)
            self.status("Astra", "Checking files")
            if not paths or any(not p.is_file() or not p.stat().st_size for p in paths):
                raise TaskError("No valid output was produced.")
            if paths[0].suffix == ".mp4":
                info, seconds = probe(paths[0], "video")
                vid = info["video"]
                detail = f"{vid['width']} × {vid['height']} · {seconds:.1f}s · H.264" + (
                    " + AAC" if "audio" in info else ""
                )
            elif paths[0].suffix in AUDIO:
                info, seconds = probe(paths[0], "audio")
                detail = f"{seconds:.1f}s · {int(info['audio']['sample_rate']) / 1000:g} kHz · WAV"
            elif paths[0].suffix in IMAGES:
                from PIL import Image

                with Image.open(paths[0]) as im:
                    detail = f"{im.width} × {im.height} · PNG"
            else:
                detail = paths[0].name
            reply = detail
        self.check()
        update(
            self.id,
            reply=reply,
            state="done",
            phase="Complete",
            files=json.dumps([p.name for p in paths]),
            plan=json.dumps(plan, ensure_ascii=False),
        )
        with connect() as db:
            finish_archive(db, self.job["thread"])


def loop():
    JOBS.mkdir(parents=True, exist_ok=True)
    with (RUNTIME / "lane.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_NB | fcntl.LOCK_EX)
        with connect() as db:
            db.execute("UPDATE astra_jobs SET state='interrupted',phase='Interrupted' WHERE state='running'")
        while not STOP.is_set():
            WAKE.clear()
            with connect() as db:
                job = db.execute(
                    "SELECT * FROM astra_jobs WHERE state='queued' ORDER BY created LIMIT 1"
                ).fetchone()
            if not job:
                WAKE.wait(5)
                continue
            runner = Run(loads(job))
            ACTIVE["id"] = runner.id
            try:
                runner.run()
            except Cancelled:
                update(runner.id, state="cancelled", phase="Stopped")
            except Exception as exc:
                with (runner.folder / "engine.log").open("a") as log:
                    traceback.print_exc(file=log)
                detail = (
                    str(exc)
                    if isinstance(exc, TaskError)
                    else "This task failed. See engine.log in the task folder."
                )
                update(runner.id, state="error", phase="Failed", reply=detail)
            finally:
                ACTIVE["id"] = None
                CANCEL.discard(runner.id)
