import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../../types';
import {drawProps, GOLD, PALE_GOLD} from '../NeonSvgFilter';
import {SceneHeading} from '../SceneShared';

export const CompareGridScene: React.FC<{scene: Scene; index: number}> = ({scene, index}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const items = scene.visual.items.length ? scene.visual.items.slice(0, 4) : [{label: '输入', value: '已知信息'}, {label: '输出', value: '新的理解'}];
  const gap = 30;
  const width = Math.min(430, (1640 - gap * (items.length - 1)) / items.length);
  const totalWidth = width * items.length + gap * (items.length - 1);
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <SceneHeading title={scene.title} subtitle={scene.subtitle} index={index} />
      <svg width="1920" height="1080" style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}>
        <line x1="220" y1="305" x2="1700" y2="305" stroke={GOLD} strokeWidth="1" opacity="0.3" {...drawProps(frame, 4, 40)} />
      </svg>
      <div style={{position: 'absolute', top: 360, left: '50%', width: totalWidth, marginLeft: -totalWidth / 2, display: 'flex', gap}}>
        {items.map((item, itemIndex) => {
          const enter = spring({frame: frame - 10 - itemIndex * 10, fps, config: {damping: 19, stiffness: 85}});
          return (
            <div key={`${item.label}-${itemIndex}`} style={{
              width, height: 350, boxSizing: 'border-box', padding: '42px 32px',
              border: `2px solid ${itemIndex === 0 ? GOLD : 'rgba(245,158,11,0.55)'}`,
              borderRadius: 10, background: 'linear-gradient(145deg, rgba(245,158,11,0.07), rgba(5,5,5,0.4))',
              boxShadow: itemIndex === 0 ? '0 0 45px rgba(245,158,11,0.14)' : 'none',
              opacity: enter, transform: `translateY(${interpolate(enter, [0, 1], [70, 0])}px) scale(${interpolate(enter, [0, 1], [0.94, 1])})`,
              textAlign: 'center', fontFamily: 'Noto Sans SC, sans-serif',
            }}>
              <div style={{color: GOLD, fontSize: 18, letterSpacing: 4, marginBottom: 34}}>{String(itemIndex + 1).padStart(2, '0')}</div>
              <div style={{color: PALE_GOLD, fontSize: 38, fontWeight: 750, lineHeight: 1.35}}>{item.label}</div>
              <div style={{width: 56, height: 2, background: GOLD, margin: '30px auto', opacity: 0.65}} />
              <div style={{color: '#D6D3D1', fontSize: 25, lineHeight: 1.55}}>{item.value}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
