"""Offline tool adapters. The planner supplies data; only these commands can run."""

import json
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
import re
import psutil
import secrets
import shutil
import subprocess
import textwrap

from models import MODELS, RUNTIME, inventory

CORE = RUNTIME / "env/core/bin"
VIDEO = RUNTIME / "env/video/bin"
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
VIDEOS = {".mp4", ".mov", ".m4v", ".webm"}
AUDIO = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".aiff"}
NOTES = {
    ".txt",
    ".md",
    ".py",
    ".csv",
    ".json",
    ".html",
    ".js",
    ".swift",
    ".css",
    ".tsx",
    ".ts",
    ".java",
    ".cpp",
    ".rs",
    ".go",
    ".sql",
    ".xml",
    ".srt",
    ".tsv",
    ".log",
    ".yaml",
    ".yml",
    ".toml",
    ".jsonl",
    ".sh",
    ".c",
    ".h",
    ".tex",
    ".vtt",
    ".rtf",
    ".mjs",
    ".kt",
    ".rb",
    ".scss",
    ".vue",
    ".jsx",
}
SIZES = {"9:16": (576, 1024), "16:9": (1024, 576), "1:1": (768, 768)}
POSTER = {"9:16": (864, 1536), "16:9": (1536, 864), "1:1": (1152, 1152)}


class TaskError(Exception):
    pass


def probe(path, kind):
    res = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-show_entries",
            "stream=codec_type,width,height,duration,codec_name,sample_rate,nb_frames:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=40,
    )
    if res.returncode:
        raise TaskError("Cannot read media. Please use a local MP4, MOV, WAV or MP3 file.")
    d = json.loads(res.stdout)
    streams = {s["codec_type"]: s for s in d["streams"]}
    duration = float(d.get("format", {}).get("duration", 0))
    if kind not in streams or not math.isfinite(duration) or duration < 0.12:
        raise TaskError("Media verification failed. Try a longer clip.")
    return streams, duration


def dimension(plan, preset=SIZES):
    return preset.get(str(plan.get("ratio")), preset["9:16"])


def require(*names):
    state = inventory()
    missing = [key for key in names if not state[key]["ready"]]
    if missing:
        raise TaskError(
            "Missing local models: " + ", ".join(missing) + ". Run ./setup.sh --full to install them."
        )


def make_still(run, desc, index, plan, reference=None):
    from PIL import Image

    require("image")
    w, h = dimension(plan, POSTER)
    out = run.folder / f"Frame-{index:02}.png"
    seed = plan["seed"] + index
    cmd = [
        CORE / "mflux-generate-z-image-turbo",
        "--model",
        MODELS / "image",
        "--base-model",
        "z-image-turbo",
        "--seed",
        str(seed),
        "--width",
        str(w),
        "--height",
        str(h),
        "--steps",
        "9",
        "--mlx-cache-limit-gb",
        "2",
        "--prompt",
        desc[:3000],
        "--output",
        out,
    ]
    if reference:
        cmd.extend(["--image", reference, "0.55"])
    run.execute(cmd, "Z-Image Turbo", f"Creating frame {index}", limit=1500)
    with Image.open(out) as im:
        if min(im.size) < 400 or im.convert("L").getextrema()[1] - im.convert("L").getextrema()[0] < 8:
            raise TaskError("Image was blank. Please retry with a different seed.")
        im.convert("RGB").save(out)
    return out


def speak(run, text, plan):
    require("tts")
    if not text.strip():
        raise TaskError("No narration. Put the words you want to hear in quotes.")
    voice = plan.get("speaker", "Vivian")
    if voice not in ["Vivian", "Ryan", "Serena", "Dylan"]:
        voice = "Vivian"
    if len(text) > 3500:
        raise TaskError("Use up to 3,500 characters of narration per turn.")
    lang = "Chinese" if re.search("[\u4e00-\u9fff]", text) else "English"
    cmd = [
        CORE / "mlx_audio.tts.generate",
        "--model",
        MODELS / "tts",
        "--text",
        text,
        "--lang_code",
        lang,
        "--voice",
        voice,
        "--output_path",
        run.folder,
        "--file_prefix",
        "Narration",
        "--join_audio",
        "--audio_format",
        "wav",
        "--temperature",
        "0.6",
    ]
    run.execute(cmd, "Qwen3 TTS", "Recording narration", limit=1200)
    out = run.folder / "Narration.wav"
    if not out.is_file():
        raise TaskError("Voice synthesis failed. Check the local model log.")
    probe(out, "audio")
    return out


