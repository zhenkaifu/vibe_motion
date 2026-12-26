import React, {useId} from 'react';
import {AbsoluteFill} from 'remotion';
import {
  SPRING_BOUNCE,
  beatImpulse,
  bounceSpring,
  easeSpring,
  popScale,
  sanitizeSvgId,
} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

const ORBITAL_RINGS = [
  {radius: 170, delay: 4, strokeWidth: 2.2, opacity: 0.78},
  {radius: 268, delay: 12, strokeWidth: 1.6, opacity: 0.52},
  {radius: 368, delay: 20, strokeWidth: 1.2, opacity: 0.32},
] as const;

export const Segment03: React.FC<SegmentRenderProps> = ({
  segmentFrame,
  fps,
  theme,
  beatAccentFrames,
  segment,
  artBible,
}) => {
  const rawUid = useId();
  const haloId = sanitizeSvgId(rawUid, 'harmonic-halo');

  const pulse = beatImpulse(segmentFrame, beatAccentFrames, 5.2);
  const titlePop = easeSpring(segmentFrame, fps, SPRING_BOUNCE, 14, 46);
  const titleScale = popScale(titlePop, 0.88, 1, 'outExpo');

  // 阻尼钟摆谐振角（弧度）：随时间衰减并趋向平衡点
  const seconds = segmentFrame / Math.max(1, fps);
  const swingRad = Math.sin(seconds * 2.55) * Math.exp(-seconds * 0.28) * 0.56;
  const pivotX = 960;
  const pivotY = 176;
  const rodLength = 342;
  const bobX = pivotX + Math.sin(swingRad) * rodLength;
  const bobY = pivotY + Math.cos(swingRad) * rodLength;
  const swingDeg = (swingRad * 180) / Math.PI;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at 50% 48%, ${theme.accentGlow} 0%, ${theme.bg} 66%)`,
        color: theme.text,
        fontFamily: theme.fontBody,
        overflow: 'hidden',
      }}
    >
      <svg
        viewBox="0 0 1920 1080"
        width="100%"
        height="100%"
        style={{position: 'absolute', inset: 0, mixBlendMode: 'screen'}}
      >
        <radialGradient id={haloId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={theme.accentBright} stopOpacity={0.34} />
          <stop offset="60%" stopColor={theme.accent} stopOpacity={0.09} />
          <stop offset="100%" stopColor={theme.accent} stopOpacity={0} />
        </radialGradient>

        <circle cx={960} cy={520} r={410 + pulse * 18} fill={`url(#${haloId})`} />

        {ORBITAL_RINGS.map((ring, index) => {
          const expand = bounceSpring(segmentFrame, fps, ring.delay, 50);
          const dynamicRadius = ring.radius * (0.45 + 0.55 * expand) + pulse * (4 + index * 2);
          const nodeAngle = seconds * (0.42 - index * 0.1) + index * 2.1;
          const nodeX = 960 + Math.cos(nodeAngle) * dynamicRadius;
          const nodeY = 520 + Math.sin(nodeAngle) * dynamicRadius;

          return (
            <g key={ring.radius}>
              <circle
                cx={960}
                cy={520}
                r={dynamicRadius}
                fill="none"
                stroke={index === 0 ? theme.accentBright : theme.accent}
                strokeWidth={ring.strokeWidth}
                opacity={ring.opacity}
              />
              <circle
                cx={nodeX}
                cy={nodeY}
                r={5.5 + pulse * 2}
                fill={theme.accentBright}
                opacity={0.9}
              />
            </g>
          );
        })}

        <ellipse
          cx={960}
          cy={520}
          rx={240 + Math.abs(swingRad) * 140}
          ry={74 + pulse * 10}
          fill="none"
          stroke={theme.accentSecondary}
          strokeWidth={1.4}
          opacity={0.46}
          transform={`rotate(${(swingDeg * 0.35).toFixed(2)} 960 520)`}
        />

        <g>
          <rect
            x={pivotX - 42}
            y={pivotY - 4}
            width={84}
            height={8}
            rx={4}
            fill={theme.accentBright}
          />
          <rect
            x={pivotX - 1.5}
            y={pivotY}
            width={3}
            height={rodLength}
            fill={theme.accent}
            opacity={0.85}
            transform={`rotate(${(-swingDeg).toFixed(2)} ${pivotX} ${pivotY})`}
          />
          <circle
            cx={bobX}
            cy={bobY}
            r={24 + pulse * 4}
            fill={theme.accentBright}
            stroke={theme.text}
            strokeWidth={2}
          />
          <circle
            cx={bobX}
            cy={bobY}
            r={44 + pulse * 8}
            fill="none"
            stroke={theme.accent}
            strokeWidth={1.5}
            opacity={0.62}
          />
        </g>
      </svg>

      <blockquote
        style={{
          position: 'absolute',
          left: '50%',
          bottom: 132,
          margin: 0,
          textAlign: 'center',
          width: 960,
          transform: `translate3d(-50%, ${((1 - titlePop) * 32).toFixed(1)}px, 0) scale(${titleScale.toFixed(3)})`,
        }}
      >
        <small
          style={{
            display: 'block',
            fontFamily: theme.fontMono,
            fontSize: 16,
            letterSpacing: '0.28em',
            color: theme.accent,
            marginBottom: 16,
          }}
        >
          HARMONIC CONVERGENCE · {artBible.motif ?? 'ORDER & EMERGENCE'}
        </small>
        <strong
          style={{
            display: 'block',
            fontFamily: theme.fontDisplay,
            fontSize: 60,
            lineHeight: 1.15,
            fontWeight: theme.headlineWeight,
            letterSpacing: `${theme.headlineTracking}em`,
            color: theme.text,
          }}
        >
          {segment.title}
        </strong>
        <em
          style={{
            display: 'block',
            marginTop: 18,
            fontStyle: 'normal',
            fontSize: 22,
            color: theme.muted,
          }}
        >
          混沌归于节律，三层黄金轨收束为唯一平衡点。
        </em>
      </blockquote>
    </AbsoluteFill>
  );
};

export default Segment03;
