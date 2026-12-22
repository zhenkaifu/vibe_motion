import type React from 'react';

/** 视觉主题：对齐参考视频（深蓝黑底 / 金 / 米纸 / 克制的线条图形） */
export const T = {
  bg0: '#0d1626',
  bg1: '#070b14',
  bg2: '#04060c',
  paper: '#e6d9bd',
  paperHi: '#f6ead0',
  gold: '#d4af5e',
  goldDim: '#8a6d34',
  red: '#a03428',
  ink: '#241d12',
  text: '#f0ead8',
  body: '#cfc9b8',
  mute: '#8d93a3',
  line: 'rgba(212,175,94,0.55)',
};

/** 垂直节奏（全网统一，改前先看这条注释）：
 *  红线/卡片带 184 / 场景图形区 200–540 / 事件文案 590 / 旁白字幕 690（上移，避免贴底） */
export const V = {
  cardTop: 184,
  sceneTop: 200,
  sceneHeight: 340,
  captionTop: 590,
  bodyTop: 690,
  chapterTop: 86,
};

export const F = {
  chapter: 30,
  chapterEn: 16,
  event: 42,
  eventEn: 17,
  body: 30,
  bodyEn: 15,
};

/** 字体：优先 Windows 自带的高平滑度字体，避免 SimSun/宋体的点阵锯齿 */
export const fontZh = '"Microsoft YaHei","微软雅黑","PingFang SC","Noto Sans SC","Hiragino Sans GB",sans-serif';
export const fontEn = '"Segoe UI","Helvetica Neue",Georgia,serif';

/** 文本渲染优化：关闭亚像素扭曲，开启抗锯齿与几何精度 */
export const smoothText: React.CSSProperties = {
  WebkitFontSmoothing: 'antialiased',
  MozOsxFontSmoothing: 'grayscale',
  textRendering: 'geometricPrecision',
  fontKerning: 'normal',
} as React.CSSProperties;
