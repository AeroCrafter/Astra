"""A small, DC-preserving luma filter fit to locally generated stills."""

from pathlib import Path
import argparse
import json

from models import RUNTIME

WEIGHTS = RUNTIME / "training" / "motion-v1" / "detail.json"


def samples(image, rng, count):
    import cv2
    import numpy as np

    source = cv2.imread(str(image), cv2.IMREAD_GRAYSCALE)
    if source is None or min(source.shape) < 20:
        raise ValueError("Need an original full-size image.")
    image = cv2.resize(source, (720, 1280), interpolation=cv2.INTER_AREA).astype("float32")
    positions = [(i, j) for i in range(-2, 3) for j in range(-2, 3)]
    for sigma in (0.38, 0.65, 0.85, 1.15, 1.4):
        low = cv2.GaussianBlur(image, (9, 9), sigma)
        low += rng.normal(0, 0.8, size=image.shape).astype("float32")
        y = rng.integers(3, 1277, size=count)
        x = rng.integers(3, 717, size=count)
        patch = np.stack([low[y + i, x + j] for i, j in positions], axis=-1)
        yield patch.astype("float64"), image[y, x].astype("float64")


def fit(inputs, validation, output=WEIGHTS):
    import numpy as np

    if validation.resolve() in {p.resolve() for p in inputs}:
        raise ValueError("Hold out one independent image.")
    rng = np.random.default_rng(2574)
    shape = np.array(
        [[(i * i + j * j) == d for d in (1, 2, 4, 5, 8)] for i in range(-2, 3) for j in range(-2, 3)],
        float,
    )
    shape[12] = -shape.sum(axis=0)
    gram = np.zeros((5, 5))
    cross = np.zeros(5)
    n = 0
    for image in inputs:
        for x, y in samples(image, rng, 8000):
            features = x @ shape
            gram += features.T @ features
            cross += features.T @ (y - x[:, 12])
            n += len(y)
    residual = shape @ np.linalg.solve(gram + n * 5 * np.eye(5), cross)
    residual *= min(0.8, 0.44 / max(1e-9, np.max(np.abs(residual))))
    units = np.rint(1024 * residual).astype(int)
    units[12] += 1024 - units.sum()
    mse = []
    for x, y in samples(validation, rng, 4000):
        mse.append([np.mean((y - x[:, 12]) ** 2), np.mean((y - x @ (units / 1024)) ** 2)])
    before, after = np.mean(mse, axis=0)
    metrics = dict(
        train_patches=n,
        test_patches=20000,
        scope="synthetic blur only",
        before=float(before),
        after=float(after),
    )
    if after >= before:
        raise ValueError(f"No improvement on held-out blur: {metrics}")
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps({"kernel": units.tolist(), "metrics": metrics}, indent=2))
    tmp.replace(output)
    return metrics


def filter_graph(path=WEIGHTS):
    try:
        values = json.loads(path.read_text())["kernel"]
        if (
            isinstance(values, list)
            and len(values) == 25
            and all(type(x) is int and abs(x) < 2048 for x in values)
            and sum(values) == 1024
        ):
            return "convolution=0m='" + " ".join(map(str, values)) + "':0rdiv=0.0009765625"
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return "cas=strength=0.26"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", nargs="+", type=Path, required=True)
    parser.add_argument("--holdout", type=Path, required=True)
    args = parser.parse_args()
    print(fit(args.train, args.holdout))
    print(filter_graph())
