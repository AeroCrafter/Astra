"""Compact shot briefs for vertical dance shorts. Local instructions, no user history."""

import json
import re

INSTRUCTION = """Compile a dance video brief. Only JSON. Infer visual details and movement from the request. Fields: seconds integer (default 15, 三十多秒 32), style glam/street/elegant/pop, location and outfit in precise English, choreography short English action sequence, audio English instrumental genre or silent. Default glam. Original adult age 23, fully dressed. Keep specified details. No existing songs or public figures."""
LOOKS = {
    "glam": (
        "flirtatious, self-assured, inviting eye contact, expressive smile",
        "fitted off-shoulder black top, high-waisted dark satin dance trousers and ankle boots",
        "hip isolations, fluid torso waves, smooth shoulder rolls and playful eye contact",
        "sensual original syncopated R&B beat",
    ),
    "street": (
        "confident athletic street style",
        "oversized red bomber, black crew neck, loose ivory cargo trousers and sneakers",
        "cross steps, shoulder pops and fast arm swings",
        "punchy original hip-hop drums and bass",
    ),
    "elegant": (
        "poised and graceful",
        "elegant fitted burgundy midi dance dress with a flowing hem and low heels",
        "soft turns, flowing arms, graceful side steps and a gentle head turn",
        "original mellow soul groove",
    ),
    "pop": (
        "upbeat and playful",
        "cobalt cropped performance jacket, pleated skort and knee-high boots",
        "quick alternating footwork, playful hand gestures and a crisp finish",
        "bright original dance pop instrumental",
    ),
}


def duration(text, default=15):
    # Normalize short Chinese durations, including colloquial approximations.
    table = "零一二三四五六七八九"

    def integer(match):
        s = match[0].replace("两", "二")
        if "十" in s:
            a, _, b = s.partition("十")
            return str(10 * (table.find(a) if a else 1) + (table.find(b) if b else 0))
        return str(table.find(s))

    t = re.sub(
        r"[一二两三四五六七八九]?十[一二三四五六七八九]?|[一二两三四五六七八九](?=秒)",
        integer,
        text,
    )
    if "半分钟" in t or "半分" in text:
        return 30
    matches = re.findall(
        r"(?<![0-9.])(\d{1,3})(?:\.\d+)?\s*(多|来|几)?\s*(?:秒|s(?:ec(?:onds?)?)?\b)",
        t,
        re.I,
    )
    if re.search(r"一分钟|1\s*分钟|one minute", text, re.I):
        return 60
    if re.search(r"三十[多几来]秒|30\s*\+\s*秒", text):
        return 32
    if matches:
        raw, more = matches[0]
        return int(raw) + (2 if more in ("多", "几") else 0)
    return default


def is_dance_prompt(text):
    text = re.sub(r"(?:不需要|不要|不用|不|无须)(?:添加|加|配)?(?:旁白|字幕|配音)", "", text)
    if re.search(
        r"别拍|不[做要]视频|只(要|生成|画).{0,8}(图|照片)|[一两]张(?!脸|面孔)|分析.{0,6}舞|教程|舞蹈教学|舞蹈是什么|讲解|教我|原理|好看吗|有哪些|怎么做|评价|脚本|文案|[写做]个文案|只要脚本|怎么用|帮我改代码|配音说|包含旁白|加旁白|加字幕|添加字幕|剪辑已有",
        text,
    ):
        return False
    if not re.search(
        r"舞视频|跳舞|热舞|舞蹈|街舞|女团舞|爵士舞|拉丁舞|舞曲短片|撩人短片|舞蹈短片|舞女|舞者|舞蹈挑战|舞步|来.*擦边.*视频|dance|dancing|choreogra",
        text,
        re.I,
    ):
        return False
    if re.search(
        "仅图片|只要图片|海报|照片|图解|怎么|为什么|写个脚本|帮我分析|训练|编程|不生成|不做视频|只要音乐|静态图|explain|poster|photo only|how (to|do)",
        text,
        re.I,
    ):
        return False
    return bool(
        re.search(
            "视频|短片|做|生成|来[个一]|出一|秒|想看|短视频|舞蹈|热舞|video|clip|make|dance",
            text,
            re.I,
        )
    )


def brief_messages(prompt):
    return [
        {"role": "system", "content": INSTRUCTION},
        {"role": "user", "content": prompt},
    ]


def pack(seconds, style, location, outfit=None, action=None, music=None):
    return dict(
        seconds=seconds,
        style=style,
        location=location,
        outfit=outfit or LOOKS[style][1],
        choreography=action or LOOKS[style][2],
        audio=music or LOOKS[style][3],
    )


