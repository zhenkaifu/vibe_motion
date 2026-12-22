import React from 'react';
import {
  AbsoluteFill,
  Img,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
  spring,
} from 'remotion';
import type {ProjectLaunchPlan, ProjectScene} from '../types';

/**
 * 第 4 幕 ui_showcase（截图展示）——3D 透视推拉镜头。
 *
 * 设计约束：
 * - 纯 props 驱动（只读 scene / plan / assetPath），不读任何全局状态，可独立渲染静帧；
 * - 组件内部用 <Sequence from={0} durationInFrames={scene.durationInFrames}> 封装，
 *   父级按 scene.startFrame 摆放；
 * - `assetPath` 指向 `remotion/public/project_assets/` 下的图片（相对 public 的路径，
 *   由 staticFile 解析）；为 null / 空串 / 脏值时渲染 dashed 占位框，绝不抛错中断渲染；
 * - 所有动效的基准帧统一从 scene.events 解析（whoosh 优先），缺失时回退 0，
 *   保证各幕动效起点不漂移。
 */

/** 深空曜石底色与冷白文字（与 HookScene / Root.tsx 保持一致）。 */
const OBSIDIAN = '#0B0D12';
const COLD_WHITE = '#F2F5F9';
/** plan.ipProfile.accentColor 非法时的兜底主色（冷调靛蓝，非黑金主题）。 */
const FALLBACK_ACCENT = '#5E6AD2';

const FONT_SANS = 'system-ui, -apple-system, "PingFang SC", "Noto Sans SC", sans-serif';
const FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace';

/** 字幕在开场后第 10 帧出现（避开镜头推拉的起始峰值），与 HookScene 一致。 */
const SUBTITLE_START_FRAME = 10;
/** 结尾 whoosh 淡出占用的帧数。 */
const EXIT_FRAMES = 12;
/** 推拉镜头占用本幕前 2/3 时长。 */
const PUSH_RATIO = 2 / 3;
/** 透视焦距（px）：1000px 是「贴近但不夸张」的平衡点。 */
const PERSPECTIVE = 1000;

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 截图缺失时的占位文案（冷灰）。 */
export const PLACEHOLDER_TEXT = '截图待补充';
/** 截图路径合法但图片加载失败时的占位文案（冷灰），避免渲染被 cancelRender 打断。 */
export const LOAD_FAILED_TEXT = '截图加载失败';
/** assetPath 非法（目录穿越 / 空串 / 绝对路径）时的兜底提示，写入 alt 而非抛错。 */
export const INVALID_ASSET_TEXT = '截图路径无效';

/**
 * 取本幕的 whoosh 对齐帧：events 中 frame 最小且 sfx === 'whoosh' 的事件；
 * 没有 whoosh 事件时回退到本幕的第一条事件，再回退到 0。
 * 与 HookScene 同源规则，动效起点永远与音效触发点对齐。
 */
export const resolveWhooshFrame = (scene: ProjectScene): number => {
  const events = Array.isArray(scene?.events) ? scene.events : [];
  const whoosh = events
    .filter((event) => event && event.sfx === 'whoosh' && Number.isFinite(event.frame))
    .sort((a, b) => a.frame - b.frame)[0];
  if (whoosh) {
    return Math.max(0, whoosh.frame);
  }
  const first = events
    .filter((event) => event && Number.isFinite(event.frame))
    .sort((a, b) => a.frame - b.frame)[0];
  return first ? Math.max(0, first.frame) : 0;
};

/** accentColor 可能来自运行时 JSON（不受 TS 约束），必须兜底成合法色值。 */
export const resolveAccent = (plan: ProjectLaunchPlan): string => {
  const candidate = plan?.ipProfile?.accentColor;
  if (typeof candidate === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(candidate.trim())) {
    return candidate.trim();
  }
  return FALLBACK_ACCENT;
};

