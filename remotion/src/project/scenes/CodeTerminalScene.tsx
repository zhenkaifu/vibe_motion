import React from 'react';
import {AbsoluteFill, Sequence, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ProjectLaunchPlan, ProjectScene} from '../types';

/**
 * 第 2 幕 code_demo（代码终端）——冷调终端窗口 + 逐行打字 + 语法高亮。
 *
 * 设计约束：
 * - 纯 props 驱动：`scene` / `plan` 来自 ProjectLaunchPlan，`code` 由父组件从
 *   `payload.code_snippet` 解析后传入（本组件不解析 code，避免静默 undefined）；
 * - 组件内部用 <Sequence from={0} durationInFrames={scene.durationInFrames}> 封装，
 *   父级按 scene.startFrame 摆放；
 * - 逐行 reveal：第 i 行在 frame >= i * 6 时出现；当前行末尾 accentColor 竖条光标
 *   每 15 帧闪烁一次；动效起点统一对齐 whoosh 帧（events 中 frame=0 的事件）。
 */

const OBSIDIAN = '#0B0D12';
const COLD_WHITE = '#F2F5F9';
const FALLBACK_ACCENT = '#5E6AD2';
/** 语法高亮配色：关键字冷蓝、字符串冷绿、注释弱化灰。 */
const KEYWORD_BLUE = '#7AA2F7';
const STRING_GREEN = '#9ECE6A';
const COMMENT_GRAY = '#5A6478';
const CODE_TEXT = '#D8E1EE';
const GUTTER_GRAY = '#3E4759';

const FONT_MONO =
  '"JetBrains Mono", "JetBrains Mono NL", "Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';

/** 行间 reveal 间隔帧数。 */
const LINE_REVEAL_STRIDE = 6;
/** 光标闪烁周期（帧）：每 15 帧翻转一次亮灭。 */
const CURSOR_BLINK_PERIOD = 15;
/** 结尾 whoosh 淡出占用的帧数。 */
const EXIT_FRAMES = 12;
/** 字幕卡起始帧（与 HookScene 保持一致的第 10 帧）。 */
const SUBTITLE_START_FRAME = 10;
/** 窗口内最多渲染的行数：超出后滚动窗口跟随当前行，避免溢出窗口。 */
const MAX_VISIBLE_LINES = 14;

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 与 HookScene 同源：取本幕 whoosh 对齐帧（无 whoosh 时回退到最小 frame 事件或 0）。 */
const resolveWhooshFrame = (scene: ProjectScene): number => {
  const events = Array.isArray(scene?.events) ? scene.events : [];
  const sorted = events
    .filter((event) => event && Number.isFinite(event.frame))
    .sort((a, b) => a.frame - b.frame);
  const whoosh = sorted.find((event) => event.sfx === 'whoosh');
  const aligned = whoosh ?? sorted[0];
  return aligned ? Math.max(0, aligned.frame) : 0;
};

/** accentColor 来自运行时 JSON（不受 TS 约束），必须兜底成合法色值。 */
const resolveAccent = (plan: ProjectLaunchPlan): string => {
  const candidate = plan?.ipProfile?.accentColor;
  if (typeof candidate === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(candidate.trim())) {
    return candidate.trim();
  }
  return FALLBACK_ACCENT;
};

/** 把 hex 转成 rgba() 用于辉光叠加；非 hex 输入返回兜底色，绝不拼出非法 CSS。 */
const withAlpha = (hex: string, alpha: number): string => {
  const raw = hex.replace('#', '');
  const full =
    raw.length === 3
      ? raw
          .split('')
          .map((char) => char + char)
          .join('')
      : raw;
  if (full.length !== 6) {
    return `rgba(94, 106, 210, ${alpha})`;
  }
  const value = Number.parseInt(full, 16);
  if (!Number.isFinite(value)) {
    return `rgba(94, 106, 210, ${alpha})`;
  }
  const r = (value >> 16) & 0xff;
  const g = (value >> 8) & 0xff;
  const b = value & 0xff;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
};

type LangFamily = 'python' | 'ts' | 'js' | 'shell' | 'other';

