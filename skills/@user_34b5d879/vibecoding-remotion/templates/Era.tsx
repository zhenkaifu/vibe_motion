import React from 'react';
import { useCurrentFrame, interpolate, AbsoluteFill } from 'remotion';
import { sec2frame, BEAT_FRAMES } from './beat';
import { T, smoothText } from './theme';
import { SCENES, SHOT_VIEW } from './scenes';
import { TitleCard } from './TitleCard';
import { fitLines } from './fit';
import { serifZh } from './serif';

type Shot = { start: number; end: number; texts: string[]; layout: string; pos?: string; kind?: string; cardTitle?: string };
type SegCard = { kicker: string; title: string; subtitle: string; en: string; gold: boolean };
type Seg = {
  id: string; year: string; age: string; event: string; en: string; gold: boolean;
  start: number; end: number;
  lines: { t: number; text: string }[];
  shots: Shot[];
  card: SegCard;
};

/** 字幕统一规格（对齐参考视频）：全部衬线、同一字重、同一基色；
 *  字号随句长变化，但**同一镜头内所有行字号一致**（以最长行为准）；
 *  金色只用于关键词点缀与整屏标题卡。 */
const MAIN_COLOR = '#f4eee0';
const textSize = (len: number) => (len <= 8 ? 100 : len <= 12 ? 86 : len <= 16 ? 76 : len <= 20 ? 68 : 60);

/** 关键词金色点缀：「」内必金；专名词表命中也金 */
const KEYWORDS = [
  '偷菜', 'QQ 号', 'QQ', '千年虫', '悲伤', '末日', '北京，欢迎你', '12 秒 88', '刘翔',
  '世博会', '澳门', '非典', '4G', '麻辣烫', '健康码', '直播间', '短视频', '世贸组织',
  '演唱会门票', 'AI', '评论区', '科学家', '宇航员',
];
const highlight = (line: string, key: string): React.ReactNode[] => {
  const out: React.ReactNode[] = [];
  const parts = line.split(/(「[^」]*」)/g).filter(Boolean);
  parts.forEach((p, pi) => {
    if (p.startsWith('「')) { out.push(<span key={`b${pi}`} style={{ color: T.gold }}>{p}</span>); return; }
    let rest = p; let k = 0;
    while (rest.length) {
      let hit: { kw: string; at: number } | null = null;
      for (const kw of KEYWORDS) {
        const at = rest.indexOf(kw);
        if (at >= 0 && (hit === null || at < hit.at)) hit = { kw, at };
      }
      if (!hit) { out.push(<span key={`${pi}-${k++}`}>{rest}</span>); break; }
      if (hit.at > 0) out.push(<span key={`${pi}-${k++}`}>{rest.slice(0, hit.at)}</span>);
      out.push(<span key={`${pi}-${k++}`} style={{ color: T.gold }}>{hit.kw}</span>);
      rest = rest.slice(hit.at + hit.kw.length);
    }
    void key;
  });
  return out;
};

/** 场景区羽化遮罩：四边淡出，避免图形被硬切成方块 */
const FEATHER: React.CSSProperties = {
  WebkitMaskImage:
    'linear-gradient(180deg, transparent 0%, #000 16%, #000 84%, transparent 100%), linear-gradient(90deg, transparent 0%, #000 6%, #000 94%, transparent 100%)',
  maskImage:
    'linear-gradient(180deg, transparent 0%, #000 16%, #000 84%, transparent 100%), linear-gradient(90deg, transparent 0%, #000 6%, #000 94%, transparent 100%)',
  WebkitMaskComposite: 'source-in',
  maskComposite: 'intersect',
};

const ChapterMark: React.FC<{ year: string; age: string; opacity: number }> = ({ year, age, opacity }) => (
  <div style={{ position: 'absolute', left: 96, top: 148, opacity, ...smoothText }}>
    <div style={{ fontSize: 38, fontWeight: 500, color: T.gold, letterSpacing: 3, fontFamily: serifZh }}>{year}
      <span style={{ fontSize: 22, color: '#8d93a3', marginLeft: 12, letterSpacing: 4 }}>{age}</span>
    </div>
    <div style={{ width: 150, height: 2, background: `linear-gradient(90deg, ${T.gold}, transparent)`, marginTop: 10 }} />
  </div>
);

