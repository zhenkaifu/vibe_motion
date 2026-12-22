import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import type {VisualTheme} from './themes';
import type {RhythmData} from './types';

/** 丝滑连续电影级动态背景（彻底移除逐拍跳变/抽搐缩放，全程 30fps 零卡顿柔动） */
export const MotionBackground: React.FC<{
  theme: VisualTheme;
  seed: number;
  rhythm?: RhythmData;
}> = ({theme, seed}) => {
  const frame = useCurrentFrame();

  const driftX = (frame * 0.28) % 80;
  const driftY = (frame * 0.16) % 80;
  const breathe = Math.sin(frame * 0.022) * 0.035;
  const breathe2 = Math.cos(frame * 0.018) * 0.03;

  return (
    <AbsoluteFill style={{background: theme.bg, overflow: 'hidden'}}>
      <AbsoluteFill style={{background: theme.bgGradient}} />

      {/* 极缓柔光呼吸光斑（纯连续正弦，无任何突兀跳变） */}
      <div
        style={{
          position: 'absolute',
          right: -140,
          top: -160,
          width: 860,
          height: 860,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accentGlow} 0%, transparent 68%)`,
          opacity: (theme.isLight ? 0.36 : 0.56) + breathe * 1.4,
          transform: `scale(${1 + breathe})`,
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: -180,
          bottom: -220,
          width: 740,
          height: 740,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${theme.accentSecondary}28 0%, transparent 70%)`,
          opacity: (theme.isLight ? 0.24 : 0.42) + breathe2 * 1.2,
          transform: `scale(${1 + breathe2})`,
          pointerEvents: 'none',
        }}
      />

      {/* 风格专属细腻底纹 */}
      <svg width="1920" height="1080" style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}>
        <defs>
          {theme.pattern === 'grid' || theme.pattern === 'scan' ? (
            <pattern
              id={`grid-${theme.id}`}
              width="80"
              height="80"
              patternUnits="userSpaceOnUse"
              patternTransform={`translate(${driftX}, ${driftY})`}
            >
              <path d="M 80 0 L 0 0 0 80" fill="none" stroke={theme.gridColor} strokeWidth="1" />
            </pattern>
          ) : null}
          {theme.pattern === 'dots' || theme.pattern === 'clean' ? (
            <pattern
              id={`dots-${theme.id}`}
              width="36"
              height="36"
              patternUnits="userSpaceOnUse"
              patternTransform={`translate(${driftX * 0.25}, ${driftY * 0.25})`}
            >
              <circle cx="2" cy="2" r={theme.pattern === 'dots' ? 1.3 : 1.0} fill={theme.gridColor} />
            </pattern>
          ) : null}
        </defs>

        {theme.pattern === 'grid' || theme.pattern === 'scan' ? (
          <rect width="1920" height="1080" fill={`url(#grid-${theme.id})`} />
        ) : null}

        {theme.pattern === 'dots' || theme.pattern === 'clean' ? (
          <rect width="1920" height="1080" fill={`url(#dots-${theme.id})`} />
        ) : null}

        {theme.pattern === 'rings' ? (
          <g fill="none" stroke={theme.accent} strokeOpacity={0.07}>
            <circle cx={1540 + (seed % 60)} cy={260} r={430 + Math.sin(frame * 0.015) * 8} strokeWidth="1.1" />
            <circle cx={1540 + (seed % 60)} cy={260} r={600} strokeWidth="0.9" strokeDasharray="8 16" />
          </g>
        ) : null}

        {/* 轻柔慢速漂浮微粒 */}
        {Array.from({length: 18}, (_, i) => {
          const x = (i * 419 + seed * 17 + frame * 0.18) % 1920;
          const y = ((i * 227 + seed * 11) % 1080) + Math.sin(frame * 0.025 + i * 1.1) * 12;
          const r = i % 4 === 0 ? 2.2 : 1.3;
          return (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={r}
              fill={i % 3 === 0 ? theme.accent : theme.accentSecondary}
              opacity={(theme.isLight ? 0.14 : 0.22) + Math.sin(frame * 0.03 + i) * 0.06}
            />
          );
        })}
      </svg>

      {/* 电影级边缘柔和暗角 */}
      <AbsoluteFill
        style={{
          boxShadow: theme.isLight
            ? 'inset 0 0 110px rgba(20, 18, 14, 0.07)'
            : 'inset 0 0 210px rgba(0, 0, 0, 0.62)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};
