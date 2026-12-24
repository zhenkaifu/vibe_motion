import type {ArtDirection, SceneType} from '../types';
import type {VisualTheme} from './themes';

/** 8 套电影级全屏镜头原型（与 pipeline/director.py 严格对应） */
export type ShotArchetype =
  | 'kinetic_hero'
  | 'split_compare'
  | 'metric_spotlight'
  | 'bento_showcase'
  | 'timeline_flow'
  | 'quote_cinema'
  | 'isometric_diagram'
  | 'visual_metaphor';

export const SHOT_ARCHETYPES: readonly ShotArchetype[] = [
  'kinetic_hero',
  'split_compare',
  'metric_spotlight',
  'bento_showcase',
  'timeline_flow',
  'quote_cinema',
  'isometric_diagram',
  'visual_metaphor',
] as const;

export const ARCHETYPE_LABELS: Record<ShotArchetype, string> = {
  kinetic_hero: '动态大字',
  split_compare: '双栏对照',
  metric_spotlight: '大数聚焦',
  bento_showcase: 'Bento 矩阵',
  timeline_flow: '时间线推演',
  quote_cinema: '电影引语',
  isometric_diagram: '2.5D 图解',
  visual_metaphor: '意象画布',
};

/** 4 套电影级转场（同时兼容 Python/JSON 的下划线写法） */
export type ShotTransitionIn =
  | 'mask-wipe'
  | 'zoom-through'
  | 'light-sweep'
  | 'cross-slide'
  | 'mask_wipe'
  | 'zoom_through'
  | 'light_sweep'
  | 'cross_slide';

export type CanonicalTransitionIn = 'mask-wipe' | 'zoom-through' | 'light-sweep' | 'cross-slide';

export const SHOT_TRANSITIONS: readonly CanonicalTransitionIn[] = [
  'mask-wipe',
  'zoom-through',
  'light-sweep',
  'cross-slide',
] as const;

export const normalizeShotTransitionIn = (value?: ShotTransitionIn | string | null): CanonicalTransitionIn => {
  const v = String(value || '').trim().toLowerCase().replace(/_/g, '-');
  return (SHOT_TRANSITIONS as readonly string[]).includes(v) ? (v as CanonicalTransitionIn) : 'mask-wipe';
};

export type CameraMove = 'dolly_in' | 'pan_soft' | 'tilt_3d' | 'static_lock';

export type VisualCard = {
  title: string;
  detail?: string;
  tag?: string;
  value?: string;
};

export type VisualMetric = {
  value: number;
  prefix?: string;
  suffix?: string;
  decimals?: number;
  label: string;
  trend?: string;
};

export type VisualStep = {
  label: string;
  detail?: string;
};

export type VisualCompareSide = {
  title: string;
  points: string[];
};

export type VisualQuote = {
  text: string;
  author?: string;
  source?: string;
};

/** 强类型视觉载荷：8 套原型共用的结构化数据槽位（无裸 SVG、无药丸堆砌） */
export type VisualPayload = {
  kicker?: string;
  headline?: string;
  emphasisWords?: string[];
  cards?: VisualCard[];
  metric?: VisualMetric | null;
  steps?: VisualStep[];
  compareLeft?: VisualCompareSide;
  compareRight?: VisualCompareSide;
  compare?: {left: VisualCompareSide; right: VisualCompareSide};
  quote?: VisualQuote | null;
  mediaBackdrop?: string | null;
  motif?: string;
};

export type DirectorShot = {
  id: string;
  sceneId: string;
  sceneIndex: number;
  shotIndex: number;
  shotCount: number;
  startFrame: number;
  durationInFrames: number;
  text: string;
  events: {
    name: string;
    frame: number;
    sound?: string;
    intensity?: number;
    pan?: number;
  }[];
  kind: 'opening' | 'explain' | 'summary';
  variant: number;
  /** 新版美学导演扩展字段（旧 director_plan.json 缺省时由 ShotStage 做确定性映射） */
  archetype?: ShotArchetype;
  transitionIn?: ShotTransitionIn;
  cameraMove?: CameraMove;
  beatAccentFrames?: number[];
  visualPayload?: VisualPayload;
};

/** 所有 8 套镜头原型组件共用的 Props 签名 */
export type ArchetypeComponentProps = {
  shot: DirectorShot;
  payload: VisualPayload;
  theme: VisualTheme;
  globalShotIndex?: number;
  totalShots?: number;
};

export type ChoreoStep = {
  index: number;
  kind: 'node' | 'compare' | 'keyword';
  label: string;
  detail: string;
  triggerFrame: number;
  highlightEndFrame: number;
  matchedWord?: boolean;
};

export type ChoreoCallout = {
  text: string;
  startFrame: number;
  endFrame: number;
};

export type SceneChoreography = {
  sceneId: string;
  sceneIndex: number;
  type: SceneType;
  startFrame: number;
  durationInFrames: number;
  transition: 'zoom-cut' | 'slide-left' | 'wipe-up' | 'slide-right' | 'scale-drop';
  steps: ChoreoStep[];
  callouts: ChoreoCallout[];
};

export type RhythmData = {
  bpm: number;
  beatFrames: number[];
  downbeatFrames: number[];
};

export type DirectorPlan = {
  metadata: {
    title: string;
    fps: number;
    totalFrames: number;
    shotCount: number;
    visualStyle: string;
    visualStyleName?: string;
    customAccent?: string | null;
    bpm?: number;
    language?: string;
    soundDesign: string;
  };
  artDirection: ArtDirection;
  themeTokens?: Record<string, unknown>;
  rhythm?: RhythmData;
  choreography?: SceneChoreography[];
  shots: DirectorShot[];
};