def native_fps(plan):
    return bool(plan.get("native_motion") or plan.get("full_refine"))


def dance_fps(plan):
    return 24 if native_fps(plan) else 30


def render(run, desc, index, frame, plan, seconds, audio_only=False):
    require("video", "gemma")
    w, h = dimension(plan)
    if plan.get("hd"):
        # Render on the diffusion model's native 64-pixel grid, then crop down to true 720p.
        w, h = dimension(plan, {"9:16": (768, 1344), "16:9": (1344, 768), "1:1": (1024, 1024)})
    if audio_only:
        w, h = 512, 320
    fast = bool(plan.get("dance") and not native_fps(plan))
    fps = 16 if fast else 24
    # Generate beyond the join so it lands inside a moving phrase.
    margin = 16 if plan.get("native_motion") else 0
    frames = 8 * math.ceil(seconds * fps / 8) + 1 + margin
    out = run.folder / f"Shot-{index:02}.mp4"
    cmd = [
        VIDEO / "ltx-2-mlx",
        "generate",
        "--distilled",
        "--model",
        MODELS / "video",
        "--gemma",
        MODELS / "gemma",
        "--seed",
        str(plan["seed"] + index),
        "--frame-rate",
        str(fps),
        "-f",
        str(frames),
        "-W",
        str(w),
        "-H",
        str(h),
        "--prompt",
        desc[:3800],
        "-o",
        out,
    ]
    if fast:
        cmd.extend(["--stage1-steps", "6", "--stage2-steps", "1"])
    elif plan.get("native_motion") and not plan.get("full_refine"):
        cmd.extend(["--stage1-steps", "8", "--stage2-steps", "2"])
    if frame:
        cmd.extend(["--image", frame, "0", "1.0", "replace", "0"])
    if plan.get("mute") and not audio_only:
        cmd.append("--no-audio")
    if plan.get("hd") or plan.get("low_ram") or frames > 125 or psutil.swap_memory().used > 4 * 1024**3:
        cmd.append("--low-ram")
    run.execute(
        cmd,
        "LTX 2.3",
        "Generating sound" if audio_only else f"Animating shot {index}",
        limit=3600,
    )
    probe(out, "audio" if audio_only else "video")
    return out


def ff(run, args, phase):
    run.execute(
        [
            FFMPEG,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-threads",
            "3",
            "-filter_threads",
            "2",
            "-filter_complex_threads",
            "2",
            *args,
        ],
        "FFmpeg",
        phase,
        limit=1200,
        heavy=False,
    )


def encode(run, args, out, phase):
    try:
        ff(
            run,
            args
            + [
                "-c:v",
                "h264_videotoolbox",
                "-allow_sw",
                "0",
                "-b:v",
                "14M",
                "-pix_fmt",
                "yuv420p",
                out,
            ],
            phase,
        )
    except TaskError:
        ff(
            run,
            args
            + [
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-threads",
                "3",
                "-preset",
                "veryfast",
                out,
            ],
            phase + " · CPU",
        )


