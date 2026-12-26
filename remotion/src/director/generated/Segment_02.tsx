import React from 'react';
import {AbsoluteFill, interpolate} from 'remotion';
import {
  EASING,
  beatImpulse,
  popScale,
  snappySpring,
  staggerDelay,
} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

const MATRIX_NODES = [
  {code: 'N-01', weight: 0.42, gain: '+14%'},
  {code: 'N-02', weight: 0.68, gain: '+28%'},
  {code: 'N-03', weight: 0.54, gain: '+19%'},
  {code: 'N-04', weight: 0.81, gain: '+46%'},
  {code: 'N-05', weight: 0.94, gain: '+72%'},
  {code: 'N-06', weight: 0.77, gain: '+39%'},
  {code: 'N-07', weight: 0.61, gain: '+24%'},
  {code: 'N-08', weight: 0.88, gain: '+63%'},
  {code: 'N-09', weight: 0.97, gain: '+89%'},
] as const;

const TRANSITION_METRICS = [
  {name: '局部邻域感知', target: 0.76, tag: 'LOCAL'},
  {name: '反馈链路叠加', target: 0.88, tag: 'CASCADE'},
  {name: '全局结构涌现', target: 0.96, tag: 'EMERGE'},
] as const;

export const Segment02: React.FC<SegmentRenderProps> = ({
  segmentFrame,
  fps,
  theme,
  beatAccentFrames,
  segment,
}) => {
  const pulse = beatImpulse(segmentFrame, beatAccentFrames, 4.4);
  const stageReveal = snappySpring(segmentFrame, fps, 0, 32);
  const tiltY = interpolate(stageReveal, [0, 1], [-18, -8], {
    easing: EASING.outExpo,
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const tiltX = 6 + Math.cos(segmentFrame / 26) * 1.6;

  return (
    <AbsoluteFill
      style={{
        background: theme.bgGradient,
        color: theme.text,
        fontFamily: theme.fontBody,
        padding: '112px 128px',
        perspective: '1320px',
        overflow: 'hidden',
      }}
    >
      <section
        style={{
          width: '100%',
          height: '100%',
          display: 'grid',
          gridTemplateColumns: '1.15fr 0.85fr',
          columnGap: 72,
          alignItems: 'center',
        }}
      >
        <article
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
            gap: 22,
            transform: `perspective(1200px) rotateY(${tiltY.toFixed(2)}deg) rotateX(${tiltX.toFixed(2)}deg)`,
            transformStyle: 'preserve-3d',
          }}
        >
          {MATRIX_NODES.map((node, index) => {
            const delay = staggerDelay(index, 4, 36);
            const springVal = snappySpring(segmentFrame, fps, delay, 30);
            const liftY = (1 - springVal) * 68;
            const tileScale = popScale(springVal, 0.84, 1, 'outExpo') + (index === 4 ? pulse * 0.04 : 0);
            const fillRatio = interpolate(
              segmentFrame - delay,
              [0, 48],
              [0.08, node.weight],
              {
                easing: EASING.outExpo,
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              },
            );
            const isCore = index === 4 || index === 8;

            return (
              <dl
                key={node.code}
                style={{
                  margin: 0,
                  padding: '24px 22px',
                  borderRadius: 16,
                  background: isCore ? theme.surfaceActive : theme.surface,
                  border: `1px solid ${isCore ? theme.borderActive : theme.border}`,
                  backdropFilter: 'blur(12px)',
                  boxShadow: isCore ? `0 18px 44px ${theme.accentGlow}` : 'none',
                  transform: `translate3d(0, ${liftY.toFixed(1)}px, ${(isCore ? 26 : 0).toFixed(0)}px) scale(${tileScale.toFixed(3)})`,
                }}
              >
                <dt
                  style={{
                    fontFamily: theme.fontMono,
                    fontSize: 14,
                    letterSpacing: '0.16em',
                    color: isCore ? theme.accentBright : theme.muted,
                  }}
                >
                  {node.code}
                </dt>
                <dd
                  style={{
                    margin: '14px 0 18px 0',
                    fontFamily: theme.fontDisplay,
                    fontSize: 34,
                    fontWeight: 700,
                    color: isCore ? theme.accentBright : theme.text,
                  }}
                >
                  {node.gain}
                </dd>
                <dd
                  style={{
                    margin: 0,
                    height: 6,
                    borderRadius: 999,
                    background: theme.border,
                    overflow: 'hidden',
                  }}
                >
                  <span
                    style={{
                      display: 'block',
                      width: '100%',
                      height: '100%',
                      borderRadius: 999,
                      background: isCore ? theme.accentBright : theme.accent,
                      transformOrigin: '0% 50%',
                      transform: `scaleX(${fillRatio.toFixed(3)})`,
                    }}
                  />
                </dd>
              </dl>
            );
          })}
        </article>

        <article
          style={{
            padding: '44px 40px',
            borderRadius: 20,
            background: theme.surface,
            border: `1px solid ${theme.border}`,
            backdropFilter: 'blur(16px)',
            transform: `translate3d(${((1 - stageReveal) * 54).toFixed(1)}px, 0, 0)`,
          }}
        >
          <h3
            style={{
              margin: 0,
              fontFamily: theme.fontMono,
              fontSize: 15,
              letterSpacing: '0.2em',
              color: theme.accent,
            }}
          >
            SIGNAL MATRIX · 02
          </h3>
          <h2
            style={{
              margin: '16px 0 32px 0',
              fontFamily: theme.fontDisplay,
              fontSize: 50,
              lineHeight: 1.18,
              fontWeight: theme.headlineWeight,
              letterSpacing: `${theme.headlineTracking}em`,
            }}
          >
            {segment.title}
          </h2>

          <dl style={{margin: 0, display: 'grid', rowGap: 26}}>
            {TRANSITION_METRICS.map((metric, idx) => {
              const barSpring = snappySpring(segmentFrame, fps, 14 + idx * 10, 38);
              const barScale = interpolate(barSpring, [0, 1], [0.05, metric.target], {
                easing: EASING.outExpo,
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              });
              return (
                <React.Fragment key={metric.tag}>
                  <dt
                    style={{
                      display: 'grid',
                      gridTemplateColumns: '1fr auto',
                      fontSize: 20,
                      color: theme.text,
                      marginBottom: 8,
                    }}
                  >
                    <span>{metric.name}</span>
                    <span style={{fontFamily: theme.fontMono, color: theme.accentBright}}>
                      {Math.round(barScale * 100)}%
                    </span>
                  </dt>
                  <dd
                    style={{
                      margin: 0,
                      height: 10,
                      borderRadius: 999,
                      background: theme.border,
                      overflow: 'hidden',
                    }}
                  >
                    <span
                      style={{
                        display: 'block',
                        width: '100%',
                        height: '100%',
                        borderRadius: 999,
                        background: idx === 2 ? theme.accentBright : theme.accent,
                        transformOrigin: '0% 50%',
                        transform: `scaleX(${(barScale + pulse * 0.02).toFixed(3)})`,
                      }}
                    />
                  </dd>
                </React.Fragment>
              );
            })}
          </dl>
        </article>
      </section>
    </AbsoluteFill>
  );
};

export default Segment02;
