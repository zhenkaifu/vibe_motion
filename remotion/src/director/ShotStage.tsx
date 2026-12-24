import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {EASING, SPRING_CINEMA, easeSpring} from '../motion/primitives';
import type {Scene} from '../types';
import type {
  ArchetypeComponentProps,
  CameraMove,
  DirectorShot,
  ShotArchetype,
  VisualPayload,
} from './types';
import {SHOT_ARCHETYPES, SHOT_TRANSITIONS, normalizeShotTransitionIn} from './types';
import type {CanonicalTransitionIn} from './types';
import type {VisualTheme} from './themes';
import {KineticHero} from './archetypes/KineticHero';
import {SplitCompare} from './archetypes/SplitCompare';
import {MetricSpotlight} from './archetypes/MetricSpotlight';
import {BentoShowcase} from './archetypes/BentoShowcase';
import {TimelineFlow} from './archetypes/TimelineFlow';
import {QuoteCinema} from './archetypes/QuoteCinema';
import {IsometricDiagram} from './archetypes/IsometricDiagram';
import {VisualMetaphor} from './archetypes/VisualMetaphor';
import {accentPulseAt} from './archetypes/shared';

const ARCHETYPE_COMPONENTS: Record<ShotArchetype, React.FC<ArchetypeComponentProps>> = {
  kinetic_hero: KineticHero,
  split_compare: SplitCompare,
  metric_spotlight: MetricSpotlight,
  bento_showcase: BentoShowcase,
  timeline_flow: TimelineFlow,
  quote_cinema: QuoteCinema,
  isometric_diagram: IsometricDiagram,
  visual_metaphor: VisualMetaphor,
};

/** 旧 director_plan.json 未带 archetype 时的 8 原型轮换（天然相邻不重复） */
const LEGACY_ROTATION: readonly ShotArchetype[] = [
  'kinetic_hero',
  'split_compare',
  'metric_spotlight',
  'bento_showcase',
  'timeline_flow',
  'quote_cinema',
  'isometric_diagram',
  'visual_metaphor',
];

const CAMERA_FALLBACK: Record<ShotArchetype, CameraMove> = {
  kinetic_hero: 'dolly_in',
  split_compare: 'pan_soft',
  metric_spotlight: 'dolly_in',
  bento_showcase: 'tilt_3d',
  timeline_flow: 'pan_soft',
  quote_cinema: 'static_lock',
  isometric_diagram: 'tilt_3d',
  visual_metaphor: 'dolly_in',
};

/** 轻量本地载荷兜底：保证旧分镜 JSON 缺 visualPayload 时也能饱满成画 */
export const buildLocalFallbackPayload = (shot: DirectorShot, archetype: ShotArchetype): VisualPayload => {
  const text = (shot.text || '').trim();
  const phrases = text
    .split(/[，,。！？!?；;：:\n]+/)
    .map((p) => p.replace(/^[·\s]+|[·\s]+$/g, '').slice(0, 22))
    .filter(Boolean);
  const primary = phrases[0] || text.slice(0, 20) || '核心洞察';
  const secondary = phrases[1] || primary;
  const emphasis = (phrases.length ? phrases : [primary]).filter((p) => Array.from(p).length <= 10).slice(0, 3);
  const safeEmphasis = emphasis.length ? emphasis : [primary.slice(0, 6)];

  const cards = (phrases.length >= 2 ? phrases : [primary, secondary, `${safeEmphasis[0]}的延伸`])
    .slice(0, 4)
    .map((p, i) => ({title: Array.from(p).slice(0, 10).join(''), detail: p, tag: `0${i + 1}`}));

  const steps = (phrases.length >= 2 ? phrases : [`理解${primary.slice(0, 6)}`, `拆解${secondary.slice(0, 6)}`, '形成行动闭环'])
    .slice(0, 4)
    .map((p) => ({label: Array.from(p).slice(0, 10).join(''), detail: p}));

  const numMatch = text.match(/(\d+(?:\.\d+)?)\s*(%|％|倍|万|亿|秒|次|个)?/);
  const metric = numMatch
    ? {value: Number(numMatch[1]), suffix: (numMatch[2] || '').replace('％', '%'), decimals: 0, label: primary, trend: '关键指标'}
    : {value: 3, suffix: '个核心维度', decimals: 0, label: primary, trend: '结构洞察'};

  return {
    kicker: `CHAPTER ${String(shot.sceneIndex + 1).padStart(2, '0')}`,
    headline: Array.from(primary).slice(0, 22).join(''),
    emphasisWords: safeEmphasis.map((w) => Array.from(w).slice(0, 8).join('')),
    cards,
    metric,
    steps,
    compareLeft: {
      title: Array.from(primary).slice(0, 12).join(''),
      points: (phrases.slice(1).filter((p) => p !== primary).length
        ? phrases.slice(1).filter((p) => p !== primary)
        : ['既有经验路径的惯性', '成本被长期低估']
      ).slice(0, 3),
    },
    compareRight: {
      title: Array.from(secondary).slice(0, 12).join(''),
      points: (phrases.slice(2).length ? phrases.slice(2) : ['新的行动方向', '建立即时反馈闭环']).slice(0, 3),
    },
    quote: {text: text.slice(0, 36) || primary, author: ''},
    mediaBackdrop: null,
    motif: archetype === 'visual_metaphor' ? 'orbit' : '',
  };
};

