import React, {useId} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {
  DEFAULT_MOTION_FPS,
  SPRING_PRESETS,
  clamp01,
  easeSpring,
  slideOffset,
} from './primitives';
import type {MotionSpringConfig, SpringPresetName} from './primitives';

/**
 * 共享电影动效内核 —— 2.5D 玻璃拟态卡片（GlassCard）。
 *
 * VibeMotion（director/）与 Project IP（project/）两侧共享同一个「玻璃卡片」容器，
 * 目的是让两侧的卡片在观感上属于同一套视觉语言，但同时允许各自配色差异。
 *
 * 结构（自内向外）：
 * 1. 玻璃表面 —— 深/浅双主题渐变底色（半透明 + 顶部亮、底部暗的光学厚度差），
 *    配合 `backdropFilter: blur() saturate()` 让背后的氛围光网透进来；
 * 2. 1px 顶部镜面高光 —— 卡片上沿一条 1px 的亮线（左端最亮、向两端衰减），
 *    这是玻璃拟态「有厚度」的关键线索，缺了就退化成普通半透明方块；
 * 3. 多层柔和投影 —— 接触阴影（近、紧、深）+ 中距离扩散 + 远距离大范围柔光 +
 *    可选的主题色辉光，四层叠加形成真实的「悬浮」重量感，而非单一 `box-shadow`；
 * 4. 可选 2.5D 透视倾斜入场 —— 外层挂 `perspective`，内层用 `rotateX/rotateY` +
 *    `translateZ` + `scale` 做「卡片从远处翻转落位」的电影入场，
 *    动效全部由 `primitives.ts` 的物理弹簧/非线性缓动驱动，绝不做线性 opacity 淡入。
 *
 * 所有数值（角度、投影、渐变）都抽成纯函数导出，便于离线单测与后续复用。
 */

/** 主题枚举：字符串直给，方便与 `director/themes.ts::VisualTheme.isLight` 对接。 */
export type GlassThemeName = 'dark' | 'light';

/** 落色兜底：任一颜色缺失/非法时使用的冷调科技色，绝不产出无色/透明卡片。 */
const FALLBACK_ACCENT = '#5E6AD2';

type GlassPalette = {
  /** 玻璃主体底色（自内向外的最底层） */
  baseBg: string;
  /** 卡片上部提亮（光从上方来，玻璃上沿更亮） */
  sheenBg: string;
  /** 1px 描边色 */
  border: string;
  /** 1px 顶部镜面高光色（必须是「接近纯白但带主题倾向」，深色主题下更亮） */
  specular: string;
  /** 多层投影的近层（接触阴影） */
  shadowNear: string;
  /** 多层投影的中层（扩散） */
  shadowMid: string;
  /** 多层投影的远层（大范围柔光） */
  shadowFar: string;
  /** backdropFilter 的饱和度提升量 */
  saturate: string;
  /** 内描边（inset 高光）：让玻璃边缘有折射感 */
  insetHighlight: string;
};

/**
 * 深/浅双主题玻璃调色板。
 *
 * 深色主题：近黑蓝底（#0B1020 系）+ 冷白描边，高光更冷更亮，投影更黑更沉；
 * 浅色主题：乳白底（#FFFFFF 系）+ 中性灰描边，高光近乎纯白，投影偏暖灰避免「脏」。
 * 两者并非简单反转，浅色主题的投影必须显著减弱，否则白底上会出现黑边。
 */
export const GLASS_PALETTES: Record<GlassThemeName, GlassPalette> = {
  dark: {
    baseBg: 'rgba(16, 22, 38, 0.62)',
    sheenBg: 'rgba(255, 255, 255, 0.09)',
    border: 'rgba(226, 240, 255, 0.14)',
    specular: 'rgba(255, 255, 255, 0.72)',
    shadowNear: 'rgba(2, 4, 12, 0.42)',
    shadowMid: 'rgba(2, 4, 12, 0.30)',
    shadowFar: 'rgba(2, 4, 12, 0.24)',
    saturate: '145%',
    insetHighlight: 'rgba(255, 255, 255, 0.10)',
  },
  light: {
    baseBg: 'rgba(255, 255, 255, 0.72)',
    sheenBg: 'rgba(255, 255, 255, 0.86)',
    border: 'rgba(15, 23, 42, 0.10)',
    specular: 'rgba(255, 255, 255, 0.98)',
    shadowNear: 'rgba(15, 23, 42, 0.10)',
    shadowMid: 'rgba(15, 23, 42, 0.07)',
    shadowFar: 'rgba(15, 23, 42, 0.06)',
    saturate: '135%',
    insetHighlight: 'rgba(255, 255, 255, 0.92)',
  },
};

