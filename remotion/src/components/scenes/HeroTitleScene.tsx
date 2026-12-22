import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../../types';
import {GeometricSymbol} from '../GeometricSymbol';
import {GOLD, PALE_GOLD} from '../NeonSvgFilter';

export const HeroTitleScene: React.FC<{scene: Scene; index: number}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const titleIn = spring({frame, fps, config: {damping: 18, stiffness: 72}});
  const symbolIn = spring({frame: frame - 10, fps, config: {damping: 20, stiffness: 80}});
  const keywords = scene.visual.keywords.length ? scene.visual.keywords : ['观察', '理解', '原理'];
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <div style={{
        position: 'absolute', top: 102, left: 120, right: 120, textAlign: 'center',
        opacity: titleIn, transform: `translateY(${interpolate(titleIn, [0, 1], [45, 0])}px)`,
      }}>
        <div style={{color: GOLD, fontFamily: 'Noto Sans SC, sans-serif', fontSize: 19, letterSpacing: 9, marginBottom: 25}}>AI EXPLAINER</div>
        <div style={{
          color: PALE_GOLD, fontFamily: 'Noto Serif SC, Songti SC, STSong, serif',
          fontWeight: 800, fontSize: 88, lineHeight: 1.18,
          textShadow: '0 0 38px rgba(245,158,11,0.42)',
        }}>{scene.title}</div>
        <div style={{color: '#E7E5E4', fontFamily: 'Noto Sans SC, sans-serif', fontSize: 29, marginTop: 24, letterSpacing: 2}}>{scene.subtitle}</div>
      </div>
      <div style={{
        position: 'absolute', left: '50%', top: 365, width: 320, height: 320,
        marginLeft: -160, opacity: symbolIn, transform: `scale(${interpolate(symbolIn, [0, 1], [0.72, 1])}) rotate(${interpolate(symbolIn, [0, 1], [-8, 0])}deg)`,
      }}><GeometricSymbol symbol={scene.visual.symbol} frame={frame} size={320} /></div>
      <div style={{position: 'absolute', left: 260, right: 260, top: 755, display: 'flex', justifyContent: 'center', gap: 34}}>
        {keywords.map((keyword, index) => {
          const enter = spring({frame: frame - 24 - index * 7, fps, config: {damping: 20}});
          return <div key={keyword} style={{
            opacity: enter, color: index === 0 ? PALE_GOLD : '#D6D3D1',
            borderTop: `1px solid ${index === 0 ? GOLD : 'rgba(245,158,11,0.35)'}`,
            padding: '16px 26px 0', minWidth: 110, textAlign: 'center',
            fontFamily: 'Noto Sans SC, sans-serif', fontSize: 25, letterSpacing: 3,
            transform: `translateY(${interpolate(enter, [0, 1], [20, 0])}px)`,
          }}>{keyword}</div>;
        })}
      </div>
    </div>
  );
};
