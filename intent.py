"""Resolve explicit requests before the local generative planner fills in creative details."""

from pathlib import Path
import re
import unicodedata

from media import IMAGES, VIDEOS, AUDIO
from dance_brief import is_dance_prompt, duration
from documents import DOCUMENTS

QUOTE = re.compile(r'“([^”]*)”|「([^」]*)」|『([^』]*)』|"([^"]*)"')
VERBS = r"生成|做|制作|画|帮我出|剪|渲染|合成|输出|create|make|render|generate"
SAY = r"旁白|配音|念出|读出|朗读|说出|台词|说|念|voice.?over|narrat|read aloud|say"
TALK = r"对[上好齐]?(?:口型|嘴型)|嘴[形型]|口[形型]|唇[形型]|口播|开口|对.{0,6}镜头说|lip.?sync|talking head"
NO = r"(?:不需要|不要|不想|不用|不必|无需|无须|禁止|不要再|别再|去掉|取消|别|不|无|without\s*|no\s*)(?:任何|生成|添加|加上|加|做|配|用|让)?\s*"
CAP = r"字幕|标题|屏幕文字|caption|subtitle|overlay"
EDIT = r"合并|拼接|剪成|剪短|精华版|剪辑|裁剪|截取|只改时长|调成|合在一起|去掉声音|静音|加字幕|加旁白|配上|加上配音|trim|merge|join|mute|edit"
NAMES = {
    "chat": "问答",
    "image": "图片",
    "speech": "配音",
    "talk": "对口型",
    "sound": "音效",
    "music": "原创配乐",
    "video": "视频",
    "dance": "舞蹈视频",
    "edit": "剪辑",
    "file": "文件",
    "auto": "自动",
}
TOOLS = {
    "chat": "Qwen",
    "image": "Z-Image",
    "speech": "Qwen TTS",
    "talk": "Qwen TTS + LTX",
    "sound": "LTX",
    "music": "ACE Music",
    "video": "LTX",
    "dance": "LTX",
    "edit": "FFmpeg",
    "file": "Qwen",
}


def outside(prompt):
    return QUOTE.sub(" ", unicodedata.normalize("NFKC", prompt))


def literals(prompt):
    return [next(t for t in m.groups() if t is not None) for m in QUOTE.finditer(prompt)]


def request_seconds(text):
    # Edits often mention the original duration first. Only the final target matters.
    t = outside(text)
    t = re.sub(NO + r"[0-9一二三四五六七八九十两半.]+\s*(?:秒|分钟|s\b)", "", t, flags=re.I)
    tokens = re.findall(
        r"(?<![\d.])(?:\d+(?:\.\d+)?|[一二三四五六七八九十两半]+)\s*(?:多|几|来|\+)?\s*(?:秒|分钟|s(?:ec(?:onds?)?)?\b)",
        t,
        re.I,
    )
    if not tokens:
        return None
    token = tokens[-1].replace(" ", "")
    if token.endswith("分钟"):
        return 30 if token == "半分钟" else duration(token[:-2] + "秒", 1) * 60
    if "." in token:
        return float(re.match(r"[0-9.]+", token)[0])
    return duration(token)


