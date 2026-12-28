# Astra

A local AI workspace for Apple Silicon Macs. Ask in Chinese or English, bring files into a conversation and play the result in the same window. Built with AppKit, WebKit, SQLite, MLX and FFmpeg.

[中文指南](README.zh-CN.md) · [Privacy and deployment](PRIVACY.md) · [MIT license](LICENSE)

## Quick start

Use an Apple Silicon Mac with macOS 14 or later, Apple command line tools, Git, [uv](https://docs.astral.sh/uv/) and FFmpeg. Tested on a 48 GB Mac. Video workloads need substantial unified memory and may take tens of minutes.

```sh
git clone https://github.com/AeroCrafter/Astra.git
cd Astra
./setup.sh --base
open build/Astra.app
```

| Setup | What it installs |
| --- | --- |
| `--base` | Local app, chat imports, memory search, attachment previews and basic FFmpeg editing. No model weights. |
| `--chat` | Core MLX environment and Qwen 3.6 27B 4-bit, about 16 GB of weights. |
| `--tools` | Both Python environments and the pinned LTX packages. Bring your own compatible model files. |
| `--full` | All of the above plus the media models. About 66 GB of weights before temporary files, outputs and dependencies. |

Review [model terms](PRIVACY.md) before downloading. Use `./setup.sh --full` for the full workflow. The script reuses an existing compatible Qwen folder under LM Studio. For selected tools, run `./setup.sh --tools` and then `"$ASTRA_HOME/runtime/env/core/bin/python" models.py --install --only chat image tts` after setting ASTRA_HOME as below. The installer requires network access. Model tasks run locally.

The default workspace is `$HOME/Library/Application Support/Astra`. To use another location, export `ASTRA_HOME` as an absolute path before building and when using CLI tools. The locally signed app contains that workspace path and a snapshot of the backend source. Rebuild after updating. Do not redistribute the local build. Login startup is optional.


A local macOS workspace for conversation, memory and short media. The Mac app uses a private WebKit session to connect to a single queue on the same Mac. There are no cloud generation calls or accounts to sign into.

## Using the workspace

Open Astra.app. Type naturally in Chinese or English. Return submits a message, Shift-Return adds a line. Use the plus button to attach pictures, audio, clips or text files. Use **Use again** to bring a file into the next request. Media cards have playback, save and share controls. The library holds completed deliverables. Quitting the window leaves the login service running.

- **Continue a chat** copies up to eight recent messages from another client into a local thread. Each is shortened to 1,500 characters. It does not connect to another client's open task or restore live unsaved edits, attachments or command state.
- **Memory** shows providers, project summaries and confirmed preferences. Type “记住：我希望先给一句结论。” or use the preference field. Search matches literal phrases. The model sees a bounded selection of retrieved notes. Review technical details against the original project.
- **Export profile** downloads a compact context for a new model. The chat options menu exports a profile and the selected conversation. Review personal data before giving either to another service.
- **Local MCP configuration** exports an optional stdio connector with two read-only tools. Attach it only to trusted local clients. Those clients receive the information they request. This installer does not change any other AI client's settings.
- **Approve for training** saves a text pair. **Remove from training** revokes it. Memory can export the approved examples as JSONL. Approval does not start training. Inspect the export for private data, bad answers and rights issues before any future fine-tuning.

## Local data

Astra initializes its own workspace from the included schema. Third-party history sync is off by default. Pick sources in Memory → Choose local histories. The application never needs your home directory to be a Git repository.

| Location in the workspace | Purpose |
| --- | --- |
| data/second_brain.db | SQLite, FTS5, history cursors, approved examples and queue |
| context.json | Compatibility snapshot for the original CLI |
| inbox/conversations/ | JSON, JSONL, Markdown and plain text exports |
| runtime/jobs/ | Per-task inputs, outputs and logs, which can contain private text |
| runtime/removed/ | Retained files for locally removed conversations |
| runtime/backups/ | Pre-install database and context backup |
| runtime/models/ | Verified generation weights |
| runtime/env/ | Isolated Python 3.12 environments |

The archive reads supported versions of Codex, Claude Code, Gemini CLI, LM Studio, DeepSeek Harness, WorkBuddy, Grok, Aider, Ollaman and OpenCode where user-visible text is available. The service polls approximately every three minutes. It uses source IDs and revisions to skip unchanged records. A shorter partial file will not replace a longer saved thread. Removing an upstream conversation does not erase the local archive. Cloud-only history needs an export. ChatGPT exports use the active branch. Tool events, system prompts, private reasoning and non-text attachments are not intended for import.

Use role headings such as `User:` and `Assistant:` in plain text, ChatGPT or Claude conversation JSON, or a list of role/content messages. Export from the source account and select the conversation file, not personal account details. Credential detection is best effort. Database and media files are private to the macOS user, without additional application-level encryption. Do not import passwords, private keys or account exports containing credentials. macOS backups and any sync software you configure separately may copy local files.

## Model and tool behavior

Qwen 3.6 27B uses the existing MLX weights under LM Studio. MLX-VLM can inspect up to three images per message. A local planner chooses conversation, files, images, voice, sound, new video or editing. Simple explicit commands can go directly to synthesis or editing. Generated code is delivered as a draft file and never executed automatically. The worker does not publish, send messages or run arbitrary shell commands from the model.

Z-Image Turbo produces stills and reference frames. Qwen3 TTS supplies preset voices. LTX 2.3 distilled makes moving footage with audio or a sound track. FFmpeg assembles shots and mixes audio with a hardware encoder and a CPU fallback. General video generation supports up to five shots and 40 seconds per request. Dance mode defaults to 15 seconds in HD, interprets “三十多秒” as 32 seconds, and allows 1 to 120 seconds, with real diffusion shots up to eight seconds each. Make longer pieces by joining finished clips. Use a separate shot for each camera angle. Include “高清” or “720p” to generate a larger shot and frame it for 720 × 1280 or 1280 × 720. HD mode streams transformer weights to conserve memory and takes longer. The caption field is a static overlay. Exact beat synchronization, identity continuity, spelling in generated images and anatomy are not guaranteed. Watch the entire clip before publishing. Check any relevant model license, media rights and platform disclosure requirements.

Only one heavyweight process is admitted at a time. Each returns memory on exit. macOS memory warnings delay new heavy jobs. Sustained critical pressure stops the active generation. Long jobs may take minutes, particularly alongside builds and 3D rendering. **Stop** cancels a job. **Retry** can reuse its saved plan. An interrupted task is never rerun at login without a user action.

## Local development

```sh
export ASTRA_HOME="${ASTRA_HOME:-$HOME/Library/Application Support/Astra}"
PY="$ASTRA_HOME/runtime/env/core/bin/python"
"$PY" -m unittest discover -s tests -q
node --check web/app.js
swiftc -swift-version 5 -parse-as-library mac/Attachments.swift tests/ClipboardSmoke.swift -o build/clipboard-test
build/clipboard-test
```

Run `"$PY" service.py install` only to opt into login startup. `"$PY" service.py remove` removes that job and keeps data. Finish work before switching servers. The app and the CLI use a single queue and listen on the loopback interface only.

## Dance, voice and adaptation

- A short dance request routes through dance_brief.py. The small domain adapter applies only here. The model chooses style and describes appearance, music and movement. Deterministic timing and choreography templates turn that brief into a sequence. The current weights live in runtime/training/dance-v1/adapter. No prompt history was used to train them.
- train_briefs.py contains the synthetic data generator and the repeatable MLX training commands. It does nothing by default. Use `--train` on an idle machine with a fresh training directory. It refuses to replace an existing adapter. A gain on the six synthetic held-out examples does not establish general improvements in reasoning, appearance, movement or timing.
- The standard dance path generates 16 source frames per second at 768 × 1344 for vertical HD. It applies optical flow to output 30 fps at 720 × 1280, encodes on the Mac media engine while the next shot renders, and reuses completed shots on retry. Full refinement is available via “最高精度” at 24 fps. Screen a moving first preview before spending the time to finish a longer project.
- ACE Music V1 Flash creates an instrumental for longer dance sequences. If it ends early the music may loop. If generation fails the fallback uses the audio generated with each shot. User-supplied music stays local. No songs are fetched.
- Use a quoted speaking prompt or a portrait and a clean voice file. Qwen3 TTS can create the voice from text. LTX distilled audio-to-video is experimental. The output retains the original voice track. Verify lip movement by watching the result. File checks validate duration and tracks, not the pronunciation of each syllable.

## Playback, storage and continuity

Use ⌘, for Settings. Appearance is stored in runtime/appearance because WebKit uses an ephemeral session. Liquid Glass uses translucent WebKit surfaces and follows macOS appearance. Each sidebar menu supports archiving, storage inspection and deletion. Archiving hides the thread from Recent. Deletion removes the local transcript and retains the media under runtime/removed for recovery. The native confirmation moves recovery files to the Mac Trash. Cleanup excludes incomplete jobs, final outputs, input files, unknown file names and symbolic links. Clearing intermediate shots removes the option to reuse those shots for faster extensions.

In Library choose Play, or type “播放最新的32秒完整版”. A preview is a single raw shot. Duration on a final film comes from the media file. The motion-25 pipeline conditions each continuation on the previous 25 frames and an original reference, trims the overlap exactly once and uses a fixed full-length camera by default. Asking to extend a compatible recent dance in the same thread reuses completed raw shots when available. Review joins in the video card. Markers describe abrupt changes, not anatomical or identity verification.

For uninterrupted dance motion, ask for “自然流畅”, “脚步不要重影” or “原生24帧”. The Native 24 fps path renders at playback cadence and trims extra frames in motion. It omits optical-flow interpolation, repeated end frames and the end-pose image guide. Each continuation sees the reference before the carried segment. For consistent timing, older optical-flow shots are excluded when regenerating in this mode. Inspect moving feet and facial detail as well as the seam markers.

The optional local checks and detail filter are retrainable using continuity.py and detail.py with --train and --holdout on separate original assets. Parameters live under runtime/training/motion-v1. Their evaluation uses artificial splices and synthetic blur. Neither modifies LTX weights. The diagnostic script verify_movie.py checks a specific existing job, runs a full decode and optionally extends it only after all joins pass. Only use --reload-idle for a code update after the queue drains.