/** 语言名归一化：python/py、typescript/ts/tsx、javascript/js/jsx、shell/bash。 */
const normalizeLanguage = (language: string | undefined | null): LangFamily => {
  const token = String(language ?? '')
    .trim()
    .toLowerCase();
  if (token === 'py' || token === 'python' || token === 'python3') {
    return 'python';
  }
  if (token === 'ts' || token === 'tsx' || token === 'typescript') {
    return 'ts';
  }
  if (token === 'js' || token === 'jsx' || token === 'mjs' || token === 'javascript') {
    return 'js';
  }
  if (token === 'sh' || token === 'bash' || token === 'zsh' || token === 'shell') {
    return 'shell';
  }
  return 'other';
};

/** 各语言的关键字浅规则集合（够用即可，不做完整词法分析）。 */
const KEYWORD_SETS: Record<LangFamily, readonly string[]> = {
  python: [
    'False',
    'None',
    'True',
    'and',
    'as',
    'assert',
    'async',
    'await',
    'break',
    'class',
    'continue',
    'def',
    'del',
    'elif',
    'else',
    'except',
    'finally',
    'for',
    'from',
    'global',
    'if',
    'import',
    'in',
    'is',
    'lambda',
    'nonlocal',
    'not',
    'or',
    'pass',
    'raise',
    'return',
    'try',
    'while',
    'with',
    'yield',
  ],
  ts: [
    'abstract',
    'as',
    'async',
    'await',
    'break',
    'case',
    'catch',
    'class',
    'const',
    'continue',
    'default',
    'delete',
    'else',
    'enum',
    'export',
    'extends',
    'false',
    'finally',
    'for',
    'from',
    'function',
    'if',
    'implements',
    'import',
    'in',
    'instanceof',
    'interface',
    'let',
    'new',
    'null',
    'of',
    'private',
    'protected',
    'public',
    'readonly',
    'return',
    'static',
    'super',
    'switch',
    'this',
    'throw',
    'true',
    'try',
    'type',
    'typeof',
    'undefined',
    'void',
    'while',
    'yield',
  ],
  js: [
    'async',
    'await',
    'break',
    'case',
    'catch',
    'class',
    'const',
    'continue',
    'default',
    'delete',
    'else',
    'export',
    'extends',
    'false',
    'finally',
    'for',
    'from',
    'function',
    'if',
    'import',
    'in',
    'instanceof',
    'let',
    'new',
    'null',
    'of',
    'return',
    'static',
    'super',
    'switch',
    'this',
    'throw',
    'true',
    'try',
    'typeof',
    'undefined',
    'var',
    'void',
    'while',
    'yield',
  ],
  shell: ['case', 'do', 'done', 'elif', 'else', 'esac', 'export', 'fi', 'for', 'if', 'then', 'while'],
  other: [],
};

/**
 * 注释前缀：命中即整行按注释灰渲染。
 * ts/js 只认 `//`、`/*` 与「行首空白 + *」（块注释续行）：
 * 裸 `*` 会把 `* 3` 这类乘法/解构行误染成注释灰。
 */
const COMMENT_PREFIXES: Record<LangFamily, readonly string[]> = {
  python: ['#'],
  shell: ['#'],
  ts: ['//', '/*', ' *'],
  js: ['//', '/*', ' *'],
  other: [],
};

const escapeRegExp = (token: string): string => token.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/**
 * 关键字 / 字符串的合并正则（一次扫描，避免多次拼接破坏高亮结构）。
 * 每次调用都新建实例：带 g 标志的 RegExp 自带 lastIndex 状态，
 * 复用模块级实例会让状态跨行、跨渲染泄漏，中途异常时甚至会停在词中间。
 */
const buildHighlightRule = (family: LangFamily): RegExp | null => {
  const keywords = KEYWORD_SETS[family];
  if (keywords.length === 0) {
    return null;
  }

  const parts: string[] = [
    // 双引号 / 单引号 / 反引号字符串（含简单转义），跨行不做处理。
    '"(?:\\\\.|[^"\\\\])*"',
    "'(?:\\\\.|[^'\\\\])*'",
    '`(?:\\\\.|[^`\\\\])*`',
    // 关键字：前后不能紧邻标识符字符或 . / $，避免把 obj.return 里的 return 染色。
    `(?<![\\w$.])(?:${keywords.map(escapeRegExp).join('|')})(?![\\w$])`,
  ];

  try {
    return new RegExp(parts.join('|'), 'g');
  } catch {
    return null;
  }
};

