import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_CINEMA, easeSpring, staggerDelay} from '../../motion/primitives';
import {GlassCard} from '../../motion/GlassCard';
import {glassThemeFor} from '../../motion/GlassCard';
import {MaskedRevealText, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps, VisualCompareSide} from '../types';
import type {VisualTheme} from '../themes';
import {ArchetypeStage, KickerLabel, STAGE_INSET, fitFontSize, useAccentPulse} from './shared';

const SideColumn: React.FC<{
  side: VisualCompareSide;
  sideLabel: string;
  theme: VisualTheme;
  accent: string;
  delay: number;
  index: string;
  pulse: number;
}> = ({side, sideLabel, theme, accent, delay, index, pulse}) => {
  const points = (side.points || []).filter(Boolean).slice(0, 3);
  return (
    <GlassCard
      theme={glassThemeFor(theme.isLight)}
      accentColor={accent}
      elevation="raised"
      preset="cinema"
      entrance="tilt"
      delay={delay}
      radius={32}
      padding={40}
      tiltY={10}
      tiltX={-8}
      surfaceStyle={{
        borderColor: textAlpha(accent, 0.24 + pulse * 0.22),
        boxShadow: `0 30px 80px ${textAlpha(accent, 0.12 + pulse * 0.1)}, inset 0 1px 0 ${textAlpha(accent, 0.35)}`,
      }}
      contentStyle={{display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 20}}
    >
      <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between'}}>
        <span
          style={{
            fontFamily: theme.fontMono,
            fontSize: 15,
            fontWeight: 700,
            letterSpacing: 2.4,
            color: accent,
          }}
        >
          {index} · {sideLabel}
        </span>
        <span
          aria-hidden
          style={{
            width: 10,
            height: 10,
            borderRadius: '50%',
            background: accent,
            boxShadow: `0 0 18px ${textAlpha(accent, 0.6)}`,
          }}
        />
      </div>

      <div
        style={{
          fontFamily: theme.fontDisplay,
          fontSize: fitFontSize(side.title || '', [[6, 44], [10, 38]], 32),
          fontWeight: theme.headlineWeight,
          color: theme.text,
          lineHeight: 1.22,
          letterSpacing: `${theme.headlineTracking}em`,
        }}
      >
        {side.title || sideLabel}
      </div>

      <div
        aria-hidden
        style={{
          height: 2,
          width: 84,
          borderRadius: 2,
          background: accent,
        }}
      />

      <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'space-evenly', flex: 1, gap: 16, marginTop: 4}}>
        {points.map((pt, idx) => (
          <div
            key={`${pt}-${idx}`}
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              gap: 14,
              paddingBottom: idx < points.length - 1 ? 14 : 0,
              borderBottom:
                idx < points.length - 1 ? `1px solid ${textAlpha(theme.accent, theme.isLight ? 0.12 : 0.14)}` : 'none',
            }}
          >
            <span
              aria-hidden
              style={{
                marginTop: 11,
                width: 18,
                height: 3,
                borderRadius: 2,
                background: accent,
                flexShrink: 0,
              }}
            />
            <span style={{fontSize: 25, lineHeight: 1.45, color: theme.text, fontWeight: 500}}>{pt}</span>
          </div>
        ))}
      </div>
    </GlassCard>
  );
};

/**
 * 杂志双栏对照（SplitCompare）
 *
 * 非对称纵向错落的左右双栏玻璃卡 + 中央发光分界梁，彻底告别「顶部标题+居中简笔画」。
 */
