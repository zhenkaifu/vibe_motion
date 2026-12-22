import React from 'react';
import {AbsoluteFill, Sequence, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {AudioMixer} from './AudioMixer';
import {ArchitectureFlowScene} from './scenes/ArchitectureFlowScene';
import {CodeTerminalScene} from './scenes/CodeTerminalScene';
import type {CodeTerminalCode} from './scenes/CodeTerminalScene';
import {HookScene} from './scenes/HookScene';
import {IpOutroScene} from './scenes/IpOutroScene';
import {UiShowcaseScene} from './scenes/UiShowcaseScene';
import {assertValidPlan} from './types';
import type {
  ArchitectureEdge,
  ArchitectureNode,
  ProjectLaunchPlan,
  ProjectLaunchVideoProps,
  ProjectScene,
  SceneKind,
} from './types';

/**
 * ProjectLaunchVideo：5 幕科技感发布视频的主合成容器。
 *
 * 结构（自底向上）：
 * 1. BackgroundGrid —— 深空曜石底 + 细网格 + 两团 accentColor 6% 透明径向极光（缓慢 drift）；
 * 2. 5 幕场景 —— 按 plan.scenes 的 startFrame/durationInFrames 用 <Sequence> 摆放，
 *    外层按 scene.kind 分发到对应场景组件（映射表见 SCENE_COMPONENT）；
 * 3. 顶部项目角标 —— project.name + tagline（截断），固定在安全区 top 48 / 左右 64；
 * 4. 全片统一 IP 角标水印 —— 右下角 displayName + handle，整片不随场景切换；
 * 5. 底部进度条 —— 宽度按 totalFrames 从 0 插值到 100%，accentColor；
 * 6. AudioMixer —— 四路音频（人声/整轨音效/背景乐/事件 SFX）。
 *
 * 安全区：9:16（竖屏）左右各留 80px，16:9（横屏）左右各留 120px，
 * 依据 plan.metadata.aspectRatio 条件化，保证两种画幅下都不出现文字裁切与元素重叠。
 */

/** 深空曜石底色与冷白文字（与各场景组件保持同一色板）。 */
const OBSIDIAN = '#0B0D12';
const COLD_WHITE = '#F2F5F9';
/** accentColor 非法时的兜底主色（冷调靛蓝，非黑金主题）。 */
const FALLBACK_ACCENT = '#5E6AD2';
const FONT_SANS = 'system-ui, -apple-system, "PingFang SC", "Noto Sans SC", sans-serif';
const FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 顶部项目角标的安全区：距顶 48，左右各 64（全画幅统一，不再叠加左右安全区）。 */
const HEADER_TOP = 48;
const HEADER_SIDE = 64;

/** 底部进度条高度与安全区。 */
const PROGRESS_HEIGHT = 8;
const PROGRESS_BOTTOM = 0;

/** 极光漂移的完整周期（帧）与两团光斑的 drift 周期基准。 */
const AURORA_PERIOD_FRAMES = 420;

/** 把 hex 色转成 rgba()；非 hex 输入返回冷调靛蓝兜底。 */
export const withAlpha = (hex: string, alpha: number): string => {
  const raw = (typeof hex === 'string' ? hex : '').replace('#', '');
  const full =
    raw.length === 3
      ? raw
          .split('')
          .map((char) => char + char)
          .join('')
      : raw;
  if (full.length !== 6 || !/^[0-9a-fA-F]{6}$/.test(full)) {
    return `rgba(94, 106, 210, ${alpha})`;
  }
  const value = Number.parseInt(full, 16);
  const r = (value >> 16) & 0xff;
  const g = (value >> 8) & 0xff;
  const b = value & 0xff;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
};

/** accentColor 来自运行时 JSON，必须兜底成合法色值，避免 CSS 静默丢失主色。 */
export const resolveAccent = (plan: ProjectLaunchPlan | null | undefined): string => {
  const candidate = plan?.ipProfile?.accentColor;
  if (typeof candidate === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(candidate.trim())) {
    return candidate.trim();
  }
  return FALLBACK_ACCENT;
};

/**
 * 安全区左右内边距：9:16 各留 80px，16:9 各留 120px。
 * aspectRatio 为运行时字符串，未命中时按 9:16（竖屏）保守兜底（留白更大更安全）。
 */
export const resolveSafeSide = (plan: ProjectLaunchPlan | null | undefined): number =>
  plan?.metadata?.aspectRatio === '16:9' ? 120 : 80;

/** 截断过长文本：保留完整可读部分并补省略号，避免角标撑破安全区。 */
export const truncateText = (text: unknown, max: number): string => {
  const value = (typeof text === 'string' ? text : '').trim();
  if (value.length <= max) {
    return value;
  }
  return `${value.slice(0, Math.max(0, max - 1)).trimEnd()}…`;
};

/**
 * BackgroundGrid：细网格 + 两团 accentColor 6% 透明径向极光（缓慢 drift）。
 *
 * 极光位置用 useCurrentFrame + interpolate 沿正弦式往返漂移（18% → 82%），
 * 只改 transform，不触发重排，静帧渲染结果确定且可复现。
 */
export const BackgroundGrid: React.FC<{accent: string}> = ({accent}) => {
  const frame = useCurrentFrame();
  // 两团光斑反向漂移，避免整片背景像一块平移的贴图。
  const driftA = interpolate(
    frame % AURORA_PERIOD_FRAMES,
    [0, AURORA_PERIOD_FRAMES / 2, AURORA_PERIOD_FRAMES],
    [18, 82, 18],
    clamp,
  );
  const driftB = interpolate(
    (frame + AURORA_PERIOD_FRAMES / 3) % AURORA_PERIOD_FRAMES,
    [0, AURORA_PERIOD_FRAMES / 2, AURORA_PERIOD_FRAMES],
    [82, 18, 82],
    clamp,
  );
  const verticalA = interpolate(
    (frame + 60) % AURORA_PERIOD_FRAMES,
    [0, AURORA_PERIOD_FRAMES / 2, AURORA_PERIOD_FRAMES],
    [14, 46, 14],
    clamp,
  );
  const verticalB = interpolate(
    (frame + 200) % AURORA_PERIOD_FRAMES,
    [0, AURORA_PERIOD_FRAMES / 2, AURORA_PERIOD_FRAMES],
    [82, 52, 82],
    clamp,
  );

  return (
    <AbsoluteFill style={{backgroundColor: OBSIDIAN, overflow: 'hidden'}}>
      {/* 细网格：56px 方格里 1px 冷白网格线，压得很淡，只作空间感提示 */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px)',
          backgroundSize: '56px 56px',
        }}
      />
      {/* 极光 A：左上暖光斑（accentColor 6% 透明），持续漂移 */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at ${driftA}% ${verticalA}%, ${withAlpha(
            accent,
            0.06,
          )} 0%, rgba(11,13,18,0) 58%)`,
        }}
      />
      {/* 极光 B：右下冷光斑（accentColor 6% 透明），反向漂移 */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at ${driftB}% ${verticalB}%, ${withAlpha(
            accent,
            0.06,
          )} 0%, rgba(11,13,18,0) 60%)`,
        }}
      />
      {/* 极角压暗：让画面四角沉下去，主体更聚焦 */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'radial-gradient(circle at 50% 50%, rgba(11,13,18,0) 46%, rgba(11,13,18,0.55) 100%)',
        }}
      />
    </AbsoluteFill>
  );
};

