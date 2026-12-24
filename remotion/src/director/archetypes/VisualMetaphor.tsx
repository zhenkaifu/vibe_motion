import React from 'react';
import {AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_CINEMA, easeSpring} from '../../motion/primitives';
import {MaskedRevealText, HighlightSweep, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps} from '../types';
import type {VisualTheme} from '../themes';
import {KickerLabel, useAccentPulse} from './shared';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 无底图时的高精分层几何光影母题（多层渐变、软光斑、细金线，绝非单层描边简笔画） */
const GeometricMotif: React.FC<{motif: string; theme: VisualTheme; progress: number; uid: string}> = ({motif, theme, progress, uid}) => {
  const rot = interpolate(progress, [0, 1], [-6, 4], {easing: Easing.inOut(Easing.sin)});
  const accent = theme.accent;
  const second = theme.accentSecondary;

  if (motif === 'wave') {
    return (
      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        <defs>
          <linearGradient id={`vm-wave-a-${uid}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity={theme.isLight ? 0.42 : 0.55} />
            <stop offset="100%" stopColor={second} stopOpacity={0} />
          </linearGradient>
          <linearGradient id={`vm-wave-b-${uid}`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor={second} stopOpacity={0} />
            <stop offset="65%" stopColor={accent} stopOpacity={0.35} />
            <stop offset="100%" stopColor={accent} stopOpacity={0} />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4].map((i) => {
          const y = 430 + i * 86 + Math.sin(progress * 3 + i) * 22;
          return (
            <path
              key={i}
              d={`M -80 ${y} C 360 ${y - 210}, 820 ${y + 180}, 1320 ${y - 60} S 1820 ${y - 160}, 2020 ${y - 40} L 2020 1180 L -80 1180 Z`}
              fill={`url(#vm-wave-a-${uid})`}
              opacity={0.55 - i * 0.07}
            />
          );
        })}
        <path
          d="M -60 520 C 420 290, 920 700, 1460 430 S 1840 360, 2020 390"
          fill="none"
          stroke={`url(#vm-wave-b-${uid})`}
          strokeWidth="3"
        />
      </svg>
    );
  }

  if (motif === 'prism') {
    return (
      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        <defs>
          <linearGradient id={`vm-prism-face-${uid}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#ffffff" stopOpacity={theme.isLight ? 0.55 : 0.24} />
            <stop offset="100%" stopColor={accent} stopOpacity={0.08} />
          </linearGradient>
          <linearGradient id={`vm-beam-${uid}`} x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor={accent} stopOpacity={0} />
            <stop offset="55%" stopColor={accent} stopOpacity={0.45} />
            <stop offset="100%" stopColor={second} stopOpacity={0.1} />
          </linearGradient>
        </defs>
        <polygon points="0,560 760,430 1180,330" fill={`url(#vm-beam-${uid})`} opacity={0.85} />
        <g transform={`rotate(${rot.toFixed(2)} 1260 460)`}>
          <polygon points="1260,170 1010,700 1510,700" fill={`url(#vm-prism-face-${uid})`} stroke={textAlpha(accent, 0.55)} strokeWidth="1.6" />
          <line x1="1260" y1="170" x2="1260" y2="700" stroke={textAlpha(accent, 0.28)} strokeWidth="1" />
        </g>
        {[0, 1, 2, 3].map((i) => (
          <polygon
            key={i}
            points={`1230,${470 + i * 14} 1920,${250 + i * 88} 1920,${290 + i * 88} 1240,${490 + i * 14}`}
            fill={[accent, second, accent, second][i]}
            opacity={0.22 - i * 0.03}
          />
        ))}
      </svg>
    );
  }

  if (motif === 'horizon' || motif === 'monolith') {
    return (
      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        <defs>
          <radialGradient id={`vm-sun-${uid}`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={theme.accentBright} stopOpacity={0.9} />
            <stop offset="45%" stopColor={accent} stopOpacity={0.45} />
            <stop offset="100%" stopColor={accent} stopOpacity={0} />
          </radialGradient>
          <linearGradient id={`vm-haze-${uid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity={0.22} />
            <stop offset="100%" stopColor={accent} stopOpacity={0} />
          </linearGradient>
        </defs>
        <circle cx="1320" cy="480" r="390" fill={`url(#vm-sun-${uid})`} />
        {[0, 1, 2, 3].map((i) => (
          <path
            key={i}
            d={`M -60 ${740 + i * 65} C 420 ${620 + i * 60}, 920 ${790 + i * 45}, 1980 ${640 + i * 70} L 1980 1140 L -60 1140 Z`}
            fill={`url(#vm-haze-${uid})`}
            opacity={0.85 - i * 0.15}
          />
        ))}
        {motif === 'monolith'
          ? [0, 1, 2].map((i) => (
              <rect
                key={i}
                x={1140 + i * 170}
                y={300 - i * 45}
                width={96}
                height={520 + i * 45}
                rx="6"
                fill={textAlpha(accent, 0.14 + i * 0.06)}
                stroke={textAlpha(accent, 0.42)}
                strokeWidth="1.2"
              />
            ))
          : null}
      </svg>
    );
  }

  // orbit / bloom：多层偏心轨道 + 发光天体节点 + 柔和径向光晕
  return (
    <div style={{position: 'absolute', inset: 0, transform: `rotate(${rot.toFixed(2)}deg)`, transformOrigin: '68% 44%'}}>
      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        <defs>
          <radialGradient id={`vm-core-${uid}`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={theme.accentBright} stopOpacity={0.95} />
            <stop offset="35%" stopColor={accent} stopOpacity={0.5} />
            <stop offset="100%" stopColor={accent} stopOpacity={0} />
          </radialGradient>
        </defs>
        <circle cx="1290" cy="470" r="360" fill={`url(#vm-core-${uid})`} />
        {[130, 215, 300, 385].map((r, i) => (
          <g key={r} transform={`rotate(${i * 24} 1290 470)`}>
            <ellipse
              cx="1290"
              cy="470"
              rx={r * 1.35}
              ry={r * 0.62}
              fill="none"
              stroke={textAlpha(i % 2 === 0 ? accent : second, 0.34 - i * 0.05)}
              strokeWidth={i === 0 ? 2 : 1.3}
            />
            <circle
              cx={1290 + r * 1.35 * Math.cos(i * 1.5 + progress * 2)}
              cy={470 + r * 0.62 * Math.sin(i * 1.5 + progress * 2)}
              r={i === 0 ? 12 : 8}
              fill={i % 2 === 0 ? accent : second}
            />
          </g>
        ))}
        <circle cx="1290" cy="470" r="44" fill={accent} opacity={0.9} />
        <circle cx="1290" cy="470" r="26" fill={theme.accentBright} />
      </svg>
    </div>
  );
};

/**
 * 精工意象画布（VisualMetaphor）
 *
 * - 若提供 mediaBackdrop：挂载氛围插画/底图并做 Ken Burns 慢推 + 电影渐变遮罩；
 * - 无底图时：渲染分层几何光影母题（orbit/wave/prism/horizon/monolith/bloom）；
 * - 前景主标题与强调词以不同视差位移叠加，形成前中后景分离的纪录片质感。
 */
export const VisualMetaphor: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const dur = Math.max(1, shot.durationInFrames);

  const backdrop = payload.mediaBackdrop && payload.mediaBackdrop.trim() ? payload.mediaBackdrop.trim() : null;
  const src = backdrop
    ? /^(https?:|\/api\/)/.test(backdrop)
      ? backdrop
      : staticFile(backdrop.replace(/^\/+/, ''))
    : null;

  const progress = interpolate(frame, [0, dur], [0, 1], {easing: Easing.bezier(0.35, 0, 0.3, 1), ...clamp});
  const kenBurnsScale = 1.05 + progress * 0.11;
  const bgShiftX = interpolate(progress, [0, 1], [-18, 18], {easing: Easing.out(Easing.quad)});
  const fgParallaxY = interpolate(progress, [0, 1], [26, 0], {easing: Easing.out(Easing.cubic)});
  const fgProgress = easeSpring(frame, fps, SPRING_CINEMA, 6, 40);
  const pulse = useAccentPulse(shot.beatAccentFrames);

  const headline = (payload.headline || shot.text || '').trim() || '核心意象';
  const kicker = (payload.kicker || 'VISUAL METAPHOR').trim();
  const emphasis = (payload.emphasisWords || []).filter(Boolean).slice(0, 2);

  // 前景遮罩渐变：确保任何底图上的标题都有高对比可读性
  const scrim = theme.isLight
    ? 'linear-gradient(90deg, rgba(247,246,242,0.92) 0%, rgba(247,246,242,0.66) 46%, rgba(247,246,242,0.12) 78%, rgba(247,246,242,0.32) 100%)'
    : 'linear-gradient(90deg, rgba(5,7,14,0.86) 0%, rgba(5,7,14,0.62) 44%, rgba(5,7,14,0.14) 78%, rgba(5,7,14,0.30) 100%)';

  return (
    <AbsoluteFill style={{overflow: 'hidden', color: theme.text, fontFamily: theme.fontBody}}>
      {/* 底层：Ken Burns 慢推底图或高精几何光影 */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          transform: `scale(${kenBurnsScale.toFixed(4)}) translateX(${bgShiftX.toFixed(2)}px)`,
          willChange: 'transform',
        }}
      >
        {src ? <Img src={src} style={{width: '100%', height: '100%', objectFit: 'cover'}} /> : <GeometricMotif motif={payload.motif || 'orbit'} theme={theme} progress={progress} uid={shot.id.replace(/[^a-zA-Z0-9_-]/g, '')} />}
      </div>

      {/* 中层：电影方向性渐变遮罩，给文字留出干净阅读面 */}
      <div aria-hidden style={{position: 'absolute', inset: 0, background: scrim, pointerEvents: 'none'}} />

      {/* 节拍微光脉冲 */}
      <div
        aria-hidden
        style={{
          position: 'absolute',
          right: '8%',
          top: '18%',
          width: 560,
          height: 560,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${textAlpha(theme.accent, 0.12 + pulse * 0.14)} 0%, ${textAlpha(theme.accent, 0)} 70%)`,
          pointerEvents: 'none',
        }}
      />

      {/* 前景：独立视差位移的杂志式标题排版 */}
      <div
        style={{
          position: 'absolute',
          left: 148,
          top: 130,
          bottom: 196,
          width: 980,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          gap: 28,
          transform: `translate3d(0, ${(fgParallaxY * (0.6 + 0.4 * fgProgress)).toFixed(2)}px, 0)`,
          zIndex: 4,
        }}
      >
        <KickerLabel text={kicker} theme={theme} fontSize={19} />
        <MaskedRevealText
          text={headline}
          delay={4}
          staggerFrames={6}
          preset="cinema"
          color={theme.text}
          accent={theme.accent}
          style={{
            fontFamily: theme.fontDisplay,
            fontSize: headline.length <= 10 ? 92 : headline.length <= 18 ? 76 : 64,
            fontWeight: theme.headlineWeight,
            lineHeight: 1.2,
            letterSpacing: `${theme.headlineTracking}em`,
          }}
        />
        {emphasis.length > 0 ? (
          <div style={{display: 'flex', gap: 34, flexWrap: 'wrap'}}>
            {emphasis.map((w, i) => (
              <HighlightSweep
                key={`${w}-${i}`}
                text={w}
                delay={22 + i * 10}
                accent={theme.accent}
                color={theme.isLight ? theme.accent : theme.accentBright}
                style={{fontSize: 30, fontWeight: 700, letterSpacing: '0.06em'}}
              />
            ))}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

export default VisualMetaphor;
