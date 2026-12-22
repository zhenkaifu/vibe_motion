import React from 'react';
import { useCurrentFrame, interpolate, spring, AbsoluteFill, useVideoConfig, Sequence } from 'remotion';
import { FPS, BEAT_FRAMES, beatSec } from './beat';
import { T, fontZh, fontEn, smoothText } from './theme';
import { TitleCard } from './TitleCard';

/** 片头：4 张年份牌逐个挂上 → 清场 → 两张全屏标题卡（对齐参考视频的排版层级） */
const M = [
  { year: '1993', age: '', zh: '一个欣欣向荣的年代', en: 'A Thriving Era', gold: false, cx: 0.30 },
  { year: '2003', age: '', zh: '非典，最长的假期', en: 'The SARS Spring', gold: false, cx: 0.435 },
  { year: '2008', age: '', zh: '汶川与北京奥运', en: 'Wenchuan & the Olympics', gold: false, cx: 0.565 },
  { year: '2024', age: '', zh: 'AI 元年', en: 'The Year of AI', gold: true, cx: 0.70 },
];
const CARD_BEATS = [2, 5, 8, 11];

const Card: React.FC<{ item: (typeof M)[number]; frame: number; w: number; dim: number; out: number }> = ({ item, frame, w, dim, out }) => {
  const bf = CARD_BEATS[M.indexOf(item)] * BEAT_FRAMES;
  const s = spring({ frame: frame - bf, fps: FPS, config: { damping: 11, stiffness: 130, mass: 0.9 }, durationInFrames: 30 });
  const rot = interpolate(s, [0, 0.55, 0.75, 1], [-10, 4, -1.5, 0], { extrapolateRight: 'clamp' });
  const sc = interpolate(s, [0, 0.55, 1], [0.65, 1.08, 1], { extrapolateRight: 'clamp' });
  const lift = (1 - out) * -180;
  return (
    <div style={{
      position: 'absolute', top: 168, left: item.cx * w - 74, width: 148,
      padding: '42px 0 18px', textAlign: 'center',
      background: item.gold ? `linear-gradient(180deg,${T.paperHi},#e8cf9a)` : `linear-gradient(180deg,#efe3c4,#e2d3ae)`,
      boxShadow: item.gold ? '0 0 44px rgba(201,164,92,0.65)' : '0 14px 38px rgba(0,0,0,0.6)',
      transformOrigin: 'top center',
      transform: `translateY(${lift}px) rotate(${rot}deg) scale(${sc})`,
      opacity: s * out * (dim ? 0.42 : 1),
      filter: dim ? 'saturate(0.55)' : 'none',
    }}>
      <div style={{ position: 'absolute', top: -10, left: '50%', marginLeft: -6, width: 12, height: 20, background: `linear-gradient(180deg,${T.gold},${T.goldDim})`, borderRadius: 2 }} />
      <div style={{ fontSize: 56, fontWeight: 700, color: item.gold ? '#7a5a14' : '#241d12', fontFamily: fontEn, letterSpacing: 1 }}>{item.year}</div>
      <div style={{ fontSize: 20, marginTop: 9, color: '#7a6a48', letterSpacing: 3, fontFamily: fontZh }}>{item.age}</div>
      <div style={{ position: 'absolute', left: 0, right: 0, bottom: -1, height: 5, background: `linear-gradient(90deg,${T.red} 50%, ${T.gold} 50%)` }} />
    </div>
  );
};

export const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const { width } = useVideoConfig();
  const dim = frame > 13 * BEAT_FRAMES ? 1 : 0;
  const out = interpolate(frame, [14 * BEAT_FRAMES, 15 * BEAT_FRAMES], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  const capIdx = CARD_BEATS.reduce((acc, b, i) => (frame >= b * BEAT_FRAMES ? i : acc), 0);
  const capAt = CARD_BEATS[capIdx] * BEAT_FRAMES;
  const capO = interpolate(frame, [capAt, capAt + 12], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) * out;
  const cur = M[capIdx];

  const A_START = Math.round(beatSec(15) * FPS);
  const B_START = Math.round(beatSec(15) * FPS);

  return (
    <AbsoluteFill style={{ fontFamily: fontZh, ...smoothText }}>
      {/* 红线 + 年份牌 */}
      <div style={{
        position: 'absolute', left: '4%', right: '4%', top: 184, height: 2,
        background: `linear-gradient(90deg, transparent, ${T.red} 6%, ${T.red} 94%, transparent)`,
        transformOrigin: 'left center',
        opacity: out,
        transform: `scaleX(${interpolate(frame, [0, 24], [0, 1], { extrapolateRight: 'clamp' })})`,
      }} />
      {M.map((m) => <Card key={m.year} item={m} frame={frame} w={width} dim={dim} out={out} />)}

      {/* 卡片期间的下方文案（进一步加大，手机端也要一眼看清） */}
      <div style={{ position: 'absolute', left: 0, right: 0, top: 480, textAlign: 'center', opacity: capO }}>
        <div style={{
          fontSize: 88, fontWeight: 700, letterSpacing: 8, lineHeight: 1.22,
          color: cur.gold ? T.gold : T.text, textShadow: '0 8px 38px rgba(0,0,0,0.92)',
        }}>{cur.zh}</div>
        <div style={{
          fontSize: 28, letterSpacing: 5, color: '#a8b0c0', marginTop: 22,
          fontFamily: fontEn, fontStyle: 'italic',
        }}>{cur.en}</div>
      </div>

      {/* 全屏标题卡 B：90 后，你出生了（唯一片头卡，不绑定出生年份） */}
      <Sequence from={B_START}>
        <TitleCard
          kicker="CHRONICLE · 90 后"
          title="90 后，你出生了"
          subtitle="一个欣欣向荣的年代"
          en="Born in a Thriving Era"
          variant="seal"
        />
      </Sequence>
    </AbsoluteFill>
  );
};
