import React from 'react';
import { Composition } from 'remotion';
import timeline from './data/timeline.json';
import { sec2frame, FPS } from './beat';
import { Intro } from './Intro';
import { Sample } from './Sample';
import { SampleMusic } from './SampleMusic';
import { Full } from './Full';
import { Debug } from './Debug';
import { Clip15 } from './Clip15';

const VIDEO = { fps: FPS, width: 1920, height: 1080 } as const;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="Intro"
        component={Intro}
        durationInFrames={sec2frame(timeline.montage.end) + 8}
        {...VIDEO}
      />
      <Composition
        id="Sample"
        component={Sample}
        durationInFrames={sec2frame(timeline.segments[1].end) + 8}
        {...VIDEO}
      />
      <Composition
        id="SampleMusic"
        component={SampleMusic}
        durationInFrames={sec2frame(timeline.segments[1].end) + 8}
        {...VIDEO}
      />
      <Composition
        id="Full"
        component={Full}
        durationInFrames={sec2frame(timeline.total)}
        {...VIDEO}
      />
      <Composition
        id="Clip15"
        component={Clip15}
        durationInFrames={450}
        {...VIDEO}
      />
      <Composition
        id="Debug"
        component={Debug}
        durationInFrames={sec2frame(timeline.total)}
        {...VIDEO}
      />
    </>
  );
};