def title_layer(folder, text, w, h):
    from PIL import Image, ImageDraw, ImageFont

    fontpath = next(
        p
        for p in [
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
        if Path(p).exists()
    )
    layer = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(layer)
    font = ImageFont.truetype(fontpath, max(20, int(min(w, h) * 0.047)))
    lines = textwrap.fill(text[:48], width=16 if w < h else 28)
    draw.multiline_text(
        (w / 2, h * 0.82),
        lines,
        font=font,
        fill="white",
        anchor="mm",
        align="center",
        stroke_width=2,
        stroke_fill=(10, 12, 17, 170),
    )
    dest = folder / "title.png"
    layer.save(dest)
    return dest


def compose(run, clips, trails, plan):
    if not clips:
        raise TaskError("Attach one or more video clips to edit.")
    metadata = [probe(f, "video") for f in clips]
    if sum(d for _, d in metadata) > 1800:
        raise TaskError("Keep the combined source footage under 30 minutes.")
    work = run.folder
    w, h = dimension(plan)
    if plan.get("hd"):
        w, h = dimension(plan, {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (1024, 1024)})
    if not plan.get("ratio") and plan["action"] == "edit":
        first = metadata[0][0]["video"]
        w, h = first["width"] // 2 * 2, first["height"] // 2 * 2
    normalized = []
    for i, path in enumerate(clips):
        streams, length = metadata[i]
        if (
            len(clips) == 1
            and plan["action"] == "video"
            and streams["video"]["codec_name"] == "h264"
            and streams["video"]["width"] == w
            and streams["video"]["height"] == h
            and "audio" in streams
        ):
            break
        args = ["-protocol_whitelist", "file,pipe", "-i", path]
        if "audio" not in streams:
            args.extend(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=48000",
                ]
            )
        out = work / f"normalized-{i}.mp4"
        fit = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps=24,format=yuv420p"
        )
        encode(
            run,
            args
            + [
                "-map",
                "0:v:0",
                "-map",
                "0:a:0" if "audio" in streams else "1:a:0",
                "-vf",
                fit,
                "-t",
                str(length),
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-b:a",
                "192k",
            ],
            out,
            f"Preparing clip {i + 1}",
        )
        normalized.append(out)
    manifest = work / "clips.txt"
    manifest.write_text("".join(f"file '{f.name}'\n" for f in normalized))
    joined = work / "joined.mp4"
    if len(normalized) > 1:
        ff(
            run,
            ["-f", "concat", "-safe", "1", "-i", manifest, "-c", "copy", joined],
            "Joining shots",
        )
        seconds = probe(joined, "video")[1]
    else:
        joined = normalized[0] if normalized else clips[0]
        seconds = metadata[0][1]
    if plan.get("seconds"):
        seconds = min(seconds, plan["seconds"])
    if seconds < 0.15:
        raise TaskError("Video is too short.")
    args = ["-i", joined]
    filters = []
    use = []
    if not plan.get("mute"):
        filters.append("[0:a]volume=" + ("0.22" if trails else "1.0") + "[bg]")
        use.append("[bg]")
    for i, track in enumerate(trails, 1):
        length = probe(track, "audio")[1]
        args.extend(["-protocol_whitelist", "file,pipe", "-i", track])
        if length > seconds + 0.35 and track.name == "Narration.wav":
            if length / seconds > 1.35:
                raise TaskError(
                    "The narration is longer than the video. Shorten the script or extend the clip."
                )
            pace = f"atempo={length / seconds:.5f},"
        else:
            pace = ""
        filters.append(
            f"[{i}:a]{pace}aresample=48000,apad=whole_dur={seconds:.3f},atrim=duration={seconds:.3f}[t{i}]"
        )
        use.append(f"[t{i}]")
    mix = ["-an"]
    if use:
        filters.append(
            "".join(use)
            + f"amix=inputs={len(use)}:duration=longest:normalize=0,alimiter=limit=0.84:level=0:latency=1,afade=t=out:st={max(seconds - 0.16, 0):.3f}:d=0.16[a]"
        )
        mix = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    video = ["-map", "0:v:0", "-c:v", "copy"]
    if plan.get("caption"):
        args += ["-i", title_layer(work, plan["caption"], w, h)]
        filters.append(f"[0:v][{len(trails) + 1}:v]overlay=0:0:format=auto,format=yuv420p[v]")
        video = ["-map", "[v]"]
    if filters:
        args.extend(["-filter_complex", ";".join(filters)])
    out = work / "Astra.mp4"
    params = args + video + mix + ["-t", str(seconds), "-movflags", "+faststart"]
    if plan.get("caption"):
        encode(run, params, out, "Mastering video")
    else:
        ff(run, params + [out], "Mastering video")
    stream, actual = probe(out, "video")
    if abs(actual - seconds) > 0.4 or (use and "audio" not in stream):
        raise TaskError("Audio or duration check failed.")
    for path in [*normalized, manifest, work / "joined.mp4"]:
        path.unlink(missing_ok=True)
    return out


def verify_motion(run, out):
    import cv2
    import numpy as np

    capture = cv2.VideoCapture(str(out))
    samples = []
    try:
        while True:
            ok, im = capture.read()
            if not ok:
                break
            if len(samples) < 4000:
                samples.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (72, 96)).astype("float32"))
    finally:
        capture.release()
    if len(samples) < 5 or np.std(samples) < 4:
        raise TaskError("The video is empty or unreadable.")
    score = float(np.abs(np.diff(np.stack(samples), axis=0)).mean())
    if score < 0.18:
        raise TaskError("The shot looks frozen. Try again with a different seed.")
    return round(score, 3)


