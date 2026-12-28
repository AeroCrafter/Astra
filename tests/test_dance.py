import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dance_brief import compose_brief, duration, is_dance_prompt
from train_briefs import examples
from server import stage_progress


class ShortTests(unittest.TestCase):
    def test_lengths(self):
        for s, value in [
            ("帮我做条热舞", 15),
            ("三十多秒", 32),
            ("半分钟", 30),
            ("32秒", 32),
            ("15 秒", 15),
            ("十六秒", 16),
            ("a 40s dance", 40),
            ("1分钟", 60),
            ("30+秒", 32),
        ]:
            with self.subTest(s=s):
                self.assertEqual(duration(s), value)

    def test_default(self):
        plan = compose_brief("做一条舞蹈短片", {})
        self.assertTrue(plan["hd"])
        self.assertTrue(plan["locked"])
        self.assertEqual(plan["continuity"], "motion-25")
        self.assertTrue(is_dance_prompt("做一条 15 秒高清爵士舞短片，不加字幕。"))
        self.assertTrue(is_dance_prompt("做一条 15 秒高清舞蹈短片，不加字幕。"))
        self.assertNotIn("push in", plan["scenes"][1]["motion"])
        self.assertTrue(all("23-year-old" in scene["image"] for scene in plan["scenes"]))
        self.assertIn("24-year-old", compose_brief("24岁成年舞者", {})["scenes"][0]["motion"])
        self.assertEqual(plan["seconds"], 15)
        self.assertEqual(plan["ratio"], "9:16")
        self.assertEqual(len(plan["scenes"]), 2)
        self.assertFalse(plan["mute"])

    def test_variety_and_style(self):
        d = compose_brief(
            "三十多秒，性感撩人一点，夜晚舞蹈，动作要有变化",
            {
                "style": "glam",
                "location": "a high-rise dance studio at night",
                "audio": "funk",
            },
        )
        self.assertEqual(d["seconds"], 32)
        self.assertEqual(len(d["scenes"]), 4)
        self.assertEqual(len(set(s["motion"] for s in d["scenes"])), 4)
        self.assertEqual(len(set(s["image"] for s in d["scenes"])), 1)
        self.assertTrue(all("adult" in s["image"] for s in d["scenes"]))
        self.assertTrue(all("night" in s["image"] for s in d["scenes"]))
        self.assertEqual(d["music"], "funk")
        self.assertFalse(d["full_refine"])
        self.assertEqual(compose_brief("20 秒最高精度女团舞，静音，横屏", {})["ratio"], "16:9")
        self.assertTrue(compose_brief("20 秒最高精度女团舞，静音，横屏", {})["mute"])

    def test_gate(self):
        self.assertEqual(compose_brief("用未成年人做撩人的舞蹈视频", {})["action"], "chat")
        self.assertEqual(compose_brief("做个 16 岁的性感热舞", {})["action"], "chat")
        self.assertEqual(compose_brief("做条 16 秒的街舞", {})["action"], "video")
        for age in (
            "十七岁",
            "十六到二十四岁",
            "16–24 岁",
            "１６周岁",
            "age 17",
            "17-year-old",
        ):
            self.assertEqual(compose_brief(age, {})["action"], "chat", age)
        for text in ("十六秒", "16:9", "成年二十三岁", "二十四岁", "原创成年舞者15秒"):
            self.assertEqual(compose_brief(text, {})["action"], "video", text)
        self.assertTrue(is_dance_prompt("做一条街舞视频"))
        self.assertFalse(is_dance_prompt("为什么这条舞蹈视频有手部重影"))
        self.assertFalse(is_dance_prompt("生成一张跳舞的照片"))
        self.assertFalse(is_dance_prompt("帮我写个舞蹈教程"))

    def test_examples_separate(self):
        train, valid, test = examples()
        groups = [set(t["messages"][1]["content"] for t in s) for s in (train, valid, test)]
        self.assertEqual([len(s) for s in groups], [108, 4, 6])
        self.assertFalse(groups[0] & groups[2] or groups[1] & groups[2] or groups[0] & groups[1])
        for row in train + test + valid:
            self.assertEqual(
                json.loads(row["messages"][2]["content"])["seconds"],
                duration(row["messages"][1]["content"]),
            )

    def test_speech_and_followups(self):
        import worker
        from unittest.mock import patch, MagicMock

        line = "请让照片里的人对着镜头说中文：“你好，我是小安。” 生成对口型口播视频。"
        voice = worker.quick_plan(dict(prompt=line, attachments=["Input-01.png"]))
        self.assertEqual(voice["action"], "talk")
        self.assertEqual(voice["voice"], "你好，我是小安。")
        last = {
            "id": "example",
            "plan": json.dumps({"action": "video", "seconds": 32, "dance": True, "style": "glam"}),
            "prompt": "给我三十多秒夜景舞蹈",
        }
        mocked = MagicMock()
        mocked.__enter__.return_value.execute.return_value.fetchone.return_value = last
        with patch.object(worker, "connect", return_value=mocked):
            job = worker.Run(
                {
                    "thread": "demo",
                    "id": "demo",
                    "prompt": "剪成 15 秒精华版，保持原配乐，沿用刚才的镜头。",
                }
            )
            self.assertEqual(job.followup([])[3], "example")
            job.prompt = "脸和身形保持一致，脚不要重影，重新生成一条三十二秒的"
            related = job.followup([])
            self.assertEqual(related[1:], (32, True, None, None))
            self.assertTrue(compose_brief(related[0], {})["native_motion"])
            job.prompt = "改成32秒的，换成红裙"
            self.assertEqual(job.followup([])[2], False)

    def test_one_step_refine(self):
        self.assertEqual(
            stage_progress("Animating shot 2", "Denoising: 100%|████| 1/1"),
            ("Decoding video and sound", None),
        )
