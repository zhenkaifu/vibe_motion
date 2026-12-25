import type React from 'react';
import type {VisualTheme} from './themes';

export type VisualStyleId =
  | 'vox_magazine'
  | 'apple_minimal'
  | 'black_gold_cinema'
  | 'deep_space_tech';

export type TransitionType =
  | 'mask-wipe'
  | 'zoom-through'
  | 'light-sweep'
  | 'cross-slide';

export type GlobalArtBible = {
  themeId: VisualStyleId;
  narrativeTone: string;
  colorDirectives: string;
  typographyRule: string;
  motionRule: string;
  seed: number;
  motif?: string;
};

export type DirectorWordTiming = {
  text: string;
  startFrame: number;
  endFrame: number;
};

export type DirectorShot = {
  id: string;
  startOffsetFrame: number;
  durationInFrames: number;
  text: string;
  words?: DirectorWordTiming[];
  emphasis?: string[];
};

export type DirectorSegment = {
  id: string;
  index: number;
  title: string;
  startFrame: number;
  durationInFrames: number;
  transitionIn: TransitionType;
  assignedVisualConcept: string;
  assignedComposition: string;
  assignedMotion: string;
  beatAccentFrames: number[];
  shots: DirectorShot[];
};

export type DirectorPlanMetadata = {
  fps: number;
  width: number;
  height: number;
  totalFrames: number;
  visualStyle: VisualStyleId;
  jobId: string;
  customAccent?: string | null;
  language?: string;
  hasAudio?: boolean;
  audioFile?: string;
  hasBgm?: boolean;
  bgmFile?: string;
  bgmVolume?: number;
  hasAnimationSfx?: boolean;
  animationSfxFile?: string;
  animationSfxVolume?: number;
  hasSoundscape?: boolean;
  soundscapeFile?: string;
  soundscapeVolume?: number;
  hasTransitionSfx?: boolean;
  transitionSfxFile?: string;
};

export type DirectorPlan = {
  metadata: DirectorPlanMetadata;
  artBible: GlobalArtBible;
  segments: DirectorSegment[];
};

export type SegmentRenderProps = {
  segmentFrame: number;
  durationInFrames: number;
  fps: number;
  width: number;
  height: number;
  theme: VisualTheme;
  beatAccentFrames: number[];
  shots: DirectorShot[];
  segment: DirectorSegment;
  artBible: GlobalArtBible;
};

export type SegmentComponent = React.FC<SegmentRenderProps>;
