import type {RhythmData} from './types';

export type BeatState = {
  beatPulse: number;
  downbeatPulse: number;
  beatIndex: number;
};

export function getBeatState(globalFrame: number, rhythm?: RhythmData): BeatState {
  const beats = rhythm?.beatFrames;
  const downbeats = rhythm?.downbeatFrames;
  if (!beats || beats.length === 0) {
    // 默认 110 BPM (约每 16 帧一拍)
    const period = 16;
    const dist = globalFrame % period;
    const downDist = globalFrame % (period * 4);
    return {
      beatPulse: Math.exp(-dist / 4.2),
      downbeatPulse: Math.exp(-downDist / 6.5),
      beatIndex: Math.floor(globalFrame / period),
    };
  }

  let lastBeat = 0;
  let beatIndex = 0;
  for (let i = 0; i < beats.length; i++) {
    if (beats[i] <= globalFrame) {
      lastBeat = beats[i];
      beatIndex = i;
    } else {
      break;
    }
  }
  const distBeat = Math.max(0, globalFrame - lastBeat);

  let lastDown = 0;
  if (downbeats && downbeats.length > 0) {
    for (let i = 0; i < downbeats.length; i++) {
      if (downbeats[i] <= globalFrame) {
        lastDown = downbeats[i];
      } else {
        break;
      }
    }
  } else {
    lastDown = beats[Math.floor(beatIndex / 4) * 4] ?? 0;
  }
  const distDown = Math.max(0, globalFrame - lastDown);

  return {
    beatPulse: Math.exp(-distBeat / 4.2),
    downbeatPulse: Math.exp(-distDown / 6.8),
    beatIndex,
  };
}
