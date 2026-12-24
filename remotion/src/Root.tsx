import React from 'react';
import {
  AbsoluteFill,
  Composition,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {MainVideo} from './MainVideo';
import {DirectedVideo} from './DirectedVideo';
import type {Timeline, VideoProps} from './types';
import type {DirectorPlan} from './director/types';
import {
  assertValidPlan,
  resolveProjectSize,
} from './project/types';
import type {
  ArchitecturePayload,
  CodeDemoPayload,
  IpOutroPayload,
  ProjectLaunchPlan,
  ProjectLaunchVideoProps,
  ProjectScene,
  SceneKind,
  UiShowcasePayload,
} from './project/types';
import timelineJson from '../public/timeline.json';
import directorPlanJson from '../public/director_plan.json';

const initialTimeline = timelineJson as Timeline;
const initialDirectorPlan = directorPlanJson as DirectorPlan;
const defaultProps: VideoProps = {timeline: initialTimeline};
const calculateMetadata = ({props}: {props: VideoProps}) => ({
  durationInFrames: props.timeline.metadata.totalFrames,
  fps: props.timeline.metadata.fps,
  width: props.timeline.metadata.width,
  height: props.timeline.metadata.height,
});

/** 各幕的视觉主色（ip_outro 采用 IP 名片 accentColor）。 */
const KIND_ACCENT: Record<SceneKind, string> = {
  hook: '#5E6AD2',
  code_demo: '#3FB68B',
  architecture: '#F5A623',
  ui_showcase: '#E5484D',
  ip_outro: '#5E6AD2',
};

const KIND_LABEL: Record<SceneKind, string> = {
  hook: 'HOOK',
  code_demo: 'CODE DEMO',
  architecture: 'ARCHITECTURE',
  ui_showcase: 'UI SHOWCASE',
  ip_outro: 'IP OUTRO',
};

const FONT_FAMILY = 'system-ui, -apple-system, "PingFang SC", sans-serif';

const asPayload = <T,>(payload: Record<string, unknown>): T => payload as unknown as T;

/** 幕骨架：深色科技感底 + 网格 + 主色辉光 + 幕序号标签 + 底部旁白字幕。 */
const SceneShell: React.FC<{
  scene: ProjectScene;
  index: number;
  accent: string;
  children: React.ReactNode;
}> = ({scene, index, accent, children}) => (
  <AbsoluteFill
    style={{
      backgroundColor: '#0B0D12',
      backgroundImage: `radial-gradient(circle at 50% 28%, ${accent}30 0%, rgba(11,13,18,0) 62%)`,
      color: '#F4F6FB',
      fontFamily: FONT_FAMILY,
      overflow: 'hidden',
    }}
  >
    <AbsoluteFill
      style={{
        backgroundImage:
          'linear-gradient(rgba(255,255,255,0.045) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.045) 1px, transparent 1px)',
        backgroundSize: '48px 48px',
      }}
    />
    <div
      style={{
        position: 'absolute',
        top: 48,
        left: 56,
        display: 'flex',
        alignItems: 'center',
        gap: 14,
        fontSize: 22,
        letterSpacing: 4,
        fontWeight: 600,
        opacity: 0.75,
      }}
    >
      <span style={{color: accent}}>{`0${index + 1}`}</span>
      <span>{KIND_LABEL[scene.kind]}</span>
    </div>
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center'}}>{children}</AbsoluteFill>
    {scene.narration ? (
      <div
        style={{
          position: 'absolute',
          bottom: 56,
          left: 0,
          right: 0,
          textAlign: 'center',
          fontSize: 26,
          opacity: 0.65,
          padding: '0 96px',
        }}
      >
        {scene.narration}
      </div>
    ) : null}
  </AbsoluteFill>
);

/** 第 1 幕 hook：主标题弹簧入场 + 展开的强调线 + 副标题。 */
const HookScene: React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan; accent: string}> = ({
  scene,
  plan,
  accent,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 14, stiffness: 120}});
  const headline = scene.headline || plan.project.name;
  const underlineWidth = interpolate(frame, [8, 34], [0, 320], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <>
      <div
        style={{
          transform: `scale(${interpolate(enter, [0, 1], [0.92, 1])})`,
          opacity: interpolate(enter, [0, 1], [0, 1]),
          fontSize: 88,
          fontWeight: 800,
          textAlign: 'center',
          padding: '0 80px',
          lineHeight: 1.2,
        }}
      >
        {headline}
      </div>
      <div
        style={{
          marginTop: 28,
          height: 6,
          width: underlineWidth,
          borderRadius: 3,
          backgroundColor: accent,
          boxShadow: `0 0 24px ${accent}`,
        }}
      />
      {plan.project.tagline ? (
        <div style={{marginTop: 30, fontSize: 34, opacity: 0.78, textAlign: 'center'}}>
          {plan.project.tagline}
        </div>
      ) : null}
    </>
  );
};

