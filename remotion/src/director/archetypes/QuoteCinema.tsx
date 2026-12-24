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
 * 电影引语（QuoteCinema）
 *
 * 纪录片级大留白构图：超大装饰引号 + 衬线逐行遮罩揭示 + 细光轨署名 + 低亮缓旋光环。
 * 留白率 ≥45%，底部字幕安全区严格避让。
 */
export const QuoteCinema: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const quoteText = (payload.quote?.text || payload.headline || shot.text || '').trim();
  const author = (payload.quote?.author || payload.quote?.source || '').trim();
  const lines = balanceLines(quoteText, 19, 3);
  const fontSize = fitFontSize(quoteText, [[22, 68], [32, 60], [44, 52]], 46);

  const ruleProgress = easeSpring(frame, fps, SPRING_CINEMA, 14, 36);
  const pulse = useAccentPulse(shot.beatAccentFrames);
  const spin = frame * 0.07;

  return (
    <ArchetypeStage theme={theme}>
      {/* 背景呼吸光环：极细同心圆缓旋，营造影院纵深 */}
      <div
        aria-hidden
        style={{
          position: 'absolute',
          right: 80,
          top: 40,
          width: 780,
          height: 780,
          opacity: 0.9,
          transform: `rotate(${spin.toFixed(2)}deg) scale(${(1 + pulse * 0.04).toFixed(4)})`,
          pointerEvents: 'none',
        }}
      >
        <svg width="780" height="780" viewBox="0 0 780 780">
          <circle cx="390" cy="390" r="330" fill="none" stroke={textAlpha(theme.accent, 0.12)} strokeWidth="1.2" strokeDasharray="3 12" />
          <circle cx="390" cy="390" r="272" fill="none" stroke={textAlpha(theme.accentSecondary, 0.14)} strokeWidth="1" />
          <path d="M 390 60 A 330 330 0 0 1 680 240" fill="none" stroke={textAlpha(theme.accent, 0.36)} strokeWidth="2.5" strokeLinecap="round" />
          <circle cx="680" cy="240" r="4" fill={theme.accent} />
        </svg>
      </div>

      {/* 超大装饰引号 */}
      <div
        aria-hidden
        style={{
          position: 'absolute',
          left: 118,
          top: 34,
          fontFamily: 'Georgia, "Times New Roman", serif',
          fontSize: 300,
          fontWeight: 700,
          lineHeight: 1,
          color: textAlpha(theme.accent, theme.isLight ? 0.24 : 0.30),
          pointerEvents: 'none',
          userSelect: 'none',
        }}
      >
        “
      </div>

      <div
        style={{
          position: 'absolute',
          left: 256,
          right: 260,
          top: STAGE_INSET.top + 10,
          bottom: STAGE_INSET.bottom,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          gap: 32,
          zIndex: 3,
        }}
      >
        <KickerLabel text={(payload.kicker || (author ? 'PERSPECTIVE · 视角' : 'QUOTE · 洞见')).trim()} theme={theme} fontSize={17} />

        <MaskedRevealText
          lines={lines}
          delay={4}
          staggerFrames={7}
          preset="cinema"
          color={theme.text}
          accent={theme.accent}
          style={{
            fontFamily: theme.fontDisplay,
            fontSize,
            fontWeight: theme.isLight ? 600 : 650,
            lineHeight: 1.42,
            letterSpacing: '0.02em',
          }}
        />

        <div style={{display: 'flex', alignItems: 'center', gap: 26}}>
          <GrowingRule progress={ruleProgress} theme={theme} width={132} height={2} />
          {author ? (
            <HighlightSweep
              text={author}
              delay={28}
              accent={theme.accent}
              color={theme.muted}
              bandHeight={0.5}
              style={{fontFamily: theme.fontBody, fontSize: 25, fontWeight: 600, letterSpacing: '0.08em'}}
            />
          ) : null}
        </div>
      </div>
    </ArchetypeStage>
  );
};

export default QuoteCinema;
