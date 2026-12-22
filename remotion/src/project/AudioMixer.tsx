import React from 'react';
import {Audio, Sequence, staticFile} from 'remotion';
import type {ProjectAudio, ProjectLaunchPlan, ProjectScene, SfxEvent, SfxName} from './types';

/**
 * AudioMixer：ProjectLaunchVideo 的四路音频混音层。
 *
 * 分轨与音量（同一时间轴，全部由 <Audio> 声明式调度，可独立静帧渲染）：
 * 1. 人声 voiceoverFile → volume 1（主轨，最高优先级）；
 * 2. 整轨音效 sfxFile   → volume 0.8；
 * 3. 背景乐 bgmFile     → volume 0.15（自动压在人声之下，不抢旁白）；
 * 4. 事件 SFX：每个 scene.events 展开为一条绝对帧 Sequence，
 *    from = scene.startFrame + event.frame，src = project_sfx/<sfx>.wav，volume 0.6。
 *
 * 任何一路为 null 时立即跳过对应 <Audio> 标签（不渲染空 src，避免渲染器加载失败），
 * 但人声/整轨音效/背景乐缺失时不静默降级画面：由上游 runner 保证文件已下载。
 */

/** 各轨固定音量（数值集中在此，避免散落在组件内部被误改）。 */
export const AUDIO_VOLUMES = {
  voiceover: 1,
  sfx: 0.8,
  bgm: 0.15,
  eventSfx: 0.6,
} as const;

/** 可用事件音效集合：用于校验运行时 JSON（不受 TS 约束）的 sfx 字段。 */
const VALID_SFX_NAMES: readonly SfxName[] = ['whoosh', 'typing', 'click', 'pop', 'spark', 'rise'];

/** 事件音效在 public/ 下的相对目录。 */
const SFX_DIR = 'project_sfx';

/**
 * 归一化一个可空的音频文件名：
 * - null / undefined / 非字符串 → null（跳过该轨）；
 * - 空字符串 / 纯空白 → null（同样是"没有这条音频"）；
 * - 其余去首尾空白返回，避免路径里带进不可见字符导致 staticFile 404。
 */
export const normalizeAudioFile = (value: unknown): string | null => {
  if (typeof value !== 'string') {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
};

/**
 * 把 plan.audio 归一化成三轨可空文件名：运行时 JSON 可能缺字段，
 * 这里统一走 normalizeAudioFile，保证后续只处理 string | null。
 */
export const resolveAudioTracks = (
  audio: ProjectAudio | null | undefined,
): {voiceover: string | null; sfx: string | null; bgm: string | null} => ({
  voiceover: normalizeAudioFile(audio?.voiceoverFile),
  sfx: normalizeAudioFile(audio?.sfxFile),
  bgm: normalizeAudioFile(audio?.bgmFile),
});

/**
 * 展开 5 幕事件为绝对帧的音效条目：
 * event.frame 相对本幕起始帧，绝对帧 = scene.startFrame + event.frame。
 *
 * 防御点（events 来自运行时 JSON）：
 * - events 非数组 → 视为空（不抛错）；
 * - 丢弃 null / 非对象条目；
 * - frame 非有限数或为负 → 丢弃（负帧 Sequence 会整片不发声且难排查）；
 * - sfx 不在合法集合内 → 丢弃（避免拼出脏文件名 project_sfx/undefined.wav）。
 */
export type ResolvedSfxEvent = {
  /** 绝对帧（自 plan 起始帧算起）。 */
  from: number;
  sfx: SfxName;
  /** 去重用的稳定 key：sceneId + 序号，避免同帧重复事件 key 冲突。 */
  key: string;
};

export const resolveSfxEvents = (
  scenes: readonly ProjectScene[] | null | undefined,
): ResolvedSfxEvent[] => {
  if (!Array.isArray(scenes)) {
    return [];
  }

  const resolved: ResolvedSfxEvent[] = [];

  scenes.forEach((scene, sceneIndex) => {
    if (!scene) {
      return;
    }
    const events: SfxEvent[] = Array.isArray(scene.events) ? scene.events : [];
    const sceneStart = Number.isFinite(scene.startFrame) ? Math.max(0, scene.startFrame) : 0;
    const sceneId = typeof scene.id === 'string' && scene.id.length > 0 ? scene.id : `scene-${sceneIndex}`;

    events.forEach((event, eventIndex) => {
      if (!event || typeof event !== 'object') {
        return;
      }
      const frame = Number(event.frame);
      if (!Number.isFinite(frame) || frame < 0) {
        return;
      }
      const sfx = event.sfx as SfxName;
      if (!VALID_SFX_NAMES.includes(sfx)) {
        return;
      }
      resolved.push({
        from: sceneStart + Math.round(frame),
        sfx,
        key: `${sceneId}-${eventIndex}-${sfx}`,
      });
    });
  });

  return resolved.sort((a, b) => a.from - b.from);
};

/** 事件音效文件的 public/ 相对路径：project_sfx/<sfx>.wav。 */
export const sfxAssetPath = (sfx: SfxName): string => `${SFX_DIR}/${sfx}.wav`;

/**
 * AudioMixer：仅渲染音频层，不产生任何可见元素。
 * 放在场景层之上/之下均可（<Audio> 不参与视觉排版），父级按需调用一次。
 */
export const AudioMixer: React.FC<{plan: ProjectLaunchPlan}> = ({plan}) => {
  const {voiceover, sfx, bgm} = resolveAudioTracks(plan?.audio);
  const events = resolveSfxEvents(plan?.scenes);

  return (
    <>
      {/* 人声主轨：全片一条，音量 1 */}
      {voiceover ? (
        <Audio src={staticFile(voiceover)} volume={AUDIO_VOLUMES.voiceover} name="voiceover" />
      ) : null}

      {/* 整轨音效：音量 0.8，略低于人声 */}
      {sfx ? <Audio src={staticFile(sfx)} volume={AUDIO_VOLUMES.sfx} name="sfx" /> : null}

      {/* 背景乐：音量 0.15，自动压在人声之下 */}
      {bgm ? <Audio src={staticFile(bgm)} volume={AUDIO_VOLUMES.bgm} name="bgm" loop /> : null}

      {/* 事件 SFX：按绝对帧逐条调度，每条独立 Sequence */}
      {events.map((event) => (
        <Sequence
          key={event.key}
          from={event.from}
          durationInFrames={90}
          name={`sfx:${event.sfx}@${event.from}`}
          layout="none"
        >
          <Audio
            src={staticFile(sfxAssetPath(event.sfx))}
            volume={AUDIO_VOLUMES.eventSfx}
            name={`event-${event.sfx}`}
          />
        </Sequence>
      ))}
    </>
  );
};

export default AudioMixer;