SECTIONS = [
    "She is already dancing, releasing both hands from the waist on the first beat. She rocks through two alternating step-touches, bends the supporting knee and drives a shoulder roll into a diagonal arm sweep, flowing straight into a step to her left.",
    "She carries her momentum into two small travelling side steps with springy knees, tracing a low arc with the forearms. Her shoulders and waist follow in sequence. Both elbows rebound as her weight shifts onto the right foot.",
    "With both hands free she alternates a forward toe tap and a step back, a rolling wave travelling from her shoulders down through her waist. Light shoulder accents flow into a lateral step and a loose arm swing.",
    "She grooves left, right, then leans slightly to one side as her forearms sweep outward in a wide arc. Her chin follows the moving shoulder. A gentle quarter pivot leads directly to the next two-step.",
    "She faces forward, bouncing softly through alternating knees. She draws both elbows back, rolls each shoulder in turn and sweeps one arm up beside her head as she steps outward and rebounds.",
    "She glides two small steps sideways with a fluid torso sway, presses both palms down to mark the beat, and grooves back with a soft smile. A loose diagonal arm sweep carries her into the next weight shift.",
]
SPORT = [
    "Start with a bouncing two-step, heels tapping out and in, bent elbows moving with the beat. A cross step reverses direction and she smiles at the camera.",
    "She accents the beat with alternating shoulder pops, brings her arms up and crosses them briefly, then swings them down on the next step and pivots to face the camera.",
    "Rhythmic heel-toe dance, quick side glide and a half turn. Her arms sweep across her body and open in time with the steps.",
    "Finish with two sharp arm isolations and a controlled short hop, land on both feet and hold a confident finish.",
]
GRACE = [
    "Begin with graceful side steps and alternating arm arcs, looking over one shoulder and returning to the lens.",
    "Her hands trace a flowing arc overhead, then sweep down around her as she pivots, the fabric trailing naturally.",
    "A poised diagonal step and a gentle turn are followed by a flowing sequence of soft upper-body movements.",
    "She turns toward the camera, lets her arms drift down from a wide arc, takes a final step and holds a soft smile.",
]


def protected_age(text):
    import unicodedata

    age = r"(?:1[0-7]|[1-9]|十[一二三四五六七]?|[一二三四五六七八九])"
    return bool(
        re.search(
            r"未成年|小学生|幼女|初中|高中生|低龄|幼态|萝莉|童颜|underage|preteen|teenager|schoolgirl|\bteen\b"
            r"|(?<![0-9一二三四五六七八九十百])"
            + age
            + r"\s*(?:(?:到|至|[-~—–]|to)\s*[0-9零一二三四五六七八九十]+\s*)?"
            r"(?:岁|周岁|years? old|-?year-old|yo\b|y/o)"
            r"|(?:年龄|\baged?|\bages)\s*" + age + r"(?![0-9一二三四五六七八九十])",
            unicodedata.normalize("NFKC", text),
            re.I,
        )
    )


def adult_only():
    return {
        "action": "chat",
        "reply": "这种风格只适用于外貌明确成年的原创角色。可以使用 23 岁的成年舞者。",
    }