def deliver(run, plan, inputs):
    action = plan.get("action")
    plan.setdefault("seed", secrets.randbelow(2**31 - 10))
    files = []
    clips = [p for p in inputs if p.suffix.lower() in VIDEOS]
    photos = [p for p in inputs if p.suffix.lower() in IMAGES]
    tracks = [p for p in inputs if p.suffix.lower() in AUDIO]
    if action == "file":
        filename = Path(str(plan.get("filename", "Draft.md"))).name
        suffix = Path(filename).suffix.lower()
        out = run.folder / ("Draft" + (suffix if suffix in NOTES else ".md"))
        if not isinstance(plan.get("content"), str) or not plan["content"].strip():
            raise TaskError("The draft was empty.")
        out.write_text(plan["content"])
        return [out]
    if action == "music":
        length = plan.get("seconds") or 15
        if not 1 <= length <= 120:
            raise TaskError("请指定 1 到 120 秒的原创纯音乐时长。")
        source = music_track(run, plan["music"], length)
        sound = run.folder / "Sound.wav"
        ff(
            run,
            [
                "-stream_loop",
                "-1",
                "-i",
                source,
                "-af",
                f"afade=t=out:st={length - 0.25}:d=0.25",
                "-t",
                str(length),
                sound,
            ],
            "Finishing instrumental",
        )
        probe(sound, "audio")
        return [sound]
    if action == "talk":
        return speaking_video(run, plan, inputs)
    if action == "video" and plan.get("dance"):
        return dance_movie(run, plan, photos, tracks)
    if action not in {"image", "speech", "video", "edit", "sound"}:
        raise TaskError("No matching tool for this request.")
    sec = plan.get("seconds")
    try:
        seconds = float(sec) if sec else (0 if action == "edit" else 4)
    except (ValueError, TypeError):
        seconds = 4
    if not math.isfinite(seconds) or seconds < 0 or (action in {"video", "sound"} and seconds > 40):
        raise TaskError("Generate up to 40 seconds per request, or join existing clips.")
    plan["seconds"] = seconds
    voice = str(plan.get("voice") or "").strip()
    if voice and action in ("video", "edit", "speech"):
        narration = speak(run, voice, plan)
        files.append(narration)
        tracks.insert(0, narration)
        if action == "video" and not plan.get("fixed_length"):
            seconds = plan["seconds"] = max(seconds, min(40, math.ceil(probe(narration, "audio")[1] + 0.15)))
    if action == "speech":
        if not files:
            raise TaskError("Please specify your narration.")
        return files
    if action in ("image", "video", "sound"):
        scenes = plan.get("scenes") or [{}]
        if not isinstance(scenes, list) or len(scenes) > 5 or not all(isinstance(s, dict) for s in scenes):
            raise TaskError("Use up to five shots per request.")
        if action in ("video", "sound") and len(scenes) < math.ceil(seconds / 8):
            scenes = (scenes * 5)[: math.ceil(seconds / 8)]
        shots = []
        reference = photos[0] if photos else None
        for i, scene in enumerate(scenes, 1):
            still = str(scene.get("image") or scene.get("motion") or run.prompt)
            motion = str(scene.get("motion") or still)
            frame = None
            if action == "video" and photos:
                frame = photos[(i - 1) % len(photos)]
            elif action != "sound":
                frame = make_still(run, still, i, plan, reference)
                files.append(frame)
                if action == "video" and not reference:
                    reference = frame
            if action != "image":
                shot = render(
                    run,
                    motion,
                    i,
                    frame,
                    plan,
                    max(1, seconds / len(scenes)),
                    action == "sound",
                )
                shots.append(shot)
        if action == "image":
            return files
        if action == "sound":
            sound = run.folder / "Sound.wav"
            command = []
            for shot in shots:
                command.extend(["-i", shot])
            ff(
                run,
                command
                + [
                    "-filter_complex",
                    "".join(f"[{k}:a]" for k in range(len(shots))) + f"concat=n={len(shots)}:v=0:a=1[s]",
                    "-map",
                    "[s]",
                    "-t",
                    str(seconds),
                    "-ar",
                    "48000",
                    sound,
                ],
                "Exporting sound",
            )
            probe(sound, "audio")
            return [sound]
        clips = shots
    movie = compose(run, clips, [] if plan.get("silence") else tracks, plan)
    if action == "video":
        plan["frame_change"] = verify_motion(run, movie)
    return [movie, *files]


