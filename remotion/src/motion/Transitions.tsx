import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {DEFAULT_MOTION_FPS, EASING, clamp01} from './primitives';

/**
 * 共享电影动效内核 —— 电影级切镜转场（Transitions）。
 *
 * 设计原则（反「线性 opacity 淡入淡出」硬红线）：
 * 1. 每套转场都由「几何形变 / 遮罩位移 / 光带扫掠 / 双向错位」驱动，绝不只做透明度变化；
 *    透明度在这里仅作为几何动作的伴随量（例如光带扫过时的曝光补偿），而非唯一动效。
 * 2. 全部使用 `./primitives` 的非线性缓动曲线（EASING.cinema / outExpo / inOutQuint），
 *    保证起势缓、中段快、收尾稳的电影节奏，而非匀速线性过渡。
 * 3. 转场是「纯函数驱动器 + 无状态呈现层」：`transitionState()` 等纯函数把
 *    (当前帧, 进场区间, 退场区间) 映射为基础几何量，便于离线单测；
 *    组件只负责把这些几何量写成内联样式。
 * 4. 相邻镜头严禁重复构图原型 —— 四套转场在构图上分别对应
 *    「硬遮罩横向擦除 / 中心对穿推进 / 斜向光带扫掠 / 上下双轨错位对滑」，
 *    视觉指纹完全不同，可放心用在连续镜头切分上。
 */

/* -------------------------------------------------------------------------- */
/* 基础工具                                                                    */
/* -------------------------------------------------------------------------- */

/** 十六进制色 → rgba 字符串（解析失败时退回白色，避免渲染路径产出非法颜色）。 */
const HEX_PATTERN = /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;

export const withAlpha = (color: string, alpha: number): string => {
  const safeAlpha = clamp01(alpha);
  const raw = (color || '').trim();
  if (!HEX_PATTERN.test(raw)) {
    return `rgba(255, 255, 255, ${safeAlpha.toFixed(3)})`;
  }
  const hex = raw.length === 4 ? `#${raw[1]}${raw[1]}${raw[2]}${raw[2]}${raw[3]}${raw[3]}` : raw;
  const r = Number.parseInt(hex.slice(1, 3), 16);
  const g = Number.parseInt(hex.slice(3, 5), 16);
  const b = Number.parseInt(hex.slice(5, 7), 16);
  return `rgba(${r}, ${g}, ${b}, ${safeAlpha.toFixed(3)})`;
};

/**
 * 同色系、透明度归零的渐变收尾色。
 *
 * 镜面高光/渐变的两端衰减必须「同色系 + alpha 归零」，否则把含 alpha 的 rgba 串
 * 再喂给插值逻辑会混入异色相，产生脏边（见仓库避坑铁律）。
 */
export const fadeToTransparent = (color: string): string => withAlpha(color, 0);

