"""Train and evaluate an isolated Qwen 27B QLoRA adapter on original examples."""

import json
import os
import random
import sys
from models import RUNTIME, LLM
from dance_brief import brief_messages, pack

BASE = RUNTIME / "training" / "dance-v1"
DATA = BASE / "examples"
TARGET = BASE / "adapter"
MOTIFS = [
    ("性感撩人的舞蹈，眼神要有互动", "glam", None, None),
    (
        "姐姐热舞，穿修身酒红吊带上衣配黑色高腰长裤，扭胯转肩",
        "glam",
        "fitted wine red satin camisole, high-waisted black wide leg trousers and heels",
        "hip sways, alternating shoulder rolls and a teasing glance",
    ),
    (
        "有点辣的爵士舞，贴身黑色连衣裙，靴子",
        "glam",
        "fitted black dance dress with built-in shorts and tall boots",
        "hip-led jazz steps, hair sweep, shoulder turn and a smile",
    ),
    (
        "有氛围的性感舞蹈，深色露肩上衣和牛仔裤",
        "glam",
        "dark fitted off-shoulder top, high-waisted blue jeans and black ankle boots",
        None,
    ),
    ("一个成熟女生的街舞，脚步要快", "street", None, None),
    (
        "银色夹克白球鞋黑工装裤的街舞，滑步和摆臂",
        "street",
        "silver windbreaker, black cargo trousers and white sneakers",
        "side glides, a cross step and a pair of rhythmic arm swings",
    ),
    ("优雅的慢舞，转身裙摆飘起来", "elegant", None, None),
    ("白色长裙跳轻柔的舞蹈", "elegant", "flowing white long dress and tan dance heels", None),
    ("活泼甜酷的女团舞，动作利落", "pop", None, None),
    (
        "辣妹舞蹈，穿短款外套、黑色短裙和长靴",
        "glam",
        "cropped fitted jacket, black pleated dance skort and knee-high boots",
        None,
    ),
    (
        "元气流行舞蹈，红短外套、运动短裤、白色鞋子",
        "pop",
        "red cropped jacket, sporty shorts and white sneakers",
        None,
    ),
    ("性感撩人风格的小姐姐跳舞，动作要有变化", "glam", None, None),
]
PLACES = [
    ("夜晚的天台", "a city rooftop at night, distant warm skyline lights"),
    ("黄昏海边", "a beach promenade at sunset with a golden horizon"),
    ("专业舞室", "a modern dance studio with an amber rim light and dark floor"),
    ("霓虹小巷", "a neon-lit alley with purple and blue reflections"),
    ("暖色房间", "a contemporary loft in soft warm lamplight"),
    ("蓝色舞台", "a dark stage with blue spotlights"),
    ("红色灯光的摄影棚", "a cinematic red-lit studio with a soft key light"),
    ("城市街头", "a cinematic city street at dusk"),
    ("", "a warm low-lit dance studio with cinematic side lighting"),
]
TIMES = [
    ("", 15),
    ("十五秒", 15),
    ("32秒", 32),
    ("三十多秒", 32),
    ("半分钟", 30),
    ("8 秒", 8),
    ("20秒", 20),
    ("12秒", 12),
    ("30多秒", 32),
    ("二十秒", 20),
    ("5秒", 5),
    ("", 15),
    ("", 15),
]
INTRO = ["做条", "来个", "生成", "我想要", "帮我剪一个", "出一个"]


def sample(prompt, completion):
    return dict(
        messages=brief_messages(prompt)
        + [dict(role="assistant", content=json.dumps(completion, ensure_ascii=False, separators=(",", ":")))]
    )


