import type {SegmentComponent} from '../types';
import Segment01 from './Segment_01';
import Segment02 from './Segment_02';
import Segment03 from './Segment_03';

/**
 * 动态分段组件注册表（由后端代码生成装配器自动维护）。
 */
export const GENERATED_SEGMENTS: Record<string, SegmentComponent> = {
  'segment_01': Segment01,
  'segment_02': Segment02,
  'segment_03': Segment03,
};

export function getGeneratedSegment(segmentId: string): SegmentComponent | undefined {
  return GENERATED_SEGMENTS[segmentId];
}
