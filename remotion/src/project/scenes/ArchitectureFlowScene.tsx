import React from 'react';
import {AbsoluteFill, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ProjectLaunchPlan, ProjectScene} from '../types';

/**
 * 第 3 幕 architecture（架构流图）——冷调玻璃拟态 / 科技感节点流图。
 *
 * 设计约束：
 * - 纯 props 驱动（只读 scene / plan / nodes / edges），不读任何全局状态，
 *   可脱离 Root.tsx 用 `npx remotion still` 直接渲染静帧；
 * - 与 HookScene 一致：组件内部用 `<Sequence from={0} durationInFrames=...>` 封装，
 *   父级按 scene.startFrame 摆放；
 * - 节点卡为玻璃拟态（backdropFilter blur + rgba(255,255,255,0.06) 底板），
 *   连线为 <svg> path（accentColor 40% 透明），其上叠加半径 4 的脉冲圆点；
 * - 入场动效基准帧统一从 scene.events 解析，缺失事件回退 0，避免各幕动效起点漂移。
 */

/** 深空曜石底色与冷白文字（与 Root.tsx 的 ProjectLaunchVideo 底色一致）。 */
const OBSIDIAN = '#0B0D12';
const COLD_WHITE = '#F2F5F9';
/** accentColor 非法时的兜底主色（冷调靛蓝，非黑金主题）。 */
const FALLBACK_ACCENT = '#5E6AD2';

const FONT_SANS = 'system-ui, -apple-system, "PingFang SC", "Noto Sans SC", sans-serif';
const FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 节点入场 stagger 间隔（帧）：各节点相差 8 帧出发。 */
const NODE_STAGGER_FRAMES = 8;
/** 节点卡基础高度（与 SVG 坐标同一像素体系）。 */
const CARD_H = 104;
/** 节点网格最大列数。 */
const MAX_COLS = 3;
/** 脉冲圆点沿连线往返的循环周期（帧）。 */
const PULSE_PERIOD_FRAMES = 30;
/** 脉冲圆点半径。 */
const PULSE_RADIUS = 4;
/** 入场前留 6 帧让背景辉光与网格先立住（与 HookScene 节奏一致）。 */
const NODE_ENTER_OFFSET = 6;
/** 字幕在开场后第 10 帧出现（避开标题弹性入场的峰值）。 */
const SUBTITLE_START_FRAME = 10;
/** 结尾淡出占用的帧数。 */
const EXIT_FRAMES = 12;

const styles = {
  root: {
    backgroundColor: OBSIDIAN,
    color: COLD_WHITE,
    fontFamily: FONT_SANS,
    overflow: 'hidden',
  },
  grid: {
    backgroundImage:
      'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
    backgroundSize: '56px 56px',
  },
  header: {
    display: 'flex',
    flexDirection: 'column' as const,
    alignItems: 'center',
  },
  eyebrowTag: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 12,
    padding: '10px 22px',
    borderRadius: 999,
    border: '1px solid rgba(255,255,255,0.10)',
    backgroundColor: 'rgba(255,255,255,0.05)',
    fontFamily: FONT_MONO,
    fontSize: 22,
    letterSpacing: 3.5,
    fontWeight: 600,
    color: 'rgba(242,245,249,0.72)',
  },
  headline: {
    margin: 0,
    marginTop: 26,
    fontSize: 64,
    fontWeight: 800,
    lineHeight: 1.16,
    letterSpacing: -0.6,
    color: COLD_WHITE,
    textAlign: 'center' as const,
    textShadow: '0 18px 60px rgba(0,0,0,0.55)',
    wordBreak: 'break-word' as const,
  },
  nodeCard: {
    borderRadius: 20,
    border: '1px solid rgba(255,255,255,0.14)',
    backgroundColor: 'rgba(255,255,255,0.06)',
    backdropFilter: 'blur(18px) saturate(140%)',
    WebkitBackdropFilter: 'blur(18px) saturate(140%)',
    boxShadow: '0 26px 70px rgba(0,0,0,0.42)',
    display: 'flex',
    flexDirection: 'column' as const,
    justifyContent: 'center',
    gap: 9,
    padding: '0 24px',
    boxSizing: 'border-box' as const,
    overflow: 'hidden' as const,
  },
  nodeIndexRow: {
    display: 'flex' as const,
    alignItems: 'center' as const,
    gap: 10,
  },
  nodeIndex: {
    fontFamily: FONT_MONO,
    fontSize: 18,
    letterSpacing: 2.4,
    fontWeight: 600,
    color: 'rgba(242,245,249,0.48)',
  },
  nodeLabel: {
    fontSize: 30,
    fontWeight: 700,
    lineHeight: 1.22,
    letterSpacing: 0.2,
    color: COLD_WHITE,
    wordBreak: 'break-word' as const,
  },
  emptyCard: {
    maxWidth: 860,
    padding: '34px 44px',
    borderRadius: 24,
    border: '1px dashed rgba(255,255,255,0.18)',
    backgroundColor: 'rgba(255,255,255,0.04)',
    color: 'rgba(242,245,249,0.72)',
    fontSize: 30,
    fontWeight: 600,
    lineHeight: 1.4,
    textAlign: 'center' as const,
  },
  subtitleWrap: {
    position: 'absolute' as const,
    left: 72,
    right: 72,
    bottom: 88,
    display: 'flex',
    justifyContent: 'center',
  },
  subtitleCard: {
    maxWidth: 940,
    padding: '22px 34px',
    borderRadius: 20,
    backgroundColor: 'rgba(255,255,255,0.80)',
    border: '1px solid rgba(255,255,255,0.55)',
    boxShadow: '0 22px 70px rgba(0,0,0,0.34)',
    color: '#10141C',
    fontSize: 34,
    fontWeight: 650,
    lineHeight: 1.38,
    letterSpacing: 0.4,
    textAlign: 'center' as const,
  },
} as const;

