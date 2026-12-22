import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../../types';
import {GOLD, PALE_GOLD} from '../NeonSvgFilter';
import {SceneHeading} from '../SceneShared';
import {GeometricSymbol} from '../GeometricSymbol';

export const TextMorphScene: React.FC<{scene: Scene; index: number}> = ({scene, index}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const keywords = (scene.visual.keywords.length ? scene.visual.keywords : ['观察', '思考', '理解']).slice(0, 6);
  const cellWidth = Math.min(270, 1500 / keywords.length);
  const totalWidth = cellWidth * keywords.length;
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <SceneHeading title={scene.title} subtitle={scene.subtitle} index={index} />
      <div style={{position: 'absolute', left: '50%', top: 400, marginLeft: -170, opacity: 0.1}}>
        <GeometricSymbol symbol={scene.visual.symbol} frame={frame} size={340} />
      </div>
      <div style={{position: 'absolute', top: 500, left: '50%', width: totalWidth, marginLeft: -totalWidth / 2, height: 180}}>
        {keywords.map((keyword, keywordIndex) => {
          const enter = spring({frame: frame - keywordIndex * 8, fps, config: {damping: 17, stiffness: 75}});
          const direction = keywordIndex % 2 === 0 ? 1 : -1;
          const initialX = direction * (360 + keywordIndex * 45);
          const initialY = (keywordIndex - keywords.length / 2) * 85;
          const dissolve = interpolate(frame, [0, 35 + keywordIndex * 5], [0.18, 1], {extrapolateRight: 'clamp'});
          return (
            <div key={`${keyword}-${keywordIndex}`} style={{
              position: 'absolute', left: keywordIndex * cellWidth, top: 0, width: cellWidth,
              textAlign: 'center', opacity: Math.min(enter, dissolve),
              transform: `translate(${interpolate(enter, [0, 1], [initialX, 0])}px, ${interpolate(enter, [0, 1], [initialY, 0])}px) scale(${interpolate(enter, [0, 1], [1.5, 1])})`,
              filter: `blur(${interpolate(enter, [0, 1], [8, 0])}px)`,
            }}>
              <div style={{color: keywordIndex === keywords.length - 1 ? PALE_GOLD : '#F5F5F4', fontFamily: 'Noto Serif SC, Songti SC, STSong, serif', fontSize: 54, fontWeight: 750, textShadow: `0 0 28px ${keywordIndex === keywords.length - 1 ? GOLD : 'transparent'}`}}>{keyword}</div>
              <div style={{width: 44, height: 2, margin: '26px auto', background: GOLD, opacity: 0.7}} />
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', top: 770, left: 320, right: 320, textAlign: 'center', color: '#A8A29E', fontFamily: 'Noto Sans SC, sans-serif', fontSize: 22, letterSpacing: 5}}>{scene.title}</div>
    </div>
  );
};
