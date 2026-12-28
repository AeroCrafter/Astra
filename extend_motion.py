"""Generate only the new part of a dance while carrying 25 real source frames."""

import argparse
from types import SimpleNamespace

from ltx_pipelines_mlx.cli import _decode_and_save
from ltx_pipelines_mlx.extend_distilled import ExtendDistilledPipeline
from ltx_pipelines_mlx.utils.args import ImageConditioningInput


class MotionPipeline(ExtendDistilledPipeline):
    """Reference appearance in the past, never prescribe a pose at a future cut."""

    def _stage1(self, *args, **kwargs):
        # The extension API indexes only the new frames. The underlying distilled
        # stage supports a look reference before the 25 actual source frames.
        kwargs["images"] = [ImageConditioningInput.guide(self.reference, -8, 0.86, crf=0)]
        return super()._stage1(*args, **kwargs)


def main():
    p = argparse.ArgumentParser()
    for key in ("model", "gemma", "video", "image", "prompt", "output"):
        p.add_argument("--" + key, required=True)
    p.add_argument("--steps", required=True, type=int)
    p.add_argument("--seed", required=True, type=int)
    p.add_argument("--full", action="store_true")
    p.add_argument("--native", action="store_true")
    args = p.parse_args()
    pipe = MotionPipeline(model_dir=args.model, gemma_model_id=args.gemma, low_ram_streaming=True)
    pipe.verbose = True
    pipe.reference = args.image
    video, audio = pipe.extend_from_video(
        prompt=args.prompt,
        video_path=args.video,
        extend_frames=args.steps,
        seed=args.seed,
        stage1_steps=8 if args.full or args.native else 6,
        stage2_steps=3 if args.full else 2 if args.native else 1,
    )
    _decode_and_save(pipe, video, audio, SimpleNamespace(output=args.output))


if __name__ == "__main__":
    main()
