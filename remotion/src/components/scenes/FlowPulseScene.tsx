import React from 'react';
import {spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../../types';
import {drawProps, GOLD, PALE_GOLD} from '../NeonSvgFilter';
import {SceneHeading} from '../SceneShared';

const pointOnCurve = (t: number) => ({
  x: (1 - t) * (1 - t) * 250 + 2 * (1 - t) * t * 960 + t * t * 1670,
  y: (1 - t) * (1 - t) * 570 + 2 * (1 - t) * t * 300 + t * t * 570,
});

export const FlowPulseScene: React.FC<{scene: Scene; index: number}> = ({scene, index}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const nodes = (scene.visual.nodes.length ? scene.visual.nodes : [{label: '输入'}, {label: '处理'}, {label: '输出'}]).slice(0, 5);
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <SceneHeading title={scene.title} subtitle={scene.subtitle} index={index} />
      <svg width="1920" height="1080" style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        <path d="M250 570 Q960 300 1670 570" fill="none" stroke="rgba(245,158,11,0.2)" strokeWidth="16" filter="url(#neon-glow)" {...drawProps(frame, 6, 55)} />
        <path d="M250 570 Q960 300 1670 570" fill="none" stroke={GOLD} strokeWidth="3" {...drawProps(frame, 6, 55)} />
        {[0, 1, 2].map((pulse) => {
          const t = ((frame / 105 + pulse / 3) % 1 + 1) % 1;
          const point = pointOnCurve(t);
          return <circle key={pulse} cx={point.x} cy={point.y} r={pulse === 0 ? 8 : 5} fill={PALE_GOLD} opacity={1 - pulse * 0.24} filter="url(#neon-glow)" />;
        })}
        {nodes.map((node, nodeIndex) => {
          const t = nodes.length === 1 ? 0.5 : nodeIndex / (nodes.length - 1);
          const point = pointOnCurve(t);
          const enter = spring({frame: frame - 18 - nodeIndex * 10, fps, config: {damping: 18}});
          return <g key={`${node.label}-${nodeIndex}`} opacity={enter}>
            <circle cx={point.x} cy={point.y} r="54" fill="#090705" stroke={GOLD} strokeWidth="3" filter="url(#neon-glow)" {...drawProps(frame, 18 + nodeIndex * 10, 26)} />
            <circle cx={point.x} cy={point.y} r="9" fill={PALE_GOLD} />
            <text x={point.x} y={point.y - 82} textAnchor="middle" fill={PALE_GOLD} fontFamily="Noto Sans SC, sans-serif" fontSize="27" fontWeight="700">{node.label}</text>
            <text x={point.x} y={point.y + 100} textAnchor="middle" fill="#A8A29E" fontFamily="Noto Sans SC, sans-serif" fontSize="18" letterSpacing="3">STEP {nodeIndex + 1}</text>
          </g>;
        })}
      </svg>
      <div style={{position: 'absolute', left: 460, right: 460, top: 770, textAlign: 'center', color: '#A8A29E', fontFamily: 'Noto Sans SC, sans-serif', fontSize: 20, letterSpacing: 5}}>{nodes.map((node) => node.label).join('  ·  ')}</div>
    </div>
  );
};
