import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_SNAPPY, easeSpring, staggerDelay} from '../../motion/primitives';
import {GlassCard, glassThemeFor} from '../../motion/GlassCard';
import {MaskedRevealText, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps, VisualCard} from '../types';
import type {VisualTheme} from '../themes';
import {ArchetypeStage, KickerLabel, STAGE_INSET, fitFontSize, useAccentPulse} from './shared';

/** 12 列非对称 Bento 网格跨度：2/3/4 项都有杂志级比例，而非等大矩阵。 */
const spanPlan = (count: number): {col: string; row?: string}[] => {
  if (count <= 2) {
    return [
      {col: 'span 7 / span 7'},
      {col: 'span 5 / span 5'},
    ];
  }
  if (count === 3) {
    return [
      {col: 'span 7 / span 7', row: 'span 2 / span 2'},
      {col: 'span 5 / span 5'},
      {col: 'span 5 / span 5'},
    ];
  }
  return [
    {col: 'span 7 / span 7'},
    {col: 'span 5 / span 5'},
    {col: 'span 5 / span 5'},
    {col: 'span 7 / span 7'},
  ];
};

const BentoCard: React.FC<{
  card: VisualCard;
  index: number;
  theme: VisualTheme;
  featured: boolean;
  pulse: number;
}> = ({card, index, theme, featured, pulse}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const accent = index % 2 === 0 ? theme.accent : theme.accentSecondary;
  const cardSpring = easeSpring(frame, fps, SPRING_SNAPPY, 10 + staggerDelay(index, 6));

  return (
    <GlassCard
      theme={glassThemeFor(theme.isLight)}
      accentColor={accent}
      elevation={featured ? 'floating' : 'raised'}
      preset="cinema"
      entrance="tilt"
      delay={6 + staggerDelay(index, 6)}
      radius={28}
      padding={featured ? 40 : 32}
      tiltY={featured ? 9 : 13}
      tiltX={-9}
      surfaceStyle={{
        borderColor: textAlpha(accent, 0.20 + (featured ? 0.08 : 0) + pulse * 0.12),
      }}
      contentStyle={{display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 16}}
    >
      <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between'}}>
        <span
          style={{
            fontFamily: theme.fontMono,
            fontSize: 17,
            fontWeight: 700,
            letterSpacing: 2.5,
            color: accent,
          }}
        >
          {card.tag || String(index + 1).padStart(2, '0')}
        </span>
        {/* 精工角标几何记号：同心弧点而非药丸 */}
        <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden>
          <circle cx="17" cy="17" r="13" fill="none" stroke={textAlpha(accent, 0.35)} strokeWidth="1.5" />
          <circle cx="17" cy="17" r={4 + 2 * cardSpring} fill={accent} opacity={0.85} />
          <path d="M17 1 A16 16 0 0 1 33 17" fill="none" stroke={accent} strokeWidth="2.4" strokeLinecap="round" />
        </svg>
      </div>

      <div style={{display: 'flex', flexDirection: 'column', gap: 12}}>
        <div
          style={{
            fontFamily: theme.fontDisplay,
            fontSize: featured ? fitFontSize(card.title, [[6, 48], [10, 40]], 34) : fitFontSize(card.title, [[7, 34], [12, 28]], 26),
            fontWeight: theme.headlineWeight,
            color: theme.text,
            lineHeight: 1.2,
            letterSpacing: `${theme.headlineTracking}em`,
          }}
        >
          {card.title}
        </div>
        {card.detail ? (
          <div style={{fontSize: featured ? 23 : 20, lineHeight: 1.5, color: theme.muted, fontWeight: 450}}>
            {card.detail}
          </div>
        ) : null}
      </div>

      <div
        aria-hidden
        style={{
          height: 3,
          width: '100%',
          borderRadius: 2,
          background: `linear-gradient(90deg, ${accent} 0%, ${textAlpha(accent, 0)} 100%)`,
          transform: `scaleX(${(0.35 + 0.65 * cardSpring).toFixed(3)})`,
          transformOrigin: 'left center',
        }}
      />
    </GlassCard>
  );
};

/**
 * Bento 信息矩阵（BentoShowcase）
 *
 * Apple Keynote 风格非均匀网格（12 列不对称跨度 + 首格跨行放大），
 * 全部使用 2.5D 玻璃卡片与物理弹簧错峰落位，禁止退化为药丸堆砌。
 */
export const BentoShowcase: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const rawCards = (payload.cards || []).filter((c) => c && c.title).slice(0, 4);
  const cards: VisualCard[] = rawCards.length >= 2
    ? rawCards
    : [
        ...rawCards,
        {title: payload.headline || shot.text || '核心要点', detail: payload.emphasisWords?.slice(0, 2).join(' · ') || ''},
      ].slice(0, 2);

  const headline = (payload.headline || shot.text || '').trim();
  const kicker = (payload.kicker || 'SYSTEM MATRIX').trim();
  const plan = spanPlan(cards.length);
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
          gap: 26,
        }}
      >
        <div style={{display: 'flex', alignItems: 'flex-end', justifyContent: 'space-between', gap: 40, minHeight: 96}}>
          <div style={{display: 'flex', flexDirection: 'column', gap: 12}}>
            <KickerLabel text={kicker} theme={theme} fontSize={17} />
            <MaskedRevealText
              text={headline || '结构化全景'}
              delay={0}
              color={theme.text}
              accent={theme.accent}
              style={{
                fontFamily: theme.fontDisplay,
                fontSize: fitFontSize(headline, [[12, 50], [18, 42]], 36),
                fontWeight: theme.headlineWeight,
                lineHeight: 1.15,
                letterSpacing: `${theme.headlineTracking}em`,
              }}
            />
          </div>
          <div style={{fontFamily: theme.fontMono, fontSize: 16, letterSpacing: 2.4, color: theme.muted, paddingBottom: 6}}>
            {String(cards.length).padStart(2, '0')} DIMENSIONS
          </div>
        </div>

        <div
          style={{
            flex: 1,
            minHeight: 0,
            display: 'grid',
            gridTemplateColumns: 'repeat(12, minmax(0, 1fr))',
            gridTemplateRows: 'repeat(2, minmax(0, 1fr))',
            gap: 26,
          }}
        >
          {cards.map((card, i) => (
            <div
              key={`${card.title}-${i}`}
              style={{
                gridColumn: plan[i].col,
                gridRow: plan[i].row,
                minHeight: 0,
                minWidth: 0,
              }}
            >
              <BentoCard card={card} index={i} theme={theme} featured={i === 0} pulse={pulse} />
            </div>
          ))}
        </div>
      </div>
    </ArchetypeStage>
  );
};

export default BentoShowcase;
