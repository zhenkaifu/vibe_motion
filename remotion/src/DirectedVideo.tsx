import React from 'react';
import {AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame} from 'remotion';
import type {DirectorPlan} from './director/types';
import {DirectedSubtitles} from './director/DirectedSubtitles';
import {ShotStage} from './director/ShotStage';
import {getThemeTokens, type VisualTheme} from './director/themes';
import {Atmosphere} from './motion/Atmosphere';
import {SegmentTransition} from './motion/Transitions';

export type DirectedVideoProps = {
  plan: DirectorPlan;
};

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
          volume={(frame) => {
            const speaking = segments.some((seg) =>
              (seg.shots || []).some((shot) => {
                const s = seg.startFrame + shot.startOffsetFrame;
                const e = s + shot.durationInFrames;
                return frame >= s - 4 && frame <= e + 4;
              }),
            );
            return bgmVolume * (speaking ? 0.45 : 1);
          }}
        />
      ) : null}

      {segments.map((segment, idx) => (
        <Sequence
          key={segment.id}
          from={segment.startFrame}
          durationInFrames={segment.durationInFrames}
        >
          <SegmentTransition
            transitionIn={segment.transitionIn}
            inFrames={idx === 0 ? 12 : 14}
            outFrames={0}
            accent={theme.accent}
          >
            <ShotStage segment={segment} artBible={artBible} theme={theme} />
          </SegmentTransition>
          {metadata.hasTransitionSfx && metadata.transitionSfxFile && idx > 0 ? (
            <Audio src={staticFile(metadata.transitionSfxFile)} volume={0.12} />
          ) : null}
        </Sequence>
      ))}

      <DirectedSubtitles
        segments={segments}
        language={metadata.language ?? 'zh-CN'}
        theme={theme}
      />

      <GlobalProgress totalFrames={metadata.totalFrames} theme={theme} />
    </AbsoluteFill>
  );
};

export default DirectedVideo;