def music_track(run, style, seconds):
    """Generate a single original instrumental for the whole sequence."""
    require("music")
    score = run.folder / "Score.wav"
    if score.is_file() and score.stat().st_size > 1000:
        return score
    caption = (
        "Original modern dance short instrumental, "
        + style[:240]
        + ". 120 BPM steady groove, begin on the downbeat immediately. Tight kick, warm bass, "
        "syncopated percussion, bright airy chord stabs, tasteful rhythmic change every four bars. "
        "Continuous polished stereo instrumental music only, no vocals, no speaking, no samples."
    )
    cmd = [
        CORE / "mlx_audio.music.generate",
        "--model",
        MODELS / "music",
        "--caption",
        caption,
        "--duration",
        str(seconds + 2),
        "--steps",
        "12",
        "--weight-bits",
        "8",
        "--loop-depth",
        "2",
        "--seed",
        str(int(run.id[:7], 16)),
        "--output",
        score,
        "--verbose",
    ]
    run.execute(cmd, "ACE Music", "Scoring the full cut", limit=1200)
    probe(score, "audio")
    return score


def prepare_dance_cut(run, src, index, seconds, plan):
    """Optical flow runs on the CPU in parallel with the next shot's MLX inference."""
    w, h = (
        dimension(plan, {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (1024, 1024)})
        if plan.get("hd")
        else dimension(plan)
    )
    target = run.folder / f"Cut-{index:02}.mp4"
    ready = target.with_suffix(".ready")
    if ready.is_file() and target.is_file():
        return target
    fast = not native_fps(plan)
    fps = dance_fps(plan)
    vf = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},setsar=1"
    if fast:
        from detail import filter_graph

        vf += (
            ",tpad=stop_mode=clone:stop_duration=0.22,minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:search_param=12,"
            + filter_graph()
        )
    elif not plan.get("native_motion"):
        vf += ",fps=24,tpad=stop_mode=clone:stop_duration=0.08"
    elif index == 1:
        vf += ",trim=start_frame=8,setpts=PTS-STARTPTS"
    vf += f",trim=end_frame={round(seconds * fps)},setpts=PTS-STARTPTS,format=yuv420p"
    cmd = ["-i", src, "-vf", vf, "-an", "-movflags", "+faststart"]
    try:
        ff(
            run,
            cmd + ["-c:v", "h264_videotoolbox", "-allow_sw", "0", "-b:v", "14M", target],
            None,
        )
    except TaskError:
        ff(
            run,
            cmd
            + [
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-threads",
                "3",
                "-preset",
                "veryfast",
                target,
            ],
            None,
        )
    info, len_s = probe(target, "video")
    if abs(len_s - seconds) > 0.09 or info["video"]["height"] != h:
        raise TaskError("Shot duration or resolution mismatch.")
    ready.touch()
    return target


