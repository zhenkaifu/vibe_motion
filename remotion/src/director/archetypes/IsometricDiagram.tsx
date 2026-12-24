import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_CINEMA, SPRING_SNAPPY, easeSpring, staggerDelay} from '../../motion/primitives';
import {MaskedRevealText, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps, VisualStep} from '../types';
import type {VisualTheme} from '../themes';
import {ArchetypeStage, KickerLabel, STAGE_INSET, fitFontSize, useAccentPulse} from './shared';

/**
 * 2.5D 等轴测景深图解（IsometricDiagram）
 *
 * 右侧 CSS 3D 透视舞台（rotateX(54deg) rotateZ(-36deg) 真等轴视角）承载 3~4 层
 * 玻璃拟态堆叠板与层间悬浮光柱；左侧杂志式编号图例与遮罩主标题平衡构图。
 */
export const IsometricDiagram: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const rawSteps = (payload.steps || []).filter((s) => s && s.label);
  const fallback = (payload.cards || []).map((c) => ({label: c.title, detail: c.detail || ''}));
  const source = rawSteps.length >= 2 ? rawSteps : fallback;
  const layers: VisualStep[] = (source.length >= 3 ? source : [
    ...source,
    {label: '底层基座', detail: ''},
    {label: '协同引擎', detail: ''},
    {label: '价值呈现', detail: ''},
  ]).slice(0, 4);

  const headline = (payload.headline || shot.text || '').trim();
  const kicker = (payload.kicker || 'ARCHITECTURE · 层级结构').trim();
  const pulse = useAccentPulse(shot.beatAccentFrames);
  const floatAmp = Math.sin(frame * 0.045) * 5;

  const plateW = 560;
  const plateH = 360;
  const plateGapZ = 108;

  return (
    <ArchetypeStage theme={theme}>
      <div
        style={{
          position: 'absolute',
          left: STAGE_INSET.left,
          right: STAGE_INSET.right,
          top: STAGE_INSET.top,
          bottom: STAGE_INSET.bottom,
          display: 'grid',
          gridTemplateColumns: 'minmax(0, 5fr) minmax(0, 7fr)',
          gap: 40,
          alignItems: 'center',
        }}
      >
        {/* 左侧：杂志式编号图例 */}
        <div style={{display: 'flex', flexDirection: 'column', gap: 28, zIndex: 5}}>
          <div style={{display: 'flex', flexDirection: 'column', gap: 14}}>
            <KickerLabel text={kicker} theme={theme} fontSize={18} />
            <MaskedRevealText
              text={headline || '系统层级'}
              delay={0}
              color={theme.text}
              accent={theme.accent}
              style={{
                fontFamily: theme.fontDisplay,
                fontSize: fitFontSize(headline, [[8, 60], [13, 50], [20, 42]], 36),
                fontWeight: theme.headlineWeight,
                lineHeight: 1.18,
                letterSpacing: `${theme.headlineTracking}em`,
              }}
            />
          </div>

          <div style={{display: 'flex', flexDirection: 'column', gap: 18}}>
            {layers.map((ly, i) => {
              const p = easeSpring(frame, fps, SPRING_SNAPPY, 8 + staggerDelay(i, 7));
              const accent = i % 2 === 0 ? theme.accent : theme.accentSecondary;
              return (
                <div
                  key={`legend-${i}`}
                  style={{
                    display: 'flex',
                    alignItems: 'flex-start',
                    gap: 18,
                    paddingBottom: i < layers.length - 1 ? 16 : 0,
                    borderBottom: i < layers.length - 1 ? `1px solid ${textAlpha(theme.accent, 0.13)}` : 'none',
                    transform: `translateX(${((1 - p) * 28).toFixed(1)}px)`,
                  }}
                >
                  <span
                    style={{
                      fontFamily: theme.fontMono,
                      fontSize: 18,
                      fontWeight: 800,
                      color: accent,
                      lineHeight: 1.5,
                    }}
                  >
                    L{i + 1}
                  </span>
                  <div style={{display: 'flex', flexDirection: 'column', gap: 4}}>
                    <span style={{fontSize: 26, fontWeight: 700, color: theme.text, lineHeight: 1.3}}>{ly.label}</span>
                    {ly.detail ? <span style={{fontSize: 19, color: theme.muted, lineHeight: 1.4}}>{ly.detail}</span> : null}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* 右侧：2.5D 等轴测层叠舞台 */}
        <div
          style={{
            position: 'relative',
            width: '100%',
            height: '100%',
            perspective: 1800,
            perspectiveOrigin: '50% 44%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 2,
          }}
        >
          {/* 底部环境投影光斑 */}
          <div
            aria-hidden
            style={{
              position: 'absolute',
              left: '14%',
              right: '8%',
              bottom: '8%',
              height: 220,
              borderRadius: '50%',
              background: `radial-gradient(ellipse, ${textAlpha(theme.accent, 0.20 + pulse * 0.08)} 0%, ${textAlpha(theme.accent, 0)} 70%)`,
              filter: 'blur(12px)',
            }}
          />

          <div
            style={{
              position: 'relative',
              width: plateW,
              height: plateH,
              transformStyle: 'preserve-3d',
              transform: `rotateX(54deg) rotateZ(-36deg) translateZ(${floatAmp.toFixed(1)}px)`,
            }}
          >
            {layers.map((ly, i) => {
              // 自上而下渲染顺序：底层的 z 坐标最低
              const fromBottom = layers.length - 1 - i;
              const targetZ = fromBottom * plateGapZ - (layers.length - 1) * plateGapZ * 0.35;
              const p = easeSpring(frame, fps, SPRING_CINEMA, 4 + staggerDelay(i, 8));
              const z = targetZ * (0.25 + 0.75 * p) + Math.sin(frame * 0.04 + i * 1.3) * 4;
              const accent = i % 2 === 0 ? theme.accent : theme.accentSecondary;

              return (
                <div
                  key={`plate-${i}`}
                  style={{
                    position: 'absolute',
                    inset: 0,
                    transformStyle: 'preserve-3d',
                    transform: `translateZ(${z.toFixed(1)}px)`,
                  }}
                >
                  {/* 层板表面：1px 镜面高光 + 多层柔和投影 */}
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      borderRadius: 30,
                      background: theme.isLight
                        ? `linear-gradient(135deg, rgba(255,255,255,0.94) 0%, ${textAlpha(accent, 0.16)} 100%)`
                        : `linear-gradient(135deg, rgba(26, 36, 58, 0.92) 0%, ${textAlpha(accent, 0.24)} 100%)`,
                      border: `1.5px solid ${textAlpha(accent, 0.55 + pulse * 0.2)}`,
                      boxShadow: [
                        `0 36px 70px rgba(0, 0, 0, ${theme.isLight ? 0.12 : 0.42})`,
                        `inset 0 2px 0 ${textAlpha(accent, 0.65)}`,
                        `inset 0 0 0 1px ${textAlpha(accent, 0.18)}`,
                      ].join(', '),
                    }}
                  />
                  {/* 等轴测板上的几何节点网格（非简笔画，是精密点位与连线） */}
                  <svg
                    width={plateW}
                    height={plateH}
                    viewBox={`0 0 ${plateW} ${plateH}`}
                    style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}
                  >
                    <rect x="54" y="54" width={plateW - 108} height={plateH - 108} rx="18" fill="none" stroke={textAlpha(accent, 0.28)} strokeWidth="1.5" strokeDasharray="6 8" />
                    <line x1="120" y1={plateH / 2} x2={plateW - 120} y2={plateH / 2} stroke={textAlpha(accent, 0.42)} strokeWidth="2" />
                    {[0.24, 0.5, 0.76].map((ratio, k) => (
                      <g key={k}>
                        <circle cx={plateW * ratio} cy={plateH / 2} r={12} fill={theme.glassSurface} stroke={accent} strokeWidth="2" />
                        <circle cx={plateW * ratio} cy={plateH / 2} r={4} fill={accent} />
                      </g>
                    ))}
                    <circle cx="44" cy="44" r="5" fill={accent} />
                    <circle cx={plateW - 44} cy="44" r="5" fill={accent} />
                  </svg>
                  {/* 层板顶面高对比标题（与左侧图例 L 序号一一对应） */}
                  <div
                    style={{
                      position: 'absolute',
                      left: 86,
                      bottom: 18,
                      right: 86,
                      display: 'flex',
                      alignItems: 'baseline',
                      gap: 20,
                      pointerEvents: 'none',
                    }}
                  >
                    <span style={{fontFamily: theme.fontMono, fontSize: 26, fontWeight: 800, color: accent}}>
                      {`L${i + 1}`}
                    </span>
                    <span
                      style={{
                        fontFamily: theme.fontDisplay,
                        fontSize: 40,
                        fontWeight: 800,
                        color: theme.text,
                        letterSpacing: '0.03em',
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        maxWidth: 390,
                      }}
                    >
                      {ly.label}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </ArchetypeStage>
  );
};

export default IsometricDiagram;
