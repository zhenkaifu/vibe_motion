import type {ArtDirection, SceneType} from '../types';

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
    soundDesign: string;
  };
  artDirection: ArtDirection;
  rhythm?: RhythmData;
  choreography?: SceneChoreography[];
  shots: DirectorShot[];
};