/** 电影级缓动区间映射：把归一化进度走一遍非线性曲线（默认 EASING.cinema）。 */
export const easedProgress = (
  progress: number,
  easing: 'cinema' | 'outExpo' | 'inOutQuint' = 'cinema',
): number =>
  interpolate(clamp01(progress), [0, 1], [0, 1], {
    easing: EASING[easing],
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/**
 * fractionOf —— 把帧区间换算成 [0,1] 进度。
 *
 * @param frame 当前帧（与 start/end 同坐标系）
 * @param start 起始帧
 * @param end   结束帧（需要 > start，否则视为已完成 1）
 */
export const fractionOf = (frame: number, start: number, end: number): number => {
  const safeFrame = Number.isFinite(frame) ? frame : 0;
  const safeStart = Number.isFinite(start) ? start : 0;
  const safeEnd = Number.isFinite(end) ? end : safeStart;
  if (safeEnd <= safeStart) {
    return safeFrame >= safeEnd ? 1 : 0;
  }
  return clamp01((safeFrame - safeStart) / (safeEnd - safeStart));
};

/* -------------------------------------------------------------------------- */
/* 转场枚举与状态模型                                                          */
/* -------------------------------------------------------------------------- */

/** 转场类型枚举 —— CinemaTransitionWrapper 按此分发到四套电影转场。 */
export type TransitionKind =
  | 'mask-wipe'
  | 'zoom-through'
  | 'light-sweep'
  | 'cross-slide';

export const TRANSITION_KINDS: readonly TransitionKind[] = [
  'mask-wipe',
  'zoom-through',
  'light-sweep',
  'cross-slide',
] as const;

/**
 * 转场状态：进场（in）与退场（out）两条独立区间驱动。
 *
 * - `inProgress`  ：0 → 1，镜头开始显现/被推入的进度；
 * - `outProgress` ：0 → 1，镜头结束前被推出/遮蔽的进度；
 * - `phase`       ：语义化的当前阶段，便于外部做音效/字幕时序对齐。
 */
export type TransitionPhase = 'in' | 'hold' | 'out';

export type TransitionState = {
  inProgress: number;
  outProgress: number;
  phase: TransitionPhase;
};

export type TransitionWindow = {
  /** 进场持续帧数（从镜头第 0 帧起算）。<= 0 表示不做进场。 */
  inFrames?: number;
  /** 退场持续帧数（从镜头末尾往前算）。<= 0 表示不做退场。 */
  outFrames?: number;
  /** 当前帧（局部帧；未传时组件内部用 useCurrentFrame()）。 */
  frame?: number;
  /** 镜头总帧数（未传时组件内部用 useVideoConfig().durationInFrames）。 */
  durationInFrames?: number;
};

/**
 * resolveTransitionState —— 把「帧 + 窗口」折算成转场状态（纯函数，可离线单测）。
 *
 * 关键约束：
 * - 进出场区间若重叠（短镜头），两者按各自进度同时生效，不互相吞掉；
 * - 帧无法确定（NaN）时一律退化为 hold，保证渲染不出现 NaN 样式。
 */
export const resolveTransitionState = (
  frame: number,
  durationInFrames: number,
  inFrames = 0,
  outFrames = 0,
): TransitionState => {
  const total = Number.isFinite(durationInFrames) && durationInFrames > 0 ? durationInFrames : 0;
  const safeFrame = Number.isFinite(frame) ? frame : 0;
  const safeIn = Number.isFinite(inFrames) && inFrames > 0 ? inFrames : 0;
  const safeOut = Number.isFinite(outFrames) && outFrames > 0 ? outFrames : 0;

  const inProgress = safeIn > 0 ? fractionOf(safeFrame, 0, safeIn) : 1;
  const outProgress =
    safeOut > 0 && total > 0 ? fractionOf(safeFrame, total - safeOut, total) : 0;

  const phase: TransitionPhase =
    inProgress < 1 ? 'in' : outProgress > 0 ? 'out' : 'hold';

  return {inProgress, outProgress, phase};
};

/* -------------------------------------------------------------------------- */
/* 1. MaskWipeTransition —— 硬遮罩擦除（横向刀切 + 硬边走带）                   */
/* -------------------------------------------------------------------------- */

export type MaskWipeDirection = 'ltr' | 'rtl' | 'ttb' | 'btt';

export type MaskWipeTransitionProps = {
  /** 镜头内容 */
  children?: React.ReactNode;
  /** 进场/退场帧区间 */
  inFrames?: number;
  outFrames?: number;
  /** 擦除方向（ltr：从左往右揭示） */
  direction?: MaskWipeDirection;
  /** 刀口高光颜色（默认主题主色） */
  accent?: string;
  /** 刀口高光宽度（像素） */
  edgeWidth?: number;
  /** 遮罩收束到 0 后是否保留占位（通常 true） */
  className?: string;
  style?: React.CSSProperties;
  /** 显式覆盖帧（用于离线静帧检查）；不传则读 useCurrentFrame() */
  frame?: number;
  durationInFrames?: number;
};

const axisVector = (direction: MaskWipeDirection): {x: number; y: number} => {
  switch (direction) {
    case 'rtl':
      return {x: -1, y: 0};
    case 'ttb':
      return {x: 0, y: 1};
    case 'btt':
      return {x: 0, y: -1};
    case 'ltr':
    default:
      return {x: 1, y: 0};
  }
};

/**
 * maskWipeGeometry —— 擦除几何量（纯函数）。
 *
 * 用 CSS `clip-path: inset(...)` 做硬边遮罩：这是「几何遮挡」而不是透明度渐变，
 * 边缘附带一条同色系高光带（从 accent 到 alpha 0 收尾）强化刀口感。
 */
export type MaskWipeGeometry = {
  /** clip-path inset 四边百分比 [top, right, bottom, left] */
  inset: {top: number; right: number; bottom: number; left: number};
  /** 高光边的中心位置（百分比，沿擦除轴） */
  edgePosition: number;
  /** 硬边方向：0 表示垂直刀口，90 表示水平刀口 */
  edgeAngle: number;
  /** 当前阶段可见性（几何收束完毕后为 false） */
  visible: boolean;
};

export const maskWipeGeometry = (
  inProgress: number,
  outProgress: number,
  direction: MaskWipeDirection = 'ltr',
): MaskWipeGeometry => {
  // 进场：遮罩从「全遮」收到「全露」；退场：再反向张开。
  const revealIn = easedProgress(inProgress, 'cinema');
  const concealOut = easedProgress(outProgress, 'inOutQuint');
  const openAmount = clamp01(revealIn - concealOut);

  const horizontal = direction === 'ltr' || direction === 'rtl';
  const hiddenPercent = (1 - openAmount) * 100;
  const vec = axisVector(direction);

  // 从未展开的一侧开始「收回」遮罩：值越大表示该边被遮住的百分比越大。
  // 只沿擦除轴张开，垂直于擦除轴的两边恒为 0（不裁切）。
  const top = vec.y < 0 ? hiddenPercent : 0;
  const bottom = vec.y > 0 ? hiddenPercent : 0;
  const left = vec.x < 0 ? hiddenPercent : 0;
  const right = vec.x > 0 ? hiddenPercent : 0;

  // 硬边位置：从 0%（起点侧）推进到 100%（终点侧）。
  const edgePosition = openAmount * 100;

  return {
    inset: {top, right, bottom, left},
    edgePosition,
    edgeAngle: horizontal ? 90 : 0,
    visible: openAmount < 0.999,
  };
};

export const MaskWipeTransition: React.FC<MaskWipeTransitionProps> = ({
  children,
  inFrames = 12,
  outFrames = 10,
  direction = 'ltr',
  accent = '#F5C46B',
  edgeWidth = 4,
  className,
  style,
  frame,
  durationInFrames,
}) => {
  const currentFrame = useCurrentFrame();
  const videoConfig = useVideoConfig();
  const f = frame ?? currentFrame;
  const total = durationInFrames ?? videoConfig?.durationInFrames ?? DEFAULT_MOTION_FPS;

  const state = resolveTransitionState(f, total, inFrames, outFrames);
  const geo = maskWipeGeometry(state.inProgress, state.outProgress, direction);
  const {top, right, bottom, left} = geo.inset;

  const horizontal = direction === 'ltr' || direction === 'rtl';
  const edgeStyle: React.CSSProperties = horizontal
    ? {
        top: 0,
        bottom: 0,
        left: `${geo.edgePosition}%`,
        width: edgeWidth,
        transform: 'translateX(-50%)',
        background: `linear-gradient(180deg, ${fadeToTransparent(
          accent,
        )} 0%, ${withAlpha(accent, 0.92)} 50%, ${fadeToTransparent(accent)} 100%)`,
      }
    : {
        left: 0,
        right: 0,
        top: `${geo.edgePosition}%`,
        height: edgeWidth,
        transform: 'translateY(-50%)',
        background: `linear-gradient(90deg, ${fadeToTransparent(
          accent,
        )} 0%, ${withAlpha(accent, 0.92)} 50%, ${fadeToTransparent(accent)} 100%)`,
      };

  return (
    <div
      className={className}
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: 0,
          clipPath: `inset(${top}% ${right}% ${bottom}% ${left}%)`,
          WebkitClipPath: `inset(${top}% ${right}% ${bottom}% ${left}%)`,
          willChange: 'clip-path',
        }}
      >
        {children}
      </div>
      {geo.visible ? (
        <span
          aria-hidden
          style={{
            position: 'absolute',
            pointerEvents: 'none',
            ...edgeStyle,
          }}
        />
      ) : null}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 2. ZoomThroughTransition —— 中心对穿推进（穿透式镜头）                       */
/* -------------------------------------------------------------------------- */

export type ZoomThroughTransitionProps = {
  children?: React.ReactNode;
  inFrames?: number;
  outFrames?: number;
  /** 进场起始缩放（<1 表示从远处推近） */
  inFromScale?: number;
  /** 退场结束缩放（>1 表示穿过镜头继续放大） */
  outToScale?: number;
  /** 缩放中心 */
  originX?: string;
  originY?: string;
  /** 中心聚焦光斑颜色 */
  accent?: string;
  className?: string;
  style?: React.CSSProperties;
  frame?: number;
  durationInFrames?: number;
};

export type ZoomThroughGeometry = {
  scale: number;
  /** 径向曝光补偿（0 → 1），模拟穿过镜头时中心过曝 */
  bloom: number;
  originX: string;
  originY: string;
  visible: boolean;
};

/**
 * zoomThroughGeometry —— 对穿推进几何量（纯函数）。
 *
 * 进场时 scale 从 inFromScale 推到 1（并伴随轻微过冲到 1.02 后回落），
 * 退场时从 1 推到 outToScale（>1，镜头穿出画面）。
 * bloom 是中心径向曝光，只在过渡帧出现，是「光」而不是纯透明度。
 */
export const zoomThroughGeometry = (
  inProgress: number,
  outProgress: number,
  inFromScale = 0.78,
  outToScale = 1.36,
  originX = '50%',
  originY = '50%',
): ZoomThroughGeometry => {
  const enter = easedProgress(inProgress, 'outExpo');
  const exit = easedProgress(outProgress, 'inOutQuint');

  // 进场：inFromScale → 1；退场：1 → outToScale。两条曲线相乘式叠加。
  const enterScale = inFromScale + (1 - inFromScale) * enter;
  const exitScale = 1 + (outToScale - 1) * exit;
  const scale = enterScale * exitScale;

  // 曝光在「进场中段」与「退场前段」各出现一次峰值。
  const enterBloom = Math.sin(Math.PI * clamp01(inProgress)) * 0.55;
  const exitBloom = Math.sin(Math.PI * clamp01(outProgress)) * 0.85;
  const bloom = clamp01(enterBloom + exitBloom);

  return {
    scale,
    bloom,
    originX,
    originY,
    visible: bloom > 0.001,
  };
};

export const ZoomThroughTransition: React.FC<ZoomThroughTransitionProps> = ({
  children,
  inFrames = 14,
  outFrames = 12,
  inFromScale = 0.78,
  outToScale = 1.36,
  originX = '50%',
  originY = '50%',
  accent = '#F5C46B',
  className,
  style,
  frame,
  durationInFrames,
}) => {
  const currentFrame = useCurrentFrame();
  const videoConfig = useVideoConfig();
  const f = frame ?? currentFrame;
  const total = durationInFrames ?? videoConfig?.durationInFrames ?? DEFAULT_MOTION_FPS;

  const state = resolveTransitionState(f, total, inFrames, outFrames);
  const geo = zoomThroughGeometry(
    state.inProgress,
    state.outProgress,
    inFromScale,
    outToScale,
    originX,
    originY,
  );

  // 伴随量：中心过曝越强，画面略微提亮（不是 opacity 淡入，而是曝光与缩放）。
  const brightness = 1 + geo.bloom * 0.18;

  return (
    <div
      className={className}
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: 0,
          transform: `scale(${geo.scale.toFixed(4)})`,
          transformOrigin: `${geo.originX} ${geo.originY}`,
          filter: `brightness(${brightness.toFixed(3)})`,
          willChange: 'transform',
        }}
      >
        {children}
      </div>
      {geo.visible ? (
        <span
          aria-hidden
          style={{
            position: 'absolute',
            inset: 0,
            pointerEvents: 'none',
            background: `radial-gradient(circle at ${geo.originX} ${geo.originY}, ${withAlpha(
              accent,
              0.42 * geo.bloom,
            )} 0%, ${withAlpha(accent, 0.14 * geo.bloom)} 34%, ${fadeToTransparent(
              accent,
            )} 68%)`,
            mixBlendMode: 'screen',
          }}
        />
      ) : null}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 3. LightSweepTransition —— 斜向光带扫掠                                      */
/* -------------------------------------------------------------------------- */

export type LightSweepTransitionProps = {
  children?: React.ReactNode;
  inFrames?: number;
  outFrames?: number;
  /** 光带倾斜角度（度），负值为右上到左下 */
  angle?: number;
  /** 光带宽度（占画面宽度百分比） */
  bandWidth?: number;
  /** 光带主色 */
  accent?: string;
  className?: string;
  style?: React.CSSProperties;
  frame?: number;
  durationInFrames?: number;
};

export type LightSweepGeometry = {
  /** 光带中心位置（百分比，沿扫掠轴） */
  bandPosition: number;
  /** 光带不透明度（峰值在扫掠中段） */
  intensity: number;
  /** 画面被光带「染亮」的比例，用于露出下层内容的遮罩驱动 */
  revealClip: number;
  visible: boolean;
};

/**
 * lightSweepGeometry —— 斜向光带扫掠几何量（纯函数）。
 *
 * 与 MaskWipe 的区别：MaskWipe 是硬边刀切（clip-path 二值），
 * LightSweep 是「柔和光带先扫过、画面被光染色后随之显影」（多层渐变 + 位移），
 * 视觉指纹是斜向的、带柔边的，不会看成一家人。
 */
export const lightSweepGeometry = (
  inProgress: number,
  outProgress: number,
  bandWidth = 34,
): LightSweepGeometry => {
  const enter = easedProgress(inProgress, 'cinema');
  const exit = easedProgress(outProgress, 'inOutQuint');

  // 进场：光带从 -bandWidth 扫到 100+bandWidth。
  const sweepSpan = 100 + bandWidth * 2;
  const enterPosition = -bandWidth + sweepSpan * enter;

  // 退场：从「当前（进场）端点」沿同一路径反向扫回起点，形成连续折返扫掠。
  // 关键是不能像 `exit > 0 ? -bandWidth + span * exit : enterPosition` 那样
  // 在退场首帧把光带从 enterPosition 一步瞬移回 -bandWidth（可见的硬跳帧）；
  // 这里按 exit 从 0 → 1 内插，退场首帧位置≈enterPosition，与 hold 段无缝衔接。
  const bandPosition =
    exit > 0 ? enterPosition - (enterPosition + bandWidth) * exit : enterPosition;

  const enterIntensity = Math.sin(Math.PI * clamp01(inProgress));
  const exitIntensity = Math.sin(Math.PI * clamp01(outProgress));
  const intensity = clamp01(Math.max(enterIntensity, exitIntensity));

  // 显影进度：光带扫过 55% 之后画面基本完全露出。
  // 进场与退场都由 0 单调推进到 1（退场阶段不能写成 1 - exit 的反向回缩），
  // 否则 contentScale / contentShift 会在镜头退场时把画面反向
  // 「缩回 / 位移 26px」，与显影语义完全相反。
  const revealClip = clamp01(Math.max(enter * 1.35, exit * 1.35));

  return {
    bandPosition,
    intensity,
    revealClip,
    visible: intensity > 0.001,
  };
};

export const LightSweepTransition: React.FC<LightSweepTransitionProps> = ({
  children,
  inFrames = 16,
  outFrames = 12,
  angle = -18,
  bandWidth = 34,
  accent = '#F5C46B',
  className,
  style,
  frame,
  durationInFrames,
}) => {
  const currentFrame = useCurrentFrame();
  const videoConfig = useVideoConfig();
  const f = frame ?? currentFrame;
  const total = durationInFrames ?? videoConfig?.durationInFrames ?? DEFAULT_MOTION_FPS;

  const state = resolveTransitionState(f, total, inFrames, outFrames);
  const geo = lightSweepGeometry(state.inProgress, state.outProgress, bandWidth);

  // 内容随光带推进做一次压缩式显现（几何，而非单纯透明度）。
  const contentScale = 1.06 - 0.06 * geo.revealClip;
  const contentShift = (1 - geo.revealClip) * 26;

  return (
    <div
      className={className}
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: 0,
          transform: `scale(${contentScale.toFixed(4)}) translateX(${contentShift.toFixed(2)}px)`,
          willChange: 'transform',
        }}
      >
        {children}
      </div>
      {geo.visible ? (
        <span
          aria-hidden
          style={{
            position: 'absolute',
            left: `calc(${geo.bandPosition.toFixed(2)}% - ${bandWidth / 2}%)`,
            top: '-25%',
            bottom: '-25%',
            width: `${bandWidth}%`,
            pointerEvents: 'none',
            transform: `rotate(${angle}deg)`,
            transformOrigin: 'center',
            background: `linear-gradient(90deg, ${fadeToTransparent(
              accent,
            )} 0%, ${withAlpha(accent, 0.34 * geo.intensity)} 38%, ${withAlpha(
              accent,
              0.78 * geo.intensity,
            )} 50%, ${withAlpha(accent, 0.34 * geo.intensity)} 62%, ${fadeToTransparent(
              accent,
            )} 100%)`,
            mixBlendMode: 'screen',
            filter: 'blur(1.5px)',
          }}
        />
      ) : null}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 4. CrossSlideTransition —— 上下双轨错位对滑                                  */
/* -------------------------------------------------------------------------- */

export type CrossSlideTransitionProps = {
  children?: React.ReactNode;
  inFrames?: number;
  outFrames?: number;
  /** 进场位移距离（像素，双向错位量） */
  distance?: number;
  /** 轴向：y 上下错位对滑 / x 左右错位对滑 */
  axis?: 'x' | 'y';
  className?: string;
  style?: React.CSSProperties;
  frame?: number;
  durationInFrames?: number;
};

export type CrossSlideGeometry = {
  /** 主轨位移（像素） */
  primaryOffset: number;
  /** 副轨（切割条）位移，方向相反 */
  secondaryOffset: number;
  /** 切割带厚度（百分比） */
  seamThickness: number;
  visible: boolean;
};

/**
 * crossSlideGeometry —— 双轨错位对滑几何量（纯函数）。
 *
 * 特点：画面被横向（或纵向）切成两条轨道，进场时两条轨反方向错位滑入，
 * 退场时再反向对滑退出。因为两条轨的方向相反，
 * 中途会出现明显的「撕开」错位感—— 与单条整体位移的 CrossSlide 完全不同。
 */
export const crossSlideGeometry = (
  inProgress: number,
  outProgress: number,
  distance = 120,
): CrossSlideGeometry => {
  const enter = easedProgress(inProgress, 'outExpo');
  const exit = easedProgress(outProgress, 'inOutQuint');

  const inRemain = 1 - enter;
  const outAdvance = exit;

  // 统一的有符号驱动量：进场由 +1 → 0，退场由 0 → -1（重叠短镜头亦连续过零）。
  // 主轨与副轨都由同一个 signedDrive 线性映射，保证任意时刻过零点连续、无符号跳变，
  // 且在切割带 seamThickness 归零（inRemain=outAdvance=0）时两条轨位移同步收敛到 0。
  const signedDrive = inRemain - outAdvance;
  const primaryOffset = signedDrive * distance;
  const secondaryOffset = -signedDrive * distance * 0.72;

  const seamThickness = clamp01(Math.max(inRemain, outAdvance)) * 100;

  return {
    primaryOffset,
    secondaryOffset,
    seamThickness,
    visible: seamThickness > 0.5,
  };
};

export const CrossSlideTransition: React.FC<CrossSlideTransitionProps> = ({
  children,
  inFrames = 14,
  outFrames = 12,
  distance = 120,
  axis = 'y',
  className,
  style,
  frame,
  durationInFrames,
}) => {
  const currentFrame = useCurrentFrame();
  const videoConfig = useVideoConfig();
  const f = frame ?? currentFrame;
  const total = durationInFrames ?? videoConfig?.durationInFrames ?? DEFAULT_MOTION_FPS;

  const state = resolveTransitionState(f, total, inFrames, outFrames);
  const geo = crossSlideGeometry(state.inProgress, state.outProgress, distance);

  const horizontal = axis === 'y';
  const primaryTransform = horizontal
    ? `translateY(${geo.primaryOffset.toFixed(2)}px)`
    : `translateX(${geo.primaryOffset.toFixed(2)}px)`;
  const secondaryTransform = horizontal
    ? `translateY(${geo.secondaryOffset.toFixed(2)}px)`
    : `translateX(${geo.secondaryOffset.toFixed(2)}px)`;

  // 切割带厚度：用于把画面按比例切成两条轨道。
  const seam = geo.seamThickness * 0.5;

  return (
    <div
      className={className}
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: 0,
          clipPath: horizontal
            ? `inset(0% 0% ${seam.toFixed(3)}% 0%)`
            : `inset(0% ${seam.toFixed(3)}% 0% 0%)`,
          WebkitClipPath: horizontal
            ? `inset(0% 0% ${seam.toFixed(3)}% 0%)`
            : `inset(0% ${seam.toFixed(3)}% 0% 0%)`,
          transform: primaryTransform,
          willChange: 'transform',
        }}
      >
        {children}
      </div>
      {geo.visible ? (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            clipPath: horizontal
              ? `inset(${(100 - seam).toFixed(3)}% 0% 0% 0%)`
              : `inset(0% 0% 0% ${(100 - seam).toFixed(3)}%)`,
            WebkitClipPath: horizontal
              ? `inset(${(100 - seam).toFixed(3)}% 0% 0% 0%)`
              : `inset(0% 0% 0% ${(100 - seam).toFixed(3)}%)`,
            transform: secondaryTransform,
            opacity: 0.82,
            willChange: 'transform',
          }}
        >
          {children}
        </div>
      ) : null}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 5. CinemaTransitionWrapper —— 按 transitionIn 枚举分发                      */