export const SplitCompare: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const fallbackTitle = (payload.headline || shot.text || '').trim() || '一体两面';
  const kicker = (payload.kicker || 'PERSPECTIVES · 双重视角').trim();
  const leftSide: VisualCompareSide = payload.compareLeft || payload.compare?.left || {title: '惯性路径', points: [fallbackTitle]};
  const rightSide: VisualCompareSide = payload.compareRight || payload.compare?.right || {title: '新范式', points: payload.emphasisWords || []};
  const titleSize = fitFontSize(fallbackTitle, [[12, 54], [18, 46]], 40);

  const beamGrow = easeSpring(frame, fps, SPRING_CINEMA, 6, 30);
  const pulse = useAccentPulse(shot.beatAccentFrames);

  return (
    <ArchetypeStage theme={theme}>
      <div
        style={{
          position: 'absolute',
          left: STAGE_INSET.left,
          right: STAGE_INSET.right,
          top: STAGE_INSET.top,
          bottom: STAGE_INSET.bottom,
          display: 'flex',
          flexDirection: 'column',
          gap: 28,
        }}
      >
        {/* 左对齐杂志头版区（不是居中标题栏） */}
        <div style={{display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 32, minHeight: 118}}>
          <div style={{display: 'flex', flexDirection: 'column', gap: 14, maxWidth: '78%'}}>
            <KickerLabel text={kicker} theme={theme} fontSize={18} />
            <MaskedRevealText
              text={fallbackTitle}
              delay={0}
              color={theme.text}
              accent={theme.accent}
              style={{
                fontFamily: theme.fontDisplay,
                fontSize: titleSize,
                fontWeight: theme.headlineWeight,
                lineHeight: 1.16,
                letterSpacing: `${theme.headlineTracking}em`,
              }}
            />
          </div>
          <div
            style={{
              fontFamily: theme.fontMono,
              fontSize: 16,
              letterSpacing: 3,
              color: theme.muted,
              paddingBottom: 8,
            }}
          >
            SIDE A / SIDE B
          </div>
        </div>

        {/* 双栏对照舞台：左栏略上、右栏下沉 32px 形成非对称编辑节奏 */}
        <div style={{flex: 1, display: 'flex', alignItems: 'flex-start', gap: 0, minHeight: 0}}>
          <div style={{flex: 1, height: '100%', minHeight: 0}}>
            <SideColumn
              side={leftSide}
              sideLabel="现状 / 左轴"
              theme={theme}
              accent={theme.muted}
              delay={4}
              index="A"
              pulse={pulse * 0.5}
            />
          </div>

          {/* 中央发光分界梁 */}
          <div style={{width: 76, alignSelf: 'stretch', position: 'relative', flexShrink: 0}}>
            <div
              aria-hidden
              style={{
                position: 'absolute',
                left: '50%',
                top: 18,
                bottom: 18,
                width: 2,
                marginLeft: -1,
                background: `linear-gradient(180deg, ${textAlpha(theme.accent, 0)} 0%, ${textAlpha(
                  theme.accent,
                  0.8,
                )} 50%, ${textAlpha(theme.accentSecondary, 0)} 100%)`,
                transform: `scaleY(${beamGrow.toFixed(4)})`,
                transformOrigin: '50% 0%',
              }}
            />
            <div
              aria-hidden
              style={{
                position: 'absolute',
                left: '50%',
                top: '50%',
                width: 34,
                height: 34,
                marginLeft: -17,
                marginTop: -17,
                transform: `rotate(45deg) scale(${(0.7 + 0.3 * beamGrow + 0.08 * pulse).toFixed(3)})`,
                borderRadius: 8,
                background: theme.glassSurface,
                border: `1.5px solid ${theme.accent}`,
                boxShadow: `0 0 ${(20 + 16 * pulse).toFixed(1)}px ${textAlpha(theme.accent, 0.35)}`,
              }}
            />
          </div>

          <div style={{flex: 1, height: 'calc(100% - 32px)', marginTop: 32, minHeight: 0}}>
            <SideColumn
              side={rightSide}
              sideLabel="跃迁 / 右轴"
              theme={theme}
              accent={theme.accent}
              delay={4 + staggerDelay(1, 8)}
              index="B"
              pulse={pulse}
            />
          </div>
        </div>
      </div>
    </ArchetypeStage>
  );
};

export default SplitCompare;
