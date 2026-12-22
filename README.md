# AI 科普视频生成器

输入一条提示词，自动生成带配音、逐词高亮字幕、同步音效和原创矢量动画的 1080p 科普视频。导演版统一使用黑金美术风格，但每条视频的构图、绘画元素、视觉隐喻和镜头运动由模型重新设计。

DeepSeek 负责生成受约束的分镜、全局视觉方向，以及每幕独立的 SVG 图元数据，不直接生成视频、音频或可执行代码。历史与哲学主题使用有前中后景的绘画式场景，数学与科技主题使用几何、集合、坐标或关系结构。Edge-TTS 负责配音与词级时间戳，本地合成器生成与动画事件对齐的短音效，Remotion 将原创画面、笔触、镜头运动与音轨渲染为 MP4。

## 功能

- 提示词生成分镜，也可复用已有分镜 JSON
- 1920×1080、30fps、H.264 MP4
- 片头、对比、流程、总结四类叙事功能，不重复固定画面模板
- 每幕由模型生成独立的路径、色块、人物、建筑或几何图元
- 全片至少三种构图，相邻幕自动避免重复构图
- 人文绘画、数理几何与科技关系图按主题自动选择
- 可选导演模式：按完整旁白句拆分镜头，渲染前检查连续性与最短时长
- 黑金纸张纹理、绘画色块、描边动画与推拉升降镜头
- 导演版按绘画入场、细节显现和总结落版生成同步音效，不含音乐或持续底音
- 真实语音词边界驱动逐词高亮字幕
- 中文与英文配音
- DeepSeek 设计每幕氛围与音效，本地合成立体声音轨
- 旁白期间自动降低氛围音量，音效峰值受限避免盖住人声
- 可额外提供背景音乐和转场音效，也可关闭自动声音设计
- 分镜、音频、时间轴和成片均保存在本地

## 环境准备

需要 Python 3、Node.js ≥18、npm 和 ffmpeg。

```bash
cd /Users/fuzhenkai/Desktop/anything2explainer
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Remotion 的 Node 依赖会在第一次渲染时自动安装。

## 配置 DeepSeek API Key

在项目根目录执行：

```bash
cp .env.example .env
open -e .env
```

在打开的 `.env` 文件中填写：

```dotenv
DEEPSEEK_API_KEY=你的真实密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

保存后即可。`.env` 已加入 `.gitignore`，不会随普通 Git 提交进入仓库。终端中已设置的同名环境变量优先于 `.env`。

## 生成视频

```bash
.venv/bin/python pipeline/generate.py \
  '用通俗语言解释 RAG 是什么，以及它为什么能减少大模型幻觉' \
  --duration 90 \
  --scenes 6 \
  --output remotion/out/rag.mp4
```

`--duration` 是提供给模型的目标时长，实际时长由最终配音决定。

也可以使用一键脚本，默认生成约 60 秒、6 幕的黑金导演版：

```bash
./test.sh '用通俗语言解释 Transformer 是如何理解一句话的'
./test.sh '用通俗语言解释量子计算' 90 6
```

脚本以时间戳命名，成片保存在 `remotion/out/ai-video-日期-时间.mp4`，结束后会在终端打印完整路径。

使用导演版画面，或从现有配音时间轴重新渲染：

```bash
.venv/bin/python pipeline/generate.py --render-only --director \
  --output remotion/out/rag-directed-lab.mp4
```

导演模式会生成 `remotion/public/director_plan.json`。镜头优先落在完整句子的边界，默认最短镜头为 2.8 秒；每个镜头的 `events` 同时驱动原创画面的动作与短音效，确保两者使用同一个帧位置。`remotion/public/animation_sfx.wav` 只包含这些短音效，其他位置保持安静，方便自行搭配音乐。

`remotion/public/storyboard.json` 中的 `artDirection` 保存整条视频的视觉主题，`scenes[].art` 保存每幕独立的构图、镜头和矢量图元。渲染器不接受 HTML、JSX 或可执行代码，只绘制经过校验的路径与基础图形；旧分镜缺少画面数据时才使用本地后备图形。

不配 API Key 也能运行内置示例：

```bash
.venv/bin/python pipeline/generate.py --demo
```

