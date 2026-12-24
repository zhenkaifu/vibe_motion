import React from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_SNAPPY, easeSpring} from '../motion/primitives';
import {captionFrostLayer, captionShadowLayers, textAlpha} from '../motion/Typography';
import type {SubtitleCue} from '../types';
import type {VisualTheme} from './themes';
import {getVisualTheme} from './themes';

const cleanWord = (value: string) => value.replace(/\s+/g, '');

/**
 * 无黑盒电影字幕（DirectedSubtitles）
 *
 * 去除旧版 0.92 不透明黑盒背景与 1.5px 粗描边：
 * 改用多层柔和文字投影 + 超轻渐变磨砂托底（alpha ≤0.30）+ 逐词遮罩微浮入场，
 * 在深色与浅色（Vox / Apple）主题下均保持高对比阅读性与安全边距。
 */
export const DirectedSubtitles: React.FC<{
  cues: SubtitleCue[];
  language: string;
  theme?: VisualTheme;
}> = ({cues, language, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const activeTheme = theme ?? getVisualTheme('deep_space_tech');
  const isLight = activeTheme.isLight;

  let cue: SubtitleCue | undefined;
  for (let i = 0; i < cues.length; i++) {
    const item = cues[i];
    const nextStart = i + 1 < cues.length ? cues[i + 1].startFrame : item.endFrame + 20;
    const holdUntil = Math.min(nextStart - 1, item.endFrame + 16);
    if (frame >= item.startFrame - 2 && frame <= holdUntil) {
      cue = item;
      break;
    }
  }
  if (!cue) return null;

  const isEnglish = !language.toLowerCase().startsWith('zh');
  const localFrame = frame - cue.startFrame;
  const enterSpring = easeSpring(localFrame, fps, SPRING_SNAPPY, 0, 16);
  const enterShift = (1 - enterSpring) * 16;

  const baseColor = isLight ? activeTheme.text : '#F8FAFC';
  const upcomingColor = isLight ? 'rgba(38, 35, 30, 0.58)' : 'rgba(226, 234, 248, 0.66)';
  const highlightColor = isLight ? activeTheme.accentBright || activeTheme.accent : activeTheme.subtitleHighlight || activeTheme.accentBright;
  const tone = isLight ? 'light' : 'dark';
  // 浅色主题的阴影要轻，深色主题投影要重
  const shadow = isLight
    ? '0 1px 2px rgba(255, 253, 248, 0.85), 0 4px 16px rgba(255, 253, 248, 0.72)'
    : captionShadowLayers(tone, activeTheme.accent);

  return (
    <div
      style={{
        position: 'absolute',
        left: 180,
        right: 180,
        bottom: 46,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        zIndex: 30,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          position: 'relative',
          maxWidth: '100%',
          padding: '12px 34px',
          boxSizing: 'border-box',
          borderRadius: 20,
          background: captionFrostLayer(tone),
          backdropFilter: 'blur(5px)',
          WebkitBackdropFilter: 'blur(5px)',
          boxShadow: 'none',
          border: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexWrap: 'wrap',
          columnGap: isEnglish ? '0.28em' : 0,
          rowGap: 6,
          fontFamily: activeTheme.fontBody,
          fontSize: isEnglish ? 34 : 37,
          fontWeight: 650,
          lineHeight: 1.38,
          letterSpacing: isEnglish ? 0 : 0.8,
          color: baseColor,
          textShadow: shadow,
          transform: `translate3d(0, ${enterShift.toFixed(2)}px, 0)`,
        }}
      >
        {cue.words.map((word, index) => {
          const active = frame >= word.startFrame && frame <= word.endFrame + 2;
          const spoken = frame > word.endFrame;
          const wordLocal = frame - word.startFrame;
          const wordPop = active ? easeSpring(wordLocal, fps, SPRING_SNAPPY, 0, 12) : 0;
          const clean = cleanWord(word.text);
          if (!clean) return null;

          return (
            <span
              key={`${word.startFrame}-${index}`}
              style={{
                color: active ? highlightColor : spoken ? baseColor : upcomingColor,
                textShadow: active
                  ? `${shadow}, 0 0 22px ${textAlpha(activeTheme.accent, isLight ? 0.24 : 0.42)}`
                  : shadow,
                display: 'inline-block',
                transform: active
                  ? `translate3d(0, ${(-2.5 * wordPop).toFixed(2)}px, 0) scale(${(1 + 0.03 * wordPop).toFixed(4)})`
                  : 'none',
                willChange: active ? 'transform' : undefined,
              }}
            >
              {clean}
            </span>
          );
        })}
      </div>
    </div>
  );
};

export default DirectedSubtitles;