/** 3 档悬浮高度：投影的扩散半径与偏移量按档位拉大，避免所有卡片都是同一个「厚度」。 */
export type GlassElevation = 'flat' | 'raised' | 'floating';

const ELEVATION_SCALE: Record<GlassElevation, number> = {
  flat: 0.5,
  raised: 1,
  floating: 1.7,
};

/** hex → rgba()；非法输入回落到 `fallback`（与 Atmosphere 同一套解析口径，防 NaN/无色）。 */
const rgba = (hex: string, alpha: number, fallback = FALLBACK_ACCENT): string => {
  const safeAlpha = clamp01(alpha);
  const normalize = (input: string): string | null => {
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

  const full = normalize(hex) ?? normalize(fallback) ?? '5E6AD2';
  const value = Number.parseInt(full, 16);
  return `rgba(${(value >> 16) & 0xff}, ${(value >> 8) & 0xff}, ${value & 0xff}, ${safeAlpha})`;
};

/**
 * 主题解析：把 `VisualTheme.isLight` 之类的布尔语义直接映射成玻璃主题。
 * @param isLight 宿主主题是否为浅色
 */
export const glassThemeFor = (isLight: boolean): GlassThemeName => (isLight ? 'light' : 'dark');

/**
 * 玻璃表面渐变（纯函数，便于单测）。
 *
 * 单段 168deg 线性渐变：顶部 `sheen` 提亮 → 中部 `base` → 底部再压暗 6%，
 * 模拟「光从上方来、玻璃下沿更厚更暗」的光学厚度差；
 * 底部再叠一段 accent 色极淡辉光（6%），让卡片和主题色产生关联而不是纯灰块。
 *
 * @param theme   深/浅主题
 * @param accent  主题强调色（hex，非法值回落）
 */
export const glassSurfaceGradient = (
  theme: GlassThemeName,
  accent: string = FALLBACK_ACCENT,
): string => {
  const palette = GLASS_PALETTES[theme] ?? GLASS_PALETTES.dark;
  const accentTint = rgba(accent, theme === 'light' ? 0.10 : 0.16);
  return [
    `linear-gradient(168deg, ${palette.sheenBg} 0%, ${palette.baseBg} 46%, ${palette.baseBg} 100%)`,
    `radial-gradient(120% 90% at 50% 118%, ${accentTint} 0%, ${rgba(accent, 0)} 62%)`,
  ].join(', ');
};

/**
 * 1px 顶部镜面高光层（纯函数）。
 *
 * 真实玻璃的镜面高光是「上沿一条亮线，中间最亮、向两端迅速衰减」，
 * 因此用 `linear-gradient(90deg)` 做左右衰减，而不是整条纯白直线（那会像描边 bug）。
 */
export const glassSpecularLayer = (theme: GlassThemeName): string => {
  const palette = GLASS_PALETTES[theme] ?? GLASS_PALETTES.dark;
  // 两端衰减必须是「同色系、透明度归零」：不能把 'rgba(...)' 再喂给只认 #hex 的
  // rgba() 解析器（解析失败会回落成 accent 蓝紫），也不能拿 accent 的 0 透明度收尾，
  // 否则插值区间混入 accent 色相，镜面高光两端会出现脏边。
  const fade = palette.specular.replace(/,\s*[0-9.]+\s*\)$/, ', 0)');
  return `linear-gradient(90deg, ${fade} 0%, ${palette.specular} 22%, ${
    palette.specular
  } 78%, ${fade} 100%)`;
};

/**
 * 多层柔和投影（纯函数）。
 *
 * 四层叠加：
 * 1. 接触阴影（y=2，blur 小，色深）—— 卡片「贴」在画面上的关键，没有它就飘；
 * 2. 中层扩散（y=12）—— 主体悬浮感；
 * 3. 远层大范围柔光（y=40，blur 很大）—— 空间纵深；
 * 4. 主题色辉光（可选，`accent` 存在时）—— 与氛围光网呼应。
 *
 * @param theme     深/浅主题
 * @param elevation 悬浮高度档位
 * @param accent    主题强调色（用于第 4 层辉光；传空字符串关闭）
 */
