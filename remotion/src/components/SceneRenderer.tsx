import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import type {Scene} from '../types';
import {HeroTitleScene} from './scenes/HeroTitleScene';
import {CompareGridScene} from './scenes/CompareGridScene';
import {FlowPulseScene} from './scenes/FlowPulseScene';
import {TextMorphScene} from './scenes/TextMorphScene';

export const SceneRenderer: React.FC<{scene: Scene; index: number}> = ({scene, index}) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(
    frame,
    [Math.max(0, scene.durationInFrames - 10), scene.durationInFrames - 1],
    [1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );
  const props = {scene, index};
  return (
    <div style={{position: 'absolute', inset: 0, opacity}}>
      {scene.type === 'hero' ? <HeroTitleScene {...props} /> : null}
      {scene.type === 'compare' ? <CompareGridScene {...props} /> : null}
      {scene.type === 'flow' ? <FlowPulseScene {...props} /> : null}
      {scene.type === 'text' ? <TextMorphScene {...props} /> : null}
    </div>
  );
};