export type ShotPresentation = {
  archetype: ShotArchetype;
  transitionIn: CanonicalTransitionIn;
  cameraMove: CameraMove;
  payload: VisualPayload;
};

/** 统一解析新版/旧版镜头字段，返回非空的安全视觉调度参数（纯函数） */
export const resolveShotPresentation = (shot: DirectorShot, globalShotIndex: number): ShotPresentation => {
  const archetype: ShotArchetype =
    shot.archetype && (SHOT_ARCHETYPES as readonly string[]).includes(shot.archetype)
      ? shot.archetype
      : LEGACY_ROTATION[globalShotIndex % LEGACY_ROTATION.length];

  const fallback = buildLocalFallbackPayload(shot, archetype);
  const mergedPayload: VisualPayload = shot.visualPayload
    ? {...fallback, ...shot.visualPayload}
    : fallback;

  const transitionIn: CanonicalTransitionIn =
    shot.transitionIn
      ? normalizeShotTransitionIn(shot.transitionIn)
      : SHOT_TRANSITIONS[globalShotIndex % SHOT_TRANSITIONS.length];

  const cameraMove: CameraMove = shot.cameraMove ?? CAMERA_FALLBACK[archetype];

  return {archetype, transitionIn, cameraMove, payload: mergedPayload};
};

/** 运镜容器：全部走物理弹簧与非线性曲线，不使用 opacity 淡入淡出 */
const CameraRig: React.FC<{
  move: CameraMove;
  durationInFrames: number;
  children: React.ReactNode;
}> = ({move, durationInFrames, children}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const dur = Math.max(1, durationInFrames);
  const progress = easeSpring(frame, fps, SPRING_CINEMA, 0, Math.min(dur, 42));
  const remain = 1 - progress;
  const slowDrift = frame / dur;

  let transform = '';
  switch (move) {
    case 'pan_soft':
      transform = `translate3d(${(remain * 44 - slowDrift * 12).toFixed(2)}px, 0, 0) scale(${(1 + 0.018 * (1 - slowDrift)).toFixed(4)})`;
      break;
    case 'tilt_3d':
      transform = `perspective(1600px) rotateX(${(remain * 9).toFixed(3)}deg) rotateY(${(-remain * 7).toFixed(3)}deg) scale(${(0.97 + 0.03 * progress + 0.012 * slowDrift).toFixed(4)})`;
      break;
    case 'static_lock':
      transform = `scale(${(1 + 0.008 * EASING.cinema(slowDrift)).toFixed(4)})`;
      break;
    case 'dolly_in':
    default:
      transform = `scale(${(0.94 + 0.06 * progress + 0.018 * slowDrift).toFixed(4)}) translateY(${(-remain * 18).toFixed(2)}px)`;
      break;
  }

  return (
    <AbsoluteFill style={{transform, transformOrigin: '50% 50%', willChange: 'transform'}}>
      {children}
    </AbsoluteFill>
  );
};

/** 丝滑电影级镜头舞台：按 shot.archetype 全屏调度 8 套原型，废除固定 PPT 舞台框。 */
export const ShotStage: React.FC<{
  scene: Scene;
  shot: DirectorShot;
  globalShotIndex: number;
  totalShots: number;
  domain?: string;
  theme: VisualTheme;
}> = ({shot, globalShotIndex, totalShots, theme}) => {
  const frame = useCurrentFrame();
  const pres = resolveShotPresentation(shot, globalShotIndex);
  const ArchetypeComp = ARCHETYPE_COMPONENTS[pres.archetype];
  const pulse = accentPulseAt(frame, shot.beatAccentFrames);
  const beatScale = 1 + pulse * 0.005;

  return (
    <AbsoluteFill style={{overflow: 'hidden', transform: `scale(${beatScale.toFixed(4)})`}}>
      <CameraRig move={pres.cameraMove} durationInFrames={shot.durationInFrames}>
        <ArchetypeComp
          shot={shot}
          payload={pres.payload}
          theme={theme}
          globalShotIndex={globalShotIndex}
          totalShots={totalShots}
        />
      </CameraRig>
    </AbsoluteFill>
  );
};

export default ShotStage;