def parse(prompt, attachments=()):
    flags = re.I
    text = outside(prompt)

    def has(p):
        return bool(re.search(p, text, flags))

    def negative(p):
        return has(NO + "(?:" + p + ")")

    clean = re.sub(
        NO
        + r"(?:对[上好齐]?(?:嘴型|口型)|嘴型|唇形|人物说话|说话|开口|口播|旁白|配音|声音|音乐|配乐|字幕|静音|视频|图片|照片|画面|横屏|竖屏|正方形|音频|voiceover|music|subtitles?|video|image|audio|lip.?sync)",
        "",
        text,
        flags=flags,
    )

    def positive(p):
        return bool(re.search(p, clean, flags))

    exts = {Path(f).suffix.lower() for f in attachments}
    video = bool(exts & VIDEOS)
    image = bool(exts & IMAGES)
    audio = bool(exts & AUDIO)
    quoted = literals(prompt)
    only_text = has(
        r"只(?:需要|要|用|做|给我|写|输出|返回)?(?:解释|分析|文字|文案|方案|描述|提示词|分镜|脚本|回答|建议|思路|告诉我)|(?:先|请)?(?:别|不要|暂不|不用|不必|不)(?:直接|实际|真的|开始|再)?(?:生成|制作|执行|渲染|做视频)(?=$|[了，,。\s]|任何)|do not generate|text only|explain only|prompt only"
    )
    question = has(
        r"^(?:请问)?(?:你会|你能|能不能|可不可以).{0,36}(?:吗|么|呢|[？?])$|为什么|怎么(?:做|实现|办|用|才能|生成|让)|如何|能不能做到|什么是|可以吗|教程|原理|how (?:do|to|can)|why |分析(?:一下|这|我|图|文|附件)|总结|解释|读懂|识别|检查一下|描述这|看看这|提示词|脚本|文案"
    )
    explicit = positive(r"(?:直接|帮我|请你|现在|再|重新)(?:做|生成|剪|画|制作|导出|输出|渲染)")
    motion = positive("视频|短片|动画|跳舞|影片|镜头|成片|video|movie|clip|animate")
    speech = positive(SAY + r"|语音|人声|配个音|voice\b|narration")
    talk = positive(TALK) and not negative(r"开口|人物说话|说话|对口型|对嘴型|lip.?sync")
    deictic = positive(
        r"刚才|上一|原片|原视频|上条|这条|这张|之前|沿用|原来|保持|继续|上面|让她|让他|previous|last (?:film|clip|photo)"
    )
    still = positive(
        r"照片|肖像|插图|图片|静态|封面|海报|壁纸|生成.{0,6}图|画一|画个|出图|[一两二三四五1-5]张(?!脸)|[Ii]mage|poster|photo|illustration"
    )
    only_image = positive(
        r"只(?:生成|做|需要|要|画|给我|输出).{0,9}(?:封面|静态|图|海报|照片)|(?:画|生成|做|出).{0,6}[一两二三四五1-5]张(?!脸).{0,20}(?:图|封面|海报|照片|写真)|photo only|still image only"
    )
    only_voice = positive(r"只(?:要|生成|做|输出|需要).{0,5}(?:语音|旁白|配音|音频|人声)|纯配音|voice only")
    edit = (video or deictic or positive(r"剪成|剪短|剪辑|只改时长|精华版")) and positive(
        EDIT + r"|添加(?:字幕|配音|旁白)|配音|配乐|加上字幕"
    )
    target = "auto"
    if (
        only_text
        or (question and (not explicit or has("提示词|脚本|文案")))
        or (exts & DOCUMENTS and not positive(VERBS))
    ):
        target = "chat"
    elif only_voice and not talk:
        target = "speech"
    elif talk:
        target = "talk"
    elif only_image and not positive("再(?:让|做|生成|合成)|动起来|然后|转成视频|做成视频"):
        target = "image"
    elif edit and not positive("重新生成|从头生成|重拍|重新做"):
        target = "edit"
    elif (
        speech
        and not motion
        and not positive("字幕|配乐|唱|翻译|怎么|为什么|如何")
        and (quoted or positive("朗读|配音|语音|念出|read aloud|voice.?over"))
    ):
        target = "speech"
    elif (
        positive("音乐|配乐|伴奏|纯音乐|BGM|music|soundtrack")
        and not motion
        and not still
        and not speech
        and positive(VERBS + "|来一|写一|编一")
    ):
        target = "music"
    elif positive("音效|环境音|sound effect") and not motion:
        target = "sound"
    elif (
        positive("动起来|图生视频|做成视频|跳舞|舞蹈|热舞|dance|街舞|爵士舞|女团舞|拉丁舞")
        and not negative("视频")
        and not positive("封面图|舞蹈海报")
        and (motion or is_dance_prompt(clean))
    ):
        target = (
            "dance" if positive("跳舞|舞蹈|热舞|dance|街舞|爵士舞|女团舞|拉丁舞") and not video else "video"
        )
    elif still and not motion and positive(VERBS + "|来一|出图|draw|paint|illustrate"):
        target = "image"
    elif motion and positive(VERBS + "|动起来|animate|来一|来个") and not negative("视频"):
        target = "video"
    elif is_dance_prompt(clean) and not video:
        target = "dance"
    elif negative("视频|图片|生成|配音|音频") or positive(r"^你是谁|^你好|写一段|帮我想|给我建议"):
        target = "chat"
    if target in {"dance", "video"} and (speech or positive("字幕|caption")) and not talk:
        target = "video"
    ratios = re.findall(
        r"竖屏|纵向|横屏|横向|方形|方图|9\s*:\s*16|16\s*:\s*9|1\s*:\s*1|landscape|vertical|portrait format|square",
        clean,
        flags,
    )
    ratio = None
    if ratios:
        r = ratios[-1].lower().replace(" ", "")
        ratio = (
            "1:1"
            if r in ("方形", "方图", "1:1", "square")
            else "16:9"
            if r in ("横屏", "横向", "16:9", "landscape")
            else "9:16"
        )
    mute = positive("无声|静音|去掉声音|silent|mute") or negative("声音|音频|audio")
    no_voice = negative("配音|旁白|人声|说话|voice|narration") or mute
    no_caption = negative(CAP + "|文字|text|titles?")
    caption = voice = ""
    for match, words in zip(QUOTE.finditer(prompt), quoted):
        lead = prompt[: match.start()].rstrip(" ：:，,")[-20:]
        if re.search(r"(?:" + CAP + r")[^，,。:：]{0,8}$", lead, flags):
            caption = words
        elif re.search(r"(?:" + SAY + r")[^，,。:：]{0,8}$", lead, flags):
            voice = words
    if not voice and len(quoted) == 1 and not caption and (speech or talk):
        voice = quoted[0]
    if not voice and not quoted and target in ("talk", "speech"):
        m = re.search(
            r"(?:朗读|念出|读出|说出|说|旁白|台词|配音|read aloud|say)(?:中文|英文)?\s*[:：]\s*(.+)$",
            prompt,
            flags,
        )
        if m:
            voice = m[1].strip()
    count = re.search(r"([一二两三四五1-5])\s*张(?!脸)", clean)
    seconds = request_seconds(text)
    return dict(
        target=target,
        ratio=ratio,
        seconds=seconds,
        mute=mute,
        no_voice=no_voice,
        no_caption=no_caption,
        no_music=negative("音乐|配乐|背景音乐|伴奏|BGM|music"),
        voice=voice,
        caption=caption,
        speaker="Ryan"
        if positive(r"男声|男性声音|\bmale voice|\bRyan\b")
        else "Vivian"
        if positive(r"女声|女性声音|female voice|Vivian")
        else None,
        hd=positive(r"高清|精制|高画质|720p|high definition|\bHD\b"),
        use_previous=deictic,
        images=int(count[1])
        if count and count[1].isdigit()
        else "一二三四五".index(count[1].replace("两", "二")) + 1
        if count
        else None,
        input_image=image,
        input_audio=audio,
        input_video=video,
    )


