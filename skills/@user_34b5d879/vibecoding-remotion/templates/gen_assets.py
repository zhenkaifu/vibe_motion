# -*- coding: utf-8 -*-
"""生成卡点时间轴（挂参考曲目 117.5 BPM 真实拍点）。
配音时长按 SAPI 实测速率 3.8 字/秒 估算（p1/p2.wav 实测），
用户后期自配真人语音时重跑本脚本即可自动重排全部时间轴。"""
import json, os, re, sys

BASE = os.path.dirname(os.path.abspath(__file__))
AUDIO = os.path.join(BASE, "audio")
os.makedirs(AUDIO, exist_ok=True)

def norm(s):
    """去掉标点与空白，用于查重"""
    return re.sub(r"[，。、！？；：「」“”（）()\s…—\-]", "", s)

FIRST_BEAT = 0.4876
BEAT = 0.5108
CHARS_PER_SEC = 3.8
def beat(n): return round(FIRST_BEAT + n * BEAT, 4)

SEGMENTS = [
 # 2026-10-16 精简版：全片控制在 3 分钟内，每段 2–3 句（约 30–40 字），柔情慢节奏
 dict(id="p1", year="1993", age="", event="你出生在一个没有手机的年代", en="Born Before the Age of Phones",
      lines=["家里最值钱的电器，是大屁股电视机。","你的第一张照片，要等一个星期才洗出来。"]),
 dict(id="p2", year="1997", age="", event="香港回归，举国同庆", en="Hong Kong's Return",
      lines=["香港回归那晚，大人们都很开心。","第二年发大水，水漫过了膝盖。"]),
 dict(id="p3", year="1999", age="", event="千禧年，等一只千年虫", en="Y2K Countdown",
      lines=["大人说，电脑里有只「千年虫」。","结果什么都没发生，只有烟花和钟声。"]),
 dict(id="p4", year="2001", age="", event="北京申奥成功", en="Beijing Wins the Bid",
      lines=["萨马兰奇念出「北京」，整条街都在喊。","你被爸爸扛在肩上，跟着人群鼓掌。"]),
 dict(id="p5", year="2003", age="", event="非典，最长的假期", en="The SARS Spring",
      lines=["那年春天，你第一次戴上口罩。","放了有生以来最长的一个假。"]),
 dict(id="p6", year="2004", age="", event="刘翔，12 秒 88", en="Liu Xiang, 12.88 Seconds",
      lines=["12 秒 88，刘翔冲过终点。","全校停课看直播，欢呼声掀翻了房顶。"]),
 dict(id="p7", year="2008", age="", event="汶川与北京奥运", en="Wenchuan & the Olympics",
      lines=["5 月 12 日，课桌晃了。","那是你第一次，懂得「悲伤」的分量。","8 月 8 日，北京，欢迎你。"]),
 dict(id="p8", year="2009", age="", event="QQ 偷菜年代", en="Days of QQ Farm",
      lines=["你有了第一个 QQ 号，夜里定闹钟「偷菜」。"]),
 dict(id="p9", year="2010", age="", event="上海世博会", en="Shanghai Expo",
      lines=["世博会的队伍，排了六个小时。","你发誓再也不排队了，后来还是排了通宵。"]),
 dict(id="p10", year="2012", age="", event="世界末日没有来", en="The Apocalypse Never Came",
      lines=["传说 12 月 21 日是世界末日。","原来最不缺的，就是明天。"]),
 dict(id="p11", year="2013", age="", event="4G 来了", en="4G Arrives",
      lines=["4G 来了，按键机换成了触屏机。","世界一下子变快了。"]),
 dict(id="p12", year="2016", age="", event="直播元年", en="The Year of Livestreaming",
      lines=["同学在直播间唱歌，说这叫「创业」。","你抱着手机，不知不觉刷到天亮。"]),
 dict(id="p13", year="2020", age="", event="口罩三年", en="Three Years of Masks",
      lines=["口罩成了随身物品。","计划好的事，随时可能被改掉。"]),
 dict(id="p14", year="2024", age="", event="AI 元年", en="The Year of AI",
      lines=["AI 秒回你的一切，从不抱怨。","可是大家没有喜悦，反而都在担心失去工作。"]),
 dict(id="p15", year="现在", age="", event="90 后，三十岁上下了", en="The Post-90s, Around Thirty",
      lines=["有一天，你也会追着孩子喂饭，","就像当年，外婆追着你喂饭。"]),
]

FFPROBE = "ffprobe"

