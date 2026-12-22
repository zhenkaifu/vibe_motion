import React from 'react';
import {useCurrentFrame} from 'remotion';
import type {SubtitleCue} from '../types';
import type {VisualTheme} from './themes';
import {getVisualTheme} from './themes';

const cleanWord = (value: string) => value.replace(/[。．，,、；;：:—–－…·~～！？!?]+$/g, '');

export const DirectedSubtitles: React.FC<{
  cues: SubtitleCue[];
  language: string;
  theme?: VisualTheme;
}> = ({cues, language, theme}) => {
  const frame = useCurrentFrame();
  const activeTheme = theme ?? getVisualTheme('cyber-studio');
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
  return (
    <div style={{
      position: 'absolute', left: 170, right: 170, bottom: 34, minHeight: 82,
      display: 'flex', alignItems: 'center', justifyContent: 'center', flexWrap: 'wrap',
      padding: '14px 32px', boxSizing: 'border-box', borderRadius: 16,
      background: activeTheme.subtitleBg,
      border: `1.5px solid ${activeTheme.subtitleBorder}`,
      boxShadow: '0 18px 50px rgba(0,0,0,0.34)', zIndex: 30,
      fontFamily: activeTheme.fontBody, fontSize: 38, fontWeight: 650, lineHeight: 1.35,
      letterSpacing: isEnglish ? 0 : 0.8,
    }}>
      <div style={{
        position: 'absolute', left: 0, top: 18, bottom: 18, width: 4,
        background: activeTheme.accent, borderRadius: 2,
      }} />
      {cue.words.map((word, index) => {
        const active = frame >= word.startFrame && frame <= word.endFrame + 2;
        const spoken = frame > word.endFrame;
        return (
          <span
            key={`${word.startFrame}-${index}`}
            style={{
              color: active ? activeTheme.subtitleHighlight : spoken ? '#F8FAFC' : 'rgba(226, 232, 240, 0.56)',
              textShadow: active ? `0 0 18px ${activeTheme.accentGlow}` : 'none',
              marginRight: isEnglish ? '0.28em' : 0,
              display: 'inline-block',
              transform: `translateY(${active ? -3 : 0}px) scale(${active ? 1.06 : 1})`,
            }}
          >
            {cleanWord(word.text)}
          </span>
        );
      })}
    </div>
  );
};
