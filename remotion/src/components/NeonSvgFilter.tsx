import React from 'react';
import {interpolate} from 'remotion';

export const GOLD = '#F59E0B';
export const PALE_GOLD = '#FEF3C7';
export const BACKGROUND = '#050505';

export const NeonSvgFilter: React.FC = () => (
  <svg width="0" height="0" style={{position: 'absolute', pointerEvents: 'none'}} aria-hidden="true">
    <defs>
      <filter id="neon-glow" x="-80%" y="-80%" width="260%" height="260%" colorInterpolationFilters="sRGB">
        <feGaussianBlur in="SourceGraphic" stdDeviation="10" result="wideBlur" />
        <feComponentTransfer in="wideBlur" result="softGlow">
          <feFuncA type="linear" slope="0.34" />
        </feComponentTransfer>
        <feGaussianBlur in="SourceGraphic" stdDeviation="4" result="blur" />
        <feMerge>
          <feMergeNode in="softGlow" />
          <feMergeNode in="blur" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
    </defs>
  </svg>
);

export const drawProgress = (frame: number, start = 0, duration = 36) => interpolate(
  frame,
  [start, start + duration],
  [0, 1],
  {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
);

export const drawProps = (frame: number, start = 0, duration = 36) => ({
  pathLength: 1,
  strokeDasharray: '1 1',
  strokeDashoffset: 1 - drawProgress(frame, start, duration),
});