/** 把 hex 色转成 rgba()，用于玻璃辉光/叠加层；非 hex 输入返回兜底色。 */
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
  const r = (value >> 16) & 0xff;
  const g = (value >> 8) & 0xff;
  const b = value & 0xff;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
};

/**
 * 把调用方传入的 assetPath 归一化成可交给 staticFile 的相对路径。
 *
 * ui_showcase 的素材在审校阶段绑定，运行期可能是 null / undefined / 空串 /
 * 非字符串 / 带目录穿越的脏值。任何非法输入都归一化为 null（走占位框分支），
 * 保证渲染流程不因单个字段脏值整体崩溃。
 *
 * 目录穿越守卫：按 Path.parts 精确拒绝任何包含 `..` 的路径段，同时拒绝绝对路径
 * （POSIX 根 `/abs` 与 Windows 盘符 `C:\`），避免绕过 public 根目录边界。
 */
export const normalizeAssetPath = (assetPath: unknown): string | null => {
  if (typeof assetPath !== 'string') {
    return null;
  }
  const trimmed = assetPath.trim();
  if (!trimmed) {
    return null;
  }
  // 统一反斜杠，避免 Windows 风格路径绕过 '/' 分隔的 `..` 段检查。
  const unified = trimmed.replace(/\\/g, '/');
  // 绝对路径不允许：staticFile 只接受 public 下的相对路径。
  if (unified.startsWith('/') || /^[a-zA-Z]:/.test(unified)) {
    return null;
  }
  if (unified.split('/').some((segment) => segment === '..')) {
    return null;
  }
  return unified;
};

/** 从 runtime JSON 里安全读取 payload.asset（payload 可能是脏值）。 */
export const resolvePayloadAsset = (scene: ProjectScene): unknown => {
  const payload = scene?.payload as {asset?: unknown} | undefined;
  return payload?.asset;
};

/**
 * 组件入口 props：
 * - scene：本幕数据（headline / narration / durationInFrames / payload）；
 * - plan：整片 plan（用于解析 accentColor 与项目名兜底）；
 * - assetPath：payload.asset 归一化后的截图路径（相对 public），null → 占位框。
 */
export type UiShowcaseSceneProps = {
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  assetPath: string | null;
};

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
    fontSize: 64,
    fontWeight: 800,
    lineHeight: 1.18,
    letterSpacing: -0.6,
    color: COLD_WHITE,
    textShadow: '0 14px 44px rgba(0,0,0,0.5)',
    wordBreak: 'break-word' as const,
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
 * UiShowcaseScene：第 4 幕截图推拉。
 * - 截图框按 3D 透视入场：rotateX/rotateY 从 -8° 收到 0°，scale 0.9 → 1.06；
 * - 推拉只占用本幕前 2/3 时长，后 1/3 保持终态供观众阅读（避免画面一直在动）；
 * - assetPath 为 null 时渲染 dashed 占位框 +「截图待补充」冷灰文字，不抛错；
 * - 图片加载失败时同样退回占位分支（文案「截图加载失败」+ 路径），避免 <Img> 的
 *   cancelRender 把整部渲染打断；
 * - 底部字幕条与 HookScene 一致（白色 80% 透明圆角卡）；
 * - 最后 12 帧整体 opacity 淡出 + 轻微上浮，与 whoosh 离场对齐。
 */
export const UiShowcaseScene: React.FC<UiShowcaseSceneProps> = ({scene, plan, assetPath}) => {
  const duration = Math.max(1, Math.round(scene?.durationInFrames ?? 1));

  return (
    <Sequence from={0} durationInFrames={duration} name={`ui_showcase:${scene?.id ?? 'scene'}`}>
      <UiShowcaseSceneBody scene={scene} plan={plan} assetPath={assetPath} duration={duration} />
    </Sequence>
  );
};