export const glassShadowLayers = (
  theme: GlassThemeName,
  elevation: GlassElevation = 'raised',
  accent: string = '',
): string[] => {
  const palette = GLASS_PALETTES[theme] ?? GLASS_PALETTES.dark;
  const scale = ELEVATION_SCALE[elevation] ?? ELEVATION_SCALE.raised;
  const layers = [
    `0 ${(2 * scale).toFixed(1)}px ${(6 * scale).toFixed(1)}px ${palette.shadowNear}`,
    `0 ${(12 * scale).toFixed(1)}px ${(28 * scale).toFixed(1)}px ${palette.shadowMid}`,
    `0 ${(40 * scale).toFixed(1)}px ${(96 * scale).toFixed(1)}px ${palette.shadowFar}`,
  ];
  if (accent) {
    layers.push(`0 0 ${(56 * scale).toFixed(1)}px ${rgba(accent, theme === 'light' ? 0.14 : 0.24)}`);
  }
  return layers;
};

/** 2.5D 透视倾斜入场的角度三元组（度 / 像素）。 */
export type GlassTiltAngles = {
  rotateX: number;
  rotateY: number;
  z: number;
};

/**
 * 2.5D 倾斜角度计算（纯函数）。
 *
 * `progress` 为 0 → 1 的弹簧进度：0 表示卡片在远处且倾角最大（背面朝上、偏向一侧），
 * 1 表示完全落位（角度归零、z 归零）。
 * 角度用 ease-out 幂函数衰减（`1 - p^2.2`），保证「先快后慢」——落位末段缓慢贴合，
 * 不会在最后几帧还在抖动。
 *
 * @param progress 0→1 弹簧进度（非法值按 0 处理）
 * @param tiltY    入场时的 Y 轴倾角上限（度，默认 16）
 * @param tiltX    入场时的 X 轴倾角上限（度，默认 -11，负值表示微微上仰）
 * @param depth    入场时 Z 轴推出距离（px，默认 160）
 */
export const glassTiltAngles = (
  progress: number,
  tiltY = 16,
  tiltX = -11,
  depth = 160,
): GlassTiltAngles => {
  const p = clamp01(progress);
  const remain = 1 - Math.pow(p, 2.2);
  const safe = (value: number, fallback: number): number =>
    Number.isFinite(value) ? value : fallback;
  return {
    rotateX: safe(tiltX, -11) * remain,
    // Y 轴取反：卡片从右侧朝镜头翻转过来，与位移方向一致（视觉上像「甩」进来）
    rotateY: -safe(tiltY, 16) * remain,
    z: -safe(depth, 160) * remain,
  };
};

/** 玻璃卡片的入场方式。 */
export type GlassEntrance =
  /** 从远处 2.5D 翻转落位（默认，最有电影感） */
  | 'tilt'
  /** 仅位移滑入（不做旋转，适合信息密度高的列表卡片） */
  | 'slide'
  /** 原地弹入（缩放，适合强调性徽章卡） */
  | 'pop';

