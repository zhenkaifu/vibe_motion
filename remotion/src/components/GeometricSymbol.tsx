import React from 'react';
import {drawProps, GOLD, PALE_GOLD} from './NeonSvgFilter';
import type {SceneVisual} from '../types';

export const GeometricSymbol: React.FC<{symbol: SceneVisual['symbol']; frame: number; size?: number}> = ({symbol, frame, size = 320}) => {
  const stroke = {fill: 'none', stroke: GOLD, strokeWidth: 3, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const};
  const draw = (start = 0) => drawProps(frame, start, 42);
  const nodes = [[60, 80], [160, 45], [260, 90], [90, 205], [220, 220], [160, 145]];
  const edges = [[0, 1], [1, 2], [0, 5], [1, 5], [2, 5], [3, 5], [4, 5], [3, 4]];
  return (
    <svg width={size} height={size} viewBox="0 0 320 320" style={{overflow: 'visible', filter: 'url(#neon-glow)'}}>
      <g {...stroke}>
        {symbol === 'network' ? <>
          {edges.map(([a, b], index) => <line key={index} x1={nodes[a][0]} y1={nodes[a][1]} x2={nodes[b][0]} y2={nodes[b][1]} {...draw(index * 2)} />)}
          {nodes.map(([x, y], index) => <g key={index}>
            <circle cx={x} cy={y} r={index === 5 ? 18 : 12} {...draw(12 + index * 3)} />
            <circle cx={x} cy={y} r="3" fill={PALE_GOLD} stroke="none" opacity={index === 5 ? 1 : 0.72} />
          </g>)}
        </> : null}
        {symbol === 'brain' ? <>
          <path d="M155 275 C110 290 78 260 88 225 C42 215 38 165 70 145 C42 105 76 65 115 76 C130 35 175 40 185 70 C230 45 270 85 250 125 C290 150 272 200 238 207 C250 250 210 282 175 262" {...draw()} />
          <path d="M158 72 L155 275 M112 78 C100 115 130 120 155 110 M70 145 C110 140 115 175 90 190 M185 70 C180 105 210 120 250 125 M155 170 C195 145 220 180 238 207 M90 225 C125 205 140 230 155 250" {...draw(12)} />
          <circle cx="155" cy="170" r="10" {...draw(30)} />
        </> : null}
        {symbol === 'chip' ? <>
          <rect x="72" y="72" width="176" height="176" rx="22" {...draw()} />
          <rect x="112" y="112" width="96" height="96" rx="12" {...draw(12)} />
          {[90, 125, 160, 195, 230].map((position, index) => <g key={position}>
            <line x1={position} y1="45" x2={position} y2="72" {...draw(16 + index * 2)} />
            <line x1={position} y1="248" x2={position} y2="275" {...draw(20 + index * 2)} />
            <line x1="45" y1={position} x2="72" y2={position} {...draw(24 + index * 2)} />
            <line x1="248" y1={position} x2="275" y2={position} {...draw(28 + index * 2)} />
          </g>)}
          <path d="M132 160 L150 140 L174 178 L190 150" {...draw(36)} />
        </> : null}
        {symbol === 'database' ? <>
          <ellipse cx="160" cy="80" rx="105" ry="42" {...draw()} />
          <path d="M55 80 L55 235 C55 258 102 278 160 278 C218 278 265 258 265 235 L265 80" {...draw(10)} />
          <path d="M55 155 C55 178 102 198 160 198 C218 198 265 178 265 155" {...draw(20)} />
          <path d="M55 225 C55 248 102 268 160 268" {...draw(28)} />
        </> : null}
        {symbol === 'globe' ? <>
          <circle cx="160" cy="160" r="118" {...draw()} />
          <ellipse cx="160" cy="160" rx="58" ry="118" {...draw(10)} />
          <path d="M42 160 L278 160 M62 100 C115 125 205 125 258 100 M62 220 C115 195 205 195 258 220" {...draw(20)} />
        </> : null}
        {symbol === 'shield' ? <>
          <path d="M160 35 L265 75 L250 185 C242 240 200 275 160 292 C120 275 78 240 70 185 L55 75 Z" {...draw()} />
          <path d="M102 165 L142 205 L224 112" stroke={PALE_GOLD} strokeWidth="7" {...draw(22)} />
        </> : null}
        {symbol === 'atom' ? <>
          <ellipse cx="160" cy="160" rx="130" ry="52" {...draw()} />
          <ellipse cx="160" cy="160" rx="130" ry="52" transform="rotate(60 160 160)" {...draw(10)} />
          <ellipse cx="160" cy="160" rx="130" ry="52" transform="rotate(120 160 160)" {...draw(20)} />
          <circle cx="160" cy="160" r="14" fill={PALE_GOLD} {...draw(28)} />
        </> : null}
        {symbol === 'generic' ? <>
          <path d="M160 35 L268 97 L268 223 L160 285 L52 223 L52 97 Z" {...draw()} />
          <circle cx="160" cy="160" r="72" {...draw(12)} />
          <path d="M105 160 L215 160 M160 105 L160 215" {...draw(24)} />
        </> : null}
      </g>
    </svg>
  );
};