/** 第 2 幕 code_demo：终端窗口 + 逐行键入的代码 + 闪烁光标。 */
const CodeDemoScene: React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan; accent: string}> = ({
  scene,
  plan,
  accent,
}) => {
  const frame = useCurrentFrame();
  const snippet = asPayload<Partial<CodeDemoPayload>>(scene.payload).code_snippet;
  const slug = plan.project.name.replace(/[^a-zA-Z0-9]+/g, '_').toLowerCase() || 'project';
  const lines = [
    `# ${snippet?.filepath || 'pipeline/project_director.py'}`,
    `def assemble_${slug}(repo):`,
    '    plan = director.direct(repo)',
    '    for scene in plan.scenes:',
    '        renderer.render(scene)',
    '    return launch(plan)',
  ];
  const visibleCount = Math.max(1, Math.min(lines.length, Math.floor(frame / 5) + 1));
  const cursorOn = Math.floor(frame / 12) % 2 === 0;

  return (
    <div
      style={{
        width: '82%',
        borderRadius: 18,
        overflow: 'hidden',
        border: `1px solid ${accent}55`,
        boxShadow: `0 24px 80px rgba(0,0,0,0.5), 0 0 40px ${accent}22`,
        backgroundColor: '#0E1117',
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          padding: '14px 20px',
          backgroundColor: '#161A23',
          fontSize: 20,
          opacity: 0.9,
        }}
      >
        <span style={{width: 14, height: 14, borderRadius: 7, backgroundColor: '#FF5F57'}} />
        <span style={{width: 14, height: 14, borderRadius: 7, backgroundColor: '#FEBC2E'}} />
        <span style={{width: 14, height: 14, borderRadius: 7, backgroundColor: '#28C840'}} />
        <span style={{marginLeft: 12, fontFamily: 'monospace'}}>
          {snippet?.filepath || 'project_director.py'}
        </span>
      </div>
      <div style={{padding: '28px 32px', fontFamily: 'monospace', fontSize: 26, lineHeight: 1.9}}>
        {lines.slice(0, visibleCount).map((line, index) => (
          <div key={index} style={{color: index === 0 ? '#7C8698' : '#D6E2EE'}}>
            <span style={{opacity: 0.4, marginRight: 20}}>{String(index + 1).padStart(2, '0')}</span>
            {line}
          </div>
        ))}
        {cursorOn ? (
          <div style={{height: 30, width: 16, backgroundColor: accent, marginTop: 4}} />
        ) : null}
      </div>
    </div>
  );
};

/** 第 3 幕 architecture：节点-连线架构图，节点按行排布、连线淡入。 */
const ArchitectureScene: React.FC<{scene: ProjectScene; accent: string}> = ({scene, accent}) => {
  const frame = useCurrentFrame();
  const payload = asPayload<Partial<ArchitecturePayload>>(scene.payload);
  const nodes = payload.nodes ?? [];
  const edges = payload.edges ?? [];
  const nodeIndex = new Map(nodes.map((node, index) => [node.id, index]));
  const positionOf = (index: number) => {
    const perRow = 3;
    const row = Math.floor(index / perRow);
    const col = index % perRow;
    const inRow = Math.min(perRow, nodes.length - row * perRow);
    const x = inRow === 1 ? 50 : 20 + (col * 60) / (inRow - 1);
    return {x, y: 28 + row * 36};
  };

  return (
    <div style={{position: 'relative', width: '84%', height: '62%'}}>
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        style={{position: 'absolute', inset: 0, width: '100%', height: '100%'}}
      >
        {edges.map((edge, index) => {
          const from = nodeIndex.get(edge.from);
          const to = nodeIndex.get(edge.to);
          if (from === undefined || to === undefined) {
            return null;
          }
          const a = positionOf(from);
          const b = positionOf(to);
          return (
            <line
              key={index}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke={accent}
              strokeWidth={0.5}
              strokeDasharray="2 1.4"
              opacity={interpolate(frame, [6 + index * 4, 18 + index * 4], [0, 0.9], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })}
            />
          );
        })}
      </svg>
      {nodes.map((node, index) => {
        const position = positionOf(index);
        return (
          <div
            key={node.id}
            style={{
              position: 'absolute',
              left: `${position.x}%`,
              top: `${position.y}%`,
              transform: `translate(-50%, -50%) scale(${interpolate(
                spring({frame: Math.max(0, frame - index * 3), fps: 30, config: {damping: 13}}),
                [0, 1],
                [0.7, 1],
              )})`,
              padding: '18px 30px',
              borderRadius: 14,
              border: `1.5px solid ${accent}`,
              backgroundColor: '#10141C',
              boxShadow: `0 0 28px ${accent}33`,
              fontSize: 24,
              fontWeight: 600,
              whiteSpace: 'nowrap',
            }}
          >
            {node.label}
          </div>
        );
      })}
    </div>
  );
};

