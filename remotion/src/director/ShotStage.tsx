import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {GENERATED_SEGMENTS, getGeneratedSegment} from './generated';
import type {DirectorSegment, GlobalArtBible} from './types';
import type {VisualTheme} from './themes';

export type ShotStageProps = {
  segment: DirectorSegment;
  artBible: GlobalArtBible;
  theme: VisualTheme;
};

/**
 * 轻量分段挂载舞台（ShotStage）。
 *
 * 按 segment.id 从 GENERATED_SEGMENTS 注册表查表挂载原生生成的分段组件。
 * 严禁静默降级或渲染预制兜底模板：若注册表缺失该分段，直接抛出包含 segment.id 的明确错误。
 */
export const ShotStage: React.FC<ShotStageProps> = ({segment, artBible, theme}) => {
  const segmentFrame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();

  const SegmentComponent = getGeneratedSegment(segment.id);
  if (!SegmentComponent) {
    const registered = Object.keys(GENERATED_SEGMENTS);
    throw new Error(
      `[VibeMotion] Missing generated segment component for segment.id="${segment.id}" ` +
        `(segment #${segment.index}, startFrame=${segment.startFrame}, ` +
        `durationInFrames=${segment.durationInFrames}). ` +
        `Registered segments: [${registered.join(', ') || 'none'}]. ` +
        `Fix: run segmented code generation for this segment before rendering — ` +
        `no fallback template or blank frame will be rendered.`,
    );
  }

  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <SegmentComponent
        segmentFrame={segmentFrame}
        durationInFrames={segment.durationInFrames}
        fps={fps}
        width={width}
        height={height}
        theme={theme}
        beatAccentFrames={segment.beatAccentFrames}
        shots={segment.shots}
        segment={segment}
        artBible={artBible}
      />
    </AbsoluteFill>
  );
};

export default ShotStage;
