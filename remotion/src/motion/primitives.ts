import {Easing, interpolate, spring} from 'remotion';
import type {SpringConfig} from 'remotion';

/**
 * 共享电影动效内核 —— 物理动力学曲线基座。
 *
 * 本模块只提供「纯函数 + 常量配置」，不依赖 React 运行时，
 * 因此 VibeMotion（director/）与 Project IP（project/）两侧都能直接复用，
 * 也便于离线单测（不需要 Remotion 渲染环境）。
 *
 * 三档弹簧预设的语义分工：
 * - SPRING_SNAPPY  —— 紧、快、几乎不过冲：用于 UI 弹入、文本逐字、图标对齐；
 * - SPRING_CINEMA  —— 阻尼大、收尾长：用于镜头主视觉的缓慢落位（电影感）；
 * - SPRING_BOUNCE  —— 低阻尼明显回弹：用于强调性数字/徽章的一次性「弹到位」。
 *
 * 所有预设都基于 Remotion `spring()`，因此天然逐帧确定，
 * 同一 frame 的渲染结果在 SSR 与浏览器端完全一致（可复现渲染）。
 */

/** Remotion 弹簧配置的类型别名（方便调用方显式标注自定义预设）。 */
export type MotionSpringConfig = Partial<SpringConfig> & {
  damping: number;
  stiffness: number;
};

/**
 * 三档统一物理弹簧预设。
 * 数值按「过冲幅度/收尾时长」三档拉开差异，避免各场景各写一套 spring config
 * 导致动效手感不统一。
 */
export const SPRING_SNAPPY: MotionSpringConfig = {
  damping: 22,
  stiffness: 240,
  mass: 0.7,
};

export const SPRING_CINEMA: MotionSpringConfig = {
  damping: 26,
  stiffness: 90,
  mass: 1.1,
};

export const SPRING_BOUNCE: MotionSpringConfig = {
  damping: 11,
  stiffness: 200,
  mass: 0.9,
};

/** 预设名 → 配置表（用于按名字批量取用，避免散落魔法数字）。 */
export const SPRING_PRESETS = {
  snappy: SPRING_SNAPPY,
  cinema: SPRING_CINEMA,
  bounce: SPRING_BOUNCE,
} as const;

export type SpringPresetName = keyof typeof SPRING_PRESETS;

/** 三档弹簧的默认 fps：调用方未传 fps 时兜底 30（与本仓库 timeline 默认帧率一致）。 */
export const DEFAULT_MOTION_FPS = 30;

/**
 * easeSpring —— 把 Remotion 弹簧封装成「带延迟 + 可选时长截断」的纯函数。
 *
 * @param frame  当前局部帧（通常是 useCurrentFrame() 或 frame - sequenceStart）
 * @param fps    帧率
 * @param config 弹簧配置（默认 SPRING_SNAPPY）
 * @param delay  起始延迟帧，负值等价于提前启动
 * @param durationInFrames 可选：在该帧数内把弹簧收尾拉平（长镜头里防止尾巴过长）
 * @returns 0 → 1 的归一化动力学进度
 */
export const easeSpring = (
  frame: number,
  fps: number = DEFAULT_MOTION_FPS,
  config: MotionSpringConfig = SPRING_SNAPPY,
  delay = 0,
  durationInFrames?: number,
): number => {
  const safeFps = Number.isFinite(fps) && fps > 0 ? fps : DEFAULT_MOTION_FPS;
  const localFrame = Number.isFinite(frame) ? frame - delay : 0;
  // Remotion spring 在负帧返回 0（弹簧尚未启动），无需额外钳制。
  const value = spring({
    frame: localFrame,
    fps: safeFps,
    config,
    durationInFrames: durationInFrames && durationInFrames > 0 ? durationInFrames : undefined,
  });
  return Number.isFinite(value) ? value : 0;
};

/** 三档预设的语法糖：直接用语义名调用 easeSpring。 */
export const snappySpring = (
  frame: number,
  fps: number = DEFAULT_MOTION_FPS,
  delay = 0,
  durationInFrames?: number,
): number => easeSpring(frame, fps, SPRING_SNAPPY, delay, durationInFrames);

export const cinemaSpring = (
  frame: number,
  fps: number = DEFAULT_MOTION_FPS,
  delay = 0,
  durationInFrames?: number,
): number => easeSpring(frame, fps, SPRING_CINEMA, delay, durationInFrames);

export const bounceSpring = (
  frame: number,
  fps: number = DEFAULT_MOTION_FPS,
  delay = 0,
  durationInFrames?: number,
): number => easeSpring(frame, fps, SPRING_BOUNCE, delay, durationInFrames);

/** 缓动曲线集合：统一非线性曲线，替代 `opacity` 线性淡入淡出。 */
export const EASING = {
  /** 标准电影加速：起步缓、中段快、收尾稳（镜头推进） */
  cinema: Easing.bezier(0.3, 0.0, 0.16, 1),
  /** 快出慢停：适合元素位移落位 */
  outExpo: Easing.bezier(0.16, 1, 0.3, 1),
  /** 轻微预抖再冲出：适合强调性位移 */
  inOutQuint: Easing.bezier(0.83, 0, 0.17, 1),
} as const;

export type EasingName = keyof typeof EASING;

/**
 * staggerDelay —— 错峰延迟计算。
 *
 * 第 index 个元素比第 0 个晚 `index * stepFrames` 帧启动。
 * 超过 maxDelay 时被截断，防止 20+ 项列表尾部延迟失控。
 *
 * @param index      元素序号（0 基，非法值按 0 处理）
 * @param stepFrames 每项错峰帧数（默认 3 帧 ≈ 30fps 下 0.1 秒）
 * @param maxDelay   错峰上限（默认 36 帧）
 */