/** 第 4 幕 ui_showcase：浏览器窗口骨架屏 + 扫过的高光。 */
const UiShowcaseScene: React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan; accent: string}> = ({
  scene,
  plan,
  accent,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const payload = asPayload<Partial<UiShowcasePayload>>(scene.payload);
  const shimmerX = interpolate(frame, [0, durationInFrames], [-160, 760], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        width: '72%',
        borderRadius: 20,
        overflow: 'hidden',
        border: `1px solid ${accent}55`,
        backgroundColor: '#0E1117',
        boxShadow: '0 24px 80px rgba(0,0,0,0.5)',
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 14,
          padding: '16px 22px',
          backgroundColor: '#161A23',
        }}
      >
        <div style={{flex: 1, borderRadius: 9, backgroundColor: '#0B0D12', padding: '8px 18px', fontSize: 20, opacity: 0.85}}>
          {payload.asset || `${plan.project.name.replace(/\s+/g, '').toLowerCase() || 'app'}.demo`}
        </div>
      </div>
      <div style={{position: 'relative', padding: 34, display: 'flex', flexDirection: 'column', gap: 22}}>
        <div style={{height: 34, width: '46%', borderRadius: 8, backgroundColor: '#1D2330'}} />
        <div style={{display: 'flex', gap: 22}}>
          <div style={{flex: 2, height: 220, borderRadius: 12, backgroundColor: '#151A24'}} />
          <div style={{flex: 1, display: 'flex', flexDirection: 'column', gap: 16}}>
            <div style={{height: 60, borderRadius: 10, backgroundColor: '#1D2330'}} />
            <div style={{height: 60, borderRadius: 10, backgroundColor: '#1D2330'}} />
            <div style={{height: 60, borderRadius: 10, backgroundColor: accent, opacity: 0.35}} />
          </div>
        </div>
        <div
          style={{
            position: 'absolute',
            top: 0,
            bottom: 0,
            width: 140,
            transform: `translateX(${shimmerX}px) skewX(-12deg)`,
            background: 'linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.08) 50%, rgba(255,255,255,0) 100%)',
          }}
        />
      </div>
      {scene.headline ? (
        <div style={{padding: '0 34px 30px', fontSize: 28, opacity: 0.8}}>{scene.headline}</div>
      ) : null}
    </div>
  );
};

