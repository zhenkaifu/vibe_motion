import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ArtDirection, Scene, SceneArt} from '../types';
import type {DirectorShot} from './types';
import {GenerativeArt} from './GenerativeArt';
import {FONT, LAB, MONO, SERIF} from './theme';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

type Layout = {
  art: React.CSSProperties;
  text: React.CSSProperties;
  scrim?: React.CSSProperties;
};

const layoutFor = (art: SceneArt): Layout => {
  if (art.composition === 'full') return {
    art: {left: 0, top: 0, width: 1920, height: 940},
    text: {left: 110, top: 112, width: 1080},
    scrim: {background: 'linear-gradient(180deg, rgba(5,4,3,0.82) 0%, rgba(5,4,3,0.15) 48%, rgba(5,4,3,0.72) 100%)'},
  };
  if (art.composition === 'left') return {
    art: {left: 58, top: 154, width: 1130, height: 690},
    text: {right: 82, top: 205, width: 525},
    scrim: {background: 'linear-gradient(90deg, transparent 55%, rgba(5,4,3,0.24) 100%)'},
  };
  if (art.composition === 'right') return {
    art: {right: 58, top: 154, width: 1130, height: 690},
    text: {left: 92, top: 205, width: 525},
    scrim: {background: 'linear-gradient(270deg, transparent 55%, rgba(5,4,3,0.24) 100%)'},
  };
  if (art.composition === 'center') return {
    art: {left: 310, top: 350, width: 1300, height: 510},
    text: {left: 210, right: 210, top: 92, textAlign: 'center'},
    scrim: {background: 'linear-gradient(180deg, rgba(5,4,3,0.2), transparent 35%, rgba(5,4,3,0.32))'},
  };
  if (art.composition === 'split') return {
    art: {left: 690, top: 88, width: 1230, height: 790, clipPath: 'polygon(13% 0, 100% 0, 100% 100%, 0 100%)'},
    text: {left: 100, top: 198, width: 610},
    scrim: {background: 'linear-gradient(90deg, rgba(5,4,3,0.55), transparent 42%)'},
  };
  return {
    art: {left: 235, top: 152, width: 1500, height: 710, transform: 'rotate(-2deg)'},
    text: {left: 105, top: 182, width: 680},
    scrim: {background: 'linear-gradient(90deg, rgba(5,4,3,0.82) 0%, rgba(5,4,3,0.16) 52%, transparent 80%)'},
  };
};

const TextBlock: React.FC<{scene: Scene; shot: DirectorShot; style: React.CSSProperties}> = ({scene, shot, style}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const detailFrame = shot.events.find((event) => event.name === 'detail')?.frame ?? 22;
  const enter = spring({frame: frame - detailFrame, fps, config: {damping: 20, stiffness: 85}});
  const opening = shot.kind === 'opening';
  const summary = shot.kind === 'summary';
  const aligned = style.textAlign === 'center';
  const title = opening ? scene.title : summary ? scene.subtitle : shot.text;
  const long = title.length > 72;
  const titleSize = opening ? (scene.title.length > 24 ? 58 : 72) : summary ? (long ? 38 : 52) : (long ? 30 : 39);
  return (
    <div style={{
      position: 'absolute', zIndex: 8, opacity: enter,
      transform: `translateY(${interpolate(enter, [0, 1], [26, 0])}px)`,
      ...style,
    }}>
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: aligned ? 'center' : 'flex-start',
        gap: 14, color: LAB.cyan, fontFamily: MONO, fontSize: 14, letterSpacing: 3,
        textTransform: 'uppercase', marginBottom: 22,
      }}>
        <span>{String(shot.sceneIndex + 1).padStart(2, '0')}</span>
        <span style={{width: 42, height: 1, background: LAB.cyan, opacity: 0.65}} />
        <span style={{overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 390}}>{opening ? 'AN ORIGINAL EXPLAINER' : scene.title}</span>
      </div>
      <div style={{
        color: opening || summary ? LAB.cyanBright : LAB.text,
        fontFamily: opening || summary || scene.art.medium === 'painting' ? SERIF : FONT,
        fontSize: titleSize, fontWeight: opening || summary ? 760 : 620,
        lineHeight: opening ? 1.2 : 1.48, letterSpacing: opening ? 1 : 0.4,
        textShadow: '0 3px 30px rgba(0,0,0,0.78)',
      }}>{title}</div>
      {opening || (summary && scene.subtitle !== title) ? <div style={{
        marginTop: 24, color: LAB.text, fontFamily: FONT, fontSize: 25, lineHeight: 1.55,
        opacity: 0.82, textShadow: '0 2px 18px rgba(0,0,0,0.8)',
      }}>{scene.subtitle}</div> : null}
      {!opening && !summary && shot.shotIndex === 0 ? <div style={{
        marginTop: 22, color: LAB.muted, fontFamily: FONT, fontSize: 21, lineHeight: 1.55,
      }}>{scene.subtitle}</div> : null}
      {summary ? <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: aligned ? 'center' : 'flex-start', gap: '12px 22px', marginTop: 34}}>
        {scene.visual.keywords.slice(0, 6).map((keyword, index) => <span key={`${keyword}-${index}`} style={{
          color: index === 0 ? LAB.cyanBright : LAB.muted, fontFamily: FONT, fontSize: 21,
          borderBottom: `1px solid ${index === 0 ? LAB.cyan : LAB.line}`, paddingBottom: 8,
        }}>{keyword}</span>)}
      </div> : null}
    </div>
  );
};