/* -------------------------------------------------------------------------- */

/** 兼容 Python/JSON 契约中常见的下划线写法（mask_wipe）与连字符写法（mask-wipe）。 */
export const normalizeTransitionKind = (value: unknown): TransitionKind | null => {
  if (typeof value !== 'string') {
    return null;
  }
  const canonical = value.trim().toLowerCase().replace(/_/g, '-') as TransitionKind;
  return (TRANSITION_KINDS as readonly string[]).includes(canonical) ? canonical : null;
};

export type CinemaTransitionWrapperProps = {
  children?: React.ReactNode;
  /** 进场转场类型（支持 mask-wipe 与 mask_wipe 两种拼写；未提供则不套转场） */
  transitionIn?: TransitionKind | string;
  /** 进场持续帧数 */
  inFrames?: number;
  /** 退场持续帧数（0 表示不做出场转场） */
  outFrames?: number;
  /** 主色（刀口/光带/曝光） */
  accent?: string;
  /** 擦除方向（仅 mask-wipe 生效） */
  wipeDirection?: MaskWipeDirection;
  /** 位移量（仅 cross-slide 生效） */
  slideDistance?: number;
  /** 双轨轴向（仅 cross-slide 生效） */
  slideAxis?: 'x' | 'y';
  className?: string;
  style?: React.CSSProperties;
  frame?: number;
  durationInFrames?: number;
};