/** 第 5 幕 ip_outro：IP 名片头像 + 逐字出现的口号 + 脉冲 CTA。 */
const IpOutroScene: React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan; accent: string}> = ({
  scene,
  plan,
  accent,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const payload = asPayload<Partial<IpOutroPayload>>(scene.payload);
  const displayName = payload.displayName || plan.ipProfile.displayName;
  const handle = payload.handle || plan.ipProfile.handle;
  const catchphrase = payload.catchphrase || plan.ipProfile.catchphrase || scene.headline;
  const cta = payload.cta || plan.ipProfile.cta || '关注我们';
  const color = payload.accentColor || plan.ipProfile.accentColor || accent;
  const enter = spring({frame, fps, config: {damping: 15, stiffness: 110}});
  const typed = catchphrase ? catchphrase.slice(0, Math.floor(frame / 2)) : '';
  const pulse = 1 + 0.05 * Math.sin(frame / 9);

  return (
    <>
      <div
        style={{
          width: 190,
          height: 190,
          borderRadius: '50%',
          border: `3px solid ${color}`,
          boxShadow: `0 0 48px ${color}55`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontSize: 84,
          fontWeight: 800,
          color,
          transform: `scale(${interpolate(enter, [0, 1], [0.6, 1])})`,
        }}
      >
        {(displayName.charAt(0) || 'A').toUpperCase()}
      </div>
      <div style={{marginTop: 34, fontSize: 56, fontWeight: 700}}>{displayName}</div>
      {handle ? <div style={{marginTop: 12, fontSize: 28, opacity: 0.6}}>{handle}</div> : null}
      {typed ? (
        <div style={{marginTop: 26, fontSize: 32, opacity: 0.85, minHeight: 44}}>{typed}</div>
      ) : null}
      <div
        style={{
          marginTop: 40,
          padding: '18px 54px',
          borderRadius: 999,
          backgroundColor: color,
          color: '#0B0D12',
          fontSize: 30,
          fontWeight: 700,
          transform: `scale(${pulse})`,
        }}
      >
        {cta}
      </div>
    </>
  );
};

/** 渲染层兜底示例 plan：字段与 Python 端 project_plan.json 一一对应，5 幕共 900 帧。 */
const defaultProjectPlan: ProjectLaunchPlan = {
  metadata: {
    fps: 30,
    width: 1080,
    height: 1920,
    aspectRatio: '9:16',
    totalFrames: 900,
    durationSeconds: 30,
    draftSource: 'rule',
    warnings: [],
  },
  project: {
    name: 'Project IP Studio',
    tagline: '把代码仓库一键拍成个人 IP 大片',
    techStack: ['Python', 'Remotion', 'DeepSeek'],
  },
  ipProfile: {
    id: 'default',
    displayName: 'AI 创作者',
    handle: '@ip_studio',
    accentColor: '#5E6AD2',
    avatarFile: null,
    catchphrase: '让每一段代码都被看见',
    cta: '关注获取同款工具',
  },
  audio: {
    voiceoverFile: null,
    sfxFile: null,
    bgmFile: null,
    voiceProvider: 'edge_tts',
  },
  scenes: [
    {
      id: 's1',
      kind: 'hook',
      startFrame: 0,
      durationInFrames: 150,
      narration: '写了三年的开源项目，却没人知道它的价值？',
      headline: '好代码，更该被看见',
      payload: {},
      events: [{frame: 0, sfx: 'whoosh'}],
    },
    {
      id: 's2',
      kind: 'code_demo',
      startFrame: 150,
      durationInFrames: 210,
      narration: '只需一行命令，自动扫描仓库生成导演分镜。',
      headline: '一行命令启动智能导演',
      payload: {
        code_snippet: {
          index: 0,
          language: 'python',
          filepath: 'pipeline/project_director.py',
          content: 'brief = analyze_repo(repo_path)\nplan = build_launch_plan(brief, profile)\n# 5 scenes ready in seconds',
        },
        snippetCount: 1,
      },
      events: [{frame: 0, sfx: 'typing'}],
    },
    {
      id: 's3',
      kind: 'architecture',
      startFrame: 360,
      durationInFrames: 180,
      narration: '从仓库洞察到声音克隆与渲染，全自动闭环。',
      headline: '全链路自动化流水线',
      payload: {
        nodes: [
          {id: 'ingest', label: 'Repo Scan'},
          {id: 'director', label: 'Director'},
          {id: 'renderer', label: 'Remotion'},
          {id: 'publish', label: 'Publish'},
        ],
        edges: [
          {from: 'ingest', to: 'director'},
          {from: 'director', to: 'renderer'},
          {from: 'renderer', to: 'publish'},
        ],
      },
      events: [{frame: 0, sfx: 'click'}],
    },
    {
      id: 's4',
      kind: 'ui_showcase',
      startFrame: 540,
      durationInFrames: 150,
      narration: '三步工作台，逐幕微调文案与视觉细节。',
      headline: '三步可视化审校工作台',
      payload: {asset: null},
      events: [{frame: 0, sfx: 'pop'}],
    },
    {
      id: 's5',
      kind: 'ip_outro',
      startFrame: 690,
      durationInFrames: 210,
      narration: '我是 AI 创作者，关注我一起玩转 AI 视频。',
      headline: '让每一段代码都被看见',
      payload: {
        displayName: 'AI 创作者',
        handle: '@ip_studio',
        tagline: '把代码仓库一键拍成个人 IP 大片',
        catchphrase: '让每一段代码都被看见',
        cta: '关注获取同款工具',
        accentColor: '#5E6AD2',
        avatarFile: null,
      },
      events: [{frame: 0, sfx: 'rise'}],
    },
  ],
};

/** 5 幕差异化视觉：每幕 kind 对应一个独立组件，不存在占位渲染。 */
const renderScene = (
  scene: ProjectScene,
  index: number,
  plan: ProjectLaunchPlan,
): React.ReactNode => {
  const accent = scene.kind === 'ip_outro' ? plan.ipProfile.accentColor : KIND_ACCENT[scene.kind];

  switch (scene.kind) {
    case 'hook':
      return (
        <SceneShell scene={scene} index={index} accent={accent}>
          <HookScene scene={scene} plan={plan} accent={accent} />
        </SceneShell>
      );
    case 'code_demo':
      return (
        <SceneShell scene={scene} index={index} accent={accent}>
          <CodeDemoScene scene={scene} plan={plan} accent={accent} />
        </SceneShell>
      );
    case 'architecture':
      return (
        <SceneShell scene={scene} index={index} accent={accent}>
          <ArchitectureScene scene={scene} accent={accent} />
        </SceneShell>
      );
    case 'ui_showcase':
      return (
        <SceneShell scene={scene} index={index} accent={accent}>
          <UiShowcaseScene scene={scene} plan={plan} accent={accent} />
        </SceneShell>
      );
    case 'ip_outro':
      return (
        <SceneShell scene={scene} index={index} accent={accent}>
          <IpOutroScene scene={scene} plan={plan} accent={accent} />
        </SceneShell>
      );
  }
};

/**
 * ProjectLaunchVideo：按 plan 的 5 幕结构渲染完整的科技感发布视频。
 * 渲染前先经共享纯函数 assertValidPlan 校验（与 calculateMetadata 同一入口），
 * 任何契约违例都会显式抛错而不是静默出空白画面。
 */
export const ProjectLaunchVideo: React.FC<ProjectLaunchVideoProps> = ({plan}) => {
  const validPlan = assertValidPlan(plan);

  return (
    <AbsoluteFill style={{backgroundColor: '#0B0D12'}}>
      {validPlan.scenes.map((scene, index) => (
        <Sequence
          key={scene.id}
          from={scene.startFrame}
          durationInFrames={scene.durationInFrames}
        >
          {renderScene(scene, index, validPlan)}
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};

/**
 * ProjectLaunchVideo 的动态元数据：复用 types.ts 的 assertValidPlan /
 * resolveProjectSize 推导画布尺寸与总帧数，规则不在此处重复定义。
 */
const calculateProjectMetadata = ({props}: {props: ProjectLaunchVideoProps}) => {
  const {metadata} = assertValidPlan(props?.plan);
  const {width, height} = resolveProjectSize(metadata);

  return {durationInFrames: metadata.totalFrames, fps: metadata.fps, width, height};
};

const defaultProjectSize = resolveProjectSize(defaultProjectPlan.metadata);

export const Root: React.FC = () => (
  <>
    <Composition
      id="MainVideo"
      component={MainVideo}
      defaultProps={defaultProps}
      durationInFrames={initialTimeline.metadata.totalFrames}
      fps={initialTimeline.metadata.fps}
      width={initialTimeline.metadata.width}
      height={initialTimeline.metadata.height}
      calculateMetadata={calculateMetadata}
    />
    <Composition
      id="DirectedVideo"
      component={DirectedVideo}
      defaultProps={{timeline: initialTimeline, plan: initialDirectorPlan}}
      durationInFrames={initialTimeline.metadata.totalFrames}
      fps={initialTimeline.metadata.fps}
      width={initialTimeline.metadata.width}
      height={initialTimeline.metadata.height}
      calculateMetadata={calculateMetadata}
    />
    <Composition
      id="ProjectLaunchVideo"
      component={ProjectLaunchVideo}
      defaultProps={{plan: defaultProjectPlan}}
      durationInFrames={defaultProjectPlan.metadata.totalFrames}
      fps={defaultProjectPlan.metadata.fps}
      width={defaultProjectSize.width}
      height={defaultProjectSize.height}
      calculateMetadata={calculateProjectMetadata}
    />
  </>
);