const UiShowcaseSceneBody: React.FC<{
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  assetPath: string | null;
  duration: number;
}> = ({scene, plan, assetPath, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const accent = resolveAccent(plan);

  // 动效基准帧统一从 scene.events 解析，缺失回退 0，避免各幕起点漂移。
  const whooshFrame = resolveWhooshFrame(scene);
  // 推拉镜头在 whoosh 帧起算的前 2/3 时长内完成；至少留 1 帧，防止 duration 极小时除零。
  const pushFrames = Math.max(1, Math.round(duration * PUSH_RATIO));
  const pushEnd = whooshFrame + pushFrames;

  // 3D 透视推拉：rotateX/rotateY 由 -8° 收到 0°，scale 0.9 → 1.06。
  const rotateX = interpolate(frame, [whooshFrame, pushEnd], [-8, 0], clamp);
  const rotateY = interpolate(frame, [whooshFrame, pushEnd], [-8, 0], clamp);
  const scale = interpolate(frame, [whooshFrame, pushEnd], [0.9, 1.06], clamp);
  const frameOpacity = interpolate(frame, [whooshFrame, whooshFrame + 14], [0, 1], clamp);

  // 标题与 eyebrow 标签的弹性入场（与 HookScene 同款 damping，保证 5 幕观感统一）。
  const enter = spring({
    frame: frame - whooshFrame,
    fps,
    delay: 0,
    config: {damping: 14, mass: 0.9, stiffness: 110},
  });
  const titleOpacity = interpolate(enter, [0, 1], [0, 1], clamp);
  const titleShiftY = interpolate(enter, [0, 1], [34, 0], clamp);

  // 推拉到位后的主色扫描线，暗示「镜头已停稳」。
  const sweepProgress = interpolate(frame, [pushEnd - 18, pushEnd + 6], [0, 1], clamp);

  // 字幕卡：第 10 帧起显示，避免与标题弹性入场的峰值打架。
  const subtitleStart = Math.max(whooshFrame, SUBTITLE_START_FRAME);
  const subtitleOpacity = interpolate(frame, [subtitleStart, subtitleStart + 12], [0, 1], clamp);
  const subtitleShift = interpolate(frame, [subtitleStart, subtitleStart + 12], [22, 0], clamp);

  // 结尾 12 帧淡出（轻微上浮，避免硬切）。
  const exitOpacity = interpolate(frame, [duration - EXIT_FRAMES, duration], [1, 0], clamp);
  const exitShift = interpolate(frame, [duration - EXIT_FRAMES, duration], [0, -22], clamp);

  const headline = (scene?.headline || '').trim() || (plan?.project?.name ?? '').trim();
  const narration = (scene?.narration ?? '').trim();

  // assetPath 可能来自未归一化的调用方，这里再过一次守卫，杜绝目录穿越。
  const safeAssetPath = normalizeAssetPath(assetPath);

  // <Img> 在重试耗尽后会调用 cancelRender 直接打断整部渲染；而截图素材在审校阶段
  // 才绑定，文件缺失/损坏是可预期状态。这里本地捕获 onError 并退回占位分支，
  // 既不静默产出空白帧，也不让单张图把整部视频渲染打断。
  const [assetFailed, setAssetFailed] = React.useState(false);
  React.useEffect(() => {
    // 换图/换幕时复位失败态，避免上一张图的失败影响下一张。
    setAssetFailed(false);
  }, [safeAssetPath]);
  const showImage = Boolean(safeAssetPath) && !assetFailed;

  return (
    <AbsoluteFill
      style={{
        ...styles.root,
        opacity: exitOpacity,
        transform: `translateY(${exitShift}px)`,
      }}
    >
      {/* 冷调辉光：主色在中心偏上，压住纯黑，形成玻璃质感的空间感 */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at 50% 34%, ${withAlpha(
            accent,
            0.2,
          )} 0%, rgba(11,13,18,0) 58%)`,
        }}
      />
      <AbsoluteFill style={styles.grid} />

      {/* 顶部标题区：eyebrow + headline，信息层级高于截图本身 */}
      <div
        style={{
          position: 'absolute',
          left: 96,
          right: 96,
          top: 92,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          gap: 26,
        }}
      >
        <div style={{...styles.eyebrowTag, opacity: titleOpacity}}>
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: 5,
              backgroundColor: accent,
              boxShadow: `0 0 16px ${withAlpha(accent, 0.9)}`,
            }}
          />
          <span>04 · UI SHOWCASE</span>
        </div>
        {headline ? (
          <h1
            style={{
              ...styles.headline,
              opacity: titleOpacity,
              transform: `translateY(${titleShiftY}px)`,
            }}
          >
            {headline}
          </h1>
        ) : null}
      </div>

      {/* 3D 舞台：perspective 挂在外层，transform 挂在截图框上，动静分离 */}
      <div
        style={{
          position: 'absolute',
          left: 72,
          right: 72,
          top: 300,
          bottom: 300,
          perspective: PERSPECTIVE,
          perspectiveOrigin: '50% 46%',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <div
          style={{
            width: '100%',
            height: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transformStyle: 'preserve-3d',
            opacity: frameOpacity,
            transform: `perspective(${PERSPECTIVE}px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) scale(${scale})`,
            transformOrigin: '50% 50%',
          }}
        >
          {showImage ? (
            <div
              style={{
                position: 'relative',
                width: '100%',
                height: '100%',
                borderRadius: 28,
                // 外框：冷白 8% 描边
                border: '1px solid rgba(242,245,249,0.08)',
                backgroundColor: 'rgba(255,255,255,0.05)',
                boxShadow: '0 40px 120px rgba(0,0,0,0.48)',
                overflow: 'hidden',
              }}
            >
              <Img
                key={safeAssetPath ?? ''}
                src={staticFile(safeAssetPath ?? '')}
                alt={headline || INVALID_ASSET_TEXT}
                onError={() => setAssetFailed(true)}
                style={{
                  width: '100%',
                  height: '100%',
                  objectFit: 'contain',
                  display: 'block',
                }}
              />
              {/* 推拉到位后的主色扫描线：轻量高光，不遮挡截图内容 */}
              <div
                style={{
                  position: 'absolute',
                  left: 0,
                  right: 0,
                  top: 0,
                  height: 3,
                  background: `linear-gradient(90deg, rgba(242,245,249,0) 0%, ${withAlpha(
                    accent,
                    0.85,
                  )} 50%, rgba(242,245,249,0) 100%)`,
                  opacity: 1 - sweepProgress,
                  transform: `translateY(${sweepProgress * 100}%)`,
                }}
              />
            </div>
          ) : (
            <div
              style={{
                width: '100%',
                height: '100%',
                borderRadius: 28,
                // dashed 占位框：明确告诉观众素材待补充，但画面仍完整
                border: '2px dashed rgba(242,245,249,0.22)',
                backgroundColor: 'rgba(255,255,255,0.03)',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 18,
              }}
            >
              <div
                style={{
                  width: 68,
                  height: 68,
                  borderRadius: 16,
                  border: '1px solid rgba(242,245,249,0.16)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: 'rgba(242,245,249,0.36)',
                  fontFamily: FONT_MONO,
                  fontSize: 26,
                  fontWeight: 600,
                }}
              >
                UI
              </div>
              <div
                style={{
                  color: 'rgba(242,245,249,0.42)',
                  fontSize: 34,
                  fontWeight: 600,
                  letterSpacing: 1.2,
                }}
              >
                {assetFailed ? LOAD_FAILED_TEXT : PLACEHOLDER_TEXT}
              </div>
              {assetFailed && safeAssetPath ? (
                <div
                  style={{
                    color: 'rgba(242,245,249,0.30)',
                    fontFamily: FONT_MONO,
                    fontSize: 20,
                    letterSpacing: 0.6,
                    maxWidth: 720,
                    textAlign: 'center',
                  }}
                >
                  {safeAssetPath}
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>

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

export default UiShowcaseScene;