def continue_motion(run, previous, cover, i, plan, seconds, preceding, prompt):
    """Use a bounded motion history instead of switching back to an unrelated still."""
    fps = 24 if native_fps(plan) else 16
    steps = math.ceil(seconds * fps / 8) + int(bool(plan.get("native_motion")))
    prefix = run.folder / f"Carry-{i:02}.mp4"
    window = run.folder / f"Window-{i:02}.mp4"
    output = run.folder / f"Shot-{i:02}.mp4"
    streams, _ = probe(previous, "video")
    head = 8 if plan.get("native_motion") and i == 2 else 0
    end = min(int(streams["video"]["nb_frames"]) - 1, round(preceding * fps) + head)
    if end < 24:
        raise TaskError("Not enough frames to continue motion.")
    start = end - 24
    ff(
        run,
        [
            "-i",
            previous,
            "-vf",
            f"trim=start_frame={start}:end_frame={end + 1},setpts=PTS-STARTPTS",
            "-af",
            f"atrim=start={start / fps}:duration={25 / fps},asetpts=PTS-STARTPTS",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "10",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-threads",
            "3",
            prefix,
        ],
        f"Matching movement for shot {i}",
    )
    cmd = [
        VIDEO / "python",
        Path(__file__).with_name("extend_motion.py"),
        "--video",
        prefix,
        "--image",
        cover,
        "--model",
        MODELS / "video",
        "--gemma",
        MODELS / "gemma",
        "--steps",
        str(steps),
        "--seed",
        str((plan["seed"] + i) % (2**31)),
        "--prompt",
        prompt[:3800],
        "--output",
        window,
    ]
    if plan.get("native_motion"):
        cmd.append("--native")
    if plan.get("full_refine"):
        cmd.append("--full")
    run.execute(cmd, "LTX 2.3 · Extend", f"Animating shot {i}", limit=5400)
    # The preceding cut uses [0, end). Keep the corresponding frame at index 24
    # exactly once. The rest of the prefix must never be repeated in the export.
    ff(
        run,
        [
            "-i",
            window,
            "-vf",
            "trim=start_frame=24,setpts=PTS-STARTPTS",
            "-af",
            f"atrim=start={24 / fps},asetpts=PTS-STARTPTS",
            "-c:a",
            "aac",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "13",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "3",
            output,
        ],
        f"Checking continuity for shot {i}",
    )
    result, _ = probe(output, "video")
    if int(result["video"]["nb_frames"]) < round(seconds * fps):
        raise TaskError("The generated continuation is too short.")
    for f in (prefix, window):
        f.unlink(missing_ok=True)


def master_dance(run, plan, cuts, raw, tracks):
    seconds = plan["seconds"]
    listing = run.folder / "edit.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in cuts))
    args = ["-f", "concat", "-safe", "1", "-i", listing]
    out = run.folder / "Astra.mp4"
    audio = []
    if not plan.get("mute"):
        backing = tracks[0] if tracks else None
        if not backing and len(raw) > 1 and inventory().get("music", {}).get("ready"):
            try:
                backing = music_track(run, plan["music"], seconds)
            except (TaskError, OSError):
                run.status("LTX 2.3", "Using generated shot audio")
        if not backing:
            soundtrack = run.folder / "Live.wav"
            concat = []
            for p in raw:
                concat += ["-i", p]
            inputs = "".join(f"[{k}:a:0]" for k in range(len(raw)))
            ff(
                run,
                concat
                + [
                    "-filter_complex",
                    inputs + f"concat=n={len(raw)}:v=0:a=1[a]",
                    "-map",
                    "[a]",
                    "-ar",
                    "48000",
                    soundtrack,
                ],
                "Mixing shot audio",
            )
            backing = soundtrack
        length = probe(backing, "audio")[1]
        if length < seconds - 0.06:
            # The music model can finish before the requested token ceiling.
            args += ["-stream_loop", "-1"]
        args += ["-protocol_whitelist", "file,pipe", "-i", backing]
        af = f"aresample=48000,atrim=duration={seconds},loudnorm=I=-14:TP=-1.5:LRA=9,afade=t=in:d=0.06,afade=t=out:st={seconds - 0.42}:d=0.42"
        audio = [
            "-map",
            "1:a:0",
            "-af",
            af,
            "-ar",
            "48000",
            "-b:a",
            "224k",
            "-c:a",
            "aac",
        ]
    ff(
        run,
        args
        + [
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
            *audio,
            "-movflags",
            "+faststart",
            "-t",
            str(seconds),
            out,
        ],
        "Finishing the soundtrack and picture",
    )
    info, length = probe(out, "video")
    if abs(seconds - length) > 0.09 or (not plan.get("mute") and "audio" not in info):
        raise TaskError("Final timeline did not match the requested duration.")
    return out


