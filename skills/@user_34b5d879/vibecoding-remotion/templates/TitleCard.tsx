import React from 'react';
import { useCurrentFrame, interpolate, AbsoluteFill, spring, useVideoConfig } from 'remotion';
import { loadFont } from '@remotion/google-fonts/NotoSerifSC';
import { T, fontEn, smoothText } from './theme';
import { fitLines } from './fit';

/** 思源宋体（Noto Serif SC）——大标题用真正的衬线体 */
const { fontFamily: serifZh } = loadFont();

export type CardVariant = 'ornament' | 'seal' | 'slate';

export type TitleCardData = {
  kicker: string;
  title: string;
  subtitle?: string;
  en?: string;
  gold?: boolean;
  /** ornament：居中 + 书名号角标（全片仅开场一次）
   *  seal    ：居中 + 火漆印（金句/第二次出场）
   *  slate   ：左对齐章节版式（每个年代开场，与居中卡完全区分） */
  variant?: CardVariant;
  /** 章节序号，如 "02 / 15" */
  index?: string;
  /** 年代总结卡慢入场（约 2.3s 渐显） */
  slow?: boolean;
  /** 卡片所在镜头的起始帧（段落内相对帧），动画计时原点 */
  startFrame?: number;
};

const GoldRule: React.FC<{ w: number; h?: number }> = ({ w, h = 2 }) => (
  <div style={{ width: w, height: h, background: `linear-gradient(90deg, transparent, ${T.gold} 20%, ${T.gold} 80%, transparent)` }} />
);

const Corner: React.FC<{ size: number; o: number; flip?: boolean }> = ({ size, o, flip }) => (
  <svg width={44} height={size} viewBox="0 0 44 100" preserveAspectRatio="none"
    style={{ opacity: o * 0.9, transform: flip ? 'scaleX(-1)' : undefined }}>
    <path d="M36 4 L10 50 L36 96" fill="none" stroke="#e0c078" strokeWidth={2.4} />
    <path d="M22 4 L-4 50 L22 96" fill="none" stroke="#c9a45c" strokeWidth={1.4} opacity={0.75} />
  </svg>
);

