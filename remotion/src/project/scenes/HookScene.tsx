import React from 'react';
import {AbsoluteFill, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ProjectLaunchPlan, ProjectScene} from '../types';

/**
 * 第 1 幕 hook（3 秒痛点钩子）——冷调玻璃拟态 / Linear-Keynote 风格。
 *
 * 设计约束：
 * - 纯 props 驱动（只读 scene / plan），不读任何全局状态，可独立渲染静帧；
 * - 组件内部用 <Sequence from={0} durationInFrames={scene.durationInFrames}> 封装，
 *   父级按 scene.startFrame 摆放；
 * - 入场动效统一对齐 whoosh 帧（scene.events 中 frame=0 的事件），
 *   所有 spring / interpolate 的延迟都从该帧起算。
 */

/** 深空曜石底色与冷白文字（与 Root.tsx 的 ProjectLaunchVideo 底色一致）。 */
const OBSIDIAN = '#0B0D12';
const COLD_WHITE = '#F2F5F9';
/** plan.ipProfile.accentColor 非法时的兜底主色（冷调靛蓝，非黑金主题）。 */
const FALLBACK_ACCENT = '#5E6AD2';

const FONT_SANS = 'system-ui, -apple-system, "PingFang SC", "Noto Sans SC", sans-serif';

/** 字幕在开场后第 10 帧出现（避开标题弹性入场的峰值）。 */
const SUBTITLE_START_FRAME = 10;
/** 结尾 whoosh 淡出占用的帧数。 */
const EXIT_FRAMES = 12;

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/**
 * 取本幕的 whoosh 对齐帧：events 中 frame 最小且 sfx === 'whoosh' 的事件；
 * 没有 whoosh 事件时回退到本幕的第一条事件，再回退到 0。
 * 这样动效起点永远与本幕的音效触发点对齐，不会出现画面先动、声音后到。
 */