/**
 * 取本幕的动效基准帧：events 中 frame 最小的事件（含 whoosh）；
 * 缺失事件时回退 0（与 HookScene 同一约定），保证各幕动效起点不漂移。
 */
const resolveEventBaseFrame = (scene: ProjectScene | null | undefined): number => {
  const events = Array.isArray(scene?.events) ? scene.events : [];
  const first = events
    .filter((event) => event && Number.isFinite(event.frame))
    .sort((a, b) => a.frame - b.frame)[0];
  return first ? Math.max(0, first.frame) : 0;
};

/** accentColor 可能来自运行时 JSON（不受 TS 约束），必须兜底成合法色值。 */
const resolveAccent = (plan: ProjectLaunchPlan | null | undefined): string => {
  const candidate = plan?.ipProfile?.accentColor;
  if (typeof candidate === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(candidate.trim())) {
    return candidate.trim();
  }
  return FALLBACK_ACCENT;
};

/** 把 hex 色转成 rgba()，用于连线/辉光/叠加层；非 hex 输入返回冷调靛蓝兜底。 */
const withAlpha = (hex: string, alpha: number): string => {
  const raw = hex.replace('#', '');
  const full =
    raw.length === 3
      ? raw
          .split('')
          .map((char) => char + char)
          .join('')
      : raw;
  if (full.length !== 6) {
    return `rgba(94, 106, 210, ${alpha})`;
  }
  const value = Number.parseInt(full, 16);
  if (!Number.isFinite(value)) {
    return `rgba(94, 106, 210, ${alpha})`;
  }
  return `rgba(${(value >> 16) & 0xff}, ${(value >> 8) & 0xff}, ${value & 0xff}, ${alpha})`;
};

/** 单个节点在画布上的绝对坐标（节点卡左上角 + 中心点 + 行列号）。 */
type NodeLayout = {
  x: number;
  y: number;
  width: number;
  height: number;
  cx: number;
  cy: number;
  col: number;
  row: number;
};

/**
 * 网格均分布局：按 MAX_COLS 列切成若干行，每行内水平均分，
 * 最后一行不足列数时整行居中；行数多时按行高压缩卡片高度，保证任何节点数量都不溢出舞台。
 */
