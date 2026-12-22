# -*- coding: utf-8 -*-
"""时间轴综合断言：渲染前的固定验收步骤。
检查项（阈值可按主题调整，通过命令行参数覆盖）：
  1. 行尾残留标点 = 0（用户硬性规则）
  2. 最短镜头 ≥ MIN_SHOT（柔情慢切保底，默认 3.0s）
  3. 总结卡时长 ≥ CARD_MIN（慢渐显需要层次，默认 3.5s）
  4. 年龄标签 = 0（若启用 age 字段）
  5. 输出统计（总时长/镜头数/平均时长）
用法：python verify_timeline.py [timeline.json] [--min-shot 3.0] [--card-min 3.5]
exit 0 = 全部通过；exit 1 = 有断言失败（禁止渲染）"""
import json, os, sys, statistics

BASE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:]]
path = os.path.join(BASE, "timeline.json") if not args or args[0].startswith("--") else args[0]
def opt(flag, default):
    return float(args[args.index(flag) + 1]) if flag in args else default
MIN_SHOT = opt("--min-shot", 3.0)
CARD_MIN = opt("--card-min", 3.5)

d = json.load(open(path, encoding="utf-8"))
PUNCT = "。．，,、；;：:—–－-…·~～"
fail = []

# 1. 行尾残留标点
bad = [t for s in d["segments"] for sh in s["shots"] for t in sh["texts"] if t and t[-1] in PUNCT]
print("① 行尾残留标点:", len(bad), bad[:5] if bad else "")
if bad:
    fail.append("行尾标点")

# 2/3. 镜头时长
durs, short, cards = [], [], []
for s in d["segments"]:
    shots = s["shots"]
    for i, sh in enumerate(shots):
        nxt = shots[i + 1]["start"] if i + 1 < len(shots) else s["end"]
        dur = nxt - sh["start"]
        durs.append(dur)
        if sh.get("kind") == "card":
            if dur < CARD_MIN:
                short.append((s["id"], round(dur, 1), "card"))
                fail.append("总结卡过短")
        elif dur < MIN_SHOT:
            short.append((s["id"], round(dur, 1), sh["texts"]))
            fail.append("短镜头")
print("② 镜头:", len(durs), "| 平均:", round(statistics.mean(durs), 1), "s | 最短:", round(min(durs), 1), "s（要求 ≥%s）" % MIN_SHOT)
if short:
    print("   不足:", short)

# 4. 年龄标签
ages = sum(1 for s in d["segments"] if s.get("age"))
print("③ 年龄标签:", ages)
if ages:
    fail.append("年龄标签")

# 5. 总结卡清单
for s in d["segments"]:
    for sh in s["shots"]:
        if sh.get("kind") == "card":
            cards.append((s["id"], round(sh["end"] - sh["start"], 1), sh.get("cardTitle", "")))
print("④ 总结卡:", cards if cards else "无")

print("⑤ 总时长:", round(d["total"], 1), "s =", round(d["total"] / 60, 2), "min")
print("=" * 40)
if fail:
    print("❌ 断言失败:", sorted(set(fail)), "——禁止渲染，先修复")
    sys.exit(1)
print("✅ 全部断言通过，可渲染")