/** 高亮片段：text 为原文，color 为 undefined 表示按默认代码色渲染。 */
type HighlightChunk = {text: string; color?: string};

/**
 * 单行语法高亮（浅规则）：
 * 1. 注释前缀命中 → 整行注释灰；
 * 2. 否则用合并正则切分：字符串 → 冷绿 #9ECE6A，关键字 → 冷蓝 #7AA2F7，其余默认色。
 * 输入非法（undefined / 非字符串）时返回空数组，由调用方兜底，不产生裸 TypeError。
 */
export const _highlightLine = (line: string, language: string): HighlightChunk[] => {
  if (typeof line !== 'string' || line.length === 0) {
    return [];
  }

  const family = normalizeLanguage(language);
  const trimmed = line.trimStart();
  if (COMMENT_PREFIXES[family].some((prefix) => trimmed.startsWith(prefix))) {
    return [{text: line, color: COMMENT_GRAY}];
  }

  const rule = buildHighlightRule(family);
  if (!rule) {
    return [{text: line}];
  }

  const chunks: HighlightChunk[] = [];
  let cursor = 0;
  let match = rule.exec(line);

  while (match !== null) {
    const token = match[0];
    if (token.length === 0) {
      // 零宽匹配保护：强制前进一位，避免死循环。
      rule.lastIndex += 1;
      match = rule.exec(line);
      continue;
    }

    if (match.index > cursor) {
      chunks.push({text: line.slice(cursor, match.index)});
    }

    const first = token.charAt(0);
    const isString = first === '"' || first === "'" || first === '`';
    chunks.push({text: token, color: isString ? STRING_GREEN : KEYWORD_BLUE});

    cursor = match.index + token.length;
    match = rule.exec(line);
  }

  if (cursor < line.length) {
    chunks.push({text: line.slice(cursor)});
  }

  return chunks.length > 0 ? chunks : [{text: line}];
};

/**
 * 终端标题栏展示的路径：优先取 scene.payload.code_snippet.filepath
 * （与 Python 端 CodeSnippet 契约同名），缺失时回退到语言名。
 * 这里是唯一读取 payload 的地方，且做完整类型守卫，不会因 undefined 解构而崩。
 */
const resolveTerminalPath = (scene: ProjectScene, language: string): string => {
  const payload = scene?.payload;
  const snippet =
    payload && typeof payload === 'object'
      ? (payload as Record<string, unknown>).code_snippet
      : undefined;
  const filepath =
    snippet && typeof snippet === 'object'
      ? (snippet as Record<string, unknown>).filepath
      : undefined;
  if (typeof filepath === 'string' && filepath.trim().length > 0) {
    return filepath.trim();
  }
  return `code_demo.${language || 'txt'}`;
};