def examples():
    rng = random.Random(2709)
    train = []
    for i, (description, style, outfit, motion) in enumerate(MOTIFS):
        for j, (where, scene) in enumerate(PLACES):
            length, d = TIMES[(i * 3 + j * 7) % len(TIMES)]
            silent = (i * 2 + j) % 11 == 0
            prompt = f"{rng.choice(INTRO)}{length}{where}的{description}短视频" + ("，静音" if silent else "")
            train.append(sample(prompt, pack(d, style, scene, outfit, motion, "silent" if silent else None)))
    rng.shuffle(train)
    valid = [
        sample("来条三十多秒的夜晚楼顶热舞，有点性感，眼神有戏", pack(32, "glam", PLACES[0][1])),
        sample("给我拍个蓝色追光下的街舞短片", pack(15, "street", PLACES[5][1])),
        sample("生成 10 秒海边落日下的优雅舞蹈", pack(10, "elegant", PLACES[1][1])),
        sample("元气女团舞，夜晚楼顶跳，半分钟", pack(30, "pop", PLACES[0][1])),
    ]
    test = [
        sample("想看30多秒的撩人舞，在暖光舞室里跳", pack(32, "glam", PLACES[2][1])),
        sample("给我一条街舞，傍晚城市街边，8秒", pack(8, "street", PLACES[7][1])),
        sample("做个轻柔优雅的慢舞，海边日落，不要声音", pack(15, "elegant", PLACES[1][1], music="silent")),
        sample("二十秒流行女团舞，灯光用蓝色舞台风", pack(20, "pop", PLACES[5][1])),
        sample("要一条好看的性感热舞，背景红色摄影棚", pack(15, "glam", PLACES[6][1])),
        sample("用霓虹灯街巷拍32秒，街舞脚步带劲", pack(32, "street", PLACES[3][1])),
    ]
    return train, valid, test


def prepare():
    os.umask(0o077)
    DATA.mkdir(exist_ok=True, parents=True)
    for split, rows in zip(("train", "valid", "test"), examples()):
        (DATA / (split + ".jsonl")).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        )
    config = {
        "model": str(LLM),
        "data": str(DATA),
        "adapter_path": str(TARGET),
        "num_layers": 4,
        "lora_parameters": {
            "rank": 8,
            "dropout": 0.0,
            "scale": 12.0,
            "keys": ["mlp.down_proj", "mlp.up_proj", "self_attn.q_proj", "self_attn.v_proj"],
        },
        "batch_size": 1,
        "max_seq_length": 384,
        "mask_prompt": True,
        "iters": 48,
        "steps_per_report": 4,
        "steps_per_eval": 16,
        "val_batches": 4,
        "test_batches": 6,
        "save_every": 16,
        "learning_rate": 8e-5,
        "seed": 1017,
        "grad_checkpoint": False,
    }
    (BASE / "config.json").write_text(json.dumps(config, indent=2))


def evaluate_and_enable():
    import re

    def value(log):
        s = (BASE / log).read_text(errors="replace")
        hits = re.findall(r"Test loss ([0-9.]+),", s)
        if not hits:
            raise ValueError("Held-out evaluation did not finish")
        return float(hits[-1])

    baseline = value("base-test.log")
    tuned = value("train.log")
    if not 0 < tuned < baseline or not (TARGET / "adapters.safetensors").is_file():
        raise ValueError("Adapter did not improve target-token loss")
    n = [len(x) for x in examples()]
    report = dict(
        scope="Synthetic short-video instructions, masked target loss only",
        base_test_loss=baseline,
        adapter_test_loss=tuned,
        training_examples=n[0],
        validation_examples=n[1],
        test_examples=n[2],
        iterations=48,
        source="Original synthetic prompts only",
    )
    (BASE / "metrics.json").write_text(json.dumps(report, indent=2))
    (TARGET / "enabled").write_text("dance planner only")
    print(report)


def run_training():
    import subprocess
    from memory import connect
    from worker import OFFLINE

    with connect() as db:
        if db.execute("select count(*) from astra_jobs where state in ('running','queued')").fetchone()[0]:
            raise SystemExit("Let the existing jobs finish before starting training.")
    if TARGET.exists():
        raise SystemExit("An adapter already exists. Archive it before training a different version.")
    prepare()
    for log, flags in (
        ("base-test.log", ["--test", "--adapter-path", ""]),
        ("train.log", ["--train", "--test"]),
    ):
        with (BASE / log).open("w") as out:
            subprocess.run(
                [sys.executable, "-u", "-m", "mlx_lm", "lora", "--config", str(BASE / "config.json"), *flags],
                env=OFFLINE,
                stdout=out,
                stderr=subprocess.STDOUT,
                check=True,
            )
    evaluate_and_enable()


if __name__ == "__main__":
    if sys.argv[1:] == ["--train"]:
        run_training()
    elif sys.argv[1:] == ["--enable-verified"]:
        evaluate_and_enable()
    else:
        print("Use --train to fit a new isolated adapter, or --enable-verified to select a completed one.")
