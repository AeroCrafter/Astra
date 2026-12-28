import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import worker
import media
from dance_brief import compose_brief, is_dance_prompt
from detail import filter_graph
from continuity import features
import numpy as np


class MotionTests(unittest.TestCase):
    def test_native_dance_stays_in_motion(self):
        prompt = "生成32秒真人跳舞，同一张脸，脚步不要重影，别停下来"
        self.assertTrue(is_dance_prompt(prompt))
        plan = compose_brief(prompt, {})
        self.assertTrue(plan["native_motion"])
        self.assertEqual(media.dance_fps(plan), 24)
        self.assertEqual(len(plan["scenes"]), 6)
        self.assertEqual(len(set(scene["phase"] for scene in plan["scenes"])), 6)
        for scene in plan["scenes"]:
            self.assertNotIn("final pose", scene["motion"])
            self.assertIn("through the last", scene["motion"])
        self.assertEqual(media.dance_fps(compose_brief("生成舞蹈快速预览", {})), 30)

    def test_native_trim_and_guide(self):
        plan = compose_brief("做一条32秒原生24帧爵士舞", {})
        plan["seed"] = 1010
        run = MagicMock()
        with (
            TemporaryDirectory() as tmp,
            patch.object(media, "require"),
            patch.object(media, "probe") as probe,
        ):
            run.folder = Path(tmp)
            src = run.folder / "Shot-01.mp4"
            cover = run.folder / "Frame-01.png"
            span = 128 / 24
            probe.return_value = ({"video": {"nb_frames": 145, "height": 1280}}, span)
            media.render(run, "dance", 1, cover, plan, span)
            cmd = run.execute.call_args.args[0]
            self.assertEqual(cmd[cmd.index("-f") + 1], "145")
            self.assertEqual(cmd[cmd.index("--frame-rate") + 1], "24")
            self.assertNotIn("last", cmd)
            with patch.object(media, "ff") as ff:
                media.prepare_dance_cut(run, src, 1, span, plan)
                vf = ff.call_args.args[1][3]
                self.assertIn("trim=start_frame=8", vf)
                self.assertIn("trim=end_frame=128", vf)
                self.assertNotIn("minterpolate", vf)
                self.assertNotIn("tpad", vf)
                ff.reset_mock()
                media.continue_motion(run, src, cover, 2, plan, span, span, "continue")
                self.assertIn("start_frame=112:end_frame=137", ff.call_args_list[0].args[1][3])
                self.assertIn("--native", run.execute.call_args.args[0])
                self.assertIn("trim=start_frame=24", ff.call_args_list[-1].args[1][3])

    def test_motion_can_be_extended_without_rerendering(self):
        old = compose_brief("15秒高清舞蹈", {})
        previous = {"id": "source", "plan": json.dumps(old), "prompt": "做15秒舞蹈视频"}
        mocked = MagicMock()
        mocked.__enter__.return_value.execute.return_value.fetchone.return_value = previous
        with (
            TemporaryDirectory() as tmp,
            patch.object(worker, "JOBS", Path(tmp)),
            patch.object(worker, "connect", return_value=mocked),
        ):
            source = Path(tmp) / "source"
            source.mkdir()
            for i in (1, 2):
                (source / f"Shot-{i:02}.mp4").write_bytes(b"x")
                (source / f"Shot-{i:02}.ready").touch()
            run = worker.Run(
                {
                    "id": "new",
                    "prompt": "延长到三十二秒，沿用角色，全程固定机位",
                    "thread": "demo",
                }
            )
            run.folder.mkdir()
            run.status = MagicMock()
            related = run.followup([])
            self.assertEqual(related[1], 32)
            self.assertTrue(related[4])
            plan = compose_brief(related[0], {})
            run.reuse_motion(plan, related)
            self.assertEqual(plan["edges"], [0, 225, 450, 620, 790, 960])
            self.assertEqual(plan["reused"], 2)
            self.assertEqual(len(plan["scenes"]), 5)
            self.assertTrue((run.folder / "Shot-02.ready").exists())
            run.prompt = "延长到32秒，换装"
            self.assertFalse(run.followup([])[4])
            (source / "Shot-01.ready").unlink()
            fresh = compose_brief(related[0], {})
            run.reuse_motion(fresh, related)
            self.assertNotIn("reused", fresh)

    def test_incompatible_model_cannot_inject_filters(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "detail.json"
            p.write_text(json.dumps({"kernel": ["fake"] * 25}))
            self.assertEqual(filter_graph(p), "cas=strength=0.26")
            p.write_text(json.dumps({"kernel": [0] * 12 + [1024] + [0] * 12}))
            self.assertTrue(filter_graph(p).startswith("convolution="))

    def test_jump_features(self):
        frames = np.zeros((12, 64, 40), dtype="float32")
        frames[6:] = 127.0
        f = features(frames, np.array([2, 5]), np.array([3, 6]))
        self.assertEqual(f.shape, (2, 9))
        self.assertGreater(f[1].mean(), f[0].mean())


if __name__ == "__main__":
    unittest.main()