const styles = {
  root: {
    backgroundColor: OBSIDIAN,
    color: COLD_WHITE,
    fontFamily: 'system-ui, -apple-system, "PingFang SC", "Noto Sans SC", sans-serif',
    overflow: 'hidden' as const,
  },
  grid: {
    backgroundImage:
      'linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px)',
    backgroundSize: '56px 56px',
  },
  terminal: {
    position: 'absolute' as const,
    left: 76,
    right: 76,
    top: 268,
    bottom: 330,
    borderRadius: 16,
    border: '1px solid rgba(255,255,255,0.08)',
    backgroundColor: 'rgba(13,16,22,0.92)',
    boxShadow: '0 36px 110px rgba(0,0,0,0.55)',
    overflow: 'hidden' as const,
    display: 'flex',
    flexDirection: 'column' as const,
  },
  titleBar: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    padding: '16px 22px',
    backgroundColor: 'rgba(255,255,255,0.045)',
    borderBottom: '1px solid rgba(255,255,255,0.06)',
    flexShrink: 0,
  },
  dot: {
    width: 13,
    height: 13,
    borderRadius: 7,
  },
  titlePath: {
    marginLeft: 14,
    fontFamily: FONT_MONO,
    fontSize: 21,
    color: 'rgba(242,245,249,0.55)',
    whiteSpace: 'nowrap' as const,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
  },
  titleLang: {
    marginLeft: 'auto',
    fontFamily: FONT_MONO,
    fontSize: 18,
    letterSpacing: 2.2,
    color: 'rgba(242,245,249,0.38)',
    textTransform: 'uppercase' as const,
  },
  codeArea: {
    flex: 1,
    padding: '26px 30px',
    fontFamily: FONT_MONO,
    fontSize: 26,
    lineHeight: 1.62,
    overflow: 'hidden' as const,
  },
  codeRow: {
    display: 'flex',
    alignItems: 'baseline',
    gap: 20,
    whiteSpace: 'pre' as const,
  },
  gutter: {
    flexShrink: 0,
    width: 44,
    textAlign: 'right' as const,
    color: GUTTER_GRAY,
    fontSize: 21,
    userSelect: 'none' as const,
  },
  codeLine: {
    flex: 1,
    color: CODE_TEXT,
    overflow: 'hidden' as const,
    textOverflow: 'ellipsis' as const,
  },
  emptyHint: {
    fontFamily: FONT_MONO,
    fontSize: 24,
    color: 'rgba(242,245,249,0.45)',
    padding: '6px 0',
  },
  subtitleWrap: {
    position: 'absolute' as const,
    left: 72,
    right: 72,
    bottom: 88,
    display: 'flex',
    justifyContent: 'center',
  },
  subtitleCard: {
    maxWidth: 940,
    padding: '22px 34px',
    borderRadius: 20,
    backgroundColor: 'rgba(255,255,255,0.80)',
    border: '1px solid rgba(255,255,255,0.55)',
    boxShadow: '0 22px 70px rgba(0,0,0,0.34)',
    color: '#10141C',
    fontSize: 32,
    fontWeight: 650,
    lineHeight: 1.38,
    letterSpacing: 0.4,
    textAlign: 'center' as const,
  },
} as const;

export type CodeTerminalCode = {
  content: string;
  language: string;
};

/**
 * CodeTerminalScene：终端窗口逐行打字 + 语法高亮 + 闪烁光标。
 * props 全部由父组件传入，不读取全局状态，支持独立渲染静帧。
 */
export const CodeTerminalScene: React.FC<{
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  code: CodeTerminalCode;
}> = ({scene, plan, code}) => {
  const duration = Math.max(1, Math.round(scene?.durationInFrames ?? 1));

  return (
    <Sequence from={0} durationInFrames={duration} name={`code_demo:${scene?.id ?? 'scene'}`}>
      <CodeTerminalBody scene={scene} plan={plan} code={code} duration={duration} />
    </Sequence>
  );
};

