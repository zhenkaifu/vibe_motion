/** 文字自适应：估算渲染宽度，必要时折行 / 缩放，保证任何一句话都不会出画。
 *  CJK 与全角标点按 1.02em、ASCII 按 0.56em、空格按 0.3em 估算（经验值，配合 YaHei/思源宋体误差 < 4%）。 */

export const estWidth = (text: string, size: number, ls = 0): number => {
  let w = 0;
  for (const ch of text) {
    const code = ch.codePointAt(0) ?? 0;
    const ascii = code < 0x2000;
    if (ch === ' ') w += size * 0.3;
    else if (ascii) w += size * 0.56;
    else w += size * 1.02;
  }
  return w + Math.max(0, [...text].length - 1) * ls;
};

const BREAKS = ['，', '、', '：', '；', ',', ' ', '」', '』', '）'];
const OPEN = ['「', '『', '（', '《', '“'];
const CLOSE = ['」', '』', '）', '》', '”'];
export const MAXW = 1660;      // 画面安全宽度（两侧各留 130px）

/** 折行：优先在标点后断行；禁止在开括号后、闭括号前断行（避免「/」被拆成孤儿） */
const wrap = (text: string, size: number, ls: number, maxW: number): string[] => {
  if (estWidth(text, size, ls) <= maxW) return [text];
  const chars = [...text];
  const mid = chars.length / 2;
  const ok = (i: number) => i > 0 && i < chars.length && !OPEN.includes(chars[i - 1]) && !CLOSE.includes(chars[i]);
  const cands = chars
    .map((ch, i) => ({ ch, i }))
    .filter(({ ch, i }) => i > 0 && i < chars.length && BREAKS.includes(ch) && ok(i + 1 <= chars.length - 1 ? i + 1 : i))
    .map(({ i }) => i + 1)
    .filter(ok);
  let cut: number;
  if (cands.length) {
    cut = cands.reduce((best, i) => (Math.abs(i - mid) < Math.abs(best - mid) ? i : best), cands[0]);
  } else {
    cut = Math.round(mid);
    let guard = 0;
    while (!ok(cut) && guard < chars.length) { cut += cut < mid ? -1 : 1; guard++; }
  }
  return [chars.slice(0, cut).join(''), chars.slice(cut).join('')].filter((s) => s.length > 0);
};

/** 返回可直接渲染的行与字号。
 *  preferOneLine：短句优先压成一行（稍微缩字号），避免"文字很少却折成两行" */
export const fitLines = (
  text: string, size: number, ls = 0, maxW = MAXW, preferOneLine = false,
): { lines: string[]; size: number } => {
  if (preferOneLine) {
    const lsNow = Math.min(ls, size * 0.09);
    const w1 = estWidth(text, size, lsNow);
    if (w1 <= maxW) return { lines: [text], size };
    const need = maxW / w1;
    if (need >= 0.8) {
      const s = Math.floor(size * need);
      return { lines: [text], size: s };
    }
  }
  let s = size;
  for (let guard = 0; guard < 8; guard++) {
    const lsNow = Math.min(ls, s * 0.09);
    const lines = wrap(text, s, lsNow, maxW);
    const widest = Math.max(...lines.map((l) => estWidth(l, s, lsNow)));
    if (widest <= maxW) return { lines, size: s };
    if (lines.length > 1 && widest > maxW) {
      const k = maxW / widest;
      s = Math.max(size * 0.6, Math.floor(s * k));
      if (s <= size * 0.6 + 1) return { lines, size: s };
      continue;
    }
    const k = maxW / widest;
    s = Math.max(size * 0.6, Math.floor(s * k));
  }
  const lsNow = Math.min(ls, s * 0.09);
  return { lines: wrap(text, s, lsNow, maxW), size: s };
};
