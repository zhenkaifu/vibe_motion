import React from 'react';
import {Composition} from 'remotion';
import {DirectedVideo, type DirectedVideoProps} from './DirectedVideo';
import type {DirectorPlan} from './director/types';
import directorPlanJson from '../public/director_plan.json';

const initialDirectorPlan = directorPlanJson as unknown as DirectorPlan;

const fallbackMetadata = {
  fps: 30,
  width: 1920,
  height: 1080,
  totalFrames: 540,
};

const calculateDirectedMetadata = ({props}: {props: DirectedVideoProps}) => {
  const meta = props?.plan?.metadata;
  return {
    durationInFrames: Math.max(1, meta?.totalFrames || fallbackMetadata.totalFrames),
    fps: meta?.fps || fallbackMetadata.fps,
    width: meta?.width || fallbackMetadata.width,
    height: meta?.height || fallbackMetadata.height,
  };
};

export const Root: React.FC = () => {
  const meta = initialDirectorPlan?.metadata ?? fallbackMetadata;
  return (
    <Composition
      id="DirectedVideo"
      component={DirectedVideo}
      defaultProps={{plan: initialDirectorPlan}}
      durationInFrames={Math.max(1, meta.totalFrames || fallbackMetadata.totalFrames)}
      fps={meta.fps || fallbackMetadata.fps}
      width={meta.width || fallbackMetadata.width}
      height={meta.height || fallbackMetadata.height}
      calculateMetadata={calculateDirectedMetadata}
    />
  );
};
