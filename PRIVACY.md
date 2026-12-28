# Data, deployment and model notices

Astra is a single-user desktop service. It binds to 127.0.0.1 on port 39227. Anyone with access to the same account, its session file or the app's memory connector may have access to private data. Keep the workspace outside public folders and source control. Never expose this listener through a public tunnel, reverse proxy or port forward.

Local history adapters are opt-in. Turning one off stops subsequent scans. Previously imported text stays until removed. Memory → Import chats or files in the workspace's inbox/conversations folder are explicit imports. Selected project directories are optional. To index only the immediate project names and README summaries in a folder, add a projects array to runtime/local-settings.json, preserving other keys. Each entry has a path and an optional depth of 1 or 2. Use only directories you control.

The app reads pasteboard files on Paste or drop. Attachments go to local storage. Unsubmitted native copies are removed on dismissal or submission and stale copies expire on a later startup. Document extraction is text-only and bounded. The app does not run macros. Logs, approved training examples, exported profiles, private prompts and outputs may contain sensitive information. Redaction is best effort. The database has no additional application-level encryption. Deleted chat media is retained for recovery. Clearing cache does not remove models, the archive or backups.

This code does not implement a multi-tenant sandbox, remote execution gateway or billing. Use independent infrastructure and a separate data boundary for any third-party service. Check model terms and the rights to all supplied media before commercial use. No publication is performed by the generator.

## Third-party dependencies

MIT covers the original Astra source. Each third-party dependency, model and dataset keeps its own terms. No weights are included. Setup installs packages from the Python ecosystem and builds the pinned [LTX MLX port](https://github.com/dgrauet/ltx-2-mlx). FFmpeg is provided by the host.

The installer uses the public files and revisions listed in chat-model.json and models.json. Review each model card and upstream terms before downloading or deploying.

- [Qwen 3.6 27B](https://huggingface.co/mlx-community/Qwen3.6-27B-4bit)
- [Gemma 3](https://huggingface.co/mlx-community/gemma-3-12b-it-4bit)
- [LTX 2.3](https://huggingface.co/dgrauet/ltx-2.3-mlx-q4)
- [Z-Image Turbo](https://huggingface.co/mflux-community/z-image-turbo-mflux-q6)
- [Qwen3 TTS](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit)
- [ACE Music](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash)
