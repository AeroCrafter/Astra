import sys
import unittest
from pathlib import Path
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from documents import document_text, DocumentError
from intent import parse, enforce
from worker import quick_plan
from dance_brief import compose_brief


class IntentTests(unittest.TestCase):
    def test_routes(self):
        cases = [
            ("为什么跳舞视频里脚有重影，怎么改？", [], "chat"),
            ("你会生成跳舞视频吗？", [], "chat"),
            ("只解释，不生成。生成一段15秒跳舞视频需要什么硬件？", [], "chat"),
            ("给我写一段生成舞蹈视频的提示词", [], "chat"),
            ("分析这张图片上的文字", ["photo.png"], "chat"),
            ("帮我生成一张舞蹈海报，不要视频", [], "image"),
            ("让这张照片动起来，生成八秒视频", ["x.png"], "video"),
            ("做一条三十多秒自然流畅的竖屏爵士舞", [], "dance"),
            ("剪成15秒，保持原来的配乐", [], "edit"),
            ("给刚才的视频加旁白「今天出发」", [], "edit"),
            ("做个视频，画外音用女声朗读「出发吧」", [], "video"),
            ("不要对口型，只要配音，读出「早安」", [], "speech"),
            ("让她开口说「早安」，嘴型同步", ["p.png"], "talk"),
            ("做对口型视频", ["p.png", "n.wav"], "talk"),
            ("生成一段五秒雨声音效", [], "sound"),
            ("创作一段原创配乐，生成30秒", [], "music"),
            ("帮我总结附件", ["test.pdf"], "chat"),
            ("制作视频的流程是什么？只解释", [], "chat"),
        ]
        for text, files, want in cases:
            with self.subTest(text=text):
                plan = parse(text, files)
                self.assertEqual(plan["target"], want)
                if want == "chat":
                    self.assertIsNone(quick_plan(dict(prompt=text, attachments=files)))
                    self.assertEqual(enforce(dict(action="video"), plan)["action"], "chat")

    def test_user_overrides(self):
        req = parse("不要横屏，做竖屏。上一条32秒剪成十五秒，静音，不要字幕。")
        plan = enforce(dict(action="edit", seconds=32, ratio="16:9", voice="wrong", caption="wrong"), req)
        self.assertEqual(
            (plan["ratio"], plan["seconds"], plan["mute"], plan["voice"], plan["caption"]),
            ("9:16", 15, True, "", ""),
        )
        req = parse("配音、字幕分别处理。男声旁白「只要30秒」，字幕「夏天」，做个10秒视频。")
        self.assertEqual(
            (req["voice"], req["caption"], req["speaker"], req["seconds"]), ("只要30秒", "夏天", "Ryan", 10)
        )
        plan = quick_plan(dict(prompt="女声朗读「生成一段5秒视频」", attachments=[]))
        self.assertEqual((plan["action"], plan["voice"]), ("speech", "生成一段5秒视频"))
        self.assertEqual(parse("只做两张图，1:1")["images"], 2)
        self.assertEqual(parse("请做3.5秒视频")["seconds"], 3.5)
        self.assertEqual(compose_brief("不是15秒，改成三十二秒的舞蹈", {})["seconds"], 32)

    def test_office(self):
        with tempfile.TemporaryDirectory() as d:
            for suffix, part, xml in [
                ("docx", "word/document.xml", "<p><t>Hello</t></p>"),
                ("pptx", "ppt/slides/slide1.xml", "<s><p><t>Hello</t></p></s>"),
                (
                    "xlsx",
                    "xl/worksheets/sheet1.xml",
                    '<t><row><c r="A1" t="inlineStr"><is><t>Hello</t></is></c></row></t>',
                ),
            ]:
                path = Path(d) / ("a." + suffix)
                with zipfile.ZipFile(path, "w") as z:
                    z.writestr(part, xml)
                self.assertIn("Hello", document_text(path))
            path.write_bytes(b"not an Office file")
            with self.assertRaises(DocumentError):
                document_text(path)