export const TitleCard: React.FC<TitleCardData> = ({
  kicker, title, subtitle, en, gold = false, variant = 'ornament', index, slow = false, startFrame = 0,
}) => {
  const frame = useCurrentFrame() - startFrame;
  const { fps } = useVideoConfig();

  /* seal = 年代总结卡：整卡缓慢显现（慢慢浮出来，不要直接出现）——卡片本身有 6s+ 停留，撑得起慢入场 */
  const SLOW = slow === true;
  const kick = interpolate(frame, [0, SLOW ? 30 : 14], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const lineW = interpolate(frame, [4, SLOW ? 44 : 26], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const titleS = spring({ frame: frame - (SLOW ? 14 : 8), fps, config: { damping: 18, stiffness: 60, mass: 1.1 }, durationInFrames: SLOW ? 70 : 34 });
  const titleO = interpolate(frame, SLOW ? [14, 70] : [8, 26], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const rule = interpolate(frame, SLOW ? [44, 88] : [22, 44], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const subO = interpolate(frame, SLOW ? [58, 102] : [34, 52], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const enO = interpolate(frame, SLOW ? [72, 112] : [44, 62], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  const len = title.length;
  const baseSize = len <= 4 ? 148 : len <= 6 ? 130 : len <= 10 ? 106 : len <= 16 ? 80 : 68;
  const titleColor = gold ? T.gold : '#f7f1e2';
  /* 自适应字号：长标题自动折行/缩放，绝不出画 */
  const fitTitle = fitLines(title, baseSize, 12);
  const fitSize = fitTitle.size;

  /* ── 章节版式：居中堆叠（小标签 → 大年份 → 金线 → 事件 → 英文 → 序号） ── */
  if (variant === 'slate') {
    const yearSize = len <= 3 ? 224 : len <= 5 ? 192 : 152;
    return (
      <AbsoluteFill style={{ ...smoothText, justifyContent: 'center', alignItems: 'center' }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 28 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 20, opacity: kick }}>
            <span style={{ width: 90 * lineW, height: 1, background: `linear-gradient(90deg, transparent, ${T.gold})` }} />
            <span style={{ fontSize: 22, letterSpacing: 9, color: T.gold, fontFamily: serifZh }}>{kicker}</span>
            <span style={{ width: 90 * lineW, height: 1, background: `linear-gradient(90deg, ${T.gold}, transparent)` }} />
          </div>
          <div style={{
            fontFamily: serifZh, fontWeight: 900, fontSize: yearSize, letterSpacing: 10, lineHeight: 1,
            color: titleColor, textShadow: '0 8px 40px rgba(0,0,0,0.75)',
            opacity: titleO, transform: `translateY(${(1 - titleS) * 26}px)`,
          }}>{title}</div>
          <div style={{ width: 660 * rule, height: 3, background: `linear-gradient(90deg, transparent, ${T.gold} 20%, ${T.red} 50%, ${T.gold} 80%, transparent)` }} />
          <div style={{ opacity: subO, display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
            {fitLines(subtitle || '', 88, 6, 1400).lines.map((ln, i) => (
              <div key={i} style={{ fontFamily: serifZh, fontWeight: 700, fontSize: 88, letterSpacing: 6, color: '#efe7d4', whiteSpace: 'nowrap', lineHeight: 1.25 }}>{ln}</div>
            ))}
          </div>
          {en ? (
            <div style={{ fontFamily: fontEn, fontStyle: 'italic', fontSize: 26, letterSpacing: 2, color: '#9aa2b4', opacity: enO }}>{en}</div>
          ) : null}
          {index ? (
            <div style={{ fontFamily: fontEn, fontSize: 24, letterSpacing: 8, color: T.gold, opacity: enO }}>{index}</div>
          ) : null}
        </div>
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill style={{ ...smoothText, justifyContent: 'center', alignItems: 'center' }}>
      {/* 顶部小标签（三种版式共用） */}
      <div style={{ position: 'absolute', top: 316, display: 'flex', alignItems: 'center', gap: 22, opacity: kick }}>
        <span style={{ width: 150 * lineW, height: 1, background: `linear-gradient(90deg, transparent, ${T.gold})` }} />
        <span style={{ fontSize: 21, letterSpacing: 9, color: T.gold, fontFamily: serifZh, whiteSpace: 'nowrap' }}>{kicker}</span>
        <span style={{ width: 150 * lineW, height: 1, background: `linear-gradient(90deg, ${T.gold}, transparent)` }} />
      </div>

      {/* ── 火漆版式：标题上方短金线 ── */}
      {variant === 'seal' ? (
        <div style={{ position: 'absolute', top: 396, opacity: titleO * 0.9 }}><GoldRule w={200 * rule} h={1} /></div>
      ) : null}

      {/* 主标题 */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 26, opacity: titleO, transform: `scale(${0.94 + titleS * 0.06})` }}>
        {variant === 'ornament' ? <Corner size={fitSize} o={titleO} /> : null}
        <div style={{
          display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6,
          fontFamily: serifZh, fontWeight: variant === 'year' ? 900 : 700, fontSize: fitSize,
          letterSpacing: 12, color: titleColor, textShadow: '0 8px 40px rgba(0,0,0,0.75)',
        }}>
          {fitTitle.lines.map((ln, i) => <div key={i} style={{ whiteSpace: 'nowrap' }}>{ln}</div>)}
        </div>
        {variant === 'ornament' ? <Corner size={fitSize} o={titleO} flip /> : null}
        {variant === 'seal' ? (
          <svg width={70} height={70} viewBox="0 0 72 72" style={{ opacity: titleO * 0.95 }}>
            <circle cx={36} cy={36} r={32} fill="url(#gWaxC)" />
            <circle cx={36} cy={36} r={23} fill="none" stroke="#f0c9b8" strokeWidth={1} opacity={0.4} />
            <text x={36} y={46} textAnchor="middle" fill="#ffe9d0" fontSize={26} fontFamily={serifZh} opacity={0.95}>志</text>
            <defs>
              <linearGradient id="gWaxC" x1="0" y1="0" x2="0.6" y2="1">
                <stop offset="0%" stopColor="#c8463a" /><stop offset="100%" stopColor="#8d2419" />
              </linearGradient>
            </defs>
          </svg>
        ) : null}
      </div>

      {/* ── 装饰线：三种版式各不相同 ── */}
      {variant === 'ornament' ? (
        <div style={{ marginTop: 30, width: 620 * rule, height: 3, background: `linear-gradient(90deg, transparent, ${T.gold} 18%, ${T.red} 50%, ${T.gold} 82%, transparent)` }} />
      ) : null}
      {variant === 'seal' ? (
        <div style={{ marginTop: 36, display: 'flex', flexDirection: 'column', gap: 12, alignItems: 'center' }}>
          <GoldRule w={520 * rule} h={3} />
          <div style={{ width: 260 * rule, height: 1, background: 'rgba(160,52,40,0.8)' }} />
        </div>
      ) : null}

      {/* 副标题 */}
      {subtitle ? (
        <div style={{
          marginTop: 40, fontFamily: serifZh, fontWeight: 600,
          fontSize: variant === 'year' ? 52 : 46,
          letterSpacing: 6, color: '#efe7d4', opacity: subO, textShadow: '0 4px 24px rgba(0,0,0,0.8)',
        }}>{subtitle}</div>
      ) : null}

      {/* 英文小字 */}
      {en ? (
        <div style={{
          marginTop: 22, fontFamily: fontEn, fontStyle: 'italic', fontSize: 24, letterSpacing: 2,
          color: T.mute, opacity: enO,
        }}>{en}</div>
      ) : null}
    </AbsoluteFill>
  );
};
