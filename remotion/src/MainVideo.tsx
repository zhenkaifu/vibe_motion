import React from 'react';
import {AbsoluteFill, Audio, Sequence, staticFile} from 'remotion';
import type {VideoProps} from './types';
import {AmbientParticles} from './components/AmbientParticles';
import {NeonSvgFilter} from './components/NeonSvgFilter';
import {SceneRenderer} from './components/SceneRenderer';
import {KineticSubtitles} from './components/KineticSubtitles';

export const MainVideo: React.FC<VideoProps> = ({timeline}) => {
  const {metadata} = timeline;
  return (
    <AbsoluteFill style={{
      backgroundColor: '#050505',
      backgroundImage: 'radial-gradient(circle at 50% 42%, rgba(120,53,15,0.2) 0%, rgba(5,5,5,0.9) 48%, #050505 78%)',
      color: 'white',
    }}>
      <style>{`
        @font-face {
          font-family: 'Noto Sans SC';
          src: url('${staticFile('fonts/NotoSansSC.ttf')}') format('truetype');
          font-weight: 100 900;
          font-display: block;
        }
        * { -webkit-font-smoothing: antialiased; }
      `}</style>
      <NeonSvgFilter />
      <AmbientParticles />
      {metadata.hasAudio ? <Audio src={staticFile(metadata.audioFile)} /> : null}
      {metadata.hasSoundscape ? <Audio src={staticFile(metadata.soundscapeFile)} volume={metadata.soundscapeVolume} /> : null}
      {metadata.hasBgm ? <Audio src={staticFile(metadata.bgmFile)} volume={metadata.bgmVolume} loop /> : null}
      {timeline.scenes.map((scene, index) => (
        <Sequence key={scene.id} from={scene.startFrame} durationInFrames={scene.durationInFrames}>
          <SceneRenderer scene={scene} index={index} />
          {metadata.hasTransitionSfx && index > 0 ? <Audio src={staticFile(metadata.transitionSfxFile)} volume={0.16} /> : null}
        </Sequence>
      ))}
      <KineticSubtitles cues={timeline.subtitles} language={metadata.language} />
      <div style={{
        position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 30,
        boxShadow: 'inset 0 0 180px rgba(0,0,0,0.66)',
      }} />
    </AbsoluteFill>
  );
};