# 重要文案 → 做成全屏标题卡（与参考视频同款的排版层级：小标签 / 大字 / 装饰线 / 副标题 / 英文）
# ⚠️ 必须与 SEGMENTS 里的行逐字一致
CARD_LINES = {
    "p3": ["结果什么都没发生，只有烟花和钟声。"],
    "p7": ["8 月 8 日，北京，欢迎你。"],
    "p10": ["原来最不缺的，就是明天。"],
    "p13": ["计划好的事，随时可能被改掉。"],
    "p14": ["可是大家没有喜悦，反而都在担心失去工作。"],
}

def clean(t):
    return t.rstrip("。！？，、；：")

def dur_of_wav(f):
    import subprocess
    r = subprocess.run([FFPROBE,"-v","error","-show_entries","format=duration","-of","csv=p=0",f],
                       capture_output=True, text=True)
    return float(r.stdout.strip())

def dur_of_text(text):
    """SAPI 实测 3.8 字/秒；同目录已有真人录音 wav 时优先用实测时长"""
    return round(len(text) / CHARS_PER_SEC + 0.6, 3)

# 片头只抽 4 个年代（0–21 拍，约 10.7s），留 1 拍空档后 P1 进场
cursor_beat = 25
schedule = {"voice": "Microsoft Huihui (SAPI5 离线占位，后期替换真人配音)", "beat": BEAT, "first_beat": FIRST_BEAT,
            "montage": {"start": 0.0, "end": beat(25)}, "segments": []}

