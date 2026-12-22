/**
 * 节拍换算：全部动画挂在参考曲目 117.5 BPM 的真实拍点上
 * 首拍 0.4876s，拍间隔 0.5108s（librosa 实测，见 beatmap.json）
 */
export const FPS = 30;
export const FIRST_BEAT = 0.4876;
export const BEAT = 0.5108;

/** 第 n 拍对应的秒 */
export const beatSec = (n: number) => FIRST_BEAT + n * BEAT;
/** 第 n 拍对应的帧 */
export const beatFrame = (n: number) => Math.round(beatSec(n) * FPS);
/** 秒 → 帧 */
export const sec2frame = (s: number) => Math.round(s * FPS);
/** 一拍多少帧 */
export const BEAT_FRAMES = BEAT * FPS; // ≈15.32