export type GlassCardProps = {
  /** 深/浅主题（默认 dark）。配合 `glassThemeFor(theme.isLight)` 可直接对接 VisualTheme */
  theme?: GlassThemeName;
  /** 强调色（hex）：驱动表面辉光 + 投影辉光（默认冷调蓝紫） */
  accentColor?: string;
  /** 悬浮高度档位（默认 raised） */
  elevation?: GlassElevation;
  /** 圆角半径 px（默认 28） */
  radius?: number;
  /** 内边距 px（默认 0；内容排版交给子元素） */
  padding?: number;
  /** 是否渲染 1px 顶部镜面高光（默认 true） */
  specular?: boolean;
  /** 是否渲染内描边（inset 高光，默认 true）—— 玻璃边缘折射感 */
  insetHighlight?: boolean;
  /** 是否启用 backdropFilter 毛玻璃（默认 true）；关闭可提升低端设备渲染速度 */
  backdrop?: boolean;
  /** 入场方式（默认 'tilt'） */
  entrance?: GlassEntrance;
  /** 弹簧预设名（默认 'cinema'） */
  preset?: SpringPresetName;
  /** 自定义弹簧配置（覆盖 preset） */
  spring?: MotionSpringConfig;
  /** 入场延迟帧（默认 0） */
  delay?: number;
  /** 入场收尾时长帧（可选）：长镜头里防止弹簧尾巴拖太长 */
  durationInFrames?: number;
  /** 帧率覆盖（默认取 useVideoConfig().fps，兜底 30） */
  fps?: number;
  /** 入场起始位移 px（默认 46） */
  offset?: number;
  /** Y 轴倾角上限（度，默认 16） */
  tiltY?: number;
  /** X 轴倾角上限（度，默认 -11） */
  tiltX?: number;
  /** 入场 Z 轴推出距离 px（默认 160） */
  depth?: number;
  /** 透视距离 px（默认 1400） */
  perspective?: number;
  /** 入场时的起始缩放（默认 0.94） */
  scaleFrom?: number;
  /**
   * 是否额外叠加透明度入场（默认 false）。
   * 默认关闭：卡片自始至终不透明，靠 2.5D 倾角 + 位移 + 缩放完成入场，
   * 避免把「线性淡入」当成主要动效（会削弱玻璃质感的落位可信度，
   * 也会让第 0 帧关键帧静帧变成空白、无法做版式与对比度检查）。
   * 需要与背景融合时，调用方可以显式开启。
   */
  fadeIn?: boolean;
  /** 外层舞台样式（定位 / 尺寸 / flex 项等） */
  style?: React.CSSProperties;
  /** 玻璃表面本身的样式（背景 / 边距等） */
  surfaceStyle?: React.CSSProperties;
  /** 内容层样式 */
  contentStyle?: React.CSSProperties;
  /** 卡片内容 */
  children?: React.ReactNode;
};

/**
 * GlassCard —— 共享 2.5D 玻璃拟态卡片容器。
 *
 * 层级（DOM 由外到内）：
 * - stage：挂 `perspective` / `perspectiveOrigin`，不参与旋转（动静分离，
 *   与 `project/scenes/UiShowcaseScene.tsx` 的 3D 舞台同一套做法）；
 * - tilt：承担 `rotateX / rotateY / translateZ / scale`，负责 2.5D 动画；
 * - surface：真正画玻璃的层 —— 渐变底色 + 1px 描边 + 多层投影 + inset 高光；
 * - specular：1px 顶部镜面高光（绝对定位在最上沿，`pointerEvents: none`）；
 * - content：内容层（相对定位，位于高光之下但不受其干扰）。
 *
 * 所有动画都由 `primitives.ts` 的物理弹簧驱动，因此逐帧确定、可复现渲染。
 */
