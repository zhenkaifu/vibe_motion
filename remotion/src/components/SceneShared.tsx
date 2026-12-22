import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {GOLD} from './NeonSvgFilter';

export const SceneHeading: React.FC<{title: string; subtitle: string; index: number}> = ({title, subtitle, index}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 18, stiffness: 90}});
  return (
    <div style={{position: 'absolute', top: 76, left: 120, right: 120, textAlign: 'center', opacity: enter}}>
      <div style={{
        color: GOLD, fontFamily: 'Noto Sans SC, sans-serif', fontSize: 18,
        letterSpacing: 6, textTransform: 'uppercase', marginBottom: 20,
      }}>KNOWLEDGE / {String(index + 1).padStart(2, '0')}</div>
      <div style={{
        color: '#FEF3C7', fontFamily: 'Noto Serif SC, Songti SC, STSong, serif',
        fontWeight: 700, fontSize: 60, lineHeight: 1.2,
        textShadow: '0 0 30px rgba(245,158,11,0.28)',
        transform: `translateY(${interpolate(enter, [0, 1], [28, 0])}px)`,
      }}>{title}</div>
      {subtitle ? <div style={{
        marginTop: 18, color: '#D6D3D1', fontFamily: 'Noto Sans SC, sans-serif',
        fontSize: 25, lineHeight: 1.45, letterSpacing: 1,
      }}>{subtitle}</div> : null}
    </div>
  );
};
