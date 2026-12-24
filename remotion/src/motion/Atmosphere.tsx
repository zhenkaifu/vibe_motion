import React, {useId, useMemo} from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_CINEMA, clamp01, easeSpring} from './primitives';

/**
 * 共享电影动效内核 —— 氛围光网层（Atmosphere）。
 *
 * VibeMotion 与 Project IP 两侧共享同一套「胶片级」氛围底：
 * 1. Mesh Gradient 流体光网 —— 4 团大色斑以互质周期反向漂移 + 呼吸缩放，
 *    只改 transform / 位置百分比，不触发重排，逐帧确定可复现；
 * 2. 胶片微颗粒（Film Grain）—— SVG feTurbulence fractalNoise + 逐帧抖动 seed，
 *    还原胶片颗粒的「跳动」而非一张静态噪点贴图；
 * 3. 景深微光粒子 —— 三层视差（远/中/近）：越近越大越虚化越亮，
 *    以此制造浅景深镜头感（近层高斯模糊 + 高亮度，远层细小低亮）；
 * 4. 电影暗角（Vignette）—— 双段径向压暗，把注意力收回画面主体。
 *
 * 全部层 `pointerEvents: 'none'` 且绝对定位铺满，不干扰上层排版与交互，
 * 也不参与布局（不会挤占安全区，不会造成文字重叠）。
 */

/** 落色兜底：任一颜色缺失/非法时使用的冷调科技色，绝不出现无色/透明画面。 */
const FALLBACK_PRIMARY = '#5E6AD2';
const FALLBACK_SECONDARY = '#22D3EE';
const FALLBACK_BASE = '#0B0D12';

/** hex → rgba()，非法输入回落到 fallback hex（与 project/ProjectLaunchVideo 同一套解析口径）。 */
export const withAlpha = (hex: string, alpha: number, fallback = FALLBACK_PRIMARY): string => {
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
  const r = (value >> 16) & 0xff;
  const g = (value >> 8) & 0xff;
  const b = value & 0xff;
  return `rgba(${r}, ${g}, ${b}, ${safeAlpha})`;
};

/** 每团光斑的初始角度（度）：分散到四个象限，避免漂移后互相压成一团。 */
const MESH_PHASES = [0, 120, 240, 330] as const;

/** 每团光斑的漂移椭圆半径（百分比）：错开数值，视觉上完全去同步。 */
const MESH_RADII_X = [26, 20, 24, 18] as const;
const MESH_RADII_Y = [16, 22, 14, 20] as const;

/** 每团光斑的基础位置（百分比），与半径相加后仍在画幅内不裁切。 */
const MESH_BASES: ReadonlyArray<{x: number; y: number}> = [
  {x: 26, y: 24},
  {x: 74, y: 30},
  {x: 62, y: 74},
  {x: 22, y: 70},
];

/** 每团光斑的直径（相对画幅的 vmax 比例 · 百分比）：越大的光斑越柔。 */
const MESH_SIZES = [78, 66, 82, 60] as const;

/** 默认光斑透明度：克制，不做成 disco（主体文字必须始终保持高对比）。 */
const MESH_OPACITY = [0.2, 0.16, 0.18, 0.14] as const;

export type AtmosphereProps = {
  /** 主色（hex）：光网主光斑 + 粒子高光 */
  primaryColor?: string;
  /** 副色（hex）：光网次光斑 + 粒子冷调 */
  secondaryColor?: string;
  /** 底色（hex）：整层兜底背景，通常与合成容器的 backgroundColor 一致 */
  backgroundColor?: string;
  /** 颗粒强度 0~1（默认 0.16）：0 关闭，1 为可见上限（实际叠加仍受 opacity 控制） */
  grainIntensity?: number;
  /** 动画速率倍率（默认 1）：0 表示完全静止（静帧出图时可用） */
  speed?: number;
  /** 景深粒子数量（默认 42）：0 关闭粒子层 */
  particleCount?: number;
  /** 暗角强度 0~1（默认 0.55）：0 关闭暗角 */
  vignette?: number;
  /** 粒子噪声种子（默认 7）：同一 seed 逐帧确定，可复现 */
  seed?: number;
  /** 是否启用网格底纹（默认 true）：极淡空间感提示 */
  mesh?: boolean;
};

