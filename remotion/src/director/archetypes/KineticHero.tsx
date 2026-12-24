import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_CINEMA, easeSpring} from '../../motion/primitives';
import {MaskedRevealText, HighlightSweep, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps} from '../types';
import {
  ArchetypeStage,
  KickerLabel,
  GrowingRule,
  STAGE_INSET,
  balanceLines,
  fitFontSize,
  useAccentPulse,
} from './shared';

/**
 * 动态大字冲击（KineticHero）
 *
 * 杂志封面级左对齐巨型字排版：
 * kicker 眉标 + MaskedRevealText 主标题 + 发光细线 + HighlightSweep 强调词列，
 * 右侧留超大镂空序号作为景深装饰，底部留足无黑盒字幕安全区（留白率 ≥40%）。
 */
export const KineticHero: React.FC<ArchetypeComponentProps> = ({
  shot,
  payload,
  theme,
  globalShotIndex = 0,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const headline = (payload.headline || shot.text || '').trim() || '核心洞察';
  const kicker = (payload.kicker || `INSIGHT · ${String(shot.sceneIndex + 1).padStart(2, '0')}`).trim();
  const emphasis = (payload.emphasisWords || []).filter(Boolean).slice(0, 3);
  const fontSize = fitFontSize(headline, [[9, 126], [13, 108], [18, 92], [26, 78]], 72);
  const lines = balanceLines(headline, fontSize >= 108 ? 12 : 16, 3);

  const ruleProgress = easeSpring(frame, fps, SPRING_CINEMA, 10, 32);
  const pulse = useAccentPulse(shot.beatAccentFrames);
  const haloScale = 1 + pulse * 0.12;
  const ghostNum = String((globalShotIndex ?? 0) + 1).padStart(2, '0');

  return (
    <ArchetypeStage theme={theme}>
      {/* 节拍共振背光：克制的光晕呼吸，不抽搐 */}
      <div
        aria-hidden
        style={{
          position: 'absolute',
          left: '8%',
          top: '14%',
          width: 1100,
          height: 760,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${textAlpha(theme.accent, 0.13 + pulse * 0.12)} 0%, ${textAlpha(
            theme.accentSecondary,
            0.06 + pulse * 0.05,
          )} 42%, ${textAlpha(theme.accentSecondary, 0)} 72%)`,
          transform: `scale(${haloScale.toFixed(4)})`,
          pointerEvents: 'none',
        }}
      />

      {/* 右侧超大镂空编辑序号：纯装饰，拉开杂志景别 */}
      <div
        aria-hidden
        style={{
          position: 'absolute',
          right: 84,
          top: 86,
          fontFamily: theme.fontDisplay,
          fontSize: 360,
          fontWeight: 800,
          lineHeight: 1,
          color: 'transparent',
          WebkitTextStroke: `1.5px ${textAlpha(theme.accent, theme.isLight ? 0.20 : 0.24)}`,
          letterSpacing: '-0.06em',
          pointerEvents: 'none',
          userSelect: 'none',
        }}
      >
        {ghostNum}
      </div>

      <div
        style={{
          position: 'absolute',
          left: STAGE_INSET.left,
          right: 290,
          top: STAGE_INSET.top,
          bottom: STAGE_INSET.bottom,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          gap: 32,
          zIndex: 3,
        }}
      >
        <KickerLabel text={kicker} theme={theme} fontSize={21} />

        <MaskedRevealText
          lines={lines}
          delay={2}
          staggerFrames={5}
          preset="cinema"
          color={theme.text}
          accent={theme.accent}
          style={{
            fontFamily: theme.fontDisplay,
            fontSize,
            fontWeight: theme.headlineWeight,
            lineHeight: 1.16,
            letterSpacing: `${theme.headlineTracking}em`,
          }}
        />

        <GrowingRule progress={ruleProgress} theme={theme} width={168} height={3} />

        {emphasis.length > 0 ? (
          <div style={{display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '0 38px'}}>
            {emphasis.map((word, i) => (
              <React.Fragment key={`${word}-${i}`}>
                {i > 0 ? (
                  <span aria-hidden style={{color: theme.accent, fontSize: 30, marginRight: 38, fontFamily: theme.fontBody}}>
                    ·
                  </span>
                ) : null}
                <HighlightSweep
                  text={word}
                  delay={18 + i * 9}
                  accent={theme.accent}
                  color={theme.isLight ? theme.text : theme.accentBright}
                  style={{
                    fontFamily: theme.fontBody,
                    fontSize: 38,
                    fontWeight: 700,
                    lineHeight: 1.3,
                    letterSpacing: '0.04em',
                  }}
                />
              </React.Fragment>
            ))}
          </div>
        ) : null}
      </div>
    </ArchetypeStage>
  );
};

export default KineticHero;
