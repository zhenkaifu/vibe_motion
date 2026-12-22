// 把上层生成的时间轴同步进 Remotion 工程
// 用法：node sync-timeline.mjs
import { copyFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, '..', 'timeline.json');
const dst = join(here, 'src', 'data', 'timeline.json');

if (!existsSync(src)) {
  console.error('找不到 ../timeline.json，请先运行 gen_assets.py');
  process.exit(1);
}
copyFileSync(src, dst);
console.log('已同步 timeline.json → src/data/timeline.json');