/** 顶部项目角标：project.name + tagline（截断），固定 top 48 / 左右 64 的安全区内。 */
const ProjectHeader: React.FC<{plan: ProjectLaunchPlan; accent: string}> = ({plan, accent}) => {
  const name = truncateText(plan?.project?.name, 28) || '这个项目';
  const tagline = truncateText(plan?.project?.tagline, 44);

  return (
    <div
      style={{
        position: 'absolute',
        top: HEADER_TOP,
        left: HEADER_SIDE,
        right: HEADER_SIDE,
        display: 'flex',
        alignItems: 'center',
        gap: 16,
        minWidth: 0,
      }}
    >
      {/* accentColor 圆点：与各幕 eyebrow 的点同位风格 */}
      <span
        style={{
          width: 12,
          height: 12,
          borderRadius: 6,
          flexShrink: 0,
          backgroundColor: accent,
          boxShadow: `0 0 18px ${withAlpha(accent, 0.85)}`,
        }}
      />
      <span
        style={{
          fontFamily: FONT_MONO,
          fontSize: 24,
          fontWeight: 700,
          letterSpacing: 2.4,
          color: COLD_WHITE,
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          maxWidth: '46%',
        }}
      >
        {name}
      </span>
      {tagline ? (
        <>
          <span style={{width: 1, height: 20, backgroundColor: 'rgba(255,255,255,0.18)', flexShrink: 0}} />
          <span
            style={{
              fontSize: 22,
              fontWeight: 500,
              letterSpacing: 0.6,
              color: 'rgba(242,245,249,0.58)',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              minWidth: 0,
            }}
          >
            {tagline}
          </span>
        </>
      ) : null}
    </div>
  );
};