英文视频：

```bash
.venv/bin/python pipeline/generate.py \
  'Explain how neural networks learn in plain language' \
  --language en-US \
  --duration 90 \
  --scenes 6
```

英文默认音色为 `en-US-AndrewNeural`，中文默认音色为 `zh-CN-YunxiNeural`。

## 常用参数

| 参数 | 用途 |
| --- | --- |
| `--storyboard <路径>` | 使用已有分镜，不调用 DeepSeek |
| `--skip-render` | 只生成分镜、配音和时间轴 |
| `--no-audio` | 跳过配音，仅测试画面 |
| `--no-sound-effects` | 关闭自动氛围底音与场景音效 |
| `--render-only` | 使用当前时间轴重新渲染 |
| `--director` | 按完整旁白句拆镜，使用深空检索实验室画面 |
| `--voice <音色>` | 覆盖默认 TTS 音色 |
| `--rate '+0%'` | 调整 Edge-TTS 语速 |
| `--frames 0-89` | 只渲染指定帧区间 |
| `--concurrency 4` | 设置渲染并发数 |

可选音频文件：

- `remotion/public/bgm.wav`：背景音乐，自动以低音量混入
- `remotion/public/transition.wav`：场景切换音效

自动声音设计支持 `calm`、`curious`、`focused`、`warm`、`tense`、`bright` 六种氛围，以及 `whoosh`、`rise`、`chime`、`pulse`、`click`、`success` 六类短音效。DeepSeek 为每幕选择氛围，并用 `at`（幕内相对位置）、`intensity`（强度）和 `pan`（左右声像）描述最多三个音效；程序只接受这些受约束参数，不执行模型返回的代码。

## 输出文件

| 文件 | 内容 |
| --- | --- |
| `remotion/public/storyboard.json` | 当前分镜 |
| `remotion/public/timeline.json` | 场景与字幕帧时间轴 |
| `remotion/public/director_plan.json` | 导演镜头与动画同步音效事件 |
| `remotion/public/animation_sfx.wav` | 无音乐、无持续底音的动画同步音效轨 |
| `remotion/public/voiceover.mp3` | 完整 MP3 配音 |
| `remotion/public/voiceover.wav` | 渲染使用的无损 WAV 配音 |
| `remotion/public/soundscape.wav` | 自动合成的立体声氛围与音效轨 |
| `remotion/out/<名称>.mp4` | 最终成片 |

推荐查看两条对照样片：

- `remotion/out/dao-black-gold-generative.mp4`：约 54 秒的黑金哲学样片，DeepSeek 为四幕分别生成“未画完的路”“纸上的河与真实的河”“圈外的空白”等原创绘画，并采用全幅、分屏、斜向和居中构图。
- `remotion/out/function-black-gold-generative.mp4`：约 51 秒的黑金数学样片，自动切换为几何表达，使用函数机器、输入输出映射、阶梯传递等原创结构。

早期的 `remotion/out/rag-directed-sfx.mp4` 仍保留用于对照，但它属于旧的实验室固定画面版本。

## 项目结构

```text
.
├── .env.example             # API 配置模板
├── pipeline/
│   ├── generate.py          # 一键生成入口
│   ├── art_direction.py     # 原创矢量画面校验、领域识别与构图审计
│   ├── director.py          # 完整句拆镜、导演审计与动画事件
│   ├── sfx_design.py        # 动画事件同步的纯音效轨
│   ├── sound_design.py      # 氛围与立体声音效合成
│   ├── test_generate.py     # 配音与音效回归测试
│   ├── test_art_direction.py# 原创画面保留、领域与构图测试
│   └── test_director.py     # 导演时间轴回归测试
├── remotion/
│   ├── src/                 # React/SVG 场景与字幕组件
│   ├── public/              # 字体、分镜、时间轴和配音
│   └── out/                 # 视频输出
├── requirements.txt         # Python 依赖
└── LICENSE                  # 项目许可
```

## 验证

```bash
.venv/bin/python -m unittest discover -s pipeline -p 'test_*.py'
npm run typecheck --prefix remotion
```

许可信息见 `LICENSE`；字体许可见 `remotion/public/fonts/LICENSE.md`。
