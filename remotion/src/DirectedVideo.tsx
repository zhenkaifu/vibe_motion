import React from 'react';
import {AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame} from 'remotion';
import type {DirectorPlan, DirectorSegment} from './director/types';
import {DirectedSubtitles} from './director/DirectedSubtitles';
import {ShotStage} from './director/ShotStage';
import {getThemeTokens, type VisualTheme} from './director/themes';
import {Atmosphere} from './motion/Atmosphere';
import {SegmentTransition} from './motion/Transitions';

export type DirectedVideoProps = {
  plan: DirectorPlan;
};

/** 段间转场时长（帧）：进场 14 帧、退场 10 帧，首段只做进场、末段只做退场。 */
const TRANSITION_IN_FRAMES = 14;
const TRANSITION_OUT_FRAMES = 10;

const GlobalProgress: React.FC<{totalFrames: number; theme: VisualTheme}> = ({
  totalFrames,
  theme,
}) => {
  const frame = useCurrentFrame();
  const pct = Math.min(100, Math.max(0, (frame / Math.max(1, totalFrames)) * 100));
  return (
    <div
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        right: 0,
        height: 3,
        background: theme.border,
        zIndex: 50,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          height: '100%',
          width: `${pct.toFixed(3)}%`,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
        }}
      />
    </div>
  );
};

/**
 * 人声闪避：当前帧是否落在任一分段镜头的说话区间内（前后各留 4 帧缓冲）。
 * 纯函数，逐帧确定，保证 SSR 与浏览器端音量曲线一致。
 */
const isSpeakingAtFrame = (segments: DirectorSegment[], frame: number): boolean =>
  segments.some((seg) =>
    (seg.shots || []).some((shot) => {
      const start = seg.startFrame + (shot.startOffsetFrame || 0);
      const end = start + Math.max(1, shot.durationInFrames || 1);
      return frame >= start - 4 && frame <= end + 4;
    }),
  );

/**
 * VibeMotion Studio 顶层分段原创视频编排器（DirectedVideo）。
 *
 * 按 plan.segments 精确挂载对应原生分段组件，叠加段间电影级转场、
 * 底层轻度胶片氛围、人声/动效/闪避 BGM 音轨以及无黑盒字幕。
 */
export const DirectedVideo: React.FC<DirectedVideoProps> = ({plan}) => {
  const {metadata, artBible, segments} = plan;
  const theme = getThemeTokens(
    artBible?.themeId || metadata.visualStyle,
    metadata.customAccent,
  );
  const bgmVolume = metadata.bgmVolume ?? 0.24;
  const orderedSegments = React.useMemo(
    () => [...(segments || [])].sort((a, b) => a.startFrame - b.startFrame),
    [segments],
  );

  // 零素材硬红线：分段计划为空时直接报错，绝不渲染空白画面或预制兜底动画。
  if (orderedSegments.length === 0) {
    throw new Error(
      `[VibeMotion] DirectorPlan for jobId="${metadata.jobId ?? 'unknown'}" contains no segments. ` +
        `Fix: run segmented planning + code generation before rendering — ` +
        `no fallback template or blank frame will be rendered.`,
    );
  }

  return (
    <AbsoluteFill style={{background: theme.bg, color: theme.text, overflow: 'hidden'}}>
      <style>{`
        @font-face {
          font-family: 'Noto Sans SC';
          src: url('${staticFile('fonts/NotoSansSC.ttf')}') format('truetype');
          font-weight: 100 900;
          font-display: block;
        }
        * { -webkit-font-smoothing: antialiased; box-sizing: border-box; }
      `}</style>

      <Atmosphere
        primaryColor={theme.meshColors?.[0] ?? theme.accent}
        secondaryColor={theme.meshColors?.[1] ?? theme.accentSecondary}
        backgroundColor={theme.bg}
        grainIntensity={theme.grainOpacity}
        particleCount={0}
        vignette={theme.vignette}
        seed={artBible?.seed ?? 7}
        mesh={false}
      />

      {metadata.hasAudio && metadata.audioFile ? (
        <Audio src={staticFile(metadata.audioFile)} />
      ) : null}

      {metadata.hasAnimationSfx && metadata.animationSfxFile ? (
        <Audio
          src={staticFile(metadata.animationSfxFile)}
          volume={metadata.animationSfxVolume ?? 0.72}
        />
      ) : metadata.hasSoundscape && metadata.soundscapeFile ? (
        <Audio
          src={staticFile(metadata.soundscapeFile)}
          volume={metadata.soundscapeVolume ?? 0.35}
        />
      ) : null}

      {metadata.hasBgm && metadata.bgmFile ? (
        <Audio
          src={staticFile(metadata.bgmFile)}
          loop={true}
          volume={(frame) => bgmVolume * (isSpeakingAtFrame(orderedSegments, frame) ? 0.45 : 1)}
        />
      ) : null}

      {orderedSegments.map((segment, idx) => {
        const isFirst = idx === 0;
        const isLast = idx === orderedSegments.length - 1;
        const durationInFrames = Math.max(1, segment.durationInFrames);
        // 转场窗口不得吃掉整段：短段按比例收缩，保证主体画面始终有可读停留时间。
        const maxWindow = Math.floor(durationInFrames / 3);
        const inFrames = Math.min(isFirst ? 12 : TRANSITION_IN_FRAMES, maxWindow);
        const outFrames = isLast ? 0 : Math.min(TRANSITION_OUT_FRAMES, maxWindow);
        return (
          <Sequence
            key={segment.id}
            from={segment.startFrame}
            durationInFrames={durationInFrames}
          >
            <SegmentTransition
              transitionIn={segment.transitionIn}
              inFrames={inFrames}
              outFrames={outFrames}
              accent={theme.accent}
            >
              <ShotStage segment={segment} artBible={artBible} theme={theme} />
            </SegmentTransition>
            {metadata.hasTransitionSfx && metadata.transitionSfxFile && !isFirst ? (
              <Audio src={staticFile(metadata.transitionSfxFile)} volume={0.12} />
            ) : null}
          </Sequence>
        );
      })}

      <DirectedSubtitles
        segments={orderedSegments}
        language={metadata.language ?? 'zh-CN'}
        theme={theme}
      />

      <GlobalProgress totalFrames={metadata.totalFrames} theme={theme} />
    </AbsoluteFill>
  );
};

export default DirectedVideo;
