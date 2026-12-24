import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {clamp01} from '../../motion/primitives';
import {textAlpha} from '../../motion/Typography';
import type {VisualTheme} from '../themes';

/** 字幕安全区之外的画布内边距：底部预留 ≥184px 给无黑盒电影字幕。 */
export const STAGE_INSET = {
  left: 148,
  right: 148,
  top: 108,
  bottom: 184,
} as const;

/** 原型公共舞台：透明背景，透出底层 Atmosphere 流体光网。 */
export const ArchetypeStage: React.FC<{
  theme: VisualTheme;
  children?: React.ReactNode;
  style?: React.CSSProperties;
}> = ({theme, children, style}) => (
  <AbsoluteFill
    style={{
      color: theme.text,
      fontFamily: theme.fontBody,
      overflow: 'hidden',
      ...style,
    }}
  >
    {children}
  </AbsoluteFill>
);

/**
 * 克制节拍高光脉冲（纯函数）：只在指定 beatAccentFrames 处起振并指数衰减，
 * 没有拍点时返回 0（绝不每 16 帧匀速抽搐）。
 */
export const accentPulseAt = (frame: number, accentFrames?: readonly number[] | null, decayFrames = 5.2): number => {
  if (!accentFrames || accentFrames.length === 0) return 0;
  let peak = 0;
  for (const f of accentFrames) {
    if (Number.isFinite(f) && frame >= f) {
      const val = Math.exp(-(frame - f) / decayFrames);
      if (val > peak) peak = val;
    }
  }
  return clamp01(peak);
};

export const useAccentPulse = (accentFrames?: readonly number[] | null): number => {
  const frame = useCurrentFrame();
  return accentPulseAt(frame, accentFrames);
};

/** 字重感知的自适应字号：防止大标题过长溢出画幅。 */
export const fitFontSize = (
  text: string,
  tiers: readonly (readonly [number, number])[],
  fallback: number,
): number => {
  const len = Array.from(text || '').reduce((acc, ch) => acc + (/[一-鿿]/.test(ch) ? 1 : 0.55), 0);
  for (const [maxLen, size] of tiers) {
    if (len <= maxLen) return size;
  }
  return fallback;
};

/** 平衡断行：避免孤字成行与标点悬挂，供 MaskedRevealText 多行揭示使用。 */
export const balanceLines = (text: string, maxWeightPerLine: number, maxLines = 3): string[] => {
  const clean = String(text || '').replace(/\s+/g, ' ').trim();
  if (!clean) return [''];
  const weight = (s: string) =>
    Array.from(s).reduce((acc, ch) => acc + (/[一-鿿]/.test(ch) ? 1 : 0.52), 0);
  if (weight(clean) <= maxWeightPerLine) return [clean];

  const lines: string[] = [];
  let cur = '';
  for (const ch of clean) {
    if (weight(cur + ch) > maxWeightPerLine && cur.trim()) {
      lines.push(cur.trim());
      cur = ch;
    } else {
      cur += ch;
    }
  }
  if (cur.trim()) lines.push(cur.trim());
  // 超过 maxLines 时把余下合并进最后一行并收敛字号
  if (lines.length > maxLines) {
    const tail = lines.slice(maxLines - 1).join('');
    return [...lines.slice(0, maxLines - 1), tail];
  }
  return lines;
};

/** 杂志栏眉（非药丸）：短色棒 + 字距拉开的眉标文字。 */
export const KickerLabel: React.FC<{
  text: string;
  theme: VisualTheme;
  fontSize?: number;
  style?: React.CSSProperties;
}> = ({text, theme, fontSize = 20, style}) => {
  if (!text || !text.trim()) return null;
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 14,
        fontFamily: theme.fontMono,
        fontSize,
        fontWeight: 700,
        letterSpacing: 2.6,
        color: theme.accent,
        ...style,
      }}
    >
      <span
        aria-hidden
        style={{
          display: 'block',
          width: 38,
          height: 3,
          borderRadius: 2,
          background: `linear-gradient(90deg, ${theme.accent}, ${textAlpha(theme.accentSecondary, 0.25)})`,
          flexShrink: 0,
        }}
      />
      <span>{text}</span>
    </div>
  );
};

/** 发光细分割线（transform: scaleX 生长，不用透明度淡入）。 */
export const GrowingRule: React.FC<{
  progress: number;
  theme: VisualTheme;
  width?: number | string;
  height?: number;
  style?: React.CSSProperties;
}> = ({progress, theme, width = 120, height = 2, style}) => (
  <div
    aria-hidden
    style={{
      width,
      height,
      background: `linear-gradient(90deg, ${theme.accent} 0%, ${textAlpha(theme.accentSecondary, 0.75)} 70%, ${textAlpha(theme.accentSecondary, 0)} 100%)`,
      transform: `scaleX(${clamp01(progress).toFixed(4)})`,
      transformOrigin: 'left center',
      borderRadius: height,
      ...style,
    }}
  />
);