const resolveWhooshFrame = (scene: ProjectScene): number => {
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
const resolveAccent = (plan: ProjectLaunchPlan): string => {
  const candidate = plan?.ipProfile?.accentColor;
  if (typeof candidate === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(candidate.trim())) {
    return candidate.trim();
  }
  return FALLBACK_ACCENT;
};

/** 把 hex 色转成 rgba()，用于玻璃辉光/叠加层；非 hex 输入返回透明兜底。 */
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
  stage: {
    position: 'absolute' as const,
    left: 96,
    right: 96,
    top: 0,
    bottom: 340,
    display: 'flex',
    flexDirection: 'column' as const,
    alignItems: 'center',
    justifyContent: 'center',
    textAlign: 'center' as const,
  },
  eyebrowTag: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: 12,
    padding: '10px 22px',
    borderRadius: 999,
    border: '1px solid rgba(255,255,255,0.10)',
    backgroundColor: 'rgba(255,255,255,0.05)',
    fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
    fontSize: 22,
    letterSpacing: 3.5,
    fontWeight: 600,
    color: 'rgba(242,245,249,0.72)',
  },
  headline: {
    margin: 0,
    marginTop: 42,
    fontSize: 96,
    fontWeight: 850,
    lineHeight: 1.14,
    letterSpacing: -1.2,
    color: COLD_WHITE,
    textShadow: '0 18px 60px rgba(0,0,0,0.55)',
    wordBreak: 'break-word' as const,
  },
  accentRule: {
    marginTop: 40,
    height: 6,
    borderRadius: 3,
  },
  tagline: {
    marginTop: 34,
    fontSize: 34,
    fontWeight: 500,
    lineHeight: 1.4,
    color: 'rgba(242,245,249,0.62)',
    maxWidth: 880,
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
 * HookScene：3 秒痛点钩子。
 * - 大字标题按 spring（damping:14）从 y+60 / opacity 0 弹性入场；
 * - accentColor 点缀线随后从 0 展开到 380px；
 * - 第 10 帧起底部出现 narration 字幕卡（白色 80% 透明底板圆角卡）；
 * - 最后 12 帧 overall opacity 淡出，与 whoosh 离场对齐。
 */
export const HookScene: React.FC<{scene: ProjectScene; plan: ProjectLaunchPlan}> = ({scene, plan}) => {
  const duration = Math.max(1, Math.round(scene?.durationInFrames ?? 1));

  return (
    <Sequence from={0} durationInFrames={duration} name={`hook:${scene?.id ?? 'scene'}`}>
      <HookSceneBody scene={scene} plan={plan} duration={duration} />
    </Sequence>
  );
};

const HookSceneBody: React.FC<{
  scene: ProjectScene;
  plan: ProjectLaunchPlan;
  duration: number;
}> = ({scene, plan, duration}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const accent = resolveAccent(plan);
  const whooshFrame = resolveWhooshFrame(scene);

  // 入场弹性：delay 由 whoosh 帧决定（通常为 0），damping:14 保证轻微回弹但不抖动。
  const enter = spring({
    frame: frame - whooshFrame,
    fps,
    delay: 0,
    config: {damping: 14, mass: 0.9, stiffness: 110},
  });
  const titleOpacity = interpolate(enter, [0, 1], [0, 1], clamp);
  const titleShiftY = interpolate(enter, [0, 1], [60, 0], clamp);
  const titleScale = interpolate(enter, [0, 1], [0.965, 1], clamp);

  // accentColor 点缀线：标题站稳后从 0 展开。
  const ruleWidth = interpolate(frame, [whooshFrame + 8, whooshFrame + 38], [0, 380], clamp);
  const ruleGlow = interpolate(frame, [whooshFrame + 8, whooshFrame + 30], [0, 1], clamp);

  // 副标题（tagline）比标题晚一拍出现，作为弱化的辅助信息。
  const taglineOpacity = interpolate(frame, [whooshFrame + 18, whooshFrame + 36], [0, 1], clamp);
  const taglineShift = interpolate(frame, [whooshFrame + 18, whooshFrame + 36], [18, 0], clamp);

  // 字幕卡：第 10 帧起显示，避免与标题弹性入场的峰值打架。
  const subtitleStart = Math.max(whooshFrame, SUBTITLE_START_FRAME);
  const subtitleOpacity = interpolate(frame, [subtitleStart, subtitleStart + 12], [0, 1], clamp);
  const subtitleShift = interpolate(frame, [subtitleStart, subtitleStart + 12], [22, 0], clamp);

  // 结尾 12 帧 whoosh 淡出（同时轻微上浮，避免硬切）。
  const exitOpacity = interpolate(frame, [duration - EXIT_FRAMES, duration], [1, 0], clamp);
  const exitShift = interpolate(frame, [duration - EXIT_FRAMES, duration], [0, -22], clamp);

  const headline = (scene?.headline || '').trim() || (plan?.project?.name ?? '').trim();
  const tagline = (plan?.project?.tagline ?? '').trim();
  const narration = (scene?.narration ?? '').trim();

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
          backgroundImage: `radial-gradient(circle at 50% 30%, ${withAlpha(accent, 0.22)} 0%, rgba(11,13,18,0) 58%)`,
        }}
      />
      <AbsoluteFill style={styles.grid} />

      {/* 玻璃拟态主卡：仅做容器，不喧宾夺主 */}
      <div
        style={{
          position: 'absolute',
          left: 56,
          right: 56,
          top: 120,
          bottom: 300,
          borderRadius: 34,
          border: '1px solid rgba(255,255,255,0.08)',
          backgroundColor: 'rgba(255,255,255,0.032)',
          boxShadow: '0 40px 120px rgba(0,0,0,0.42)',
        }}
      />

      <div style={styles.stage}>
        <div
          style={{
            ...styles.eyebrowTag,
            opacity: titleOpacity,
            transform: `translateY(${interpolate(enter, [0, 1], [28, 0], clamp)}px)`,
          }}
        >
          <span
            style={{
              width: 9,
              height: 9,
              borderRadius: 5,
              backgroundColor: accent,
              boxShadow: `0 0 16px ${withAlpha(accent, 0.9)}`,
            }}
          />
          <span>01 · HOOK</span>
        </div>

        <h1
          style={{
            ...styles.headline,
            opacity: titleOpacity,
            transform: `translateY(${titleShiftY}px) scale(${titleScale})`,
          }}
        >
          {headline || '这个项目'}
        </h1>

        <div
          style={{
            ...styles.accentRule,
            width: ruleWidth,
            backgroundColor: accent,
            opacity: ruleGlow,
            boxShadow: `0 0 28px ${withAlpha(accent, 0.85)}`,
          }}
        />

        {tagline ? (
          <div
            style={{
              ...styles.tagline,
              opacity: taglineOpacity,
              transform: `translateY(${taglineShift}px)`,
            }}
          >
            {tagline}
          </div>
        ) : null}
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

export default HookScene;