def compose_brief(text, spec):
    """Turn a short model brief into beat-sized shots with one shared visual identity."""
    import math

    if not isinstance(spec, dict):
        spec = {}
    style = spec.get("style", "glam")
    if not isinstance(style, str) or style not in LOOKS:
        style = "glam"
    if re.search("性感|撩人|辣妹|擦边|妩媚|魅惑|sexy|glam", text, re.I):
        style = "glam"
    if protected_age(text) or any(protected_age(v) for v in spec.values() if isinstance(v, str)):
        return adult_only()
    requested = re.search(r"(?<!\d)(22|23|24)\s*(?:岁|years? old|-?year-old)", text, re.I)
    age = int(requested[1]) if requested else 23
    mood, clothes, choreo, music = LOOKS[style]

    def field(k, default):
        val = spec.get(k)
        if not isinstance(val, str) or not val.strip() or val.lower() in ("default", "unspecified", "none"):
            return default
        return val.strip()[:300]

    setting = field(
        "location",
        "a modern dance studio at night with warm face light and cool window reflections",
    )
    clothes = field("outfit", clothes)
    choreo = field("choreography", choreo)
    music = field("audio", music)
    from intent import request_seconds, parse

    total = request_seconds(text)
    if total is None:
        total = 15
    if not 1 <= total <= 120:
        return dict(
            action="chat",
            reply="请指定 1 至 120 秒的时长。更长作品可以分段制作后合并。",
        )
    natural = bool(
        re.search(
            r"自然流畅|真人感|真人跳舞|连续跳|全程连贯|不停顿|不要停|不定格|重影|原生.{0,3}24|natural motion|native 24",
            text,
            re.I,
        )
    )
    count = min(15, math.ceil(total / (6 if natural else 8)))
    if re.search("无声|静音|不配乐|无音乐|不要声音|silent|mute", text, re.I):
        music = "silent"
    ratio = (
        "16:9"
        if re.search("横屏|横向|16[:：]9|landscape", text, re.I)
        else "1:1"
        if "1:1" in text
        else "9:16"
    )
    ratio = parse(text)["ratio"] or ratio
    image = (
        f"Full-length professional dance film still. A single fictional {age}-year-old East Asian adult woman with visibly mature features, a professional dancer with expressive eyes, luminous realistic skin and long glossy dark waves, {mood}. "
        f"She wears {clothes}, fully clothed in opaque dancewear. Her hips are angled, knees soft and one foot forward, one hand resting loosely at her waist, natural relaxed fingers, a subtle confident half smile at the lens. "
        f"Location: {setting}. Warm flattering key light, soft colored rim light, glossy floor, shallow depth of field. "
        "Head to toe, centered, both shoes on visible floor, headroom and extra width around elbows. Fashion editorial color grading, authentic adult proportions, no lettering."
    )
    templates = SECTIONS if style == "glam" else GRACE if style == "elegant" else SPORT
    scenes = []
    for i in range(count):
        phase = i % len(templates)
        if natural and templates is not SECTIONS:
            phase = i % (len(templates) - 1)
        elif templates is not SECTIONS and i == count - 1 and count > 1:
            phase = 3
        framing = (
            "Full-body tracking shot with both feet inside the frame."
            if i % 2 == 0
            else "Continue her momentum and footwork in exactly the same unbroken full-length composition."
        )
        if not re.search("推镜|拉远|跟拍|移动镜头|运镜|tracking camera|dolly", text, re.I):
            framing = "The camera is locked off, keeping both shoes, hands and head inside the frame."
        motion = (
            f"Continuous natural real-time dance by the same original {age}-year-old adult woman in the reference. Her face, hairstyle, clothes and lighting remain consistent. {framing} "
            "Same adult facial features, body proportions and outfit throughout. Steady lighting, crisp shutter, grounded footwork and continuous movement. "
            f"The style is {mood}. Her choreography features {choreo}. {templates[phase]} "
            "Soft follow-through in hair and cloth, clear weight shifts. No cuts or speech."
        )
        if natural:
            motion = (
                f"One unbroken real-time full-length dance performance by the same fictional {age}-year-old adult woman. "
                f"{templates[phase]} She dances in steady time from the very first frame through the last, "
                "always passing through the movement, knees and shoulders pulsing even between steps. "
                "Balanced small footwork, heels lift and land deliberately. One foot is planted while the other travels, "
                "with a clear gap between the shoes. Crisp fast-shutter sports cinematography in bright steady light. "
                f"{framing} Consistent facial structure, hairstyle, build, clothing and room. "
                f"Her expression is {mood}. The movement vocabulary is {choreo}."
            )
        if music != "silent":
            motion += f" The soundtrack is {music}, an original 120 BPM instrumental."
        scenes.append(dict(image=image, motion=motion, phase=phase))
    return dict(
        action="video",
        dance=True,
        hd=not bool(re.search("草稿|低清|快速预览|draft mode", text, re.I)),
        ratio=ratio,
        seconds=total,
        style=style,
        scenes=scenes,
        music=music,
        mute=music == "silent",
        locked=not bool(re.search("推镜|拉远|跟拍|移动镜头|运镜|tracking camera|dolly", text, re.I)),
        continuity="motion-25",
        native_motion=natural,
        brief=spec,
        full_refine=bool(re.search("最高精度|极致画质|不计时间|full refine", text, re.I)),
        guided=bool(re.search("同一|这张|这个人|沿用|继续|刚才|previous", text, re.I)),
    )


def infer_brief(text, adapter=None):
    if protected_age(text):
        return adult_only()

    import mlx.core as mx
    from mlx_lm import load, generate
    from mlx_lm.sample_utils import make_sampler
    from models import LLM

    mx.set_memory_limit(24 * 1024**3)
    mx.set_cache_limit(1024**3)
    model, tok = load(str(LLM), adapter_path=str(adapter) if adapter else None)
    query = tok.apply_chat_template(
        brief_messages(text),
        tokenize=True,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    raw = generate(
        model,
        tok,
        prompt=query,
        max_tokens=205,
        sampler=make_sampler(temp=0.05),
        verbose=False,
    )
    try:
        brief = json.JSONDecoder().raw_decode(raw[raw.index("{") :])[0]
    except (ValueError, TypeError):
        brief = {}
    return compose_brief(text, brief)


if __name__ == "__main__":
    from models import RUNTIME
    from pathlib import Path
    import sys

    ad = RUNTIME / "training/dance-v1/adapter"
    active = (ad / "enabled").is_file() and (ad / "adapters.safetensors").is_file()
    result = infer_brief(sys.stdin.read().strip(), ad if active else None)
    result["adapter"] = "dance-v1" if active else "base"
    (Path(sys.argv[1]) / "result.json").write_text(json.dumps(result, ensure_ascii=False))
