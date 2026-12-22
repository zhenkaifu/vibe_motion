import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ArtDirection, ArtElement, SceneArt} from '../types';
import type {DirectorShot} from './types';
import {FONT, LAB, MONO} from './theme';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const colors = {
  gold: '#D8AA50',
  ivory: '#F5EBD7',
  copper: '#CE8842',
  umber: '#98613B',
  charcoal: '#2A1C12',
  smoke: '#BBA285',
};

const cameraTransform = (art: SceneArt, frame: number, duration: number, variant: number) => {
  const progress = interpolate(frame, [0, Math.max(1, duration)], [0, 1], clamp);
  const origins = ['48% 52%', '58% 42%', '42% 58%', '50% 45%'];
  let transform = '';
  if (art.camera === 'push') transform = `scale(${1 + progress * 0.085})`;
  if (art.camera === 'pull') transform = `scale(${1.09 - progress * 0.07})`;
  if (art.camera === 'pan-left') transform = `translateX(${28 - progress * 62}px) scale(1.055)`;
  if (art.camera === 'pan-right') transform = `translateX(${-28 + progress * 62}px) scale(1.055)`;
  if (art.camera === 'rise') transform = `translateY(${24 - progress * 55}px) scale(1.045)`;
  return {transform, transformOrigin: origins[variant % origins.length]};
};

const Element: React.FC<{
  element: ArtElement;
  index: number;
  art: SceneArt;
  shot: DirectorShot;
  paintFilter: string;
  glowFilter: string;
}> = ({element, index, art, shot, paintFilter, glowFilter}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const artFrame = shot.events.find((event) => event.name === 'art')?.frame ?? 6;
  const local = frame - artFrame - element.delay;
  const duration = element.animation === 'draw' ? fps * 1.1 : fps * 0.72;
  const progress = interpolate(local, [0, duration], [0, 1], clamp);
  if (progress <= 0) return null;
  const color = colors[element.role];
  const isText = element.kind === 'text';
  const isStroke = element.style === 'stroke';
  const focus = shot.shotIndex === 0 || index % 3 === shot.shotIndex % 3 ? 1 : 0.68;
  const float = element.animation === 'float' ? Math.sin(frame / 24 + index) * 4 * progress : 0;
  const rise = element.animation === 'rise' ? (1 - progress) * 28 : 0;
  const transform = `translate(0 ${float + rise})`;
  const filter = element.style === 'wash' ? `url(#${paintFilter})` : element.role === 'gold' && !isText ? `url(#${glowFilter})` : undefined;
  const common = {
    fill: isStroke ? 'none' : color,
    fillOpacity: element.style === 'wash' ? element.opacity * 0.74 : element.opacity,
    stroke: isStroke || element.style === 'wash' ? color : 'none',
    strokeOpacity: element.style === 'wash' ? element.opacity * 0.44 : element.opacity,
    strokeWidth: isStroke ? (element.role === 'gold' ? 2.5 : 1.7) : element.style === 'wash' ? 2.2 : 0,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    pathLength: 1,
    strokeDasharray: isStroke ? 1 : undefined,
    strokeDashoffset: isStroke ? 1 - progress : 0,
  };
  return (
    <g opacity={progress * focus} transform={transform} filter={filter}>
      {element.kind === 'path' ? <path d={element.d} {...common} /> : null}
      {element.kind === 'rect' ? <rect x={element.x} y={element.y} width={element.width} height={element.height} rx={element.rx} {...common} /> : null}
      {element.kind === 'circle' ? <circle cx={element.cx} cy={element.cy} r={element.r} {...common} /> : null}
      {element.kind === 'ellipse' ? <ellipse cx={element.cx} cy={element.cy} rx={element.rx} ry={element.ry} {...common} /> : null}
      {element.kind === 'line' ? <line x1={element.x1} y1={element.y1} x2={element.x2} y2={element.y2} {...common} /> : null}
      {element.kind === 'polygon' ? <polygon points={element.points} {...common} /> : null}
      {isText ? <text
        x={element.x}
        y={element.y}
        fill={color}
        opacity={art.medium === 'painting' && (art.composition === 'full' || art.composition === 'diagonal') ? element.opacity * 0.48 : element.opacity}
        fontSize={element.fontSize}
        fontFamily={art.medium === 'painting' ? 'Noto Serif SC, Songti SC, STSong, serif' : art.medium === 'geometry' ? MONO : FONT}
        fontWeight={element.role === 'gold' ? 650 : 500}
        textAnchor={element.anchor}
        letterSpacing={art.medium === 'painting' ? 1 : 0.5}
      >{element.content}</text> : null}
    </g>
  );
};

export const GenerativeArt: React.FC<{
  art: SceneArt;
  shot: DirectorShot;
  direction: ArtDirection;
}> = ({art, shot, direction}) => {
  const frame = useCurrentFrame();
  const id = shot.id.replace(/[^a-zA-Z0-9-]/g, '-');
  const paintFilter = `paint-${id}`;
  const glowFilter = `glow-${id}`;
  const grainFilter = `grain-${id}`;
  const camera = cameraTransform(art, frame, shot.durationInFrames, shot.variant);
  return (
    <div style={{position: 'absolute', inset: 0, overflow: 'hidden', ...camera}}>
      <svg width="100%" height="100%" viewBox="0 0 800 520" preserveAspectRatio="xMidYMid slice" style={{display: 'block'}}>
        <defs>
          <radialGradient id={`backdrop-${id}`} cx="62%" cy="32%" r="82%">
            <stop offset="0%" stopColor={art.medium === 'painting' ? '#52341D' : '#2B1D0F'} />
            <stop offset="52%" stopColor={art.medium === 'painting' ? '#1B120B' : '#100C08'} />
            <stop offset="100%" stopColor="#050403" />
          </radialGradient>
          <linearGradient id={`wash-${id}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={LAB.cyan} stopOpacity="0.12" />
            <stop offset="100%" stopColor={LAB.copper} stopOpacity="0" />
          </linearGradient>
          <filter id={paintFilter} x="-20%" y="-20%" width="140%" height="140%">
            <feTurbulence type="fractalNoise" baseFrequency="0.012 0.065" numOctaves="2" seed={direction.seed % 97} result="noise" />
            <feDisplacementMap in="SourceGraphic" in2="noise" scale="8" xChannelSelector="R" yChannelSelector="G" />
          </filter>
          <filter id={glowFilter} x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
          <filter id={grainFilter} x="0" y="0" width="100%" height="100%">
            <feTurbulence type="fractalNoise" baseFrequency="0.72" numOctaves="3" seed={direction.seed % 89} />
            <feColorMatrix type="matrix" values="0 0 0 0 0.75  0 0 0 0 0.59  0 0 0 0 0.34  0 0 0 0.16 0" />
          </filter>
        </defs>
        <rect x="0" y="0" width="800" height="520" fill={`url(#backdrop-${id})`} />
        <rect x="0" y="0" width="800" height="520" fill={`url(#wash-${id})`} />
        {art.elements.map((element, index) => <Element
          key={`${element.kind}-${index}`}
          element={element}
          index={index}
          art={art}
          shot={shot}
          paintFilter={paintFilter}
          glowFilter={glowFilter}
        />)}
        <rect x="0" y="0" width="800" height="520" filter={`url(#${grainFilter})`} opacity={art.medium === 'painting' ? 0.34 : 0.16} pointerEvents="none" />
      </svg>
    </div>
  );
};
