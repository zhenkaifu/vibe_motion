export type SceneType = 'hero' | 'compare' | 'flow' | 'text';

export type VisualItem = {label: string; value: string};
export type SceneVisual = {
  symbol: 'network' | 'brain' | 'chip' | 'database' | 'globe' | 'shield' | 'atom' | 'generic';
  items: VisualItem[];
  nodes: {label: string}[];
  keywords: string[];
};

export type ArtDomain = 'humanities' | 'math' | 'science' | 'technology' | 'general';
export type ArtDirection = {
  domain: ArtDomain;
  thesis: string;
  motif: string;
  seed: number;
};
export type ArtElement = {
  kind: 'path' | 'rect' | 'circle' | 'ellipse' | 'line' | 'polygon' | 'text';
  role: 'gold' | 'ivory' | 'copper' | 'umber' | 'charcoal' | 'smoke';
  style: 'fill' | 'stroke' | 'wash';
  animation: 'draw' | 'fade' | 'rise' | 'float';
  delay: number;
  opacity: number;
  d?: string;
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  rx?: number;
  ry?: number;
  cx?: number;
  cy?: number;
  r?: number;
  x1?: number;
  y1?: number;
  x2?: number;
  y2?: number;
  points?: string;
  content?: string;
  fontSize?: number;
  anchor?: 'start' | 'middle' | 'end';
};
export type SceneArt = {
  medium: 'painting' | 'geometry' | 'diagram';
  composition: 'full' | 'left' | 'right' | 'center' | 'split' | 'diagonal';
  camera: 'push' | 'pull' | 'pan-left' | 'pan-right' | 'rise';
  motif: string;
  elements: ArtElement[];
};

export type SoundEffectType = 'whoosh' | 'rise' | 'chime' | 'pulse' | 'click' | 'success';
export type SoundCue = {
  type: SoundEffectType;
  at: number;
  intensity: number;
  pan: number;
};
export type SceneSound = {
  ambience: 'calm' | 'curious' | 'focused' | 'warm' | 'tense' | 'bright';
  effects: SoundCue[];
};

export type Scene = {
  id: string;
  type: SceneType;
  title: string;
  subtitle: string;
  narration: string;
  visual: SceneVisual;
  art: SceneArt;
  sound: SceneSound;
  startFrame: number;
  durationInFrames: number;
  audioStartFrame: number;
  audioEndFrame: number;
};

export type SubtitleWord = {text: string; startFrame: number; endFrame: number};
export type SubtitleCue = {
  sceneId: string;
  startFrame: number;
  endFrame: number;
  words: SubtitleWord[];
};

export type Timeline = {
  metadata: {
    title: string;
    language: string;
    fps: number;
    width: number;
    height: number;
    totalFrames: number;
    durationSeconds: number;
    hasAudio: boolean;
    audioFile: string;
    hasBgm: boolean;
    bgmFile: string;
    bgmVolume: number;
    hasTransitionSfx: boolean;
    transitionSfxFile: string;
    hasSoundscape: boolean;
    soundscapeFile: string;
    soundscapeVolume: number;
    hasAnimationSfx?: boolean;
    animationSfxFile?: string;
    animationSfxVolume?: number;
    soundEffectCount: number;
    soundCues: {sceneId: string; type: SoundEffectType; frame: number; intensity: number; pan: number}[];
    voice?: string;
    rate?: string;
  };
  artDirection: ArtDirection;
  scenes: Scene[];
  subtitles: SubtitleCue[];
};

export type VideoProps = {timeline: Timeline};