const CodeTerminalBody: React.FC<{
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  code: CodeTerminalCode;
  duration: number;
}> = ({scene, plan, code, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const accent = resolveAccent(plan);
  const whooshFrame = resolveWhooshFrame(scene);
  const localFrame = Math.max(0, frame - whooshFrame);

  const language = typeof code?.language === 'string' ? code.language : '';
  const rawContent = typeof code?.content === 'string' ? code.content : '';
  // 统一换行并去掉尾部空行：行号与 reveal 计数才能稳定。
  const lines = rawContent.replace(/\r\n/g, '\n').split('\n');
  while (lines.length > 0 && lines[lines.length - 1].trim() === '') {
    lines.pop();
  }

  // 第 i 行在 frame >= i * 6 时出现（相对 whoosh 对齐帧）。
  const revealedCount =
    lines.length === 0
      ? 0
      : Math.min(lines.length, Math.floor(localFrame / LINE_REVEAL_STRIDE) + 1);
  const activeLineIndex = revealedCount - 1;

  // 滚动窗口：行数超过上限时只保留最近 MAX_VISIBLE_LINES 行，最新的自然排到末尾。
  const windowStart = Math.max(0, revealedCount - MAX_VISIBLE_LINES);
  const visibleLines = lines.slice(windowStart, revealedCount);

  // 光标每 15 帧闪烁一次：0..14 亮，15..29 灭。
  const cursorVisible =
    activeLineIndex >= 0 && Math.floor(localFrame / CURSOR_BLINK_PERIOD) % 2 === 0;

  // 窗口整体入场（轻微上浮 + 淡入），与 whoosh 对齐。
  const enter = interpolate(localFrame, [0, Math.max(1, Math.round(fps * 0.4))], [0, 1], clamp);
  const windowShift = interpolate(enter, [0, 1], [26, 0], clamp);

  // 字幕卡：第 10 帧起出现。
  const subtitleStart = Math.max(whooshFrame, SUBTITLE_START_FRAME);
  const subtitleOpacity = interpolate(frame, [subtitleStart, subtitleStart + 12], [0, 1], clamp);
  const subtitleShift = interpolate(frame, [subtitleStart, subtitleStart + 12], [22, 0], clamp);

  // 结尾 12 帧淡出。
  const exitOpacity = interpolate(frame, [duration - EXIT_FRAMES, duration], [1, 0], clamp);
  const exitShift = interpolate(frame, [duration - EXIT_FRAMES, duration], [0, -22], clamp);

  const narration = (scene?.narration ?? '').trim();
  const terminalPath = resolveTerminalPath(scene, language);

  return (
    <AbsoluteFill
      style={{
        ...styles.root,
        opacity: exitOpacity,
        transform: `translateY(${exitShift}px)`,
      }}
    >
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at 50% 34%, ${withAlpha(accent, 0.16)} 0%, rgba(11,13,18,0) 60%)`,
        }}
      />
      <AbsoluteFill style={styles.grid} />

      <div
        style={{
          ...styles.terminal,
          opacity: enter,
          transform: `translateY(${windowShift}px)`,
        }}
      >
        <div style={styles.titleBar}>
          <span style={{...styles.dot, backgroundColor: '#FF5F57'}} />
          <span style={{...styles.dot, backgroundColor: '#FEBC2E'}} />
          <span style={{...styles.dot, backgroundColor: '#28C840'}} />
          <span style={styles.titlePath}>{terminalPath}</span>
          <span style={styles.titleLang}>{language || 'text'}</span>
        </div>

        <div style={styles.codeArea}>
          {visibleLines.length === 0 ? (
            <div style={styles.emptyHint}>// 等待代码片段…</div>
          ) : (
            visibleLines.map((line, visibleIndex) => {
              const absoluteIndex = windowStart + visibleIndex;
              const lineStart = absoluteIndex * LINE_REVEAL_STRIDE;
              const lineOpacity = interpolate(
                localFrame,
                [lineStart, lineStart + LINE_REVEAL_STRIDE],
                [0, 1],
                clamp,
              );
              const isActiveLine = absoluteIndex === activeLineIndex;
              const chunks = _highlightLine(line, language);

              return (
                <div
                  key={`${absoluteIndex}-${line.slice(0, 12)}`}
                  style={{
                    ...styles.codeRow,
                    opacity: lineOpacity,
                    transform: `translateX(${interpolate(lineOpacity, [0, 1], [-14, 0], clamp)}px)`,
                  }}
                >
                  <span style={styles.gutter}>{String(absoluteIndex + 1).padStart(2, '0')}</span>
                  <span style={styles.codeLine}>
                    {chunks.map((chunk, chunkIndex) => (
                      <span key={chunkIndex} style={chunk.color ? {color: chunk.color} : undefined}>
                        {chunk.text}
                      </span>
                    ))}
                    {isActiveLine ? (
                      <span
                        style={{
                          display: 'inline-block',
                          width: 13,
                          height: 26,
                          marginLeft: 3,
                          verticalAlign: 'text-bottom',
                          backgroundColor: accent,
                          boxShadow: `0 0 14px ${withAlpha(accent, 0.9)}`,
                          opacity: cursorVisible ? 1 : 0,
                        }}
                      />
                    ) : null}
                  </span>
                </div>
              );
            })
          )}
        </div>
      </div>

      {narration ? (
        <div style={styles.subtitleWrap}>
          <div
            style={{
              ...styles.subtitleCard,
              opacity: subtitleOpacity,
              transform: `translateY(${subtitleShift}px)`,
            }}
          >
            {narration}
          </div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

export default CodeTerminalScene;