const buildLayout = (
  count: number,
  area: {left: number; top: number; width: number; height: number},
): NodeLayout[] => {
  if (count <= 0) {
    return [];
  }
  const cols = Math.min(MAX_COLS, count);
  const rows = Math.ceil(count / cols);
  const colGap = rows > 2 ? 40 : 64;
  const cellW = (area.width - colGap * (cols - 1)) / cols;
  const cellH = area.height / rows;
  const cardH = Math.min(CARD_H, Math.max(64, Math.round(cellH * 0.82)));

  const layouts: NodeLayout[] = [];
  for (let index = 0; index < count; index += 1) {
    const row = Math.floor(index / cols);
    const col = index % cols;
    const inRow = Math.min(cols, count - row * cols);
    const rowWidth = inRow * cellW + colGap * (inRow - 1);
    const rowOffsetX = area.left + (area.width - rowWidth) / 2;
    const x = rowOffsetX + col * (cellW + colGap);
    const y = area.top + row * cellH + (cellH - cardH) / 2;
    layouts.push({
      x,
      y,
      width: cellW,
      height: cardH,
      cx: x + cellW / 2,
      cy: y + cardH / 2,
      col,
      row,
    });
  }
  return layouts;
};

/**
 * 连线的二次贝塞尔几何：起点在源卡片下缘中点（同行时用左右缘中点），
 * 终点在目标卡片上缘中点；控制点按列差做轻微外凸，让横向连线带弧度、不压住卡片文字。
 */
type EdgeGeometry = {
  p0: {x: number; y: number};
  p1: {x: number; y: number};
  p2: {x: number; y: number};
  d: string;
};

const buildEdgeGeometry = (from: NodeLayout, to: NodeLayout): EdgeGeometry => {
  const sameRow = from.row === to.row;
  const forward = to.col >= from.col;

  const p0 = sameRow
    ? {x: forward ? from.x + from.width : from.x, y: from.cy}
    : {x: from.cx, y: from.y + from.height};
  const p2 = sameRow
    ? {x: forward ? to.x : to.x + to.width, y: to.cy}
    : {x: to.cx, y: to.y};

  const bulge = forward ? 1 : -1;
  const magnitude = from.cx === to.cx ? 0 : Math.min(46, Math.abs(p2.x - p0.x) * 0.12);
  const p1 = {x: (p0.x + p2.x) / 2 + bulge * magnitude, y: (p0.y + p2.y) / 2};

  return {p0, p1, p2, d: `M ${p0.x} ${p0.y} Q ${p1.x} ${p1.y} ${p2.x} ${p2.y}`};
};

/** 二次贝塞尔取点：t ∈ [0,1]，用于脉冲圆点沿连线端点插值移动。 */
const quadPoint = (
  p0: {x: number; y: number},
  p1: {x: number; y: number},
  p2: {x: number; y: number},
  t: number,
): {x: number; y: number} => {
  const mt = 1 - t;
  return {
    x: mt * mt * p0.x + 2 * mt * t * p1.x + t * t * p2.x,
    y: mt * mt * p0.y + 2 * mt * t * p1.y + t * t * p2.y,
  };
};

export type ArchitectureFlowSceneProps = {
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  nodes: Array<{id: string; label: string}>;
  edges: Array<{from: string; to: string}>;
};

/**
 * ArchitectureFlowScene：5 幕中的第 3 幕（架构流图）。
 * - 节点按网格均分，入场为 8 帧 stagger 的 spring（轻微弹性回弹）；
 * - 连线用 <svg> path（accentColor 40% 透明），其上叠加半径 4 的脉冲圆点，
 *   按 30 帧周期沿连线端点往返插值；
 * - 节点卡为玻璃拟态，底部字幕条与 HookScene 完全一致；
 * - 末 12 帧整体淡出，避免硬切。
 */
export const ArchitectureFlowScene: React.FC<ArchitectureFlowSceneProps> = ({
  scene,
  plan,
  nodes,
  edges,
}) => {
  const duration = Math.max(1, Math.round(scene?.durationInFrames ?? 1));

  return (
    <Sequence from={0} durationInFrames={duration} name={`architecture:${scene?.id ?? 'scene'}`}>
      <ArchitectureFlowSceneBody
        scene={scene}
        plan={plan}
        nodes={nodes}
        edges={edges}
        duration={duration}
      />
    </Sequence>
  );
};