export const GlassCard: React.FC<GlassCardProps> = ({
  theme = 'dark',
  accentColor = FALLBACK_ACCENT,
  elevation = 'raised',
  radius = 28,
  padding = 0,
  specular = true,
  insetHighlight = true,
  backdrop = true,
  entrance = 'tilt',
  preset = 'cinema',
  spring,
  delay = 0,
  durationInFrames,
  fps,
  offset = 46,
  tiltY = 16,
  tiltX = -11,
  depth = 160,
  perspective = 1400,
  scaleFrom = 0.94,
  fadeIn = false,
  style,
  surfaceStyle,
  contentStyle,
  children,
}) => {
  const frame = useCurrentFrame();
  // useVideoConfig() 在 composition 内恒有值；但 SSR / 离线单测里可能拿到空值，
  // 用可选访问兜底，绝不让 fps 解析抛出 TypeError 打断整帧渲染。
  const config = useVideoConfig() as {fps?: number} | null | undefined;
  // useId 输出含 ':'（React 18 为 ':r0:'，React 19 为 '«r0»'），
  // 若被拼进 CSS/SVG 引用会解析出错；这里只用于 React key 之外的稳定标识，
  // 因此先做字符清洗并保留唯一性，供后续 filter/渐变 id 复用。
  const reactId = useId();
  const safeId = `glass-card-${reactId.replace(/[^a-zA-Z0-9_-]/g, '')}`;

  const safeTheme: GlassThemeName = theme === 'light' ? 'light' : 'dark';
  const palette = GLASS_PALETTES[safeTheme];
  const safeFps =
    Number.isFinite(fps) && (fps as number) > 0
      ? (fps as number)
      : Number.isFinite(config?.fps) && (config?.fps as number) > 0
        ? (config?.fps as number)
        : DEFAULT_MOTION_FPS;

  const springConfig: MotionSpringConfig = spring ?? SPRING_PRESETS[preset] ?? SPRING_PRESETS.cinema;
  const progress = clamp01(
    easeSpring(frame, safeFps, springConfig, delay, durationInFrames),
  );

  const tilt = glassTiltAngles(progress, tiltY, tiltX, depth);
  const shift = slideOffset(progress, offset, 'outExpo');
  const scale = 1 - (1 - clamp01(scaleFrom)) * (1 - progress);

  // 动画 transform：按入场方式组合，绝不产出 'NaN'（progress 已 clamp）。
  const animateTransform =
    entrance === 'tilt'
      ? `translate3d(0, ${shift.toFixed(2)}px, ${tilt.z.toFixed(2)}px) rotateX(${tilt.rotateX.toFixed(
          3,
        )}deg) rotateY(${tilt.rotateY.toFixed(3)}deg) scale(${scale.toFixed(4)})`
      : entrance === 'slide'
        ? `translate3d(0, ${shift.toFixed(2)}px, 0) scale(${scale.toFixed(4)})`
        : `scale(${scale.toFixed(4)})`;

  // 透明度只作为「显式开启」的辅助层：落地时用弹簧进度做非线性收尾，
  // 而不是线性淡入；默认 1（不透明）保证玻璃质感的落位可信度。
  const opacity = fadeIn ? clamp01(Math.pow(progress, 0.72)) : 1;

  const shadows = glassShadowLayers(safeTheme, elevation);
  const boxShadow = [
    ...shadows,
    insetHighlight
      ? `inset 0 1px 0 ${palette.insetHighlight}, inset 0 0 0 1px ${palette.border}`
      : null,
  ]
    .filter((layer): layer is string => Boolean(layer))
    .join(', ');

  return (
    <div
      style={{
        position: 'relative',
        // 舞台必须显式拿到父级尺寸：内部三层都是 height:100%，
        // 若舞台高度依赖内容（auto）会形成「父等子、子等父」的循环，
        // 浏览器把 100% 解析成 auto → 玻璃表面高度塌陷成内容高度（实测只剩 ~130px）。
        width: '100%',
        height: '100%',
        perspective: `${perspective}px`,
        perspectiveOrigin: '50% 46%',
        ...style,
      }}
    >
      <div
        style={{
          position: 'relative',
          width: '100%',
          height: '100%',
          transformStyle: 'preserve-3d',
          transform: animateTransform,
          transformOrigin: '50% 50%',
          opacity,
          // 提示合成器提前提升图层：2.5D 旋转 + backdrop blur 逐帧重绘，避免掉帧
          willChange: 'transform, opacity',
        }}
      >
        <div
          data-glass-theme={safeTheme}
          data-glass-id={safeId}
          style={{
            position: 'relative',
            width: '100%',
            height: '100%',
            boxSizing: 'border-box',
            padding,
            borderRadius: radius,
            border: `1px solid ${palette.border}`,
            backgroundImage: glassSurfaceGradient(safeTheme, accentColor),
            boxShadow,
            backdropFilter: backdrop
              ? `blur(22px) saturate(${palette.saturate})`
              : undefined,
            WebkitBackdropFilter: backdrop
              ? `blur(22px) saturate(${palette.saturate})`
              : undefined,
            overflow: 'hidden',
            ...surfaceStyle,
          }}
        >
          {specular ? (
            <div
              aria-hidden
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                top: 0,
                height: 1,
                // 1px 顶部镜面高光：中间最亮、两端衰减，是玻璃「有厚度」的关键线索
                backgroundImage: glassSpecularLayer(safeTheme),
                pointerEvents: 'none',
              }}
            />
          ) : null}
          <div
            style={{
              position: 'relative',
              width: '100%',
              height: '100%',
              ...contentStyle,
            }}
          >
            {children}
          </div>
        </div>
      </div>
    </div>
  );
};

export default GlassCard;