def summary(intent):
    target = intent["target"]
    if target == "auto":
        return ""
    items = [NAMES[target], TOOLS[target]]
    if target in ("image", "talk", "dance", "video", "edit"):
        if intent["ratio"]:
            items.append(intent["ratio"])
        if intent["hd"]:
            items.append("HD")
    if target not in ("image", "talk", "chat", "speech") and intent["seconds"]:
        items.append(f"{intent['seconds']} 秒")
    if target == "image" and intent["images"]:
        items.append(str(intent["images"]) + " 张")
    if target in ("video", "edit", "dance"):
        if intent["mute"]:
            items.append("静音")
        elif intent["voice"] and not intent["no_voice"]:
            items.append("旁白")
        if intent["no_caption"]:
            items.append("无字幕")
    return " · ".join(items)


def enforce(plan, req):
    """Exact user constraints outrank model defaults. Refuse mismatched expensive work."""
    target = req["target"]
    actual = plan.get("action")
    if target == "chat":
        if actual == "chat":
            return plan
        return {
            "action": "chat",
            "reply": "我保留了仅回答的要求，没有启动生成任务。请再说明想了解的具体问题。",
        }
    if actual in ("chat", "highlights"):
        return plan
    if target not in ("auto", "dance") and target != actual:
        if target in ("video", "image", "sound") and actual in ("video", "image", "sound"):
            plan["action"] = actual = target
        elif target == "edit" and actual == "video":
            plan["action"] = actual = "edit"
        else:
            return {
                "action": "chat",
                "reply": "这次工具选择和你的要求不一致，已暂停生成。请明确需要的输出类型。",
            }
    if req["seconds"] is not None and actual in ("video", "sound", "edit", "music"):
        plan["seconds"] = req["seconds"]
        plan["fixed_length"] = True
    if req["ratio"]:
        plan["ratio"] = req["ratio"]
    if req["hd"]:
        plan["hd"] = True
    if req["mute"]:
        plan.update(mute=True, silence=True)
    if req["speaker"]:
        plan["speaker"] = req["speaker"]
    if req["no_voice"]:
        plan["voice"] = ""
    elif req["voice"] and actual in ("speech", "talk", "video", "edit"):
        plan["voice"] = req["voice"]
    if req["no_caption"]:
        plan["caption"] = ""
    elif req["caption"]:
        plan["caption"] = req["caption"]
    if req["use_previous"]:
        plan["use_previous"] = True
    if req["no_music"] and actual in ("video", "edit"):
        plan["mute"] = True
    if actual == "image" and req["images"] and plan.get("scenes"):
        plan["scenes"] = (plan["scenes"] * req["images"])[: req["images"]]
    return plan