const ArchitectureFlowSceneBody: React.FC<ArchitectureFlowSceneProps & {duration: number}> = ({
  scene,
  plan,
  nodes,
  edges,
  duration,
}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const accent = resolveAccent(plan);
  const baseFrame = resolveEventBaseFrame(scene);

  // payload 来自运行时 JSON，必须防御性过滤掉缺字段条目，避免 undefined 解构。
  const safeNodes = (Array.isArray(nodes) ? nodes : []).filter(
    (node): node is {id: string; label: string} =>
      Boolean(node) && typeof node.id === 'string' && node.id.length > 0,
  );
  const safeEdges = (Array.isArray(edges) ? edges : []).filter(
    (edge): edge is {from: string; to: string} =>
      Boolean(edge) && typeof edge.from === 'string' && typeof edge.to === 'string',
  );

  // 舞台安全区：顶部留给标题，底部留给字幕条。
  const stageLeft = Math.round(width * 0.07);
  const stageTop = Math.round(height * 0.24);
  const stageWidth = width - stageLeft * 2;
  const stageHeight = Math.round(height * 0.47);

  const layouts = buildLayout(safeNodes.length, {
    left: stageLeft,
    top: stageTop,
    width: stageWidth,
    height: stageHeight,
  });
  const indexById = new Map(safeNodes.map((node, index) => [node.id, index]));

  // 标题区入场（与 HookScene 同一 spring 手感），从基准帧起算。
  const headerEnter = spring({
    frame: frame - baseFrame,
    fps,
    config: {damping: 14, mass: 0.9, stiffness: 110},
  });
  const headerOpacity = interpolate(headerEnter, [0, 1], [0, 1], clamp);
  const headerShiftY = interpolate(headerEnter, [0, 1], [24, 0], clamp);

  // 字幕卡：第 10 帧起显示，避开节点弹性入场的峰值。
  const subtitleStart = Math.max(baseFrame, SUBTITLE_START_FRAME);
  const subtitleOpacity = interpolate(frame, [subtitleStart, subtitleStart + 12], [0, 1], clamp);
  const subtitleShift = interpolate(frame, [subtitleStart, subtitleStart + 12], [22, 0], clamp);

  // 结尾淡出（同时轻微上浮，避免硬切）。
  const exitOpacity = interpolate(frame, [duration - EXIT_FRAMES, duration], [1, 0], clamp);
  const exitShift = interpolate(frame, [duration - EXIT_FRAMES, duration], [0, -22], clamp);

  const headline = (scene?.headline || '').trim() || (plan?.project?.name ?? '').trim();
  const narration = (scene?.narration ?? '').trim();

  // 节点 stagger：每个节点比前一个晚 NODE_STAGGER_FRAMES 帧出发。
  const nodeEnter = (index: number) =>
    spring({
      frame: frame - baseFrame - NODE_ENTER_OFFSET - index * NODE_STAGGER_FRAMES,
      fps,
      config: {damping: 13, mass: 0.85, stiffness: 120},
    });

  // 连线淡入：所有节点「出发」后再点亮（避免线先于节点出现），
  // 同时把起点夹在结尾淡出之前，避免短幕时连线几乎看不到。
  const lastNodeStart =
    baseFrame + NODE_ENTER_OFFSET + Math.max(0, safeNodes.length - 1) * NODE_STAGGER_FRAMES;
  const revealDeadline = Math.max(lastNodeStart, duration - EXIT_FRAMES - 14);
  const edgesRevealStart = Math.min(lastNodeStart + 6, revealDeadline);
  const edgesReveal = interpolate(frame, [edgesRevealStart, edgesRevealStart + 14], [0, 1], clamp);

  // 脉冲循环：30 帧周期内在连线上 0→1→0 往返（线性插值，非缓动）。
  const pulsePhase = ((frame % PULSE_PERIOD_FRAMES) + PULSE_PERIOD_FRAMES) % PULSE_PERIOD_FRAMES;
  const pulseT = interpolate(
    pulsePhase,
    [0, PULSE_PERIOD_FRAMES / 2, PULSE_PERIOD_FRAMES],
    [0, 1, 0],
    clamp,
  );

  return (
    <AbsoluteFill
      style={{
        ...styles.root,
        opacity: exitOpacity,
        transform: `translateY(${exitShift}px)`,
      }}
    >
      {/* 冷调辉光：主色压在中心偏上，形成玻璃质感的空间感 */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at 50% 26%, ${withAlpha(accent, 0.22)} 0%, rgba(11,13,18,0) 60%)`,
        }}
      />
      <AbsoluteFill style={styles.grid} />

      {/* 标题区：编号标签 + 本幕 headline */}
      <div
        style={{
          ...styles.header,
          position: 'absolute',
          left: 72,
          right: 72,
          top: Math.round(height * 0.085),
          opacity: headerOpacity,
          transform: `translateY(${headerShiftY}px)`,
        }}
      >
        <div style={styles.eyebrowTag}>
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: 5,
              backgroundColor: accent,
              boxShadow: `0 0 16px ${withAlpha(accent, 0.9)}`,
            }}
          />
          <span>03 · ARCHITECTURE</span>
        </div>
        {headline ? <h1 style={styles.headline}>{headline}</h1> : null}
      </div>

      {/* SVG 连线层：与节点卡片共用绝对像素坐标系 */}
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}
      >
        {safeEdges.map((edge, index) => {
          const fromIndex = indexById.get(edge.from);
          const toIndex = indexById.get(edge.to);
          if (fromIndex === undefined || toIndex === undefined || fromIndex === toIndex) {
            return null;
          }
          const from = layouts[fromIndex];
          const to = layouts[toIndex];
          if (!from || !to) {
            return null;
          }
          const geometry = buildEdgeGeometry(from, to);
          const pulse = quadPoint(geometry.p0, geometry.p1, geometry.p2, pulseT);
          return (
            <g key={`edge-${edge.from}->${edge.to}-${index}`} opacity={edgesReveal}>
              <path
                d={geometry.d}
                fill="none"
                stroke={withAlpha(accent, 0.4)}
                strokeWidth={2.5}
                strokeLinecap="round"
              />
              <circle cx={pulse.x} cy={pulse.y} r={PULSE_RADIUS * 2.6} fill={withAlpha(accent, 0.18)} />
              <circle cx={pulse.x} cy={pulse.y} r={PULSE_RADIUS} fill={accent} opacity={0.95} />
            </g>
          );
        })}
      </svg>

      {/* 节点卡层：玻璃拟态 + stagger spring 入场 */}
      {safeNodes.map((node, index) => {
        const layout = layouts[index];
        if (!layout) {
          return null;
        }
        const enter = nodeEnter(index);
        const opacity = interpolate(enter, [0, 1], [0, 1], clamp);
        const shiftY = interpolate(enter, [0, 1], [46, 0], clamp);
        const scale = interpolate(enter, [0, 1], [0.86, 1], clamp);
        return (
          <div
            key={node.id}
            style={{
              ...styles.nodeCard,
              position: 'absolute',
              left: layout.x,
              top: layout.y,
              width: layout.width,
              height: layout.height,
              opacity,
              transform: `translateY(${shiftY}px) scale(${scale})`,
              borderColor: withAlpha(accent, 0.22),
              boxShadow: `0 26px 70px rgba(0,0,0,0.42), inset 0 0 0 1px ${withAlpha(accent, 0.12)}`,
            }}
          >
            <div style={styles.nodeIndexRow}>
              <span
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: 5,
                  backgroundColor: accent,
                  boxShadow: `0 0 14px ${withAlpha(accent, 0.85)}`,
                }}
              />
              <span style={styles.nodeIndex}>{String(index + 1).padStart(2, '0')}</span>
            </div>
            <div style={styles.nodeLabel}>{node.label}</div>
          </div>
        );
      })}

      {/* 节点为空时给显式中文提示，不静默渲染空白画面 */}
      {safeNodes.length === 0 ? (
        <div
          style={{
            position: 'absolute',
            left: 0,
            right: 0,
            top: stageTop + stageHeight / 2 - 60,
            display: 'flex',
            justifyContent: 'center',
            opacity: headerOpacity,
          }}
        >
          <div style={styles.emptyCard}>
            该幕未提供架构节点（payload.nodes 为空），请检查 project_plan.json 中 architecture 幕的数据。
          </div>
        </div>
      ) : null}

      {narration ? (
        <div style={styles.subtitleWrap}>
          <div
            style={{
              ...styles.subtitleCard,
              opacity: subtitleOpacity,
              transform: `translateY(${subtitleShift}px)`,
            }}
          >
            {narration}
          </div>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

export default ArchitectureFlowScene;