/** 全片统一 IP 角标水印：右下角 displayName + handle，整片不随场景切换。 */
const IpWatermark: React.FC<{plan: ProjectLaunchPlan; side: number}> = ({plan, side}) => {
  const displayName = truncateText(plan?.ipProfile?.displayName, 16);
  const handle = truncateText(plan?.ipProfile?.handle, 24);
  const label = [displayName, handle].filter((part) => part.length > 0).join(' · ');

  if (!label) {
    return null;
  }

  return (
    <div
      style={{
        position: 'absolute',
        right: side,
        bottom: PROGRESS_BOTTOM + PROGRESS_HEIGHT + 22,
        display: 'flex',
        alignItems: 'center',
        gap: 10,
        padding: '10px 20px',
        borderRadius: 999,
        border: '1px solid rgba(255,255,255,0.14)',
        backgroundColor: 'rgba(11,13,18,0.55)',
        fontFamily: FONT_MONO,
        fontSize: 20,
        fontWeight: 600,
        letterSpacing: 1.4,
        color: 'rgba(242,245,249,0.72)',
        maxWidth: `calc(100% - ${side * 2}px)`,
        whiteSpace: 'nowrap',
        overflow: 'hidden',
        textOverflow: 'ellipsis',
      }}
    >
      {label}
    </div>
  );
};

/** 底部进度条：宽度按 totalFrames 从 0 线性推进到 100%，accentColor 填充。 */
const ProgressBar: React.FC<{totalFrames: number; accent: string}> = ({totalFrames, accent}) => {
  const frame = useCurrentFrame();
  const safeTotal = Number.isFinite(totalFrames) && totalFrames > 0 ? totalFrames : 1;
  const progress = interpolate(frame, [0, safeTotal], [0, 100], clamp);

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: PROGRESS_BOTTOM,
        height: PROGRESS_HEIGHT,
        backgroundColor: 'rgba(255,255,255,0.08)',
      }}
    >
      <div
        style={{
          width: `${progress}%`,
          height: '100%',
          backgroundColor: accent,
          boxShadow: `0 0 20px ${withAlpha(accent, 0.75)}`,
        }}
      />
    </div>
  );
};

/** payload 的防御性读取（运行时 JSON 不受 TS 约束，禁止直接点号解构）。 */
const readPayload = (scene: ProjectScene): Record<string, unknown> => {
  const payload = scene?.payload;
  return payload && typeof payload === 'object' ? (payload as Record<string, unknown>) : {};
};

/**
 * code_demo 幕的代码内容：
 * 优先用 payload.code_snippet，缺省（或 snippet 无效）时回退 narration 全文，
 * 保证终端里永远有内容可打，而不是空窗口。
 */
export const resolveCodeContent = (scene: ProjectScene): CodeTerminalCode => {
  const payload = readPayload(scene);
  const snippet = payload.code_snippet;
  const language =
    snippet && typeof snippet === 'object'
      ? String((snippet as Record<string, unknown>).language ?? '').trim()
      : '';
  const filepath =
    snippet && typeof snippet === 'object'
      ? String((snippet as Record<string, unknown>).filepath ?? '').trim()
      : '';
  const inlineSource =
    snippet && typeof snippet === 'object'
      ? (snippet as Record<string, unknown>).content ?? (snippet as Record<string, unknown>).code
      : undefined;

  const resolvedLanguage = language || 'python';

  if (typeof inlineSource === 'string' && inlineSource.trim().length > 0) {
    return {content: inlineSource, language: resolvedLanguage};
  }

  // payload 里通常只有 filepath/index（代码正文由审校阶段绑定），
  // 此时回退到 narration 全文，并在首行带出 filepath 提示，避免空终端。
  const narration = typeof scene?.narration === 'string' ? scene.narration.trim() : '';
  if (narration.length > 0) {
    const header = filepath ? `# ${filepath}\n` : '';
    return {content: `${header}${narration}`, language: resolvedLanguage};
  }

  if (filepath) {
    return {content: `# ${filepath}`, language: resolvedLanguage};
  }

  return {content: '', language: resolvedLanguage};
};

/** architecture 幕的 nodes / edges（逐条类型守卫，丢弃残缺条目）。 */
export const resolveArchitecturePayload = (
  scene: ProjectScene,
): {nodes: ArchitectureNode[]; edges: ArchitectureEdge[]} => {
  const payload = readPayload(scene);
  const rawNodes = Array.isArray(payload.nodes) ? payload.nodes : [];
  const rawEdges = Array.isArray(payload.edges) ? payload.edges : [];

  const nodes = rawNodes.filter(
    (node): node is ArchitectureNode =>
      Boolean(node) &&
      typeof (node as ArchitectureNode).id === 'string' &&
      (node as ArchitectureNode).id.length > 0,
  );
  const edges = rawEdges.filter(
    (edge): edge is ArchitectureEdge =>
      Boolean(edge) &&
      typeof (edge as ArchitectureEdge).from === 'string' &&
      typeof (edge as ArchitectureEdge).to === 'string',
  );

  return {nodes, edges};
};

