import React from 'react';
import {Composition} from 'remotion';
import {MainVideo} from './MainVideo';
import {DirectedVideo} from './DirectedVideo';
import type {Timeline, VideoProps} from './types';
import type {DirectorPlan} from './director/types';
import timelineJson from '../public/timeline.json';
import directorPlanJson from '../public/director_plan.json';

const initialTimeline = timelineJson as Timeline;
const initialDirectorPlan = directorPlanJson as DirectorPlan;
const defaultProps: VideoProps = {timeline: initialTimeline};
const calculateMetadata = ({props}: {props: VideoProps}) => ({
  durationInFrames: props.timeline.metadata.totalFrames,
  fps: props.timeline.metadata.fps,
  width: props.timeline.metadata.width,
  height: props.timeline.metadata.height,
});

export const Root: React.FC = () => (
  <>
    <Composition
      id="MainVideo"
      component={MainVideo}
      defaultProps={defaultProps}
      durationInFrames={initialTimeline.metadata.totalFrames}
      fps={initialTimeline.metadata.fps}
      width={initialTimeline.metadata.width}
      height={initialTimeline.metadata.height}
      calculateMetadata={calculateMetadata}
    />
    <Composition
      id="DirectedVideo"
      component={DirectedVideo}
      defaultProps={{timeline: initialTimeline, plan: initialDirectorPlan}}
      durationInFrames={initialTimeline.metadata.totalFrames}
      fps={initialTimeline.metadata.fps}
      width={initialTimeline.metadata.width}
      height={initialTimeline.metadata.height}
      calculateMetadata={calculateMetadata}
    />
  </>
);
