import React, {useId} from 'react';
import {AbsoluteFill, interpolate} from 'remotion';
import {
  EASING,
  beatImpulse,
  cinemaSpring,
  sanitizeSvgId,
  slideOffset,
} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

const TIME_STREAMS = [
  {
    id: 'stream-alpha',
    label: '01 · 底层规则',
    path: 'M 690 492 C 890 420, 1080 310, 1460 250',
    length: 840,
    delay: 10,
    ticks: [
      {x: 920, y: 392},
      {x: 1150, y: 312},
      {x: 1360, y: 266},
    ],
  },
  {
    id: 'stream-beta',
    label: '02 · 能量折射',
    path: 'M 716 534 C 940 532, 1140 538, 1490 540',
    length: 800,
    delay: 20,
    ticks: [
      {x: 940, y: 534},
      {x: 1170, y: 537},
      {x: 1390, y: 540},
    ],
  },
  {
    id: 'stream-gamma',
    label: '03 · 秩序显现',
    path: 'M 684 576 C 890 652, 1090 755, 1460 826',
    length: 860,
    delay: 30,
    ticks: [
      {x: 920, y: 670},
      {x: 1150, y: 754},
      {x: 1360, y: 808},
    ],
  },
] as const;

export const Segment01: React.FC<SegmentRenderProps> = ({
  segmentFrame,
  durationInFrames,
  fps,
  theme,
  beatAccentFrames,
  segment,
  artBible,
}) => {
  const rawUid = useId();
  const beamGradId = sanitizeSvgId(rawUid, 'prism-beam');
  const prismGradId = sanitizeSvgId(rawUid, 'prism-glass');

  const prismEnter = cinemaSpring(segmentFrame, fps, 0, 42);
  const noteEnter = cinemaSpring(segmentFrame, fps, 16, 44);
  const pulse = beatImpulse(segmentFrame, beatAccentFrames, 5.0);

  const prismTilt = -12 + Math.sin(segmentFrame / 28) * 1.8 + pulse * 1.4;
  const prismScale = 0.88 + prismEnter * 0.12 + pulse * 0.025;
  const incidentDraw = interpolate(segmentFrame, [0, 34], [520, 0], {
    easing: EASING.cinema,
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const noteShiftX = slideOffset(noteEnter, 56, 'cinema');
  const progressRatio = Math.min(1, Math.max(0, segmentFrame / Math.max(1, durationInFrames)));

  return (
    <AbsoluteFill
      style={{
        background: theme.bgGradient,
        color: theme.text,
        fontFamily: theme.fontBody,
        overflow: 'hidden',
      }}
    >
      <svg
        viewBox="0 0 1920 1080"
        width="100%"
        height="100%"
        style={{position: 'absolute', inset: 0}}
      >
        <defs>
          <linearGradient id={prismGradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={theme.accentBright} stopOpacity={0.34} />
            <stop offset="55%" stopColor={theme.accent} stopOpacity={0.14} />
            <stop offset="100%" stopColor={theme.accentSecondary} stopOpacity={0.28} />
          </linearGradient>
          <linearGradient id={beamGradId} x1="0%" y1="50%" x2="100%" y2="50%">
            <stop offset="0%" stopColor={theme.accentBright} stopOpacity={0.95} />
            <stop offset="65%" stopColor={theme.accent} stopOpacity={0.78} />
            <stop offset="100%" stopColor={theme.accentSecondary} stopOpacity={0.2} />
          </linearGradient>
        </defs>

        <line
          x1={110}
          y1={568}
          x2={560}
          y2={534}
          stroke={theme.accentBright}
          strokeWidth={4 + pulse * 2}
          strokeDasharray={520}
          strokeDashoffset={incidentDraw}
          strokeLinecap="round"
        />

        {TIME_STREAMS.map((stream, index) => {
          const grow = cinemaSpring(segmentFrame, fps, stream.delay, 52);
          const dashOffset = stream.length * (1 - grow);
          const strokeWidth = 3.2 + (index === 1 ? 1.2 : 0) + pulse * 1.8;

          return (
            <React.Fragment key={stream.id}>
              <path
                d={stream.path}
                fill="none"
                stroke={`url(#${beamGradId})`}
                strokeWidth={strokeWidth}
                strokeDasharray={stream.length}
                strokeDashoffset={dashOffset}
                strokeLinecap="round"
              />
              {stream.ticks.map((tick, tickIndex) => {
                const tickAppear = cinemaSpring(
                  segmentFrame,
                  fps,
                  stream.delay + 18 + tickIndex * 8,
                  26,
                );
                const tickLen = 18 * tickAppear + pulse * 4;
                return (
                  <line
                    key={`${stream.id}-${tickIndex}`}
                    x1={tick.x}
                    y1={tick.y - tickLen}
                    x2={tick.x}
                    y2={tick.y + tickLen}
                    stroke={theme.accentBright}
                    strokeWidth={1.8}
                    opacity={tickAppear * 0.85}
                  />
                );
              })}
            </React.Fragment>
          );
        })}

        <polygon
          points="590,320 755,548 535,735"
          fill={`url(#${prismGradId})`}
          stroke={theme.accentBright}
          strokeWidth={2.5}
          transform={`translate(620 535) rotate(${prismTilt.toFixed(2)}) scale(${prismScale.toFixed(3)}) translate(-620 -535)`}
        />
        <polygon
          points="598,356 716,544 558,696"
          fill="none"
          stroke={theme.borderActive}
          strokeWidth={1.2}
          opacity={0.7}
          transform={`translate(620 535) rotate(${(prismTilt * 0.85).toFixed(2)}) scale(${(prismScale * 0.96).toFixed(3)}) translate(-620 -535)`}
        />
      </svg>

      <aside
        style={{
          position: 'absolute',
          right: 124,
          top: 168,
          width: 470,
          transform: `translate3d(${noteShiftX}px, 0, 0)`,
        }}
      >
        <figure style={{margin: 0}}>
          <figcaption
            style={{
              fontFamily: theme.fontMono,
              fontSize: 16,
              letterSpacing: '0.24em',
              color: theme.accent,
              textTransform: 'uppercase',
              marginBottom: 18,
            }}
          >
            {artBible.motif ?? 'ORDER & EMERGENCE'} · 01
          </figcaption>
          <p
            style={{
              margin: 0,
              fontFamily: theme.fontDisplay,
              fontSize: 58,
              lineHeight: 1.18,
              fontWeight: theme.headlineWeight,
              letterSpacing: `${theme.headlineTracking}em`,
              color: theme.text,
            }}
          >
            {segment.title}
          </p>
          <p
            style={{
              marginTop: 28,
              marginBottom: 0,
              fontSize: 22,
              lineHeight: 1.6,
              color: theme.muted,
            }}
          >
            一束白光穿过倾斜棱镜，拆解出三条可量化的时间流刻度。
          </p>
          <p
            style={{
              marginTop: 34,
              marginBottom: 0,
              fontFamily: theme.fontMono,
              fontSize: 15,
              color: theme.accentBright,
              backgroundImage: `linear-gradient(90deg, ${theme.accent} ${Math.round(progressRatio * 100)}%, transparent ${Math.round(progressRatio * 100)}%)`,
              backgroundRepeat: 'no-repeat',
              backgroundSize: '100% 2px',
              backgroundPosition: '0 100%',
              paddingBottom: 12,
            }}
          >
            PHASE 01 / PRISM REFRACTION · {Math.round(progressRatio * 100)}%
          </p>
        </figure>
      </aside>
    </AbsoluteFill>
  );
};

export default Segment01;
