import React from 'react';
import {AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame} from 'remotion';
import type {VideoProps} from './types';
import type {DirectorPlan} from './director/types';
import {DirectedSubtitles} from './director/DirectedSubtitles';
import {ShotStage, resolveShotPresentation} from './director/ShotStage';
import {getVisualTheme, type VisualTheme} from './director/themes';
import {Atmosphere} from './motion/Atmosphere';
import {CinemaTransitionWrapper} from './motion/Transitions';

export type DirectedVideoProps = VideoProps & {plan: DirectorPlan};

const GlobalProgress: React.FC<{totalFrames: number; theme: VisualTheme}> = ({totalFrames, theme}) => {
  const frame = useCurrentFrame();
  return (
    <div style={{position: 'absolute', top: 0, left: 0, right: 0, height: 4, background: theme.border, zIndex: 50}}>
      <div
        style={{
          height: '100%',
          width: `${Math.min(100, (frame / Math.max(1, totalFrames)) * 100)}%`,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
        }}
      />
    </div>
  );
};

export const DirectedVideo: React.FC<DirectedVideoProps> = ({timeline, plan}) => {
  const {metadata} = timeline;
  const theme = getVisualTheme(plan.metadata.visualStyle, plan.metadata.customAccent);
  const sceneById = new Map(timeline.scenes.map((scene) => [scene.id, scene]));
  const totalShots = plan.shots.length;

  return (
    <AbsoluteFill style={{background: theme.bg, color: theme.text}}>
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
        particleCount={theme.isLight ? 12 : 28}
        vignette={theme.vignette}
        seed={plan.artDirection.seed}
        mesh={!theme.isLight}
      />

      {metadata.hasAudio ? <Audio src={staticFile(metadata.audioFile)} /> : null}
      {metadata.hasAnimationSfx && metadata.animationSfxFile ? (
        <Audio src={staticFile(metadata.animationSfxFile)} volume={metadata.animationSfxVolume ?? 0.72} />
      ) : metadata.hasSoundscape ? (
        <Audio src={staticFile(metadata.soundscapeFile)} volume={metadata.soundscapeVolume} />
      ) : null}
      {metadata.hasBgm ? (
        <Audio
          src={staticFile(metadata.bgmFile)}
          loop={true}
          volume={(frame) => {
            const speaking = timeline.scenes.some(
              (scene) => frame >= scene.audioStartFrame - 5 && frame <= scene.audioEndFrame + 5
            );
            return metadata.bgmVolume * (speaking ? 0.45 : 1);
          }}
        />
      ) : null}

      {/* 逐镜电影原型舞台 + CinemaTransitionWrapper 电影级转场（零线性淡入淡出） */}
      {plan.shots.map((shot, globalIndex) => {
        const scene = sceneById.get(shot.sceneId);
        if (!scene) return null;
        const pres = resolveShotPresentation(shot, globalIndex);
        return (
          <Sequence key={shot.id} from={shot.startFrame} durationInFrames={shot.durationInFrames}>
            <CinemaTransitionWrapper
              transitionIn={pres.transitionIn}
              inFrames={14}
              outFrames={0}
              accent={theme.accent}
            >
              <ShotStage
                scene={scene}
                shot={shot}
                globalShotIndex={globalIndex}
                totalShots={totalShots}
                domain={plan.artDirection.domain}
                theme={theme}
              />
            </CinemaTransitionWrapper>
            {metadata.hasTransitionSfx && shot.shotIndex === 0 && globalIndex > 0 ? (
              <Audio src={staticFile(metadata.transitionSfxFile)} volume={0.12} />
            ) : null}
          </Sequence>
        );
      })}

      {/* 顶部极简杂志感抬头（去掉跳动均衡器，保持电影级沉稳顺滑） */}
      <div
        style={{
          position: 'absolute',
          top: 28,
          left: 112,
          right: 112,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          zIndex: 25,
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 10}}>
          <span style={{width: 7, height: 7, borderRadius: '50%', background: theme.accent}} />
          <span style={{color: theme.accent, fontFamily: theme.fontMono, fontSize: 12.5, fontWeight: 700, letterSpacing: 3}}>
            {theme.label}
          </span>
        </div>
        <span style={{color: theme.muted, fontFamily: theme.fontBody, fontSize: 13.5, letterSpacing: 1}}>
          {plan.artDirection.motif}
        </span>
      </div>

      <DirectedSubtitles cues={timeline.subtitles} language={metadata.language} theme={theme} />
      <GlobalProgress totalFrames={metadata.totalFrames} theme={theme} />
    </AbsoluteFill>
  );
};
