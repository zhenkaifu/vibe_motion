import React from 'react';
import {
  AbsoluteFill,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import type {IpOutroPayload, ProjectLaunchPlan, ProjectScene} from '../types';

/**
 * 第 5 幕 ip_outro（个人 IP 名片落版）——冷调玻璃拟态名片卡。
 *
 * 设计约束：
 * - 纯 props 驱动（只读 scene / plan），不读任何全局状态，可脱离 Root.tsx
 *   用 `npx remotion still` 直接渲染静帧；
 * - 与 HookScene / UiShowcaseScene 一致：组件内部用
 *   `<Sequence from={0} durationInFrames={scene.durationInFrames}>` 封装，
 *   父级按 scene.startFrame 摆放；
 * - 信息层级：头像 → displayName（主标题）→ handle（弱化辅助）→ accentColor 细横线
 *   → cta（唯一主 CTA）→ plan.project.name 角标（弱化归属信息），
 *   每块区域最多 1 个主按钮，其余全部降权，避免「一屏全是主操作」；
 * - 头像来自 plan.ipProfile.avatarFile（经 staticFile 解析）：null / 脏值 / 图片加载失败
 *   三种情况都退回「首字母圆形占位」，绝不静默空白，也不让 <Img> 的 cancelRender
 *   打断整部渲染；
 * - 入场动效基准帧统一从 scene.events 解析，缺失事件回退 0，避免各幕动效起点漂移。
 */

/** 深空曜石底色与冷白文字（与 Root.tsx 的 ProjectLaunchVideo 底色一致）。 */
const OBSIDIAN = '#0B0D12';
const COLD_WHITE = '#F2F5F9';
/** accentColor 非法时的兜底主色（冷调靛蓝，非黑金主题）。 */
const FALLBACK_ACCENT = '#5E6AD2';

const FONT_SANS = 'system-ui, -apple-system, "PingFang SC", "Noto Sans SC", sans-serif';
const FONT_MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace';

/** 名片整体入场位移（px）：从下方 y+40 弹起。 */
const ENTER_SHIFT_Y = 40;
/** 收尾亮度微升占用的帧数（末 15 帧）。 */
const BRIGHTEN_FRAMES = 15;
/** 收尾亮度微升幅度：克制，避免最后一帧过曝。 */
const BRIGHTEN_AMOUNT = 0.07;
/** 细横线展开起始偏移（帧，相对基准帧）。 */
const RULE_START_OFFSET = 10;
/** 细横线展开耗时（帧）。 */
const RULE_SPAN_FRAMES = 26;
/** handle 出现偏移（帧，相对基准帧）。 */
const HANDLE_START_OFFSET = 16;
/** cta 与角标出现偏移（帧，相对基准帧）。 */
const CTA_START_OFFSET = 24;
/** 单元素出现淡入耗时（帧）。 */
const FADE_SPAN_FRAMES = 14;

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/**
 * 取本幕的入场基准帧：events 中 frame 最小的事件（通常为 whoosh）；
 * 没有事件时回退 0。与其它 4 幕同源规则，动效起点与音效触发点对齐。
 */
export const resolveBaseFrame = (scene: ProjectScene): number => {
  const events = Array.isArray(scene?.events) ? scene.events : [];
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

/** 把 hex 色转成 rgba()，用于辉光/叠加层；非 hex 输入返回兜底色。 */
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
 * 把 avatarFile 归一化成可交给 staticFile 的相对路径。
 *
 * avatarFile 由 Python 端 ip_profile 校验为「assets 目录内的纯文件名」，但
 * project_plan.json 属于运行时 JSON，渲染层不能假设它一定合规，因此这里再做一次
 * 守卫：按路径段精确拒绝包含 `..` 的穿越路径，同时拒绝绝对路径（POSIX 根 `/`、
 * Windows 盘符 `C:\`）与空串。任何非法输入归一化为 null（走首字母占位分支），
 * 保证渲染流程不因单个字段脏值整体崩溃。
 */
export const normalizeAvatarPath = (avatarFile: unknown): string | null => {
  if (typeof avatarFile !== 'string') {
    return null;
  }
  const trimmed = avatarFile.trim();
  if (!trimmed) {
    return null;
  }
  // 统一反斜杠，避免 Windows 风格路径绕过 '/' 分隔的 `..` 段检查。
  const unified = trimmed.replace(/\\/g, '/');
  if (unified.startsWith('/') || /^[a-zA-Z]:/.test(unified)) {
    return null;
  }
  if (unified.split('/').some((segment) => segment === '..')) {
    return null;
  }
  return unified;
};

/** 安全读取 payload（payload 属于运行时 JSON，可能是脏值 / undefined 解构）。 */
const asPayload = (scene: ProjectScene): Partial<IpOutroPayload> => {
  const payload = scene?.payload as Partial<IpOutroPayload> | undefined;
  // 数组 / null / 基础类型都不是合法 payload 视图，统一降级为空对象。
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return {};
  }
  return payload;
};

/** 取第一个非空字符串（payload 优先，plan.ipProfile 兜底）。 */
const pickText = (...candidates: unknown[]): string => {
  for (const candidate of candidates) {
    if (typeof candidate === 'string' && candidate.trim()) {
      return candidate.trim();
    }
  }
  return '';
};

/** 头像首字母占位字符：取 displayName 首字符（支持中文/emoji），兜底 'I'。 */
const initialOf = (displayName: string): string => {
  const first = Array.from(displayName.trim())[0];
  return first ? first.toUpperCase() : 'I';
};

export type IpOutroSceneProps = {scene: ProjectScene; plan: ProjectLaunchPlan};

const CARD_BORDER_RADIUS = 40;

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
  cornerBadge: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 10,
    padding: '9px 20px',
    borderRadius: 999,
    border: '1px solid rgba(242,245,249,0.12)',
    backgroundColor: 'rgba(255,255,255,0.05)',
    fontFamily: FONT_MONO,
    fontSize: 22,
    letterSpacing: 2.6,
    fontWeight: 600,
    color: 'rgba(242,245,249,0.66)',
    maxWidth: 720,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap' as const,
  },
  displayName: {
    margin: 0,
    fontSize: 84,
    fontWeight: 850,
    lineHeight: 1.12,
    letterSpacing: -1,
    color: COLD_WHITE,
    textAlign: 'center' as const,
    wordBreak: 'break-word' as const,
  },
  handle: {
    marginTop: 16,
    fontFamily: FONT_MONO,
    fontSize: 30,
    fontWeight: 500,
    letterSpacing: 1.2,
    color: 'rgba(242,245,249,0.58)',
    textAlign: 'center' as const,
  },
  cta: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 14,
    marginTop: 54,
    padding: '26px 62px',
    borderRadius: 999,
    borderWidth: 3,
    borderStyle: 'solid',
    backgroundColor: 'rgba(255,255,255,0.04)',
    fontSize: 36,
    fontWeight: 750,
    letterSpacing: 0.8,
    textAlign: 'center' as const,
  },
} as const;

/**
 * IpOutroScene：IP 名片落版。
 * - 整张名片从 y+40 / opacity 0 以 spring（delay 0, damping 14）入场；
 * - 头像 → displayName → handle → accentColor 细横线 → cta → 项目名角标
 *   依次错开极少帧出现，形成阅读节奏而非一屏同时砸下；
 * - 末 15 帧整体亮度微升（filter brightness 1 → 1.07）收尾，给落版留一个呼吸感，
 *   与其它幕的淡出不同：落版是「停住」，不是「退场」。
 */
export const IpOutroScene: React.FC<IpOutroSceneProps> = ({scene, plan}) => {
  const duration = Math.max(1, Math.round(scene.durationInFrames));

  return (
    <Sequence from={0} durationInFrames={duration} name={`ip_outro:${scene?.id ?? 'scene'}`}>
      <IpOutroSceneBody scene={scene} plan={plan} duration={duration} />
    </Sequence>
  );
};

const IpOutroSceneBody: React.FC<{
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  duration: number;
}> = ({scene, plan, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const payload = asPayload(scene);
  const profile = plan?.ipProfile;
  const project = plan?.project;

  const displayName = pickText(payload.displayName, profile?.displayName, project?.name);
  const handle = pickText(payload.handle, profile?.handle);
  const cta = pickText(payload.cta, profile?.cta, '关注不迷路');
  const projectName = pickText(project?.name);
  const accent = resolveAccent(plan);

  // 头像路径：payload.avatarFile 优先，plan.ipProfile.avatarFile 兜底，再过一次路径守卫。
  const rawAvatarFile =
    typeof payload.avatarFile === 'string' && payload.avatarFile.trim()
      ? payload.avatarFile
      : profile?.avatarFile;
  const avatarPath = normalizeAvatarPath(rawAvatarFile);

  // <Img> 在重试耗尽后会调用 cancelRender 直接打断整部渲染，而头像属于可预期缺失
  // 素材（用户未上传 / 文件被清理）。这里本地捕获 onError 并退回首字母占位分支。
  const [avatarFailed, setAvatarFailed] = React.useState(false);
  React.useEffect(() => {
    setAvatarFailed(false);
  }, [avatarPath]);
  // avatarPath 已过路径守卫；用局部非空绑定让 TS 直接收窄类型，避免类型断言。
  const avatarSrc = avatarPath && !avatarFailed ? staticFile(avatarPath) : null;

  // 动效基准帧统一从 scene.events 解析，缺失回退 0。
  const base = resolveBaseFrame(scene);

  // 整体入场：y+40 / opacity 0 → 原位，delay 固定 0、damping 14（与其它 4 幕同款弹性）。
  const enter = spring({
    frame: frame - base,
    fps,
    delay: 0,
    config: {damping: 14, mass: 0.9, stiffness: 110},
  });
  const cardOpacity = interpolate(enter, [0, 1], [0, 1], clamp);
  const cardShiftY = interpolate(enter, [0, 1], [ENTER_SHIFT_Y, 0], clamp);
  const avatarScale = interpolate(enter, [0, 1], [0.86, 1], clamp);

  // 细横线从 0 展开到全宽（名片宽度），主色辉光同步点亮。
  const ruleProgress = interpolate(
    frame,
    [base + RULE_START_OFFSET, base + RULE_START_OFFSET + RULE_SPAN_FRAMES],
    [0, 1],
    clamp,
  );
  const handleOpacity = interpolate(
    frame,
    [base + HANDLE_START_OFFSET, base + HANDLE_START_OFFSET + FADE_SPAN_FRAMES],
    [0, 1],
    clamp,
  );
  const ctaProgress = interpolate(
    frame,
    [base + CTA_START_OFFSET, base + CTA_START_OFFSET + FADE_SPAN_FRAMES],
    [0, 1],
    clamp,
  );
  const ctaShift = interpolate(ctaProgress, [0, 1], [16, 0], clamp);

  // 末 15 帧整体亮度微升收尾（1 → 1.07），落版停住不淡出。
  const brightenStart = Math.max(0, duration - BRIGHTEN_FRAMES);
  const brightness = interpolate(frame, [brightenStart, duration], [1, 1 + BRIGHTEN_AMOUNT], clamp);

  return (
    <AbsoluteFill style={{...styles.root, filter: `brightness(${brightness})`}}>
      {/* 冷调辉光：主色在名片中心偏上，压住纯黑，形成玻璃质感空间感 */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(circle at 50% 46%, ${withAlpha(
            accent,
            0.22,
          )} 0%, rgba(11,13,18,0) 60%)`,
        }}
      />
      <AbsoluteFill style={styles.grid} />

      <AbsoluteFill
        style={{
          alignItems: 'center',
          justifyContent: 'center',
          paddingLeft: 72,
          paddingRight: 72,
        }}
      >
        {/* 整张名片：整体入场（y+40 / opacity 0 → 原位），内部元素各自错开出现 */}
        <div
          style={{
            position: 'relative',
            width: '100%',
            maxWidth: 880,
            padding: '64px 68px 58px',
            borderRadius: CARD_BORDER_RADIUS,
            border: '1px solid rgba(242,245,249,0.10)',
            backgroundColor: 'rgba(255,255,255,0.045)',
            boxShadow: `0 44px 130px rgba(0,0,0,0.5), 0 0 0 1px ${withAlpha(accent, 0.10)} inset`,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            opacity: cardOpacity,
            transform: `translateY(${cardShiftY}px)`,
          }}
        >
          {/* 项目名角标：弱化归属信息，放右上角不抢主视觉 */}
          {projectName ? (
            <div
              style={{
                ...styles.cornerBadge,
                position: 'absolute',
                top: 28,
                right: 32,
                opacity: ctaProgress,
              }}
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: 4,
                  backgroundColor: accent,
                  boxShadow: `0 0 12px ${withAlpha(accent, 0.9)}`,
                }}
              />
              <span>{projectName}</span>
            </div>
          ) : null}

          {/* 头像：图片可用走 staticFile，否则退回首字母圆形占位 */}
          <div
            style={{
              width: 190,
              height: 190,
              borderRadius: '50%',
              border: `3px solid ${withAlpha(accent, 0.85)}`,
              backgroundColor: withAlpha(accent, 0.14),
              boxShadow: `0 0 56px ${withAlpha(accent, 0.42)}`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              overflow: 'hidden',
              transform: `scale(${avatarScale})`,
            }}
          >
            {avatarSrc ? (
              <Img
                src={avatarSrc}
                onError={() => setAvatarFailed(true)}
                style={{width: '100%', height: '100%', objectFit: 'cover'}}
              />
            ) : (
              <span
                style={{
                  fontSize: 86,
                  fontWeight: 850,
                  lineHeight: 1,
                  color: COLD_WHITE,
                  letterSpacing: 0,
                }}
              >
                {initialOf(displayName)}
              </span>
            )}
          </div>

          {/* displayName：名片主标题，唯一的最大字号 */}
          <h1 style={{...styles.displayName, marginTop: 40}}>{displayName || '个人 IP'}</h1>

          {/* handle：弱化辅助信息 */}
          {handle ? (
            <div style={{...styles.handle, opacity: handleOpacity}}>{handle}</div>
          ) : null}

          {/* accentColor 全宽细横线：品牌强调，从 0 展开到满宽 */}
          <div
            style={{
              marginTop: 44,
              width: '100%',
              height: 5,
              borderRadius: 3,
              overflow: 'hidden',
              backgroundColor: 'rgba(242,245,249,0.08)',
            }}
          >
            <div
              style={{
                width: `${ruleProgress * 100}%`,
                height: '100%',
                borderRadius: 3,
                backgroundColor: accent,
                boxShadow: `0 0 22px ${withAlpha(accent, 0.85)}`,
              }}
            />
          </div>

          {/* cta：全片唯一主 CTA，圆角 pill + accentColor 边框 */}
          {cta ? (
            <div
              style={{
                ...styles.cta,
                borderColor: accent,
                color: accent,
                boxShadow: `0 0 34px ${withAlpha(accent, 0.28)}`,
                opacity: ctaProgress,
                transform: `translateY(${ctaShift}px)`,
              }}
            >
              <span>{cta}</span>
            </div>
          ) : null}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export default IpOutroScene;
