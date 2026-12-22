import React from 'react';
import {Easing, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../types';
import type {DirectorShot} from './types';
import type {VisualTheme} from './themes';
import {GENERATED_SCENES} from './GeneratedScenes';
import {getFallbackScene} from './FallbackScenes';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const easeOut = Easing.out(Easing.cubic);

/** 丝滑逐镜动态舞台：每一镜（每 4–6 秒）呈现专属具象动画，全程顺滑零卡顿、零重复 */
export const ShotStage: React.FC<{
  scene: Scene;
  shot: DirectorShot;
  globalShotIndex: number;
  totalShots: number;
  domain?: string;
  theme: VisualTheme;
}> = ({scene, shot, globalShotIndex, totalShots, domain, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const dur = Math.max(1, shot.durationInFrames);

  // 丝滑柔和的入场与离场（12 帧三次方缓出，无突兀跳变）
  const enter = interpolate(frame, [0, 14], [0, 1], {...clamp, easing: easeOut});
  const exit = interpolate(frame, [dur - 10, dur], [1, 0], clamp);
  const opacity = Math.min(enter, exit);

  // 极轻微的电影连续推镜（全程平滑 1.00 -> 1.028，绝不抽搐）
  const smoothScale = interpolate(frame, [0, dur], [1.0, 1.028], clamp);
  const enterShiftY = interpolate(enter, [0, 1], [18, 0]);

  const BespokeAnim = GENERATED_SCENES[shot.id];
  const AnimComp = BespokeAnim ?? getFallbackScene(globalShotIndex, domain);

  const isOpening = globalShotIndex === 0;
  const titleShift = interpolate(frame, [0, 18], [26, 0], {...clamp, easing: easeOut});
  const titleOpacity = interpolate(frame, [0, 16], [0, 1], clamp);

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        opacity,
        transform: `translateY(${enterShiftY}px)`,
      }}
    >
      {/* 顶部极简章节与动态标题区（不遮挡下方主动画舞台，也不和字幕重复长段旁白） */}
      <div
        style={{
          position: 'absolute',
          top: 84,
          left: 112,
          right: 112,
          display: 'flex',
          alignItems: 'flex-end',
          justifyContent: 'space-between',
          opacity: titleOpacity,
          transform: `translateY(${titleShift}px)`,
          zIndex: 12,
        }}
      >
        <div>
          <div style={{display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8}}>
            <span
              style={{
                width: 28,
                height: 3,
                borderRadius: 2,
                background: theme.accent,
                display: 'inline-block',
              }}
            />
            <span
              style={{
                fontFamily: theme.fontMono,
                fontSize: 13.5,
                fontWeight: 700,
                letterSpacing: 2.5,
                color: theme.accent,
              }}
            >
              {String(shot.sceneIndex + 1).padStart(2, '0')} · {isOpening ? 'OPENING' : scene.type.toUpperCase()}
            </span>
            {scene.subtitle ? (
              <span style={{fontFamily: theme.fontBody, fontSize: 18, color: theme.muted}}>
                — {scene.subtitle}
              </span>
            ) : null}
          </div>
          <h1
            style={{
              margin: 0,
              fontFamily: theme.fontDisplay,
              fontSize: isOpening ? 62 : 46,
              fontWeight: 850,
              color: theme.text,
              lineHeight: 1.15,
              letterSpacing: -0.5,
            }}
          >
            {scene.title}
          </h1>
        </div>

        <div
          style={{
            fontFamily: theme.fontMono,
            fontSize: 13,
            letterSpacing: 2,
            color: theme.muted,
            paddingBottom: 6,
          }}
        >
          SHOT {String(globalShotIndex + 1).padStart(2, '0')} / {String(totalShots).padStart(2, '0')}
        </div>
      </div>

      {/* 中央宽幅 1200×540 专属逐帧程序化动画舞台 */}
      <div
        style={{
          position: 'absolute',
          left: 110,
          right: 110,
          top: 210,
          bottom: 148,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transform: `scale(${smoothScale})`,
          transformOrigin: '50% 50%',
          zIndex: 6,
        }}
      >
        <svg width="100%" height="100%" viewBox="0 0 1200 540" style={{overflow: 'visible', display: 'block'}}>
          <AnimComp frame={frame} duration={dur} fps={fps} theme={theme} />
        </svg>
      </div>
    </div>
  );
};
