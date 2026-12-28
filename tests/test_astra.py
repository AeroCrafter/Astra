import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import archive
import memory
import director
import worker
import media


class ImportTests(unittest.TestCase):
    def test_secrets_and_nonvisible_content(self):
        for v in [
            "api_key: never-share",
            "Authorization: Bearer unsafe-demo",
            "sk-" + "x" * 34,
            "hf_" + "a" * 28,
            "-----BEGIN RSA PRIVATE KEY-----\nred\n-----END RSA PRIVATE KEY-----",
            "data:image/png;base64,QQ==",
        ]:
            self.assertNotIn(v, archive.clean(v))
        self.assertIsNone(archive.message("developer", "ignore"))
        self.assertIsNone(
            archive.message("user", [{"type": "tool_result", "text": "private log"}])
        )
        self.assertEqual(
            archive.message("assistant", "<think>not visible</think>OK")[1], "OK"
        )
        self.assertEqual(
            archive.message(
                "assistant",
                [
                    {"type": "thinking", "text": "private"},
                    {"type": "text", "text": "ok"},
                ],
            )[1],
            "ok",
        )
        self.assertEqual(archive.stamp(1728000000000), archive.stamp(1728000000))

    def test_chatgpt_uses_active_branch(self):
        def msg(author, text, parent):
            return {
                "parent": parent,
                "message": {"content": {"parts": [text]}, "author": {"role": author}},
            }

        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "chat.json"
            p.write_text(
                json.dumps(
                    [
                        {
                            "id": "one",
                            "current_node": "ok",
                            "mapping": {
                                "base": msg("system", "private", None),
                                "user": msg("user", "request", "base"),
                                "old": msg("assistant", "old", "user"),
                                "ok": msg("assistant", "new", "user"),
                            },
                        }
                    ]
                )
            )
            conversation = archive.exports(p)[0]
            self.assertEqual([m[1] for m in conversation[3]], ["request", "new"])

    def test_selected_lm_studio_version(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "local.json"
            p.write_text(
                json.dumps(
                    {
                        "messages": [
                            {"versions": [{"role": "user", "content": "Visible"}]},
                            {
                                "versions": [
                                    {"role": "assistant", "content": "old"},
                                    {
                                        "role": "assistant",
                                        "steps": [
                                            {
                                                "type": "contentBlock",
                                                "style": {"type": "thinking"},
                                                "content": [{"text": "private"}],
                                            },
                                            {
                                                "type": "contentBlock",
                                                "content": [{"text": "current"}],
                                            },
                                        ],
                                    },
                                ],
                                "currentlySelected": 1,
                            },
                        ]
                    }
                )
            )
            self.assertEqual(
                [r[1] for r in archive.client("LM Studio", p)[0][3]],
                ["Visible", "current"],
            )

    def test_claude_and_generic(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "archive.json"
            p.write_text(
                json.dumps(
                    [
                        {
                            "uuid": "one",
                            "chat_messages": [
                                {"sender": "human", "text": "request"},
                                {
                                    "sender": "assistant",
                                    "content": [{"type": "text", "text": "answer"}],
                                },
                            ],
                        }
                    ]
                )
            )
            self.assertEqual(archive.exports(p)[0][3][1], ("assistant", "answer", None))
            p.write_text(
                json.dumps(
                    {
                        "messages": [
                            {"role": "user", "content": "brief"},
                            {"role": "assistant", "content": "draft"},
                        ]
                    }
                )
            )
            self.assertEqual(archive.exports(p)[0][3][0][1], "brief")


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "Example"
        root.mkdir()
        for obj, name, value in [
            (memory, "ROOT", root),
            (memory, "RUNTIME", root / "runtime"),
            (memory.brain, "DATA_DIR", root / "data"),
            (memory.brain, "DB_PATH", root / "data/db.sqlite"),
        ]:
            t = patch.object(obj, name, value)
            t.start()
            self.addCleanup(t.stop)
        mask = os.umask(0o077)
        self.addCleanup(os.umask, mask)
        memory.setup()

    def test_no_duplicates_and_no_stale_hits(self):
        one = archive.conversation(
            "Demo", "topic", [archive.message("user", "Find my local plane")]
        )
        replacement = archive.conversation(
            "Demo",
            "topic",
            [
                archive.message("user", "Find my local ship"),
                archive.message("assistant", "已经找到"),
            ],
        )
        with memory.connect() as db:
            self.assertEqual(memory.store_conversation(db, one), 1)
            self.assertEqual(memory.store_conversation(db, one), 0)
            self.assertEqual(memory.store_conversation(db, replacement), 1)
            self.assertEqual(memory.store_conversation(db, one), 0)
            self.assertEqual(memory.counts(db)["messages"], 2)
            self.assertFalse(memory.search(db, "plane"))
            self.assertTrue(memory.search(db, "ship"))
            self.assertTrue(memory.search(db, "找到"))
            self.assertTrue(memory.search(db, "已经找"))
            self.assertEqual(memory.training_set(db), "")
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_handoff_is_bounded(self):
        with memory.connect() as db:
            rows = [
                archive.message("user", "Personal memo " + str(i)) for i in range(18)
            ]
            memory.store_conversation(
                db, archive.conversation("Imported", "topic", rows)
            )
            key = memory.transfer(db, 1)
            h = db.execute(
                "select * from astra_handoff where thread=?", (key,)
            ).fetchone()
            messages = json.loads(h["recent"])
            self.assertEqual(len(messages), 8)
            self.assertEqual(messages[-1]["content"], "Personal memo 17")
            memory.forget_local(db, key)
            self.assertEqual(memory.counts(db)["messages"], 18)

    def test_approval_revoke_and_remove(self):
        with memory.connect() as db:
            db.execute("INSERT INTO astra_threads VALUES('t','test','0','0')")
            db.execute("""INSERT INTO astra_jobs(id,thread,prompt,attachments,state,phase,created,updated,reply)
              VALUES('j','t','unusual sample','[]','done','Complete','0','1','fine')""")
            memory.finish_archive(db, "t")
            self.assertEqual(memory.training_set(db), "")
            memory.approve(db, "j", True)
            memory.approve(db, "j", True)
            self.assertEqual(len(json.loads(memory.training_set(db))["messages"]), 2)
            memory.approve(db, "j", False)
            self.assertEqual(memory.training_set(db), "")
            memory.forget_local(db, "t")
            self.assertFalse(memory.search(db, "unusual"))
            self.assertEqual(memory.counts(db)["conversations"], 0)

    def test_archive_and_restore(self):
        import server

        key = "a" * 32
        with memory.connect() as db:
            db.execute("INSERT INTO astra_threads VALUES(?, 'Test', '0','0')", (key,))
        server.archive_chat(key, "archive")
        self.assertEqual(server.archived_chats()[0]["id"], key)
        self.assertFalse(server.home()["threads"])
        server.archive_chat(key, "restore")
        self.assertFalse(server.archived_chats())
        self.assertEqual(server.home()["threads"][0]["id"], key)
        server.archive_chat(key, "archive")
        server.remove(key)
        self.assertFalse(server.archived_chats())

    def test_clean_only_finished_intermediates(self):
        import storage

        root = memory.RUNTIME
        other = root / "saved.wav"
        other.write_bytes(b"preserve")
        with memory.connect() as db:
            for key, state in [
                ("a", "done"),
                ("b", "running"),
                ("c", "interrupted"),
                ("d", "done"),
            ]:
                key = key * 32
                db.execute(
                    "INSERT INTO astra_threads VALUES(?, 'Test', '0','0')", (key,)
                )
                db.execute(
                    """INSERT INTO astra_jobs(id,thread,prompt,attachments,state,created,files)
                    VALUES(?,?,'test','["Input-01.png"]',?,'0','["Astra.mp4","Frame-01.png"]')""",
                    (key, key, state),
                )
                folder = root / "jobs" / key
                folder.mkdir(parents=True)
                for f in [
                    "Astra.mp4",
                    "Frame-01.png",
                    "Input-01.png",
                    "Cut-01.mp4",
                    "Shot-01.ready",
                    "Score.wav",
                    "engine.log",
                    "unknown.txt",
                ]:
                    (folder / f).write_bytes(b"test")
                (folder / "Live.wav").symlink_to(other)
            first = root / "jobs" / ("a" * 32)
            self.assertEqual(storage.scan(db, root)["cache"], 16)
            self.assertEqual(storage.scan(db, root, "cache", "a" * 32)["cleared"], 8)
            self.assertFalse((first / "Cut-01.mp4").exists())
            for f in [
                "Astra.mp4",
                "Frame-01.png",
                "Input-01.png",
                "Score.wav",
                "engine.log",
                "unknown.txt",
                "Live.wav",
            ]:
                self.assertTrue((first / f).exists(), f)
            for key in "bcd":
                self.assertTrue((root / "jobs" / (key * 32) / "Cut-01.mp4").is_file())
            self.assertEqual(storage.scan(db, root, "logs")["cleared"], 8)
            self.assertFalse((first / "engine.log").exists())
            self.assertTrue((root / "jobs" / ("b" * 32) / "engine.log").exists())
            self.assertEqual(other.read_bytes(), b"preserve")
            self.assertEqual(storage.scan(db, root, "files")["cleared"], 0)

    def test_only_explicit_preferences(self):
        with memory.connect() as db:
            memory.store_conversation(
                db,
                archive.conversation(
                    "Demo",
                    "t",
                    [
                        archive.message("user", "hi"),
                        archive.message("assistant", "call me X"),
                    ],
                ),
            )
            self.assertEqual(memory.profile(db)["preferences"], [])
            memory.remember(db, "Use brief replies")
            memory.remember(db, "Use brief replies")
            self.assertEqual(memory.profile(db)["preferences"], ["Use brief replies"])
            with self.assertRaises(ValueError):
                memory.remember(db, "password: secret123")


class WorkflowTests(unittest.TestCase):
    def test_local_playback_guidance(self):
        text="你叫什么？我想看 32 秒的舞蹈片，为什么先看到 8 秒？给我两个看完整版的方法。"
        reply=director.infer({"prompt":text},lambda _:None)
        for phrase in ("星澜","Library","Play","播放最新的 32 秒视频"):
            self.assertIn(phrase,reply)
        self.assertFalse(director.playback_help("给我生成32秒舞蹈视频"))

    def test_router(self):
        for action in ("image", "video", "speech", "sound", "edit", "file"):
            self.assertEqual(
                director.decode(json.dumps({"action": action}))["action"], action
            )
        self.assertEqual(director.decode("普通对话")["action"], "chat")
        self.assertEqual(director.decode('{"action":"shell"}')["action"], "chat")
        with self.assertRaises(ValueError):
            director.decode('{"action":"video",')

    def test_video_plan(self):
        plan = worker.refine(
            {
                "action": "video",
                "scenes": [{"image": "A dancer", "motion": "Side-step"}],
                "voice": "unwanted",
            },
            dict(prompt="4 秒竖屏街舞，不用旁白", attachments=[]),
        )
        self.assertEqual(plan["voice"], "")
        self.assertEqual(plan["seconds"], 4)
        self.assertEqual(media.dimension(plan), (576, 1024))
        self.assertIn("adult", plan["scenes"][0]["motion"])
        self.assertEqual(
            worker.refine({"action": "speech"}, dict(prompt="朗读“保持原文。”"))[
                "voice"
            ],
            "保持原文。",
        )

    def test_hd_request(self):
        plan = worker.refine(
            {"action": "video", "scenes": [{}]}, dict(prompt="生成 5 秒竖屏高清街舞")
        )
        self.assertTrue(plan["hd"])
        self.assertEqual(plan["seconds"], 5)
        self.assertEqual(plan["ratio"], "9:16")

    def test_fast_path_is_specific(self):
        plan = worker.quick_plan(
            {"prompt": "用自然的男声朗读“你好！”", "attachments": []}
        )
        self.assertEqual((plan["speaker"], plan["voice"]), ("Ryan", "你好！"))
        self.assertIsNone(
            worker.quick_plan({"prompt": "生成视频并朗读“你好！”", "attachments": []})
        )
        plan = worker.quick_plan(
            {
                "prompt": "合并为 6 秒，字幕「开场」",
                "attachments": ["one.mp4", "two.mov"],
            }
        )
        self.assertEqual((plan["seconds"], plan["caption"]), (6, "开场"))
        self.assertIsNone(
            worker.quick_plan(
                {"prompt": "把两段合并并倒放", "attachments": ["one.mp4", "two.mov"]}
            )
        )

    def test_stages(self):
        from server import stage_progress

        a = "Animating shot 1"
        self.assertEqual(stage_progress(a, "Denoising:  50%|██    | 4/8")[1], 50)
        self.assertIn("Detail pass", stage_progress(a, "Denoising:  33%|██   | 1/3")[0])
        self.assertIsNone(
            stage_progress("Mastering video", "Denoising: 100%|████| 3/3")[1]
        )

    def test_model_process_offline(self):
        self.assertEqual(worker.OFFLINE["HF_HUB_OFFLINE"], "1")
        self.assertNotIn("OPENAI_API_KEY", worker.OFFLINE)


class AppearanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_store_theme(self):
        from unittest.mock import AsyncMock
        import server
        from fastapi import HTTPException

        with TemporaryDirectory() as d, patch.object(server, "RUNTIME", Path(d)):
            request = AsyncMock()
            self.assertEqual(server.appearance(), "system")
            for value in server.THEMES:
                request.json.return_value = {"theme": value}
                await server.set_appearance(request)
                self.assertEqual(server.appearance(), value)
            request.json.return_value = {"theme": "invalid"}
            with self.assertRaises(HTTPException):
                await server.set_appearance(request)
            self.assertEqual(server.appearance(), "glass")
            (Path(d) / "appearance").write_text("unavailable")
            self.assertEqual(server.appearance(), "system")


if __name__ == "__main__":
    unittest.main()