export const DirectedScene: React.FC<{
  scene: Scene;
  shot: DirectorShot;
  direction: ArtDirection;
}> = ({scene, shot, direction}) => {
  const frame = useCurrentFrame();
  const enter = interpolate(frame, [0, 8], [0, 1], clamp);
  const exit = interpolate(frame, [shot.durationInFrames - 7, shot.durationInFrames], [1, 0.72], clamp);
  const layout = layoutFor(scene.art);
  const framed = scene.art.composition !== 'full' && scene.art.composition !== 'split';
  return (
    <div style={{position: 'absolute', inset: 0, opacity: enter * exit, overflow: 'hidden'}}>
      <div style={{position: 'absolute', ...layout.art, boxShadow: framed ? '0 30px 110px rgba(0,0,0,0.38)' : undefined}}>
        <GenerativeArt art={scene.art} shot={shot} direction={direction} />
        <div style={{position: 'absolute', inset: 0, pointerEvents: 'none', ...layout.scrim}} />
        {framed ? <>
          <div style={{position: 'absolute', left: 0, top: 0, width: 94, height: 1, background: LAB.cyan, opacity: 0.72}} />
          <div style={{position: 'absolute', left: 0, top: 0, width: 1, height: 94, background: LAB.cyan, opacity: 0.72}} />
          <div style={{position: 'absolute', right: 0, bottom: 0, width: 94, height: 1, background: LAB.cyan, opacity: 0.4}} />
        </> : null}
      </div>
      {scene.art.composition === 'full' || scene.art.composition === 'diagonal' ? <div style={{position: 'absolute', inset: 0, pointerEvents: 'none', ...layout.scrim}} /> : null}
      <TextBlock scene={scene} shot={shot} style={layout.text} />
      <div style={{position: 'absolute', left: 105, bottom: 148, display: 'flex', alignItems: 'center', gap: 14, zIndex: 9}}>
        <span style={{color: LAB.cyan, fontFamily: MONO, fontSize: 12, letterSpacing: 2}}>{scene.art.medium === 'painting' ? 'PAINTED SCENE' : scene.art.medium === 'geometry' ? 'GEOMETRIC STUDY' : 'CONSTRUCTED VIEW'}</span>
        <span style={{width: 34, height: 1, background: LAB.line}} />
        <span style={{color: LAB.muted, fontFamily: FONT, fontSize: 14, letterSpacing: 1}}>{scene.art.motif}</span>
      </div>
      <div style={{position: 'absolute', right: 104, bottom: 146, color: LAB.muted, fontFamily: MONO, fontSize: 12, letterSpacing: 2}}>
        {String(shot.sceneIndex + 1).padStart(2, '0')} / {String(shot.shotIndex + 1).padStart(2, '0')}
      </div>
    </div>
  );
};