/**
 * 流体 Mesh Gradient 光网层。
 *
 * 运动模型：每团光斑沿椭圆轨道漂移（sin / cos），周期为 `basePeriod * (1 + i*0.17)`，
 * 互不成整数比 → 视觉上永不同步，永远像在「流动」而不是整片平移。
 */
export const MeshGradient: React.FC<{
  primaryColor: string;
  secondaryColor: string;
  speed: number;
}> = ({primaryColor, secondaryColor, speed}) => {
  const frame = useCurrentFrame();
  const t = frame * speed;

  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {MESH_BASES.map((base, index) => {
        const phase = (MESH_PHASES[index] * Math.PI) / 180;
        // 互质周期：光斑永远不会同步成整体平移。
        const period = 150 * (1 + index * 0.17);
        const angle = (t / period) * Math.PI * 2 + phase;
        const x = base.x + Math.cos(angle) * MESH_RADII_X[index];
        const y = base.y + Math.sin(angle) * MESH_RADII_Y[index];
        // 呼吸：0.92 ~ 1.08，与漂移同频但相位滞后 90°，避免机械感。
        const breathe = 1 + Math.sin(angle + Math.PI / 2) * 0.08;
        const color = index % 2 === 0 ? primaryColor : secondaryColor;
        const size = MESH_SIZES[index];
        return (
          <div
            key={index}
            style={{
              position: 'absolute',
              left: `${x}%`,
              top: `${y}%`,
              width: `${size}vmax`,
              height: `${size}vmax`,
              marginLeft: `-${size / 2}vmax`,
              marginTop: `-${size / 2}vmax`,
              borderRadius: '50%',
              background: `radial-gradient(circle at 50% 50%, ${withAlpha(
                color,
                MESH_OPACITY[index],
              )} 0%, ${withAlpha(color, MESH_OPACITY[index] * 0.34)} 38%, ${withAlpha(
                color,
                0,
              )} 68%)`,
              transform: `scale(${breathe.toFixed(4)})`,
              filter: 'blur(28px)',
              pointerEvents: 'none',
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

/**
 * 胶片微颗粒层（Film Grain）。
 *
 * 用 SVG feTurbulence fractalNoise 生成噪点，并逐帧抖动 `seed`：
 * 胶片颗粒的本质是「每帧都不同的随机噪声」，静态贴图会立刻露馅。
 * 噪点用 feColorMatrix 压成中性灰白（不染色），再靠 layer opacity 控制强度。
 */
export const FilmGrain: React.FC<{
  intensity: number;
  /** 抖动帧号：建议传 `Math.floor(frame * speed / 2)`，2 帧一变避免高频闪烁 */
  tick: number;
}> = ({intensity, tick}) => {
  // 唯一 filter id：同一页面可能同时/先后挂载多个 Atmosphere/FilmGrain
  //（VibeMotion 与 Project IP 双侧共享内核），硬编码 id 会让 filter 引用互相冲突，
  // 后挂载者可能引用到已卸载的 defs → 颗粒渲染失效或闪烁。
  // useId 在 SSR 与浏览器端生成同一 id，不破坏逐帧可复现性。
  const reactId = useId();
  const filterId = `motion-film-grain-${reactId.replace(/[^a-zA-Z0-9_-]/g, '')}`;

  const strength = clamp01(intensity);
  if (strength <= 0) {
    return null;
  }
  // seed 只在 1..999 之间抖动（feTurbulence seed 有效范围很小）。
  // tick 非有限值兜底为 0；负 tick 归一化到 0..996（`%` 会保留负号）。
  const safeTick = Number.isFinite(tick) ? tick : 0;
  const seed = (((safeTick * 37) % 997) + 997) % 997;

  return (
    <AbsoluteFill style={{pointerEvents: 'none', mixBlendMode: 'overlay', opacity: strength}}>
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 1920 1080"
        preserveAspectRatio="none"
        style={{display: 'block', width: '100%', height: '100%'}}
      >
        <defs>
          <filter id={filterId} x="0" y="0" width="100%" height="100%">
            <feTurbulence
              type="fractalNoise"
              baseFrequency="0.82"
              numOctaves={3}
              seed={Math.max(1, seed)}
              stitchTiles="stitch"
            />
            {/* 压成中性灰：R/G/B 取同一通道，alpha 抬一点让噪点可见但不脏画面 */}
            <feColorMatrix
              type="matrix"
              values="0 0 0 0 0.86  0 0 0 0 0.88  0 0 0 0 0.92  0.62 0.62 0.62 0 0"
            />
          </filter>
        </defs>
        <rect x="0" y="0" width="1920" height="1080" filter={`url(#${filterId})`} />
      </svg>
    </AbsoluteFill>
  );
};

type Particle = {
  x: number;
  y: number;
  radius: number;
  /** 0 = 远（细小低亮），1 = 近（大 + 虚化 + 高亮） */
  depth: number;
  driftSpeed: number;
  swayAmp: number;
  phase: number;
  brightness: number;
};

/** 确定性伪随机（同一 seed 恒定）—— 保证 SSR 与浏览器渲染结果一致。 */
const seededRandom = (index: number, seed: number): number => {
  const value = Math.sin(index * 12.9898 + seed * 78.233) * 43758.5453;
  return value - Math.floor(value);
};

/**
 * 景深微光粒子层。
 *
 * 三层视差：
 * - 远层（depth < 0.34）：半径 0.8~1.6px，低亮、慢速，做「空气里的尘埃」；
 * - 中层（0.34 ~ 0.72）：半径 1.4~2.6px，中等亮度，水平漂移；
 * - 近层（> 0.72）：半径 2.6~4.6px + 高斯模糊 + 光晕，快速漂移，制造浅景深散景（bokeh）。
 *
 * 位置用 `%` + `translate`，全程只改 transform，不触发重排。
 */
export const BokehParticles: React.FC<{
  primaryColor: string;
  secondaryColor: string;
  count: number;
  speed: number;
  seed: number;
}> = ({primaryColor, secondaryColor, count, speed, seed}) => {
  const frame = useCurrentFrame();
  const safeCount = Number.isFinite(count) && count > 0 ? Math.floor(count) : 0;

  const particles = useMemo<Particle[]>(() => {
    return Array.from({length: safeCount}, (_, index) => {
      const depth = seededRandom(index + 1, seed);
      const r = seededRandom(index + 97, seed);
      const radius = depth > 0.72 ? 2.6 + r * 2 : depth > 0.34 ? 1.4 + r * 1.2 : 0.8 + r * 0.8;
      return {
        x: seededRandom(index + 211, seed) * 100,
        y: seededRandom(index + 331, seed) * 100,
        radius,
        depth,
        // 越近的粒子漂移越快（视差）
        driftSpeed: 0.16 + depth * 1.1,
        swayAmp: 6 + depth * 20,
        phase: seededRandom(index + 577, seed) * Math.PI * 2,
        brightness: 0.2 + depth * 0.62,
      };
    });
  }, [safeCount, seed]);

  if (safeCount === 0) {
    return null;
  }

  // t 防御：speed/frame 为非有限值或乘积溢出（Infinity/NaN）时，left 会变成
  // 'NaN%' 使粒子整体消失，因此逐级兜底。
  const safeSpeed = Number.isFinite(speed) ? speed : 0;
  const safeFrame = Number.isFinite(frame) ? frame : 0;
  const rawT = safeFrame * safeSpeed;
  const t = Number.isFinite(rawT) ? rawT : 0;

  return (
    <AbsoluteFill style={{overflow: 'hidden', pointerEvents: 'none'}}>
      {particles.map((particle, index) => {
        // 水平漂移：绕圈回收，永不跑出画幅（归一化到 [0,100)）。
        // 负值走 (x % 100 + 100) % 100；非有限值时回落到初始 x，绝不产出 'NaN%'。
        const driftRaw = (particle.x + t * particle.driftSpeed) % 100;
        const driftX = Number.isFinite(driftRaw) ? (driftRaw + 100) % 100 : particle.x;
        const swayY = Math.sin(t / 46 + particle.phase) * particle.swayAmp;
        const twinkle = 0.62 + Math.sin(t / 28 + particle.phase * 1.7) * 0.38;
        const color = index % 3 === 0 ? secondaryColor : primaryColor;
        const near = particle.depth > 0.72;
        const opacity = clamp01(particle.brightness * twinkle);

        return (
          <div
            key={index}
            style={{
              position: 'absolute',
              left: `${driftX}%`,
              top: `${particle.y}%`,
              width: particle.radius * 2,
              height: particle.radius * 2,
              marginLeft: -particle.radius,
              marginTop: -particle.radius,
              borderRadius: '50%',
              backgroundColor: withAlpha(color, near ? 0.9 : 0.72),
              opacity,
              // 近层做散景光晕；中/远层只留轻微光晕，避免整屏发灰。
              boxShadow: near
                ? `0 0 ${particle.radius * 4}px ${withAlpha(color, 0.55)}, 0 0 ${
                    particle.radius * 9
                  }px ${withAlpha(color, 0.22)}`
                : `0 0 ${particle.radius * 2.4}px ${withAlpha(color, 0.32)}`,
              filter: near ? `blur(${(particle.radius * 0.22).toFixed(2)}px)` : undefined,
              transform: `translate3d(0, ${swayY.toFixed(2)}px, 0)`,
              willChange: 'transform, opacity',
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

/**
 * 电影暗角层：双段径向压暗。
 * 内段 46% 保持通透（主体区不压暗，保证文字对比度），外段向四角压到 vignette 深度。
 */
export const Vignette: React.FC<{intensity: number}> = ({intensity}) => {
  const strength = clamp01(intensity);
  if (strength <= 0) {
    return null;
  }
  return (
    <AbsoluteFill
      style={{
        pointerEvents: 'none',
        backgroundImage: `radial-gradient(circle at 50% 46%, rgba(0,0,0,0) 42%, ${withAlpha(
          '#000000',
          strength * 0.62,
          '#000000',
        )} 78%, ${withAlpha('#000000', strength, '#000000')} 100%)`,
      }}
    />
  );
};

/**
 * Atmosphere —— 氛围层总装。
 *
 * 层级顺序（自下而上）：
 * 底色 → 极淡网格 → 流体 Mesh 光网 → 景深粒子 → 暗角 → 胶片颗粒。
 * 颗粒放最上层：真实胶片的颗粒是覆盖在整幅画面之上的（含暗角），
 * 这样才能把「数字纯色块」和「光网」黏合成一张有质感的画面。
 */
export const Atmosphere: React.FC<AtmosphereProps> = ({
  primaryColor = FALLBACK_PRIMARY,
  secondaryColor = FALLBACK_SECONDARY,
  backgroundColor = FALLBACK_BASE,
  grainIntensity = 0.16,
  speed = 1,
  particleCount = 42,
  vignette = 0.55,
  seed = 7,
  mesh = true,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const safeSpeed = Number.isFinite(speed) && speed >= 0 ? speed : 1;

  // 入场：光网在 0.9 秒内用电影弹簧淡入，避免第 0 帧直接「啪」地全亮。
  const enter = easeSpring(frame, fps, SPRING_CINEMA, 0, Math.round(fps * 0.9));
  const enterOpacity = clamp01(enter);

  // 颗粒抖动节奏：默认 2 帧一变（≈15fps 的颗粒频率，接近 24fps 胶片手感）。
  const grainTick = Math.floor((frame * safeSpeed) / 2);

  return (
    <AbsoluteFill style={{backgroundColor, overflow: 'hidden'}}>
      {mesh ? (
        <AbsoluteFill
          style={{
            backgroundImage:
              'linear-gradient(rgba(255,255,255,0.028) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.028) 1px, transparent 1px)',
            backgroundSize: '64px 64px',
            pointerEvents: 'none',
          }}
        />
      ) : null}

      <AbsoluteFill style={{opacity: enterOpacity, pointerEvents: 'none'}}>
        <MeshGradient
          primaryColor={primaryColor}
          secondaryColor={secondaryColor}
          speed={safeSpeed}
        />
      </AbsoluteFill>

      <BokehParticles
        primaryColor={primaryColor}
        secondaryColor={secondaryColor}
        count={particleCount}
        speed={safeSpeed}
        seed={seed}
      />

      <Vignette intensity={vignette} />

      <FilmGrain intensity={grainIntensity} tick={grainTick} />
    </AbsoluteFill>
  );
};

export default Atmosphere;