/** ui_showcase 幕的截图素材：payload.asset 为 string 且非空时取用，否则 null。 */
export const resolveUiAsset = (scene: ProjectScene): string | null => {
  const payload = readPayload(scene);
  const asset = payload.asset;
  if (typeof asset === 'string' && asset.trim().length > 0) {
    return asset.trim();
  }
  return null;
};

/**
 * kind → 场景组件的分发映射表（5 幕各一个差异化组件，不存在占位渲染）。
 * 每个分支都按各场景组件的 props 契约传参，不做任何字段省略。
 */
const SCENE_COMPONENT: Record<
  SceneKind,
  React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan}>
> = {
  hook: ({scene, plan}) => <HookScene scene={scene} plan={plan} />,
  code_demo: ({scene, plan}) => (
    <CodeTerminalScene scene={scene} plan={plan} code={resolveCodeContent(scene)} />
  ),
  architecture: ({scene, plan}) => {
    const {nodes, edges} = resolveArchitecturePayload(scene);
    return <ArchitectureFlowScene scene={scene} plan={plan} nodes={nodes} edges={edges} />;
  },
  ui_showcase: ({scene, plan}) => (
    <UiShowcaseScene scene={scene} plan={plan} assetPath={resolveUiAsset(scene)} />
  ),
  ip_outro: ({scene, plan}) => <IpOutroScene scene={scene} plan={plan} />,
};

/** 场景容器：按 plan.scenes 的 startFrame/durationInFrames 用 Sequence 摆放单幕。 */
const SceneSlot: React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan; safeSide: number}> = ({
  scene,
  plan,
  safeSide,
}) => {
  const Component = SCENE_COMPONENT[scene.kind];

  return (
    <Sequence
      from={scene.startFrame}
      durationInFrames={scene.durationInFrames}
      name={`${scene.kind}:${scene.id}`}
    >
      {/* 场景内容统一内缩到安全区，9:16 与 16:9 都不贴边、不裁字 */}
      <AbsoluteFill
        style={{
          paddingLeft: safeSide,
          paddingRight: safeSide,
          boxSizing: 'border-box',
          overflow: 'hidden',
        }}
      >
        {Component ? <Component scene={scene} plan={plan} /> : null}
      </AbsoluteFill>
    </Sequence>
  );
};

/**
 * ProjectLaunchVideo：主合成容器。
 * 渲染前经共享纯函数 assertValidPlan 校验（与 calculateMetadata 同一入口），
 * 契约违例显式抛错，绝不静默出空白画面。
 */
export const ProjectLaunchVideo: React.FC<ProjectLaunchVideoProps> = ({plan}) => {
  const validPlan = assertValidPlan(plan);
  const accent = resolveAccent(validPlan);
  const safeSide = resolveSafeSide(validPlan);
  const totalFrames = validPlan.metadata.totalFrames;

  return (
    <AbsoluteFill style={{backgroundColor: OBSIDIAN, fontFamily: FONT_SANS, color: COLD_WHITE}}>
      {/* Noto Sans SC 字体声明：与 MainVideo 一致的 @font-face 注入方式 */}
      <style>{`
        @font-face {
          font-family: 'Noto Sans SC';
          src: url('${staticFile('fonts/NotoSansSC.ttf')}') format('truetype');
          font-weight: 100 900;
          font-display: block;
        }
      `}</style>

      {/* 1) 背景层：细网格 + 两团 accentColor 6% 透明径向极光（缓慢 drift） */}
      <BackgroundGrid accent={accent} />

      {/* 2) 5 幕场景：按 startFrame/durationInFrames 用 Sequence 摆放 */}
      {validPlan.scenes.map((scene) => (
        <SceneSlot key={scene.id} scene={scene} plan={validPlan} safeSide={safeSide} />
      ))}

      {/* 3) 顶部项目角标（安全区内，不可被场景遮挡） */}
      <ProjectHeader plan={validPlan} accent={accent} />

      {/* 4) 全片统一 IP 角标水印 */}
      <IpWatermark plan={validPlan} side={safeSide} />

      {/* 5) 底部进度条：totalFrames 内 0 → 100% */}
      <ProgressBar totalFrames={totalFrames} accent={accent} />

      {/* 6) 音频层：voiceover(1) / sfx(0.8) / bgm(0.15) / 事件 SFX(0.6) */}
      <AudioMixer plan={validPlan} />
    </AbsoluteFill>
  );
};

export default ProjectLaunchVideo;