export const staggerDelay = (index: number, stepFrames = 3, maxDelay = 36): number => {
  const safeIndex = Number.isFinite(index) && index > 0 ? Math.floor(index) : 0;
  const safeStep = Number.isFinite(stepFrames) && stepFrames > 0 ? stepFrames : 0;
  const safeMax = Number.isFinite(maxDelay) && maxDelay > 0 ? maxDelay : 0;
  return Math.min(safeIndex * safeStep, safeMax);
};

/** clamp01 —— 把任意数值钳到 [0,1]，非数值按 0 处理（渲染路径防 NaN 扩散）。 */
export const clamp01 = (value: number): number => {
  if (!Number.isFinite(value)) {
    return 0;
  }
  return value < 0 ? 0 : value > 1 ? 1 : value;
};

/**
 * beatImpulse —— 克制的节拍衰减脉冲。
 *
 * 语义：从「最近一次拍点」起按指数衰减到 0；拍点为 1，decayFrames 帧后约 0.37，
 * 2×decayFrames 后约 0.13——保证节奏存在感但绝不做逐拍跳变抽搐。
 *
 * 与 `director/rhythm.ts::getBeatState().beatPulse` 同一衰减数学（exp(-d/decay)），
 * 区别是本函数为无状态纯函数，只接受帧与显式拍点数组。
 *
 * @param frame            当前帧（局部或全局，与 beatFrames 同坐标系）
 * @param beatFrames       拍点帧数组；空值退化为等间隔 `beatPeriodFrames`
 * @param decayFrames      指数衰减时间常数（默认 4.2，与 rhythm.ts 对齐）
 * @param beatPeriodFrames 无拍点数组时的等间隔节拍周期（默认 16 帧 ≈ 110BPM@30fps）
 * @returns [0, 1] 区间的脉冲强度，非拍点帧恒大于 0（渐隐而非硬切）
 */
export const beatImpulse = (
  frame: number,
  beatFrames?: readonly number[] | null,
  decayFrames = 4.2,
  beatPeriodFrames = 16,
): number => {
  const safeFrame = Number.isFinite(frame) ? frame : 0;
  const safeDecay = Number.isFinite(decayFrames) && decayFrames > 0 ? decayFrames : 4.2;
  const safePeriod =
    Number.isFinite(beatPeriodFrames) && beatPeriodFrames > 0 ? beatPeriodFrames : 16;

  let lastBeat: number;

  if (beatFrames && beatFrames.length > 0) {
    // 找 <= frame 的最后一个拍点；若首拍还没到，用首拍做「未来拍点」的负帧距衰减（钳 0 帧距）。
    let found = Number.NEGATIVE_INFINITY;
    for (let i = 0; i < beatFrames.length; i++) {
      const beat = beatFrames[i];
      if (Number.isFinite(beat) && beat <= safeFrame && beat > found) {
        found = beat;
      }
    }
    if (found === Number.NEGATIVE_INFINITY) {
      const firstBeat = beatFrames.find((beat) => Number.isFinite(beat));
      lastBeat = firstBeat === undefined ? 0 : Math.min(firstBeat, safeFrame);
    } else {
      lastBeat = found;
    }
  } else {
    // 无拍点数据：等间隔节拍兜底，保证节奏层依然有脉动。
    lastBeat = Math.floor(safeFrame / safePeriod) * safePeriod;
  }

  const distance = Math.max(0, safeFrame - lastBeat);
  return clamp01(Math.exp(-distance / safeDecay));
};

/**
 * popScale —— 归一化进度 → 缩放插值（弹簧 + 非线性曲线）。
 * 用于把「弹簧进度」直接变成可用的 scale（从 from 到 to），
 * 集中收口避免各场景重复写 interpolate。
 */
export const popScale = (
  progress: number,
  from = 0.82,
  to = 1,
  easing: EasingName = 'outExpo',
): number =>
  interpolate(clamp01(progress), [0, 1], [from, to], {
    easing: EASING[easing],
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/**
 * slideOffset —— 归一化进度 → 位移插值（带非线性缓动）。
 * @param progress 0→1
 * @param distance 起始位移像素（正数：从右/下方滑入）
 */
export const slideOffset = (
  progress: number,
  distance = 40,
  easing: EasingName = 'cinema',
): number =>
  interpolate(clamp01(progress), [0, 1], [distance, 0], {
    easing: EASING[easing],
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/**
 * sanitizeSvgId —— 清洗 React useId() 等字符串，确保 SVG filter/gradient id
 * 仅含安全字符 [a-zA-Z0-9_-] 且以字母开头，避免 React 18 冒号 `:r0:` 或
 * React 19 `«»` 在 SVG `url(#...)` 引用中解析失效。
 */
export const sanitizeSvgId = (rawId: string, prefix = 'vm-svg'): string => {
  const safePrefix = (prefix || 'vm-svg').replace(/[^a-zA-Z0-9_-]/g, '') || 'vm-svg';
  const normalizedPrefix = /^[a-zA-Z]/.test(safePrefix) ? safePrefix : `id-${safePrefix}`;
  const cleaned = String(rawId ?? '').replace(/[^a-zA-Z0-9_-]/g, '');
  return cleaned ? `${normalizedPrefix}-${cleaned}` : `${normalizedPrefix}-0`;
};
