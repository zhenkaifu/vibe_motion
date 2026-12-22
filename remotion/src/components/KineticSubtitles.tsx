import React from 'react';
import {useCurrentFrame} from 'remotion';
import {GOLD, PALE_GOLD} from './NeonSvgFilter';
import type {SubtitleCue} from '../types';

export const KineticSubtitles: React.FC<{cues: SubtitleCue[]; language: string}> = ({cues, language}) => {
  const frame = useCurrentFrame();
  const cue = cues.find((item) => frame >= item.startFrame - 2 && frame <= item.endFrame + 8);
  if (!cue) return null;
  const isEnglish = !language.toLowerCase().startsWith('zh');
  return (
    <div style={{
      position: 'absolute', left: 150, right: 150, bottom: 42, minHeight: 88,
      display: 'flex', alignItems: 'center', justifyContent: 'center', flexWrap: 'wrap',
      padding: '16px 30px', boxSizing: 'border-box', borderRadius: 18,
      background: 'rgba(5, 5, 5, 0.78)', border: '1px solid rgba(245, 158, 11, 0.16)',
      boxShadow: '0 12px 50px rgba(0,0,0,0.42)', zIndex: 20,
      fontFamily: 'Noto Sans SC, sans-serif', fontSize: 42, fontWeight: 650,
      lineHeight: 1.35, letterSpacing: isEnglish ? 0 : 1,
    }}>
      {cue.words.map((word, index) => {
        const active = frame >= word.startFrame && frame <= word.endFrame + 2;
        const spoken = frame > word.endFrame;
        return (
          <span key={`${word.startFrame}-${index}`} style={{
            color: active ? PALE_GOLD : spoken ? '#F5F5F4' : '#A8A29E',
            textShadow: active ? `0 0 20px ${GOLD}, 0 2px 4px #000` : '0 2px 4px #000',
            marginRight: isEnglish ? '0.28em' : 0,
            transform: `translateY(${active ? -2 : 0}px)`,
          }}>{word.text}</span>
        );
      })}
    </div>
  );
};
