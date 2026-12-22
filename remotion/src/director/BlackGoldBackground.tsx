import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {LAB} from './theme';

export const BlackGoldBackground: React.FC<{seed: number}> = ({seed}) => {
  const frame = useCurrentFrame();
  const points = Array.from({length: 44}, (_, index) => ({
    x: (index * 347 + seed * 13) % 1920,
    y: (index * 191 + seed * 7) % 1080,
    phase: index * 0.73 + seed * 0.001,
  }));
  return (
    <AbsoluteFill style={{background: LAB.ink, overflow: 'hidden'}}>
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 67% 36%, #24170B 0%, #0D0906 40%, #050403 76%)'}} />
      <AbsoluteFill style={{background: 'linear-gradient(112deg, transparent 24%, rgba(216,170,80,0.035) 48%, transparent 67%)'}} />
      <svg width="1920" height="1080" style={{position: 'absolute', inset: 0}}>
        <g fill="none" stroke={LAB.cyan} strokeOpacity="0.075">
          <ellipse cx={1540 + (seed % 80)} cy="210" rx="620" ry="540" transform="rotate(-24 1540 210)" />
          <ellipse cx={1540 + (seed % 80)} cy="210" rx="480" ry="410" transform="rotate(-24 1540 210)" />
          <path d={`M-180 ${900 - seed % 120} Q700 ${420 + seed % 160} 2050 760`} />
        </g>
        {points.map((point, index) => {
          const drift = Math.sin(frame / 80 + point.phase) * 15;
          const opacity = 0.08 + (Math.sin(frame / 53 + point.phase) + 1) * 0.075;
          return <circle key={index} cx={point.x} cy={point.y + drift} r={index % 7 === 0 ? 2.1 : 1.1} fill={index % 5 === 0 ? LAB.cyanBright : LAB.cyan} opacity={opacity} />;
        })}
        <path d="M86 106H132M86 106V152M1834 106H1788M1834 106V152" stroke={LAB.cyan} strokeOpacity="0.32" strokeWidth="1.5" />
      </svg>
      <AbsoluteFill style={{boxShadow: 'inset 0 0 240px rgba(0,0,0,0.72)'}} />
    </AbsoluteFill>
  );
};
