"""Local cut detector. Its scores describe frame discontinuities, never identity."""

import argparse
import json
from pathlib import Path

from models import RUNTIME

STORE = RUNTIME / "training" / "motion-v1" / "detector.json"


def read_frames(path):
    import cv2
    import numpy as np

    capture = cv2.VideoCapture(str(path))
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    frames = []
    try:
        while True:
            ok, image = capture.read()
            if not ok:
                break
            small = cv2.resize(image, (40, 64), interpolation=cv2.INTER_AREA)
            frames.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
    finally:
        capture.release()
    if fps <= 0 or len(frames) < 12:
        raise ValueError("Too few frames for continuity analysis.")
    return np.stack(frames).astype("float32"), fps


def features(frames, pre, post):
    """Compare gap energy to motion on either side and to normally static edges."""
    import numpy as np

    a, b = frames[pre], frames[post]
    left = a - frames[pre - 1]
    right = frames[post + 1] - b
    delta = b - a
    gap = np.abs(delta)

    def average(x):
        return x.mean(axis=(1, 2))

    d = average(gap)
    context = 0.5 * (average(np.abs(left)) + average(np.abs(right)))
    residual = average(np.abs(delta - 0.5 * (left + right)))
    edges = (average(gap[:, :, :5]) + average(gap[:, :, -5:])) * 0.5
    return np.log1p(
        np.stack(
            [
                d,
                d / (context + 0.6),
                residual,
                residual / (context + 0.6),
                edges,
                average(gap[:, :18, 9:31]),
                average(gap[:, 18:48, 8:32]),
                100 * average(gap > 22),
                100 * average(gap > 50),
            ],
            axis=1,
        )
    )


def dataset(path, rng):
    import numpy as np

    frames, _ = read_frames(path)
    i = np.arange(1, len(frames) - 2)
    pos = (i + rng.integers(5, len(frames) - 3, size=len(i))) % (len(frames) - 2) + 1
    return np.vstack([features(frames, i, i + 1), features(frames, i, pos)]), np.repeat([0.0, 1.0], len(i))


def train(clips, holdout, target=STORE):
    import numpy as np

    if holdout.resolve() in {c.resolve() for c in clips}:
        raise ValueError("Use a separate validation clip.")
    rng = np.random.default_rng(174)
    sets = [dataset(clip, rng) for clip in clips]
    x = np.vstack([r[0] for r in sets])
    y = np.concatenate([r[1] for r in sets])
    mean = x.mean(axis=0)
    scale = np.maximum(0.01, x.std(axis=0))
    norm = np.column_stack([(x - mean) / scale, np.ones(len(x))])
    w = np.zeros(norm.shape[1])
    for _ in range(600):
        p = 1 / (1 + np.exp(-np.clip(norm @ w, -40, 40)))
        w -= 0.18 * (norm.T @ (p - y) / len(y) + 0.002 * w)
    vx, vy = dataset(holdout, rng)
    prob = 1 / (1 + np.exp(-np.clip(((vx - mean) / scale) @ w[:-1] + w[-1], -40, 40)))
    metrics = dict(
        train_pairs=len(x),
        validation_pairs=len(vx),
        threshold=0.9,
        observed_false_alarms=int((prob[vy == 0] >= 0.9).sum()),
        artificial_cuts_detected=int((prob[vy == 1] >= 0.9).sum()),
        artificial_cuts=int((vy == 1).sum()),
    )
    model = dict(mean=mean.tolist(), scale=scale.tolist(), weights=w.tolist(), metrics=metrics)
    if (
        metrics["observed_false_alarms"] > len(vy) * 0.025
        or metrics["artificial_cuts_detected"] < len(vy) * 0.25
    ):
        raise ValueError(f"Candidate rejected: {metrics}")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(model, indent=2))
    temp.replace(target)
    return metrics


def review(path, joins, model_path=STORE):
    import numpy as np

    model = json.loads(model_path.read_text())
    frames, fps = read_frames(path)
    weights = np.array(model["weights"])
    boundaries = [int(round(sec * fps)) for sec in joins]
    results = []
    for j in boundaries:
        if j < 2 or j >= len(frames) - 1:
            continue
        ix = np.arange(max(2, j - 2), min(len(frames) - 1, j + 3))
        x = features(frames, ix - 1, ix)
        logits = ((x - model["mean"]) / model["scale"]) @ weights[:-1] + weights[-1]
        scores = 1 / (1 + np.exp(-np.clip(logits, -40, 40)))
        gap = float(np.abs(frames[j] - frames[j - 1]).mean())
        results.append(
            {
                "at": round(j / fps, 3),
                "jump": round(float(scores.max()), 5),
                "pixel_change": round(gap, 3),
                "flagged": bool(scores.max() >= model["metrics"]["threshold"]),
            }
        )
    return results


def inspect_joins(movie, joins):
    if not STORE.is_file():
        return []
    try:
        report = review(movie, joins)
        path = movie.with_name("continuity.json")
        path.write_text(json.dumps(report))
        return report
    except (ValueError, OSError, KeyError, TypeError) as error:
        # A disabled or incompatible diagnostic must not lose a finished render.
        print("Skipped cut analysis:", type(error).__name__, flush=True)
        return []


def read_report(job_dir):
    try:
        report = json.loads((job_dir / "continuity.json").read_text())
        return report if isinstance(report, list) else []
    except (ValueError, OSError):
        return []


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, nargs="+")
    parser.add_argument("--holdout", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--joins", nargs="+", type=float)
    args = parser.parse_args()
    if args.train and args.holdout:
        print(train(args.train, args.holdout))
    if args.review and args.joins:
        print(review(args.review, args.joins))
