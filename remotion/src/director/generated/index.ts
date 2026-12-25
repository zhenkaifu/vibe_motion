import type {SegmentComponent} from '../types';

/**
 * 动态分段组件注册表（由后端代码生成装配器自动维护）。
 */
export const GENERATED_SEGMENTS: Record<string, SegmentComponent> = {};

export function getGeneratedSegment(segmentId: string): SegmentComponent | undefined {
  return GENERATED_SEGMENTS[segmentId];
}