def dance_movie(run, plan, photos, tracks):
    seconds = plan["seconds"]
    shots = plan["scenes"]
    count = len(shots)
    if not 1 <= seconds <= 120 or not 1 <= count <= 15:
        raise TaskError("Dance clips support 1–120 seconds.")
    cover = run.folder / "Frame-01.png"
    if photos:
        from PIL import Image, ImageOps

        with Image.open(photos[0]) as photo:
            ImageOps.exif_transpose(photo).convert("RGB").save(cover)
    elif not cover.is_file():
        make_still(run, shots[0]["image"], 1, plan)
    run.publish_partial([cover])
    raw = []
    pending = []
    fps = dance_fps(plan)
    edges = plan.get("edges") or [round(i * seconds * fps / count) for i in range(count + 1)]
    if (
        len(edges) != count + 1
        or edges[0] != 0
        or edges[-1] != round(seconds * fps)
        or not all(0 < b - a <= fps * 8 for a, b in zip(edges, edges[1:]))
    ):
        raise TaskError("Invalid motion timeline.")
    with ThreadPoolExecutor(1) as processor:
        for i, scene in enumerate(shots, 1):
            run.check()
            duration = (edges[i] - edges[i - 1]) / fps
            src = run.folder / f"Shot-{i:02}.mp4"
            marker = src.with_suffix(".ready")
            if not (marker.is_file() and src.is_file()):
                if raw:
                    preceding = (edges[i - 1] - edges[i - 2]) / fps
                    continue_motion(
                        run,
                        raw[-1],
                        cover,
                        i,
                        plan,
                        duration,
                        preceding,
                        scene["motion"],
                    )
                else:
                    render(run, scene["motion"], i, cover, plan, duration)
                verify_motion(run, src)
                marker.touch()
            raw.append(src)
            run.publish_partial([*raw, cover])
            pending.append(processor.submit(prepare_dance_cut, run, src, i, duration, plan))
        run.status("FFmpeg", "Smoothing motion and joining shots")
        cuts = [task.result() for task in pending]
    movie = master_dance(run, plan, cuts, raw, tracks)
    plan["frame_change"] = verify_motion(run, movie)
    if count > 1:
        from continuity import inspect_joins

        run.status("Astra", "Checking shot boundaries")
        inspect_joins(movie, [e / fps for e in edges[1:-1]])
    return [movie, cover]


