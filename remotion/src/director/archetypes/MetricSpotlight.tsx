import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_CINEMA, easeSpring} from '../../motion/primitives';
import {AnimatedCounter, MaskedRevealText, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps} from '../types';
import type {VisualTheme} from '../themes';
import {ArchetypeStage, KickerLabel, STAGE_INSET, fitFontSize, useAccentPulse} from './shared';

/**
 * 大数数据聚焦（MetricSpotlight）
 *
 * 超大号 tabular-nums 滚动数字 + 克制的刻度尺基准线 + 单侧编辑说明区，
 * 大面积留白（≥50%）把视觉重量完全交给核心指标。
 */
export const MetricSpotlight: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const metric = payload.metric || {value: 73, prefix: '', suffix: '%', decimals: 0, label: payload.headline || '核心指标', trend: 'KEY METRIC'};
  const digits = String(Math.abs(metric.value ?? 0)).length + (metric.decimals ? metric.decimals + 1 : 0);
  const numberSize = digits <= 4 ? 236 : digits <= 6 ? 192 : 152;
  const headline = (payload.headline || metric.label || '').trim();
  const kicker = (payload.kicker || 'DATA SPOTLIGHT').trim();
  const ticks = Array.from({length: 41}, (_, i) => i);

  const ruleProgress = easeSpring(frame, fps, SPRING_CINEMA, 4, 42);
  const pulse = useAccentPulse(shot.beatAccentFrames);

  return (
    <ArchetypeStage theme={theme}>
      {/* 数字背后的柔和背光环 */}
      <div
        aria-hidden
        style={{
          position: 'absolute',
          left: 120,
          top: 130,
          width: 1080,
          height: 760,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${textAlpha(theme.accent, 0.16 + pulse * 0.12)} 0%, ${textAlpha(
            theme.accentSecondary,
            0.06,
          )} 46%, ${textAlpha(theme.accentSecondary, 0)} 72%)`,
          transform: `scale(${(1 + pulse * 0.08).toFixed(4)})`,
          pointerEvents: 'none',
        }}
      />

      <div
        style={{
          position: 'absolute',
          left: STAGE_INSET.left,
          right: STAGE_INSET.right,
          top: STAGE_INSET.top,
          bottom: STAGE_INSET.bottom,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
        }}
      >
        {/* 顶部左对齐眉标与精炼说明（非居中标题栏） */}
        <div style={{display: 'flex', flexDirection: 'column', gap: 14, maxWidth: '72%'}}>
          <KickerLabel text={kicker} theme={theme} fontSize={19} />
          {headline ? (
            <MaskedRevealText
              text={headline}
              delay={0}
              color={theme.text}
              accent={theme.accent}
              style={{
                fontFamily: theme.fontBody,
                fontSize: fitFontSize(headline, [[14, 36], [20, 30]], 26),
                fontWeight: 600,
                color: theme.muted,
                lineHeight: 1.35,
              }}
            />
          ) : null}
        </div>

        {/* 核心大数区：超大数字 + 单位基线对齐 + 右侧趋势标签 */}
        <div style={{display: 'flex', flexDirection: 'column', gap: 22}}>
          <div style={{display: 'flex', alignItems: 'baseline', gap: 24, flexWrap: 'wrap'}}>
            <AnimatedCounter
              value={metric.value}
              decimals={metric.decimals || 0}
              prefix={metric.prefix || ''}
              suffix={metric.suffix || ''}
              delay={4}
              durationInFrames={48}
              color={theme.text}
              accent={theme.accent}
              style={{
                fontFamily: theme.fontDisplay,
                fontSize: numberSize,
                fontWeight: 800,
                lineHeight: 1.02,
                letterSpacing: '-0.045em',
              }}
              affixStyle={{
                fontSize: Math.round(numberSize * 0.34),
                fontWeight: 700,
                color: theme.accent,
                letterSpacing: 0,
              }}
            />
            {metric.trend ? (
              <span
                style={{
                  fontFamily: theme.fontMono,
                  fontSize: 22,
                  fontWeight: 700,
                  letterSpacing: 2,
                  color: theme.accent,
                  transform: `translateY(-${Math.round(numberSize * 0.16)}px)`,
                }}
              >
                ↗ {metric.trend}
              </span>
            ) : null}
          </div>

          {/* 精密刻度基准线：非线性推进展开 */}
          <div style={{position: 'relative', height: 44, width: '100%'}}>
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                top: 0,
                height: 2,
                background: `linear-gradient(90deg, ${theme.accent} 0%, ${textAlpha(theme.accentSecondary, 0.5)} 60%, ${textAlpha(
                  theme.accentSecondary,
                  0,
                )} 100%)`,
                transform: `scaleX(${ruleProgress.toFixed(4)})`,
                transformOrigin: 'left center',
              }}
            />
            <div style={{position: 'absolute', left: 0, top: 2, display: 'flex', justifyContent: 'space-between', width: '100%'}}>
              {ticks.map((t) => (
                <span
                  key={t}
                  aria-hidden
                  style={{
                    width: 1,
                    height: t % 5 === 0 ? 22 : 10,
                    background: textAlpha(theme.accent, t % 5 === 0 ? 0.55 : 0.25),
                  }}
                />
              ))}
            </div>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 22,
              fontFamily: theme.fontMono,
              fontSize: 18,
              letterSpacing: 2,
              color: theme.muted,
            }}
          >
            <span>{metric.label}</span>
            {payload.emphasisWords && payload.emphasisWords.length > 0 ? (
              <span style={{color: theme.accent}}>— {payload.emphasisWords.slice(0, 2).join(' · ')}</span>
            ) : null}
          </div>
        </div>
      </div>
    </ArchetypeStage>
  );
};

export default MetricSpotlight;
