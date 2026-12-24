import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {
  DEFAULT_MOTION_FPS,
  EASING,
  SPRING_BOUNCE,
  SPRING_CINEMA,
  SPRING_SNAPPY,
  clamp01,
  easeSpring,
  staggerDelay,
} from './primitives';
import type {MotionSpringConfig} from './primitives';

/**
 * 共享电影动效内核 —— 电影级动效排版（Typography）。
 *
 * VibeMotion（director/）与 Project IP（project/）两侧共享的「文字动效」基座，
 * 目标是彻底取代「每镜固定顶部标题 + 居中裸 SVG + 底部三个药丸」的 PPT 模板化排布：
 *
 * 1. MaskedRevealText        —— overflow:hidden 位移遮罩揭示（大标题「从裁切线里推出来」）；
 * 2. HighlightSweep          —— 重点词荧光高亮扫过（先扫亮、再收成常驻描亮）；
 * 3. AnimatedCounter         —— 缓动数字计数滚动（千分位 + 前后缀，逐帧可复现）；
 * 4. CinemaCaptionLine       —— 无僵硬黑盒边框的字幕行（精致多层投影 + 超轻磨砂）；
 * 5. CinemaCaptionTypography —— 无黑盒电影字幕排布基础组件（整句逐词揭示 + 进度线）。
 *
 * 全部动效由 primitives.ts 的物理弹簧 / 非线性缓动曲线驱动，
 * 严禁线性 opacity 淡入淡出充当动效；所有插值逻辑都抽成纯函数导出，
 * 便于离线单测（不需要 Remotion 渲染环境）与跨场景复用。
 */

/* -------------------------------------------------------------------------- */
/* 颜色工具                                                                    */
/* -------------------------------------------------------------------------- */

/** 落色兜底：任一颜色缺失/非法时使用的冷调科技色，绝不产出无色/透明文字。 */
const FALLBACK_ACCENT = '#5E6AD2';
const FALLBACK_TEXT = '#F8FAFC';

const normalizeHex = (input: string): string | null => {
  const raw = (typeof input === 'string' ? input : '').trim().replace('#', '');
  const full =
    raw.length === 3
      ? raw
          .split('')
          .map((char) => char + char)
          .join('')
      : raw;
  return /^[0-9a-fA-F]{6}$/.test(full) ? full : null;
};

/**
 * hex → rgba()；非法输入回落到 fallback（与 Atmosphere.withAlpha、GlassCard 同一套解析口径）。
 *
 * 注意：本函数只吃 hex，不要把已含 alpha 的 rgba(...) 串再喂进来
 * （解析失败会回落成默认色，导致两端衰减出现脏边）。
 */
export const textAlpha = (
  hex: string,
  alpha: number,
  fallback: string = FALLBACK_ACCENT,
): string => {
  const safeAlpha = clamp01(alpha);
  const full = normalizeHex(hex) ?? normalizeHex(fallback) ?? '5E6AD2';
  const value = Number.parseInt(full, 16);
  return `rgba(${(value >> 16) & 0xff}, ${(value >> 8) & 0xff}, ${value & 0xff}, ${safeAlpha})`;
};

/**
 * 把 hex 转成「同色系、透明度归零」的收尾色。
 * 用于渐变两端衰减（镜面高光 / 荧光扫过的尾部），避免混入异色相产生脏边。
 */
export const fadeToZero = (hex: string, fallback: string = FALLBACK_ACCENT): string =>
  textAlpha(hex, 0, fallback);

/* -------------------------------------------------------------------------- */
/* 1. MaskedRevealText —— overflow:hidden 位移遮罩揭示                          */
/* -------------------------------------------------------------------------- */

/** 揭示方向：文字从哪一侧的裁切线里推出来。 */
export type RevealDirection = 'up' | 'down' | 'left' | 'right';

/** 遮罩揭示的弹簧档位：snappy（UI 快）/ cinema（镜头主视觉缓慢落位）/ bounce。 */
export type RevealPreset = 'snappy' | 'cinema' | 'bounce';

const REVEAL_SPRINGS: Record<RevealPreset, MotionSpringConfig> = {
  snappy: SPRING_SNAPPY,
  cinema: SPRING_CINEMA,
  bounce: SPRING_BOUNCE,
};