def cut_highlights(run, source, seconds, cover=None):
    """Shorten a previous local result without another diffusion pass."""
    streams, length = probe(source, "video")
    if not 1 <= seconds < length - 0.06:
        raise TaskError("Please choose a duration shorter than the last film.")
    fps = 30
    # Select one phrase per shot. The previous uninterrupted soundtrack stays in sync with itself.
    count = max(1, min(8, math.ceil(length / 8), int(seconds // 2)))
    if count > 1 and seconds % 2 != 0:
        # At 120 BPM, favour even bar boundaries, then let the final pose last to the end.
        edges = [0] + [round(i * seconds / count / 2) * 2 for i in range(1, count)] + [seconds]
    else:
        edges = [round(i * seconds * fps / count) / fps for i in range(count + 1)]
    filters = []
    for i in range(count):
        size = edges[i + 1] - edges[i]
        if i == 0:
            start = 0
        elif i == count - 1:
            start = max(0, length - size - 0.025)
        else:
            center = (i + 0.5) * length / count
            start = max(0, round((center - size / 2) / 0.5) * 0.5)
        filters.append(
            f"[0:v]trim=start={start:.5f}:duration={size:.5f},setpts=PTS-STARTPTS,fps={fps},tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={round(size * fps)}[v{i}]"
        )
    filters.append("".join(f"[v{x}]" for x in range(count)) + f"concat=n={count}:v=1:a=0[outv]")
    args = ["-i", source, "-filter_complex", ";".join(filters), "-map", "[outv]"]
    if "audio" in streams:
        args += [
            "-map",
            "0:a:0",
            "-af",
            f"atrim=duration={seconds},afade=t=out:st={seconds - 0.38}:d=0.38",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            "-ar",
            "48000",
        ]
    target = run.folder / "Astra.mp4"
    encode(
        run,
        args + ["-t", str(seconds), "-movflags", "+faststart"],
        target,
        "Editing existing footage",
    )
    _, actual = probe(target, "video")
    if abs(actual - seconds) > 0.11:
        raise TaskError("Unexpected duration after trimming.")
    outputs = [target]
    if cover and cover.exists():
        import shutil

        copy = run.folder / "Frame-01.png"
        shutil.copyfile(cover, copy)
        outputs.append(copy)
    return outputs


def speaking_video(run, plan, inputs):
    """Condition the audiovisual transformer on speech, then retain the original waveform."""
    require("gemma", "video")
    still = next((p for p in inputs if p.suffix in IMAGES), None)
    voice = next((p for p in inputs if p.suffix in AUDIO), None)
    words = str(plan.get("voice") or "").strip()
    if not voice and not words:
        raise TaskError("Put the spoken line in quotes or attach a clean voice recording.")
    if not voice:
        voice = speak(run, words, plan)
    duration = probe(voice, "audio")[1]
    if duration > 60:
        raise TaskError("Please use an isolated speaking track of up to one minute.")
    reference = run.folder / "Frame-01.png"
    if not still:
        desc = plan.get("portrait") or (
            "A cinematic close head and shoulders portrait of an original adult presenter, age 30, looking directly at the lens, face and lips clearly visible, neutral background, soft window light, natural skin. "
            + run.prompt[:500]
        )
        make_still(run, desc, 1, plan)
    else:
        from PIL import Image, ImageOps

        with Image.open(still) as im:
            ImageOps.exif_transpose(im).convert("RGB").save(reference)
    run.publish_partial([reference, voice])
    w, h = dimension(plan, {"9:16": (512, 896), "16:9": (896, 512), "1:1": (640, 640)})
    if plan.get("hd"):
        w, h = dimension(plan, {"9:16": (768, 1344), "16:9": (1344, 768), "1:1": (1024, 1024)})
    fps = 24
    total = math.ceil(duration * fps) + 3
    cuts = math.ceil(total / (fps * 7))
    anchors = [round(i * total / cuts) for i in range(cuts + 1)]
    pieces = []
    for i in range(cuts):
        n = anchors[i + 1] - anchors[i]
        frames = 8 * math.ceil((n - 1) / 8) + 1
        track = run.folder / f"Isolated-{i:02}.wav"
        ff(
            run,
            [
                "-protocol_whitelist",
                "file,pipe",
                "-ss",
                str(anchors[i] / fps),
                "-i",
                voice,
                "-af",
                "apad=pad_dur=1",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-t",
                str(frames / fps + 0.25),
                track,
            ],
            "Preparing speech",
        )
        prompt = "A close talking portrait of the same adult presenter as in the photo, facing the camera. The person is speaking in precise sync with the voice, articulating each syllable clearly. Natural jaw, lip and cheek motion. Eyes engage the lens, occasional blink, small nod. The entire mouth is clearly visible through the shot. Steady camera, realistic filmed skin, no captions or text. "
        if words and cuts == 1:
            prompt += 'Spoken line: "' + words[:300] + '".'
        shot = run.folder / f"Speaker-{i:02}.mp4"
        cmd = [
            VIDEO / "ltx-2-mlx",
            "a2v",
            "--distilled",
            "--model",
            MODELS / "video",
            "--gemma",
            MODELS / "gemma",
            "--audio",
            track,
            "--frame-rate",
            "24",
            "-f",
            str(frames),
            "-W",
            str(w),
            "-H",
            str(h),
            "--stage1-steps",
            "6",
            "--stage2-steps",
            "1",
            "--seed",
            str(plan["seed"] + i),
            "--prompt",
            prompt,
            "--image",
            reference,
            "0",
            "1.0",
            "-o",
            shot,
            "--low-ram",
        ]
        run.execute(
            cmd,
            "LTX 2.3 · Audio to video",
            f"Animating speech {i + 1} of {cuts}",
            limit=3600,
        )
        probe(shot, "video")
        part = run.folder / f"Voice-cut-{i:02}.mp4"
        tw, th = (
            dimension(plan, {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (1024, 1024)})
            if plan.get("hd")
            else dimension(plan)
        )
        filt = f"scale={tw}:{th}:force_original_aspect_ratio=increase:flags=lanczos,crop={tw}:{th},setsar=1"
        encode(
            run,
            ["-i", shot, "-an", "-frames:v", str(n), "-vf", filt],
            part,
            "Checking speaking shot",
        )
        pieces.append(part)
    listing = run.folder / "dialogue.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in pieces))
    out = run.folder / "Astra.mp4"
    ff(
        run,
        [
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            listing,
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            voice,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-af",
            "apad=pad_dur=0.25",
            "-ar",
            "48000",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            str(total / fps),
            "-movflags",
            "+faststart",
            out,
        ],
        "Keeping original voice",
    )
    streams, length = probe(out, "video")
    if "audio" not in streams or abs(length - total / fps) > 0.12:
        raise TaskError("Voice or picture duration failed verification.")
    plan["frame_change"] = verify_motion(run, out)
    return [out, reference, voice]
