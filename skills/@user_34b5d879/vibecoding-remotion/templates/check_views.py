# -*- coding: utf-8 -*-
"""SHOT_VIEW 映射审计：解析 scenes.tsx 的 SHOT_VIEW，与 timeline.json 的镜头逐一对账。
检查：① 映射是否覆盖全部镜头（不足 = 静默回退到取模轮换，情绪可能错配）；
     ② 映射索引是否越界（超出视图组长度会崩）；③ 打印 镜头→视图 对照表供人工复核情绪。
用法：python check_views.py  （在 gen_assets.py 之后、渲染之前跑）"""
import json, re, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(BASE, "remotion", "src", "scenes.tsx"), encoding="utf-8").read()

# 解析 SHOT_VIEW 表
m = re.search(r"SHOT_VIEW: Record<string, number\[\]> = \{(.*?)\n\};", src, re.S)
if not m:
    errors = ["无法解析 scenes.tsx 的 SHOT_VIEW 表"]
    body = ""
else:
    body = m.group(1)
mapping = {}
for k, v in re.findall(r"(\w+):\s*\[([\d,\s]+)\]", body):
    mapping[k] = [int(x) for x in v.replace(" ", "").split(",") if x]

# 解析视图组长度（SCENES 表：SceneName: [V0, V1, ...]）
groups = {}
for row in re.findall(r"(\w+): \[([A-Za-z0-9_,\s]+)\],", src.split("SHOT_VIEW")[0]):
    items = [x.strip() for x in row[1].split(",") if x.strip()]
    if items:
        groups[row[0]] = len(items)

d = json.load(open(os.path.join(BASE, "timeline.json"), encoding="utf-8"))
# SCENE_MAP 在 Full.tsx 里（单引号、多列）：id → 场景名
full = open(os.path.join(BASE, "remotion", "src", "Full.tsx"), encoding="utf-8").read()
sm_m = re.search(r"SCENE_MAP: Record<string, string> = \{(.*?)\};", full, re.S)
scene_map = dict(re.findall(r"(p\d+):\s*'(\w+)'", sm_m.group(1))) if sm_m else {}
if not scene_map:
    errors.append("无法解析 Full.tsx 的 SCENE_MAP")

errors, warnings = [], []
print("=" * 60)
for s in d["segments"]:
    sid, scene = s["id"], scene_map.get(s["id"], "")
    shots = s["shots"]
    n_views = groups.get(scene, 0)
    mp = mapping.get(scene)
    print(f"── {sid} {s['year']}  场景={scene}  视图组={n_views}  镜头={len(shots)}")
    for i, sh in enumerate(shots):
        if sh.get("kind") == "card":
            view = "（整屏卡，无场景视图）"
            idx = "-"
        elif mp is None:
            idx = i % max(1, n_views)
            view = f"轮换 V{idx}"
            warnings.append(f"{sid} 镜{i} 无映射条目（走轮换），文案：{sh['texts'][0][:18]}")
        elif i >= len(mp):
            idx = i % max(1, len(mp))
            view = f"V{idx}（⚠️ 映射不足，取模回退）"
            errors.append(f"{sid} 镜{i} 超出映射长度（映射 {len(mp)} < 镜头 {len(shots)}）")
        else:
            idx = mp[i]
            view = f"V{idx}"
            if idx >= n_views:
                errors.append(f"{sid} 镜{i} 映射索引 {idx} 越界（视图组仅 {n_views} 个）")
        print(f"   镜{i} → {view}  {sh['pos']:6} {sh['texts']}")
print("=" * 60)
if errors:
    print("❌ 错误："); [print("  ", e) for e in errors]
if warnings:
    print("⚠️ 提醒："); [print("  ", w) for w in warnings]
if not errors:
    print("✅ 映射覆盖与索引全部合法（情绪匹配仍需人工看对照表）")
sys.exit(1 if errors else 0)