/**
 * 遮罩揭示位移（纯函数）。
 *
 * progress 为 0→1 的弹簧进度：0 表示文字完全被 overflow:hidden 裁切在可视区之外，
 * 1 表示完全落位。方向语义：
 * - up    文字自下而上顶出（从下方裁切线推入）→ 起始 translateY 为正；
 * - down  自上而下落位 → 起始 translateY 为负；
 * - left  自右向左滑入 → 起始 translateX 为正；
 * - right 自左向右滑入 → 起始 translateX 为负。
 *
 * 位移使用 EASING.outExpo 非线性衰减（先快后慢），绝不做线性位移。
 *
 * @param progress  0→1 弹簧进度（非法值按 0 处理）
 * @param direction 揭示方向
 * @param travel    起始位移像素（默认 108，由调用方按字号折算）
 */
export const maskedRevealOffset = (
  progress: number,
  direction: RevealDirection = 'up',
  travel = 108,
): {x: number; y: number} => {
  const safeTravel = Number.isFinite(travel) && travel > 0 ? travel : 108;
  const remaining = interpolate(clamp01(progress), [0, 1], [1, 0], {
    easing: EASING.outExpo,
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const distance = remaining * safeTravel;
  switch (direction) {
    case 'down':
      return {x: 0, y: -distance};
    case 'left':
      return {x: distance, y: 0};
    case 'right':
      return {x: -distance, y: 0};
    case 'up':
    default:
      return {x: 0, y: distance};
  }
};

/**
 * 遮罩揭示的裁切轴：up/down 沿垂直轴裁切，left/right 沿水平轴裁切。
 * 水平揭示时需收窄裁切盒，让裁切线紧贴文字宽度。
 */
export const revealClipAxis = (direction: RevealDirection): 'y' | 'x' =>
  direction === 'left' || direction === 'right' ? 'x' : 'y';

export type MaskedRevealTextProps = {
  /** 要揭示的文本（支持多行：以换行符分隔） */
  text?: string;
  /** 多行文本；给出时优先于 text（逐行错峰揭示） */
  lines?: readonly string[];
  /** 起始延迟帧（相对当前 Sequence 局部帧） */
  delay?: number;
  /** 每行错峰帧数（默认 4 帧） */
  staggerFrames?: number;
  /** 揭示时长（帧）；不传则用弹簧自然收尾 */
  durationInFrames?: number;
  /** 揭示方向（默认 up） */
  direction?: RevealDirection;
  /** 弹簧档位（默认 cinema） */
  preset?: RevealPreset;
  /** 文字样式（字号、字重、字体族等） */
  style?: React.CSSProperties;
  /** 外层容器样式（定位、宽度等） */
  containerStyle?: React.CSSProperties;
  /** 文本颜色（默认冷白） */
  color?: string;
  /** 主题强调色（用于揭示时的轻微辉光） */
  accent?: string;
  /** 是否在揭示过程中附带辉光（默认 true） */
  glow?: boolean;
  /** 行内元素标签，默认 div */
  as?: 'div' | 'span' | 'h1' | 'h2' | 'h3' | 'p';
};

/**
 * MaskedRevealText —— 遮罩揭示大字。
 *
 * 结构：外层（定位容器）→ 每行一个 overflow:hidden 的裁切盒 → 内层文字按
 * maskedRevealOffset() 做位移。因为是位移遮罩揭示（不是 opacity 淡入），
 * 文字会像从裁切线里被「推」出来，形成真正的电影级字幕入场感。
 *
 * 逐行错峰用 staggerDelay() 截断，避免多行文本尾部延迟失控。
 */
export const MaskedRevealText: React.FC<MaskedRevealTextProps> = ({
  text,
  lines,
  delay = 0,
  staggerFrames = 4,
  durationInFrames,
  direction = 'up',
  preset = 'cinema',
  style,
  containerStyle,
  color = FALLBACK_TEXT,
  accent = FALLBACK_ACCENT,
  glow = true,
  as = 'div',
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;

  const resolvedLines: string[] =
    lines && lines.length > 0
      ? lines.filter((line): line is string => typeof line === 'string')
      : (typeof text === 'string' ? text : '').split('\n');
  const safeLines = resolvedLines.length > 0 ? resolvedLines : [''];

  const axis = revealClipAxis(direction);
  const Tag = as;

  return (
    <Tag style={{display: 'flex', flexDirection: 'column', ...containerStyle}}>
      {safeLines.map((line, index) => {
        const lineDelay = delay + staggerDelay(index, staggerFrames, 36);
        const progress = easeSpring(
          frame,
          safeFps,
          REVEAL_SPRINGS[preset] ?? SPRING_CINEMA,
          lineDelay,
          durationInFrames,
        );
        const offset = maskedRevealOffset(progress, direction, 108);
        // 辉光强度：揭示初段最强（文字刚被推出裁切线），落位后归零，避免常驻脏光。
        const glowStrength = glow ? clamp01(1 - progress) : 0;
        const textShadow =
          glowStrength > 0.01
            ? `0 0 ${(26 * glowStrength).toFixed(1)}px ${textAlpha(accent, 0.55 * glowStrength)}`
            : 'none';

        return (
          <span
            key={`${index}-${line}`}
            style={{
              display: 'block',
              overflow: 'hidden',
              ...(axis === 'x' ? {width: 'fit-content', maxWidth: '100%'} : {}),
            }}
          >
            <span
              style={{
                display: 'block',
                color,
                textShadow,
                transform: `translate3d(${offset.x.toFixed(2)}px, ${offset.y.toFixed(2)}px, 0)`,
                willChange: 'transform',
                ...style,
              }}
            >
              {line === '' ? '\u00A0' : line}
            </span>
          </span>
        );
      })}
    </Tag>
  );
};

/* -------------------------------------------------------------------------- */
/* 2. HighlightSweep —— 重点词荧光高亮扫过                                      */
/* -------------------------------------------------------------------------- */

/** 荧光扫过状态（纯函数）。 */
export type HighlightSweepState = {
  /** 荧光带已推进比例（0~100，直接用于 clip-path: inset） */
  sweepPct: number;
  /** 荧光带不透明度（扫过期间高亮、收尾段衰减） */
  sweepOpacity: number;
  /** 常驻描亮的收敛强度 0→1 */
  settled: number;
};

/**
 * 荧光扫过状态（纯函数）。
 *
 * 两段式：
 * - 0 → 0.72：扫过段（sweep），荧光从左侧 0% 一路推到 100%，用 EASING.cinema；
 * - 0.72 → 1：收尾段（settle），高亮带衰减、留下常驻描亮。
 *
 * @param progress 0→1 扫过进度（非法值按 0 处理）
 */
export const highlightSweepState = (progress: number): HighlightSweepState => {
  const p = clamp01(progress);
  const sweepPct = interpolate(p, [0, 0.72, 1], [0, 100, 100], {
    easing: EASING.cinema,
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  // 荧光带在扫过期间保持高亮，收尾段衰减到 0.16（留下一点常驻亮边）
  const sweepOpacity = interpolate(p, [0, 0.1, 0.72, 1], [0, 1, 0.9, 0.16], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const settled = clamp01(
    interpolate(p, [0.62, 1], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }),
  );
  return {sweepPct, sweepOpacity, settled};
};

export type HighlightSweepProps = {
  /** 需要重点高亮的词 */
  text: string;
  /** 起始延迟帧 */
  delay?: number;
  /** 扫过时长（帧，默认 26） */
  durationInFrames?: number;
  /** 荧光色（默认取 accent） */
  accent?: string;
  /** 文字基色（默认冷白） */
  color?: string;
  /** 字号 / 字重等样式 */
  style?: React.CSSProperties;
  /** 高亮带高度占比（相对文字盒，默认 0.62） */
  bandHeight?: number;
  /** 是否在扫过后保留常驻荧光底色（默认 true） */
  persist?: boolean;
};

/**
 * HighlightSweep —— 重点词荧光高亮扫过。
 *
 * 实现方式：文字叠在两层之上 —— 底层是普通文字；上层是一条 linear-gradient
 * 荧光带（左右两端用 fadeToZero() 同色系归零，避免脏边），按 sweepPct
 * 用 clip-path: inset(...) 从左向右推进；扫过末段把荧光带收敛成常驻描亮。
 *
 * 关键：不是整块 opacity 淡入，而是遮罩化的宽度推进（sweep），
 * 视觉上是「荧光笔划过重点词」的电影感。
 */
export const HighlightSweep: React.FC<HighlightSweepProps> = ({
  text,
  delay = 0,
  durationInFrames = 26,
  accent = FALLBACK_ACCENT,
  color = FALLBACK_TEXT,
  style,
  bandHeight = 0.62,
  persist = true,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;
  const safeDuration =
    Number.isFinite(durationInFrames) && durationInFrames > 0 ? durationInFrames : 26;
  const safeBand = clamp01(Number.isFinite(bandHeight) ? bandHeight : 0.62);

  // 弹簧进度（snappy 档）驱动扫过，再交给纯函数拆成 sweepPct / opacity / settled。
  const progress = easeSpring(frame, safeFps, SPRING_SNAPPY, delay, safeDuration);
  const {sweepPct, sweepOpacity, settled} = highlightSweepState(progress);

  const tail = fadeToZero(accent, FALLBACK_ACCENT);
  const bandGradient = `linear-gradient(90deg, ${tail} 0%, ${textAlpha(
    accent,
    0.82,
  )} 42%, ${textAlpha(accent, 0.42)} 78%, ${tail} 100%)`;
  const settledTint = persist ? textAlpha(accent, 0.16 * settled) : 'rgba(0, 0, 0, 0)';
  const bandStyle: React.CSSProperties = {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: '0.1em',
    height: `${(safeBand * 100).toFixed(1)}%`,
    borderRadius: '0.12em',
    pointerEvents: 'none',
  };

  return (
    <span
      style={{
        position: 'relative',
        display: 'inline-block',
        // 高亮带沿文字底部对齐（荧光笔的真实手感：压在基线上）
        paddingBottom: '0.06em',
        ...style,
      }}
    >
      {/* 常驻荧光底色（settle 后残留，扫过期间几乎不可见） */}
      <span aria-hidden style={{...bandStyle, background: settledTint}} />
      {/* 扫过的荧光带：clip-path 从左向右推进（遮罩化推进，非 opacity 淡入） */}
      <span
        aria-hidden
        style={{
          ...bandStyle,
          background: bandGradient,
          opacity: clamp01(sweepOpacity),
          clipPath: `inset(0 ${(100 - sweepPct).toFixed(2)}% 0 0)`,
        }}
      />
      <span
        style={{
          position: 'relative',
          color,
          textShadow:
            settled > 0.01
              ? `0 0 ${(18 * settled).toFixed(1)}px ${textAlpha(accent, 0.4 * settled)}`
              : 'none',
        }}
      >
        {text}
      </span>
    </span>
  );
};

/* -------------------------------------------------------------------------- */
/* 3. AnimatedCounter —— 缓动数字计数滚动                                        */
/* -------------------------------------------------------------------------- */

/** 数字格式选项。 */
export type CounterFormatOptions = {
  /** 小数位数（默认 0） */
  decimals?: number;
  /** 千分位分隔符（默认 ','） */
  groupSeparator?: string;
  /** 是否强制显示正号（默认 false） */
  signed?: boolean;
};

/**
 * 数字格式化（纯函数）。
 * 逐帧渲染路径上必须避免 toLocaleString() 的 locale 不确定性，
 * 因此手写千分位分组，保证 SSR 与浏览器端完全一致（可复现渲染）。
 */
export const formatCounterValue = (
  value: number,
  {decimals = 0, groupSeparator = ',', signed = false}: CounterFormatOptions = {},
): string => {
  const safeValue = Number.isFinite(value) ? value : 0;
  const safeDecimals = Number.isFinite(decimals) && decimals > 0 ? Math.floor(decimals) : 0;
  const negative = safeValue < 0;
  const abs = Math.abs(safeValue);
  const fixed = abs.toFixed(safeDecimals);
  const [intPart, fracPart] = fixed.split('.');
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, groupSeparator);
  const body = fracPart ? `${grouped}.${fracPart}` : grouped;
  const sign = negative ? '-' : signed ? '+' : '';
  return `${sign}${body}`;
};

/**
 * 计数滚动进度（纯函数）。
 * 用 EASING.outExpo 缓动：起始快速攀升、末段缓慢贴合目标值，
 * 这是「计数滚动」看起来有重量的关键（线性递增会像进度条，很廉价）。
 */
export const counterProgress = (progress: number): number =>
  interpolate(clamp01(progress), [0, 1], [0, 1], {
    easing: EASING.outExpo,
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

export type AnimatedCounterProps = {
  /** 目标值 */
  value: number;
  /** 起始值（默认 0） */
  from?: number;
  /** 起始延迟帧 */
  delay?: number;
  /** 滚动时长（帧，默认 45） */
  durationInFrames?: number;
  /** 前缀（如货币符号） */
  prefix?: string;
  /** 后缀（如百分号、加号） */
  suffix?: string;
  /** 小数位数（默认 0） */
  decimals?: number;
  /** 千分位分隔符（默认 ','） */
  groupSeparator?: string;
  /** 强制显示正号（默认 false） */
  signed?: boolean;
  /** 数字样式 */
  style?: React.CSSProperties;
  /** 前缀/后缀样式 */
  affixStyle?: React.CSSProperties;
  /** 数字颜色（默认冷白） */
  color?: string;
  /** 主题强调色（落位瞬间的辉光） */
  accent?: string;
};

/**
 * AnimatedCounter —— 缓动数字计数滚动。
 *
 * 由 easeSpring()（cinema 档）+ counterProgress() 非线性缓动驱动，
 * 数字逐帧递增并有轻微「落位辉光」；末段用 EASING.outExpo 收尾，
 * 不会出现线性递增的廉价感。
 */
export const AnimatedCounter: React.FC<AnimatedCounterProps> = ({
  value,
  from = 0,
  delay = 0,
  durationInFrames = 45,
  prefix = '',
  suffix = '',
  decimals = 0,
  groupSeparator = ',',
  signed = false,
  style,
  affixStyle,
  color = FALLBACK_TEXT,
  accent = FALLBACK_ACCENT,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;
  const safeDuration =
    Number.isFinite(durationInFrames) && durationInFrames > 0 ? durationInFrames : 45;

  const rawProgress = easeSpring(frame, safeFps, SPRING_CINEMA, delay, safeDuration);
  const eased = counterProgress(rawProgress);
  const start = Number.isFinite(from) ? from : 0;
  const target = Number.isFinite(value) ? value : start;
  const current = start + (target - start) * eased;
  const display = formatCounterValue(current, {decimals, groupSeparator, signed});

  // 落位瞬间的辉光：进度 0.55→0.92 区间最强，之后衰减。
  const landingGlow = clamp01(
    interpolate(rawProgress, [0.55, 0.92, 1], [0, 1, 0.35], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }),
  );

  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'baseline',
        gap: '0.06em',
        color,
        // 数字必须等宽，否则逐帧位数变化会造成横向抖动（视觉噪声）。
        fontVariantNumeric: 'tabular-nums',
        fontFeatureSettings: '"tnum" 1',
        textShadow:
          landingGlow > 0.01
            ? `0 0 ${(20 * landingGlow).toFixed(1)}px ${textAlpha(accent, 0.42 * landingGlow)}`
            : 'none',
        ...style,
      }}
    >
      {prefix ? <span style={{opacity: 0.82, ...affixStyle}}>{prefix}</span> : null}
      <span>{display}</span>
      {suffix ? <span style={{opacity: 0.82, ...affixStyle}}>{suffix}</span> : null}
    </span>
  );
};

/* -------------------------------------------------------------------------- */
/* 4. CinemaCaptionLine —— 无僵硬黑盒边框的精致字幕行                            */
/* -------------------------------------------------------------------------- */

/** 字幕色调：深色主题 / 浅色主题。 */
export type CaptionTone = 'dark' | 'light';

/**
 * 字幕行投影层（纯函数）。
 *
 * 裸文字压在画面上必须有「脱离背景」的层次，但禁止用一块不透明黑盒 + 粗边框
 * （那是 PPT 模板感）。这里用四层柔和阴影：
 * 1. 紧贴字的接触阴影（保证任何背景上都可读）；
 * 2. 中距离扩散（把文字从背景里「抬」起来）；
 * 3. 远距离大范围压暗（形成局部压黑，提升对比度）；
 * 4. 主题色冷辉光（与画面氛围呼应）。
 */
export const captionShadowLayers = (
  tone: CaptionTone = 'dark',
  accent: string = FALLBACK_ACCENT,
): string => {
  const deep = tone === 'light' ? 'rgba(15, 23, 42' : 'rgba(2, 4, 12';
  return [
    `0 1px 2px ${deep}, 0.72)`,
    `0 6px 18px ${deep}, 0.46)`,
    `0 22px 48px ${deep}, 0.34)`,
    `0 0 32px ${textAlpha(accent, tone === 'light' ? 0.16 : 0.24)}`,
  ].join(', ');
};

/** 字幕行的超轻磨砂底（纯函数）：几乎不可见的局部暗化，而不是黑盒。 */
export const captionFrostLayer = (tone: CaptionTone = 'dark'): string =>
  tone === 'light'
    ? 'linear-gradient(180deg, rgba(255, 255, 255, 0.34) 0%, rgba(255, 255, 255, 0.16) 100%)'
    : 'linear-gradient(180deg, rgba(6, 10, 20, 0.30) 0%, rgba(6, 10, 20, 0.14) 100%)';

export type CinemaCaptionLineProps = {
  /** 单行字幕内容 */
  text: string;
  /** 起始延迟帧 */
  delay?: number;
  /** 揭示方向（默认 up） */
  direction?: RevealDirection;
  /** 字号（默认 38） */
  fontSize?: number;
  /** 字重（默认 650） */
  fontWeight?: number;
  /** 字体族 */
  fontFamily?: string;
  /** 文字颜色（默认冷白） */
  color?: string;
  /** 主题强调色（描边竖线 / 辉光） */
  accent?: string;
  /** 深/浅主题（决定投影与磨砂底） */
  tone?: CaptionTone;
  /** 是否显示左侧强调竖条（默认 true） */
  accentBar?: boolean;
  /** 是否显示超轻磨砂底（默认 true） */
  frost?: boolean;
  /** 额外样式 */
  style?: React.CSSProperties;
};

/**
 * CinemaCaptionLine —— 无僵硬黑盒边框的字幕行。
 *
 * 与「大圆角盒子 + 1.5px 描边」的旧字幕不同，本组件不使用不透明黑盒与描边，只用：
 * - 多层柔和投影（captionShadowLayers）把字从画面上「抬」起来；
 * - 极轻的磨砂渐变底（captionFrostLayer，透明度 0.14~0.30，提升对比度但不显形）；
 * - 一条 3px 的主题色渐变竖条（两端同色系归零）作为视觉锚点；
 * - 遮罩位移揭示入场（maskedRevealOffset），绝不做 opacity 淡入。
 */
export const CinemaCaptionLine: React.FC<CinemaCaptionLineProps> = ({
  text,
  delay = 0,
  direction = 'up',
  fontSize = 38,
  fontWeight = 650,
  fontFamily,
  color = FALLBACK_TEXT,
  accent = FALLBACK_ACCENT,
  tone = 'dark',
  accentBar = true,
  frost = true,
  style,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;
  const safeFont = Number.isFinite(fontSize) && fontSize > 0 ? fontSize : 38;

  const progress = easeSpring(frame, safeFps, SPRING_SNAPPY, delay);
  const offset = maskedRevealOffset(progress, direction, safeFont * 1.05);
  // 强调竖条随揭示进度「长」出来（scaleY 推进，非 opacity）。
  const barScale = clamp01(progress);
  const barGlow = clamp01(1 - progress);

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: Math.round(safeFont * 0.32),
        maxWidth: '100%',
        ...style,
      }}
    >
      {accentBar ? (
        <span
          aria-hidden
          style={{
            display: 'block',
            width: 3,
            alignSelf: 'stretch',
            minHeight: Math.round(safeFont * 1.1),
            borderRadius: 2,
            background: `linear-gradient(180deg, ${fadeToZero(accent)} 0%, ${textAlpha(
              accent,
              0.95,
            )} 22%, ${textAlpha(accent, 0.95)} 78%, ${fadeToZero(accent)} 100%)`,
            transform: `scaleY(${barScale.toFixed(3)})`,
            transformOrigin: '50% 50%',
            boxShadow:
              barGlow > 0.01
                ? `0 0 ${(16 * barGlow).toFixed(1)}px ${textAlpha(accent, 0.5 * barGlow)}`
                : 'none',
            flexShrink: 0,
          }}
        />
      ) : null}
      <span
        style={{
          position: 'relative',
          display: 'inline-block',
          overflow: 'hidden',
          flex: '1 1 auto',
          minWidth: 0,
        }}
      >
        {frost ? (
          <span
            aria-hidden
            style={{
              position: 'absolute',
              inset: '-0.22em -0.4em',
              background: captionFrostLayer(tone),
              borderRadius: Math.round(safeFont * 0.42),
              backdropFilter: 'blur(6px) saturate(120%)',
              pointerEvents: 'none',
            }}
          />
        ) : null}
        <span
          style={{
            position: 'relative',
            display: 'block',
            fontSize: safeFont,
            fontWeight,
            lineHeight: 1.34,
            letterSpacing: 0.4,
            color,
            fontFamily,
            textShadow: captionShadowLayers(tone, accent),
            transform: `translate3d(${offset.x.toFixed(2)}px, ${offset.y.toFixed(2)}px, 0)`,
            willChange: 'transform',
          }}
        >
          {text === '' ? '\u00A0' : text}
        </span>
      </span>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 5. CinemaCaptionTypography —— 无黑盒电影字幕排布基础组件                     */
/* -------------------------------------------------------------------------- */

/** 字幕排布进度（纯函数）：返回 [0,1] 的整句推进比。 */
export const captionTimelineProgress = (
  frame: number,
  startFrame: number,
  endFrame: number,
): number => {
  const safeStart = Number.isFinite(startFrame) ? startFrame : 0;
  const safeEnd = Number.isFinite(endFrame) ? endFrame : safeStart + 1;
  const span = Math.max(1, safeEnd - safeStart);
  const safeFrame = Number.isFinite(frame) ? frame : safeStart;
  return clamp01((safeFrame - safeStart) / span);
};

/**
 * 逐词揭示进度（纯函数）：按 wordIndex 错峰给出 0→1 的弹簧进度。
 * 用于整句字幕的「逐词浮现」——每个词都在自己的裁切盒里做位移揭示。
 */
export const wordRevealProgress = (
  frame: number,
  wordIndex: number,
  fps: number = DEFAULT_MOTION_FPS,
  stepFrames = 3,
  durationInFrames = 16,
): number => {
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;
  const delay = staggerDelay(wordIndex, stepFrames, 36);
  const safeDuration =
    Number.isFinite(durationInFrames) && durationInFrames > 0 ? durationInFrames : 16;
  return easeSpring(frame, safeFps, SPRING_SNAPPY, delay, safeDuration);
};

/**
 * 切词（纯函数）：中文按字切，英文/拉丁按空格切。
 * 与 director/DirectedSubtitles 的语言判断口径一致（zh 前缀视为中文）。
 */
export const splitCaptionWords = (text: string, language = 'zh'): string[] => {
  const source = typeof text === 'string' ? text : '';
  if (source.trim() === '') {
    return [];
  }
  const isEnglish = !language.toLowerCase().startsWith('zh');
  if (isEnglish) {
    return source.split(/\s+/).filter((token) => token !== '');
  }
  // 中文：按字符切开，保证每个字都在自己的裁切盒里做位移揭示。
  return source.split('').filter((char) => char !== ' ' && char !== '\n');
};

export type CinemaCaptionTypographyProps = {
  /** 字幕文本（按 language 切词后逐词揭示） */
  text: string;
  /** 语言（决定切词策略，默认 zh） */
  language?: string;
  /** 字幕在时间轴上的起止帧（局部帧坐标）；给出时渲染底部细进度线 */
  startFrame?: number;
  endFrame?: number;
  /** 起始延迟帧 */
  delay?: number;
  /** 每词错峰帧数（默认 3） */
  staggerFrames?: number;
  /** 每词揭示时长（帧，默认 16） */
  wordDurationInFrames?: number;
  /** 字号（默认 40） */
  fontSize?: number;
  /** 字重（默认 650） */
  fontWeight?: number;
  /** 字体族 */
  fontFamily?: string;
  /** 文字颜色（默认冷白） */
  color?: string;
  /** 主题强调色（进度线 / 辉光 / 已读高亮） */
  accent?: string;
  /** 深/浅主题 */
  tone?: CaptionTone;
  /** 是否显示已读高亮（读过的词变亮） */
  highlightRead?: boolean;
  /** 是否在底部渲染细进度线（需给出 startFrame/endFrame） */
  progressBar?: boolean;
  /** 外层容器样式 */
  style?: React.CSSProperties;
};

/**
 * CinemaCaptionTypography —— 无黑盒电影字幕排布基础组件。
 *
 * 与旧字幕（大圆角黑盒 + 描边 + 整块淡入）不同，这里的字幕是：
 * - 逐词在自己的 overflow:hidden 裁切盒里做位移揭示（wordRevealProgress）；
 * - 已读词用主题色轻微提亮（highlightRead），形成「读完即高亮」的阅读节奏；
 * - 底部一条 2px 的极细进度线（可选），两端同色系归零，不抢主体；
 * - 无任何不透明黑盒与描边，只靠多层投影 + 极轻磨砂保证可读性。
 *
 * 本组件是排版「基础件」：调用方只负责把它摆到画面上（安全区位置），
 * 不必再关心逐词动效与对比度处理。
 */
export const CinemaCaptionTypography: React.FC<CinemaCaptionTypographyProps> = ({
  text,
  language = 'zh',
  startFrame,
  endFrame,
  delay = 0,
  staggerFrames = 3,
  wordDurationInFrames = 16,
  fontSize = 40,
  fontWeight = 650,
  fontFamily,
  color = FALLBACK_TEXT,
  accent = FALLBACK_ACCENT,
  tone = 'dark',
  highlightRead = true,
  progressBar = true,
  style,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;
  const safeFont = Number.isFinite(fontSize) && fontSize > 0 ? fontSize : 40;
  const safeStagger =
    Number.isFinite(staggerFrames) && staggerFrames > 0 ? Math.floor(staggerFrames) : 3;

  const words = splitCaptionWords(text, language);
  const isEnglish = !language.toLowerCase().startsWith('zh');
  const hasTimeline =
    Number.isFinite(startFrame) && Number.isFinite(endFrame) && (endFrame as number) > (startFrame as number);
  const lineProgress = hasTimeline
    ? captionTimelineProgress(frame, startFrame as number, endFrame as number)
    : 0;
  const barOpacity = hasTimeline && progressBar ? 1 : 0;

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: Math.round(safeFont * 0.22),
        maxWidth: '100%',
        ...style,
      }}
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'baseline',
          columnGap: isEnglish ? '0.3em' : 0,
          rowGap: Math.round(safeFont * 0.14),
          fontSize: safeFont,
          fontWeight,
          lineHeight: 1.34,
          color,
          fontFamily,
          textShadow: captionShadowLayers(tone, accent),
        }}
      >
        {words.map((word, index) => {
          const progress = wordRevealProgress(
            frame - delay,
            index,
            safeFps,
            safeStagger,
            wordDurationInFrames,
          );
          const offset = maskedRevealOffset(progress, 'up', safeFont * 1.02);
          // 已读高亮：词完全落位后轻微提亮（不是 opacity 淡入，而是颜色温度变化）。
          const readBoost = highlightRead ? clamp01(progress) : 0;
          const wordColor =
            readBoost > 0.9
              ? color
              : readBoost > 0.01
              ? `color-mix(in srgb, ${color} ${(60 + 40 * readBoost).toFixed(0)}%, ${textAlpha(
                  accent,
                  1,
                )})`
              : color;

          return (
            <span
              key={`${index}-${word}`}
              style={{display: 'inline-block', overflow: 'hidden'}}
            >
              <span
                style={{
                  display: 'inline-block',
                  color: wordColor,
                  textShadow:
                    readBoost > 0.01 && readBoost < 0.99
                      ? `0 0 ${(14 * (1 - readBoost)).toFixed(1)}px ${textAlpha(
                          accent,
                          0.45 * (1 - readBoost),
                        )}`
                      : 'none',
                  transform: `translate3d(0, ${offset.y.toFixed(2)}px, 0)`,
                  willChange: 'transform',
                }}
              >
                {word}
              </span>
            </span>
          );
        })}
      </div>
      {barOpacity > 0 ? (
        <span
          aria-hidden
          style={{
            position: 'relative',
            display: 'block',
            height: 2,
            borderRadius: 1,
            background: textAlpha(accent, 0.16),
            overflow: 'hidden',
          }}
        >
          <span
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              bottom: 0,
              width: `${(lineProgress * 100).toFixed(2)}%`,
              background: `linear-gradient(90deg, ${fadeToZero(accent)} 0%, ${textAlpha(
                accent,
                0.9,
              )} 72%, ${textAlpha(accent, 0.55)} 100%)`,
              borderRadius: 1,
            }}
          />
        </span>
      ) : null}
    </div>
  );
};
