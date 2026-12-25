import React, {useMemo} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {SPRING_SNAPPY, easeSpring} from '../motion/primitives';
import {captionFrostLayer, captionShadowLayers, textAlpha} from '../motion/Typography';
import type {DirectorSegment, DirectorWordTiming} from './types';
import type {VisualTheme} from './themes';
import {getThemeTokens} from './themes';

export type SubtitleCueLike = {
  startFrame: number;
  endFrame: number;
  text: string;
  words?: DirectorWordTiming[];
};

const cleanWord = (value: string) => value.replace(/\s+/g, '');

function tokenizeTextToWords(
  text: string,
  startFrame: number,
  endFrame: number,
  isEnglish: boolean,
): DirectorWordTiming[] {
  const cleaned = (text || '').trim();
  if (!cleaned) return [];
  const tokens = isEnglish
    ? cleaned.split(/\s+/).filter(Boolean)
    : Array.from(cleaned).filter((ch) => !/\s/.test(ch));
  if (tokens.length === 0) return [];
  const span = Math.max(1, endFrame - startFrame);
  return tokens.map((tok, idx) => {
    const wStart = startFrame + Math.floor((idx * span) / tokens.length);
    const wEnd = startFrame + Math.max(wStart - startFrame + 1, Math.floor(((idx + 1) * span) / tokens.length));
    return {text: tok, startFrame: wStart, endFrame: Math.min(endFrame, wEnd)};
  });
}

function buildCuesFromSegments(segments: DirectorSegment[], isEnglish: boolean): SubtitleCueLike[] {
  const result: SubtitleCueLike[] = [];
  for (const segment of segments) {
    for (const shot of segment.shots || []) {
      const startFrame = segment.startFrame + (shot.startOffsetFrame || 0);
      const endFrame = startFrame + Math.max(1, shot.durationInFrames || 1);
      const text = (shot.text || '').trim();
      if (!text) continue;
      const words =
        shot.words && shot.words.length > 0
          ? shot.words
          : tokenizeTextToWords(text, startFrame, endFrame, isEnglish);
      result.push({startFrame, endFrame, text, words});
    }
  }
  result.sort((a, b) => a.startFrame - b.startFrame);
  return result;
}

/**
 * 无黑盒电影字幕（DirectedSubtitles）
 *
 * 适配 DirectorPlan.segments[].shots 时间轴，也可兼容直接传入 cues。
 * 采用多层柔和文字投影 + 超轻渐变磨砂托底 + 逐词微浮高亮，零黑盒边框。
 */
export const DirectedSubtitles: React.FC<{
  segments?: DirectorSegment[];
  cues?: SubtitleCueLike[];
  language?: string;
  theme?: VisualTheme;
}> = ({segments, cues, language = 'zh-CN', theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const activeTheme = theme ?? getThemeTokens('deep_space_tech');
  const isLight = activeTheme.isLight;
  const isEnglish = !language.toLowerCase().startsWith('zh');

  const resolvedCues = useMemo<SubtitleCueLike[]>(() => {
    if (cues && cues.length > 0) return cues;
    if (segments && segments.length > 0) return buildCuesFromSegments(segments, isEnglish);
    return [];
  }, [cues, segments, isEnglish]);

  let cue: SubtitleCueLike | undefined;
  for (let i = 0; i < resolvedCues.length; i++) {
    const item = resolvedCues[i];
    const nextStart = i + 1 < resolvedCues.length ? resolvedCues[i + 1].startFrame : item.endFrame + 18;
    const holdUntil = Math.min(nextStart - 1, item.endFrame + 12);
    if (frame >= item.startFrame - 2 && frame <= holdUntil) {
      cue = item;
      break;
    }
  }
  if (!cue) return null;

  const words =
    cue.words && cue.words.length > 0
      ? cue.words
      : tokenizeTextToWords(cue.text, cue.startFrame, cue.endFrame, isEnglish);

  const localFrame = frame - cue.startFrame;
  const enterSpring = easeSpring(localFrame, fps, SPRING_SNAPPY, 0, 16);
  const enterShift = (1 - enterSpring) * 16;

  const baseColor = isLight ? activeTheme.text : '#F8FAFC';
  const upcomingColor = isLight ? 'rgba(38, 35, 30, 0.58)' : 'rgba(226, 234, 248, 0.66)';
  const highlightColor = isLight
    ? activeTheme.accentBright || activeTheme.accent
    : activeTheme.subtitleHighlight || activeTheme.accentBright;
  const tone = isLight ? 'light' : 'dark';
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
        {words.map((word, index) => {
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