for seg in SEGMENTS:
    wav = os.path.join(AUDIO, seg["id"] + ".wav")
    card_set = set(CARD_LINES.get(seg["id"], []))
    # ① 剔除与大标题（事件文案）重复的台词：大标题已经说过，不再以旁白字幕重复出现
    ev = norm(seg["event"])
    kept = []
    for ln in seg["lines"]:
        n = norm(ln)
        if n and (n in ev or ev in n):
            continue
        kept.append(ln)
    if not kept:
        kept = seg["lines"][-1:]
    lines_used = kept
    full_text = "".join(lines_used)
    # 已有真人/占位录音则按实测，否则按 3.8 字/秒估算
    if os.path.exists(wav):
        d = dur_of_wav(wav)
    else:
        d = dur_of_text(full_text)
    start = beat(cursor_beat)
    # 每行字幕均匀铺在语音时长上，再吸附到最近拍点；
    # 柔情慢节奏：单镜最短 3.5s——语音太快时放慢行距，宁可不切（用户硬性要求）
    MIN_SHOT = 3.5
    n = len(lines_used)
    step = max(d / (n + 0.6), MIN_SHOT)
    line_ts = []
    for j in range(n):
        t = start + (j + 1) * step
        b = round((t - FIRST_BEAT) / BEAT)
        line_ts.append({"t": beat(b), "text": lines_used[j]})
    # 尾长：① 末句是短金句（将被拆成独立屏）给 3.6s；② 末句是总结卡给 4.2s（慢渐显需要 3.7s 层次）；
    #      ③ 其余 2.8s
    last_ln = lines_used[-1]
    is_card_last = last_ln in card_set
    will_split = n >= 2 and len(last_ln) <= 14 and not is_card_last
    tail = 4.2 if is_card_last else (3.6 if will_split else 2.8)
    end = beat(round((max(start + d + 1.0, start + n * step + tail) - FIRST_BEAT) / BEAT))

    # ── 分镜：1–2 行一镜；每镜给版式与取景（画面按镜切换，不等文案念完）──
    shots, i = [], 0
    card_set = set(CARD_LINES.get(seg["id"], []))
    while i < n:
        if lines_used[i] in card_set:
            take = 1                      # 重要文案独占一镜，便于做成整屏标题卡
        else:
            nxt = lines_used[i + 1] if i + 1 < n else None
            take = 2 if (len(lines_used[i]) > 13 and nxt is not None and len(nxt) <= 16 and nxt not in card_set) else 1
        grp = line_ts[i:i + take]
        shots.append({"start": grp[0]["t"], "texts": [g["text"] for g in grp]})
        i += take
    for k, sh in enumerate(shots):
        sh["end"] = shots[k + 1]["start"] if k + 1 < len(shots) else end
        single = len(sh["texts"]) == 1
        L = len(sh["texts"][0]) if single else 99
        # 版式轮换：短句给大字标题，长句给常规，间或给"金句"与"注释"样式
        if k == 0:
            sh["layout"] = "title" if (single and L <= 14) else "lead"
        elif k == len(shots) - 1:
            sh["layout"] = "quote" if single else "lead"
        else:
            sh["layout"] = ["em", "lead", "note", "lead"][(k - 1) % 4]
        sh["focus"] = k % 3
        # 重要文案 → 整屏标题卡
        if single and sh["texts"][0] in card_set:
            sh["kind"] = "card"
            sh["cardTitle"] = clean(sh["texts"][0])

    # 金句独立成镜：多行镜的最后一行若是短句（≤14 字），拆出来单独一屏播放
    def split_key_lines(ss):
        out = []
        for sh in ss:
            if len(sh["texts"]) > 1:
                last = sh["texts"][-1]
                dur = sh["end"] - sh["start"]
                # 拆分保护：整镜不足 6.5s 时拆出来会两头都 <3.2s（切太快），保持两行同屏（景深错落）
                if len(last) <= 14 and dur >= 6.5:
                    dur = sh["end"] - sh["start"]
                    total_chars = max(1, sum(len(t) for t in sh["texts"]))
                    d1 = dur * sum(len(t) for t in sh["texts"][:-1]) / total_chars
                    a = dict(sh); a["texts"] = sh["texts"][:-1]; a["end"] = sh["start"] + d1
                    b = dict(sh); b["texts"] = [last]; b["start"] = sh["start"] + d1
                    b["layout"] = "quote"; b["key"] = True   # 金句独立屏标记（pos 阶段固定居中）
                    out.append(a); out.append(b)
                    continue
            out.append(sh)
        return out
    shots = split_key_lines(shots)

    # 版式分配：只有"单行且 ≤12 字"的短句才用左右分栏（图在一侧、一句话在另一侧）；
    # 多行 / 长句一律回到"上图下文"（侧栏塞多行会显得乱）；金句独立屏固定居中
    for k, sh in enumerate(shots):
        short = len(sh["texts"]) == 1 and len(sh["texts"][0]) <= 12
        if sh.get("key"):
            sh["pos"] = "center"          # 金句独立屏，固定居中播放
        elif k == 0 or not short:
            sh["pos"] = "center"
        else:
            sh["pos"] = ["left", "right"][(k - 1) % 2]

    # ── 行尾符号统一清理（用户硬性规则：屏幕上的每一行末尾，不留任何标点）──
    # 包括：句号、冒号、逗号、顿号、分号、破折号（——/—/-）、省略号、波浪号等；
    # 连续循环剥离，直到行尾是文字或成对收尾符（」/）/"）。引号内标点不动。
    TAIL_PUNCT = "。．，,、；;：:—–－-…‥·~～〰 ～ "
    def clean_tail(t: str) -> str:
        t = t.rstrip()
        while t and t[-1] in TAIL_PUNCT:
            t = t[:-1].rstrip()
        return t
    for sh in shots:
        sh["texts"] = [clean_tail(t) for t in sh["texts"]]
        sh["texts"] = [t for t in sh["texts"] if t]

    # 段落开场：整屏标题卡（年份大字 + 事件 + 英文）
    seg_card = {
        "kicker": "90 后年代志 · CHRONICLE",
        "title": seg["year"],
        "subtitle": seg["event"],
        "en": seg["en"],
        "gold": seg["id"] == "p14",
    }

    # 尾镜保底 3.0s：拍点吸附可能吃掉尾长（柔性节奏，宁可整片长一点也不快切）
    if shots and shots[-1]["end"] - shots[-1]["start"] < 3.0:
        end = shots[-1]["start"] + 3.0
        shots[-1]["end"] = end

    schedule["segments"].append({
        "id": seg["id"], "year": seg["year"], "age": seg["age"],
        "event": seg["event"], "en": seg["en"], "gold": seg["id"] == "p14",
        "audio": "audio/" + seg["id"] + ".wav",
        "start": start, "end": end, "speech": round(d, 3),
        "lines": line_ts, "shots": shots, "card": seg_card,
    })
    cursor_beat = round((end - FIRST_BEAT) / BEAT) + 1
    print(seg["id"], seg["year"], "start", start, "end", end, "shots", len(shots))

end_card = beat(cursor_beat + 2)
schedule["end_card"] = end_card
schedule["total"] = end_card + 3.0
with open(os.path.join(BASE, "timeline.json"), "w", encoding="utf-8") as f:
    json.dump(schedule, f, ensure_ascii=False, indent=1)
print("TOTAL:", schedule["total"], "s")
