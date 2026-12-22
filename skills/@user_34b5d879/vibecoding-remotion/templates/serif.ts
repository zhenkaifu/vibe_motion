import { loadFont } from '@remotion/google-fonts/NotoSerifSC';

/** 全片统一字体：思源宋体（参考视频的字体质感）。
 *  字幕与标题共用同一字体家族，避免"有的粗有的细"的割裂感。 */
const loaded = loadFont();
export const serifZh = loaded.fontFamily;