export const Era: React.FC<{ seg: Seg; scene: string; idx?: number; total?: number }> = ({ seg, scene, idx = 1, total = 15 }) => {
  const frame = useCurrentFrame();
  const base = sec2frame(seg.start);
  const views = SCENES[scene] ?? SCENES.Crt1993;
  const segLen = sec2frame(seg.end) - base;
  const shots: Shot[] = seg.shots && seg.shots.length
    ? seg.shots
    : [{ start: seg.start, end: seg.end, texts: seg.lines.map((l) => l.text), layout: 'lead', pos: 'center' }];

  const openEnd = sec2frame(shots[0].start) - base;
  const showOpen = frame < openEnd && seg.id !== 'p1';

  const shotIdx = shots.reduce((acc, sh, i) => (frame >= sec2frame(sh.start) - base ? i : acc), 0);
  const shot = shots[shotIdx];
  const shotStart = sec2frame(shot.start) - base;
  const shotEnd = sec2frame(shot.end) - base;

  const gone = interpolate(frame, [segLen - 16, segLen - 6], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const inO = interpolate(frame, [shotStart, shotStart + 9], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const outO = interpolate(frame, [shotEnd - 6, shotEnd], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const flash = interpolate(frame, [shotStart, shotStart + 3, shotStart + 8], [0, 0.12, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const chap = interpolate(frame, [openEnd, openEnd + 14], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) * gone;

  /* ① 段落开场：章节卡（居中堆叠） */
  if (showOpen) {
    return (
      <AbsoluteFill>
        <TitleCard
          kicker={seg.card.kicker}
          title={seg.card.title}
          subtitle={seg.card.subtitle}
          en={seg.card.en}
          gold={seg.card.gold}
          variant="slate"
          index={`${String(idx).padStart(2, '0')} / ${total}`}
        />
      </AbsoluteFill>
    );
  }

  /* ② 重要文案：整屏标题卡（火漆版式） */
  if (shot.kind === 'card') {
    return (
      <AbsoluteFill>
        <TitleCard kicker={`CHRONICLE ${seg.year}`} title={shot.cardTitle || shot.texts[0]} en={seg.en} variant="seal" slow startFrame={shotStart} />
      </AbsoluteFill>
    );
  }

  /* ③ 常规镜头 */
  const mapping = SHOT_VIEW[scene];
  const View = views[mapping && mapping[shotIdx] !== undefined ? mapping[shotIdx] : shotIdx % views.length];
  const viewStart = shotIdx === 0 ? 0 : shotStart;
  const viewIn = interpolate(frame, [viewStart, viewStart + 10], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const viewOut = interpolate(frame, [shotEnd - 8, shotEnd], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const viewO = Math.min(viewIn, viewOut) * gone;
  const drift = interpolate(frame, [shotStart, shotEnd], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const op = inO * outO * gone;

  /* 版式：center = 上图下文；left/right = 短句分栏（图形一侧、一句话另一侧） */
  const pos = shot.pos ?? 'center';
  const sceneBox: React.CSSProperties =
    pos === 'left'
      ? { left: 90, width: 740, top: 210, height: 500 }
      : pos === 'right'
        ? { right: 90, width: 740, top: 210, height: 500 }
        : { left: 0, right: 0, top: 200, height: 340 };
  const sceneScale = (pos === 'center' ? 1.26 : 1.3) * (1 + drift * 0.03);
  const textBox: React.CSSProperties =
    pos === 'left'
      ? { left: 900, right: 140, top: 0, height: 1080, justifyContent: 'center', alignItems: 'flex-start' }
      : pos === 'right'
        ? { left: 140, right: 900, top: 0, height: 1080, justifyContent: 'center', alignItems: 'flex-start' }
        : { left: 0, right: 0, top: 690, alignItems: 'center' };
  const maxW = pos === 'center' ? 1660 : 820;

  /* 同镜统一字号：以最长行定档，所有行一致（不再"有的粗有的细"） */
  const maxLineLen = Math.max(...shot.texts.map((t) => [...t].length));
  const tier = textSize(maxLineLen);

  /* 景深：下一行出场时，本行虚化并压暗（参考视频的景深手法） */
  const stagger = Math.round(BEAT_FRAMES * 1.5);
  const textNodes = (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 30 }}>
      {shot.texts.map((tx, i) => {
        const fitted = fitLines(tx, tier, 3, maxW, pos !== 'center');
        /* 入场方向轮换：左滑入 / 下方升入 / 右滑入 / 上方落下（不再全从左侧划入） */
        const m = i % 4;
        const dir = i % 2 === 0 ? 1 : -1;
        const dx0 = (m === 0 ? dir : m === 2 ? -dir : 0) * 110;
        const dy0 = (m === 1 ? 1 : m === 3 ? -1 : 0) * 90;
        const lineAt = shotStart + i * stagger;
        const ease = (t: number) => 1 - Math.pow(1 - t, 3);
        const sx = interpolate(frame, [lineAt, lineAt + 20], [dx0, 0], {
          extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease,
        });
        const sy = interpolate(frame, [lineAt, lineAt + 20], [dy0, 0], {
          extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease,
        });
        /* 横向入场才带持续漂移；垂直入场只做轻微下沉，避免叠加晃动 */
        const flow = dy0 === 0 ? interpolate(frame, [lineAt, shotEnd], [0, -dir * 30], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) : 0;
        const settle = interpolate(frame, [lineAt, lineAt + 22], [1.05, 1], {
          extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
          easing: (t) => 1 - Math.pow(1 - t, 2),
        });
        const o = interpolate(frame, [lineAt, lineAt + 13], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) * op;
        /* 景深：下一行出场并停留约 1.6 秒后，本行才虚化压暗（第一句要读得完） */
        const isLast = i === shot.texts.length - 1;
        const nextAt = shotStart + (i + 1) * stagger;
        const blur = isLast ? 0 : interpolate(frame, [nextAt + 48, nextAt + 64], [0, 6], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
        const dim = isLast ? 1 : interpolate(frame, [nextAt + 48, nextAt + 64], [1, 0.45], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
        return (
          <div key={i} style={{
            display: 'flex', flexDirection: 'column', gap: 4,
            opacity: o * dim,
            transform: `translate(${(sx + flow).toFixed(1)}px, ${sy.toFixed(1)}px) scale(${settle.toFixed(3)})`,
            transformOrigin: pos === 'center' ? 'center center' : 'left center',
            filter: blur > 0.15 ? `blur(${blur.toFixed(2)}px)` : undefined,
          }}>
            {fitted.lines.map((ln, j) => (
              <div key={j} style={{
                fontSize: fitted.size, color: MAIN_COLOR, fontWeight: 600,
                letterSpacing: 3, lineHeight: 1.3, whiteSpace: 'nowrap',
                textShadow: '0 4px 22px rgba(0,0,0,0.92)',
              }}>{highlight(ln, `${i}-${j}`)}</div>
            ))}
          </div>
        );
      })}
    </div>
  );

  return (
    <AbsoluteFill style={{ fontFamily: serifZh, ...smoothText }}>
      <ChapterMark year={seg.year} age={seg.age} opacity={chap} />

      <div style={{
        position: 'absolute', overflow: 'hidden', opacity: viewO, ...FEATHER, ...sceneBox,
        display: 'flex', justifyContent: 'center', alignItems: 'center',
      }}>
        <div style={{ transform: `scale(${sceneScale})`, transformOrigin: 'center center' }}>
          <View frame={frame} shot={shotIdx} />
        </div>
        {/* 氛围光尘：缓慢上浮，让画面有呼吸感 */}
        {Array.from({ length: 12 }).map((_, i) => {
          const px = ((i * 137 + 30) % 96) + 2;
          const speed = 6 + (i % 5) * 3;
          const py = (((i * 89 + 15) - drift * speed) % 90 + 90) % 90;
          const r = 1.6 + (i % 3) * 0.8;
          return (
            <div key={`d${i}`} style={{
              position: 'absolute', left: `${px}%`, top: `${py + 4}%`,
              width: r, height: r, borderRadius: '50%',
              background: '#f0d693', opacity: 0.05 + (i % 3) * 0.025,
            }} />
          );
        })}
      </div>

      <div style={{ position: 'absolute', inset: 0, background: '#fff', opacity: flash, pointerEvents: 'none' }} />

      <div style={{ position: 'absolute', display: 'flex', flexDirection: 'column', ...textBox }}>
        {textNodes}
      </div>

      <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: 3, background: 'rgba(212,175,94,0.12)' }}>
        <div style={{ height: 3, width: `${Math.min(100, (frame / Math.max(1, segLen)) * 100)}%`, background: T.gold, opacity: 0.7 }} />
      </div>
    </AbsoluteFill>
  );
};
