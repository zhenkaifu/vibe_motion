import React from 'react';
import { AbsoluteFill, Sequence, useCurrentFrame, interpolate } from 'remotion';
import timeline from './data/timeline.json';
import { sec2frame } from './beat';
import { Bg } from './Background';
import { Intro } from './Intro';
import { Era } from './Era';
import { SCENES } from './scenes';
import { T, F, fontZh, fontEn } from './theme';
import { serifZh } from './serif';

type Seg = (typeof timeline)['segments'][number];

/** 年代 → 场景组件映射（每段一张"具体的事情"的画面） */
export const SCENE_MAP: Record<string, string> = {
  p1: 'Crt1993', p2: 'Tv1997', p3: 'Y2K1999', p4: 'Bid2001',
  p5: 'Sars2003', p6: 'LiuXiang2004', p7: 'Fireworks2008', p8: 'QqFarm2009',
  p9: 'Expo2010', p10: 'Doomsday2012', p11: 'Phone2013', p12: 'Live2016',
  p13: 'Mask2020', p14: 'Ai2024', p15: 'NowLife',
};

const Outro: React.FC = () => {
  const frame = useCurrentFrame();
  const a = interpolate(frame, [0, 16], [0, 1], { extrapolateRight: 'clamp' });
  const b = interpolate(frame, [2 * 15.32, 2 * 15.32 + 16], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const UmbrellaView = SCENES.Umbrella[0];   // 场景重构后取视图组的第一套构图（蜡烛 + 撑伞人）
  return (
    <AbsoluteFill style={{ fontFamily: serifZh }}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 230, display: 'flex', justifyContent: 'center', transform: 'scale(1.2)' }}>
        <UmbrellaView frame={frame} />
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 540, textAlign: 'center', opacity: a }}>
        <div style={{ fontSize: F.event, fontWeight: 600, letterSpacing: 6, color: T.text, fontFamily: serifZh }}>
          如果你也是 90 后，<span style={{ color: T.gold }}>评论区报个到</span>
        </div>
        <div style={{ fontSize: F.eventEn, letterSpacing: 3, color: T.mute, marginTop: 12, fontFamily: fontEn, fontStyle: 'italic' }}>
          Leave a Comment If You Are Also a Post-90s
        </div>
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 660, textAlign: 'center', opacity: b }}>
        <div style={{ fontSize: 64, fontWeight: 700, letterSpacing: 6, color: T.gold, fontFamily: serifZh }}>我们，真的是一起长大的</div>
      </div>
    </AbsoluteFill>
  );
};

export const Full: React.FC = () => {
  const introEnd = sec2frame(timeline.montage.end);
  const endCard = sec2frame(timeline.end_card);
  const total = sec2frame(timeline.total);
  return (
    <AbsoluteFill>
      <Bg />
      <Sequence from={0} durationInFrames={introEnd + 4}>
        <Intro />
      </Sequence>
      {timeline.segments.map((seg: Seg, i: number) => (
        <Sequence key={seg.id} from={sec2frame(seg.start)} durationInFrames={sec2frame(seg.end) - sec2frame(seg.start)}>
          <Era seg={seg} scene={SCENE_MAP[seg.id]} idx={i + 1} total={timeline.segments.length} />
        </Sequence>
      ))}
      <Sequence from={endCard} durationInFrames={total - endCard}>
        <Outro />
      </Sequence>
    </AbsoluteFill>
  );
};