/** 转场类型 → 中文语义说明（供日志 / 调试面板 / 测试断言使用）。 */
export const TRANSITION_KIND_LABELS: Record<TransitionKind, string> = {
  'mask-wipe': '硬遮罩横向擦除',
  'zoom-through': '中心对穿推进',
  'light-sweep': '斜向光带扫掠',
  'cross-slide': '双轨错位对滑',
};

/** 是否是可用的转场类型（防御外部来的字符串）。 */
export const isTransitionKind = (value: unknown): value is TransitionKind =>
  typeof value === 'string' && (TRANSITION_KINDS as readonly string[]).includes(value);

/**
 * CinemaTransitionWrapper —— 按 `transitionIn` 枚举分发到四套电影转场。
 *
 * 无法识别的枚举值不会静默降级成「透明淡入」，而是原样返回内容
 * （`undefined` 则直接渲染 children），避免掩盖调用方传错参数的问题。
 */
export const CinemaTransitionWrapper: React.FC<CinemaTransitionWrapperProps> = ({
  children,
  transitionIn,
  inFrames = 14,
  outFrames = 0,
  accent = '#F5C46B',
  wipeDirection = 'ltr',
  slideDistance = 120,
  slideAxis = 'y',
  className,
  style,
  frame,
  durationInFrames,
}) => {
  const resolvedKind = normalizeTransitionKind(transitionIn);
  if (!resolvedKind) {
    return <div style={{width: '100%', height: '100%', ...style}}>{children}</div>;
  }

  const common = {inFrames, outFrames, className, style, frame, durationInFrames};

  switch (resolvedKind) {
    case 'mask-wipe':
      return (
        <MaskWipeTransition {...common} direction={wipeDirection} accent={accent}>
          {children}
        </MaskWipeTransition>
      );
    case 'zoom-through':
      return (
        <ZoomThroughTransition {...common} accent={accent}>
          {children}
        </ZoomThroughTransition>
      );
    case 'light-sweep':
      return (
        <LightSweepTransition {...common} accent={accent}>
          {children}
        </LightSweepTransition>
      );
    case 'cross-slide':
      return (
        <CrossSlideTransition {...common} distance={slideDistance} axis={slideAxis}>
          {children}
        </CrossSlideTransition>
      );
    default:
      return <div style={{width: '100%', height: '100%', ...style}}>{children}</div>;
  }
};

export const MaskWipe = MaskWipeTransition;
export const ZoomThrough = ZoomThroughTransition;
export const LightSweep = LightSweepTransition;
export const CrossSlide = CrossSlideTransition;
export const SegmentTransition = CinemaTransitionWrapper;
