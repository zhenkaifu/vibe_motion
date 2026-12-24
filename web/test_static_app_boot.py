#!/usr/bin/env python3
"""``web/static/app.js`` 顶层启动回归测试（TDZ 防回归）。

背景（quick 修复）
------------------
``app.js`` 里 IP 档案弹窗（T13d1a）以及头像 / 声纹 / Key 配置等模块的
``const`` 声明（如 ``IP_PROFILE_FIELD_ERRORS``）都排在 ``bindEvents()``
之后，而 ``bindEvents()`` 会同步调用 ``bindIpProfileModal()`` →
``ipEnsureProfileModal()``。此前 ``boot()`` 的调用点位于文件中部（早于
这些 ``const`` 声明），于是页面一加载就抛：

    Uncaught ReferenceError: Cannot access 'IP_PROFILE_FIELD_ERRORS'
    before initialization
        at ipEnsureProfileModal (...)

修复手段：把 ``boot();`` 的调用点挪到文件最末尾，保证所有模块级
``const`` / ``let`` 声明都已求值。

本测试用 Node 在最小 DOM stub 下真实执行整份 ``app.js``，断言：

* 顶层求值不抛任何 ``ReferenceError`` / TDZ 错误；
* ``boot()`` 确实在最末尾被调用（即 ``bindEvents()`` 已经跑过）；
* ``ipEnsureProfileModal()`` 被调用时不再踩 TDZ。

若环境没有 Node，则跳过（不静默通过：``skipTest`` 会在 pytest 报告里显式留痕）。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "web" / "static" / "app.js"
STYLES_CSS = ROOT / "web" / "static" / "styles.css"

# 最小 DOM / 浏览器 stub：足以让 app.js 顶层求值与 boot() 跑完，不引入 jsdom。
# 与仓库里既有的排查思路一致（存在性优先：getElementById 缺失时惰性造节点）。
_STUB_JS = r"""
const fs = require('fs');
const vm = require('vm');

// 目标文件走环境变量（不依赖 argv 位置：`node -e` 与脚本文件执行时
// process.argv 的排列不同，按位置取容易读错文件）。
const code = fs.readFileSync(process.env.APP_JS_PATH, 'utf8');

function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(),
    id: '',
    className: '',
    textContent: '',
    innerHTML: '',
    value: '',
    hidden: false,
    disabled: false,
    checked: false,
    type: '',
    style: {},
    dataset: {},
    files: null,
    parentElement: null,
    children: [],
    isConnected: true,
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    setAttribute() {},
    getAttribute() { return null; },
    removeAttribute() {},
    appendChild(c) { this.children.push(c); if (c) c.parentElement = this; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() {},
    insertBefore(c) { this.children.unshift(c); if (c) c.parentElement = this; return c; },
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() { return true; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    focus() {},
    click() {},
    contains() { return false; },
    get firstChild() { return this.children[0] || null; },
    get childElementCount() { return this.children.length; },
    getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: 0 }; },
    scrollIntoView() {},
  };
  return el;
}

const els = new Map();
const documentStub = {
  readyState: 'complete',
  head: makeEl('head'),
  body: makeEl('body'),
  documentElement: makeEl('html'),
  getElementById(id) {
    if (!id) return null;
    if (!els.has(id)) {
      const el = makeEl('div');
      el.id = id;
      els.set(id, el);
    }
    return els.get(id);
  },
  createElement: makeEl,
  createTextNode: (t) => ({ nodeValue: t }),
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
  removeEventListener() {},
};
documentStub.documentElement.appendChild(documentStub.body);

const sandbox = {
  console,
  document: documentStub,
  navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
  location: {
    href: 'http://127.0.0.1:8888/',
    origin: 'http://127.0.0.1:8888',
    search: '',
    pathname: '/',
    hash: '',
  },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  fetch: () => Promise.resolve({
    ok: true,
    status: 200,
    json: async () => ({ ok: true }),
    text: async () => '{}',
  }),
  setTimeout: () => 0,
  clearTimeout: () => {},
  setInterval: () => 0,
  clearInterval: () => {},
  requestAnimationFrame: () => 0,
  cancelAnimationFrame: () => {},
  addEventListener() {},
  removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  alert() {},
  confirm: () => true,
  prompt: () => '',
  Headers: class {},
  FormData: class {},
  Event: class {},
  CustomEvent: class {},
  ErrorEvent: class {},
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;

vm.createContext(sandbox);

const result = {
  ok: false,
  error: null,
  rejections: [],
  bootCallPresent: false,
  modalBound: false,
};

function capture(err) {
  return {
    name: (err && err.name) || 'Error',
    message: (err && err.message) || String(err),
    stack: String((err && err.stack) || '').split('\n').slice(0, 8).join('\n'),
  };
}

// boot() 是 async 函数：TDZ 错误会以「未处理的 Promise 拒绝」形式逃出来，
// 同步 try/catch 抓不到（result.ok 会仍是 true）。所以必须显式挂
// unhandledRejection 监听，并且等一个宏任务之后才下结论。
process.on('unhandledRejection', (reason) => {
  result.rejections.push(capture(reason));
});

try {
  vm.runInContext(code, sandbox, { filename: 'app.js' });
  result.ok = true;
} catch (err) {
  result.error = capture(err);
}

// boot() 在最末尾被调用 → bindEvents() 已跑过 → IP 档案弹窗事件已绑定。
try {
  result.bootCallPresent = /(^|\n)boot\(\);\s*$/.test(code.trimEnd() + '\n');
  result.modalBound = !!(
    sandbox.document.getElementById('ip-profile-modal') &&
    typeof sandbox.bindIpProfileModal === 'function' &&
    sandbox.bindIpProfileModal._bound
  );
} catch (err) {
  result.probeError = String((err && err.message) || err);
}

// 等几个宏任务，让 boot() 的 Promise 链（含可能的 TDZ 拒绝）浮出水面。
let ticks = 0;
const timer = setInterval(() => {
  ticks += 1;
  if (ticks < 5) return;
  clearInterval(timer);
  console.log(JSON.stringify(result));
  process.exit(0);
}, 10);
"""


def _node_path() -> str | None:
    return shutil.which("node")


class StaticAppBootTest(unittest.TestCase):
    """整份 app.js 顶层求值必须无 TDZ / ReferenceError。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.node = _node_path()
        if not cls.node:
            raise unittest.SkipTest("未找到 node，跳过 app.js 顶层启动回归（需 Node 24）")
        if not APP_JS.exists():  # pragma: no cover - 仓库结构被破坏时明确失败
            raise AssertionError(f"缺少 {APP_JS}")
        cls.result = cls._run_app()

    @classmethod
    def _run_app(cls) -> dict:
        env = dict(os.environ, APP_JS_PATH=str(APP_JS))
        proc = subprocess.run(
            [cls.node, "-e", _STUB_JS],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        if proc.returncode != 0:
            raise AssertionError(
                "node 执行 app.js stub 失败：\n"
                f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
            )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:  # pragma: no cover
            raise AssertionError(f"stub 无输出；stderr: {proc.stderr}")
        return json.loads(lines[-1])

    def test_no_reference_error_on_top_level_eval(self) -> None:
        """顶层求值不得抛 ReferenceError（TDZ）。"""
        err = self.result.get("error")
        self.assertTrue(
            self.result.get("ok"),
            msg=f"app.js 顶层求值抛错：{json.dumps(err, ensure_ascii=False, indent=2)}",
        )

    def test_no_tdz_message(self) -> None:
        """错误信息里不得出现 'before initialization'（TDZ 指纹）。"""
        err = self.result.get("error") or {}
        blob = f"{err.get('name')} {err.get('message')} {err.get('stack')}"
        self.assertNotIn("before initialization", blob)

    def test_no_unhandled_rejection(self) -> None:
        """boot() 的 async 链路不得产生未处理的 Promise 拒绝。

        TDZ 错误在 ``boot()``（async）内部抛出时会变成 unhandledRejection，
        同步 try/catch 抓不到 —— 这正是本任务 bug 的真实逃逸路径，必须显式断言。
        """
        rejections = self.result.get("rejections") or []
        self.assertEqual(
            rejections,
            [],
            msg=f"boot() 链路抛出了未处理的 Promise 拒绝：{rejections}",
        )

    def test_no_tdz_in_rejections(self) -> None:
        """拒绝原因里同样不得含 TDZ 指纹。"""
        rejections = self.result.get("rejections") or []
        blob = json.dumps(rejections, ensure_ascii=False)
        self.assertNotIn("before initialization", blob)
        self.assertNotIn("IP_PROFILE_FIELD_ERRORS", blob)

    def test_boot_call_is_last_statement(self) -> None:
        """boot() 的调用点在文件最末尾（所有 const/let 声明之后）。"""
        self.assertTrue(
            self.result.get("bootCallPresent"),
            msg="boot(); 未出现在文件末尾 —— 又会被提前到 const 声明之前，TDZ 会复现",
        )

    def test_ip_profile_modal_binding_ran(self) -> None:
        """bindIpProfileModal() 已执行（说明 boot → bindEvents 链路跑通）。"""
        self.assertTrue(
            self.result.get("modalBound"),
            msg="bindIpProfileModal 未绑定：boot() 可能没跑或提前 return 了",
        )

    def test_sources_do_not_reference_boot_before_declaration_block(self) -> None:
        """静态断言：中部不再留有孤立的 boot(); 调用。"""
        text = APP_JS.read_text(encoding="utf-8")
        stripped = [ln.strip() for ln in text.splitlines()]
        idxs = [i for i, ln in enumerate(stripped) if ln == "boot();"]
        self.assertEqual(
            len(idxs), 1,
            msg=f"顶层 boot(); 调用点应唯一，实际 {len(idxs)} 处：{idxs}",
        )
        last_code = max(i for i, ln in enumerate(stripped) if ln and not ln.startswith("//"))
        self.assertEqual(
            idxs[0], last_code,
            msg="boot(); 必须位于文件最后一条可执行语句",
        )


class ProjectIpFirstScreenGuardTest(unittest.TestCase):
    """T17a：Project IP 首屏渲染入口的四件套防御（静态断言）。

    空白首屏的两条根因：
      1. ``boot()`` 探活失败直接 ``return``，首屏工作流渲染没被触发（修复见 T17b）；
      2. 首屏渲染入口本身缺防御 → 任一 ``#pi-*`` 节点缺失即 throw，异常冒泡后被
         全局 error/unhandledrejection 兜底接住，页面只剩一条错误条 = 空白首屏。

    本类只锁「入口本身」的四件套：piSafeNode 探测 / piEnsureContainer 幂等懒建 /
    外层 try 包裹 / 异常降级骨架空态，外加「首屏渲染不依赖后端在线」。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = APP_JS.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()

    # ── 工具：按函数名截取函数体（按大括号配平，允许嵌套）──────────────
    @classmethod
    def _function_body(cls, name: str) -> str:
        """取出 ``function <name>(...) { ... }`` 的函数体；找不到直接 fail。"""
        pattern = re.compile(rf"^(?:async\s+)?function\s+{re.escape(name)}\s*\(", re.M)
        match = pattern.search(cls.text)
        if not match:
            raise AssertionError(f"app.js 里找不到函数 {name}()")
        start = cls.text.index("{", match.end())
        depth = 0
        for idx in range(start, len(cls.text)):
            ch = cls.text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return cls.text[start:idx + 1]
        raise AssertionError(f"函数 {name}() 的大括号没有配平")

    # ── ① piSafeNode 探测关键节点 ────────────────────────────────────────
    def test_first_screen_entry_exists(self) -> None:
        """首屏渲染入口 piBootFirstScreen() 必须存在（且被 boot() 调用）。"""
        self.assertIn("function piBootFirstScreen()", self.text)
        boot_body = self._function_body("boot")
        self.assertIn("piBootFirstScreen()", boot_body)

    def test_first_screen_probes_nodes_with_piSafeNode(self) -> None:
        """四件套①：首屏入口必须用 piSafeNode 探测 #pi-* 关键节点。"""
        body = self._function_body("piEnsureFirstScreenNodes")
        self.assertIn("piSafeNode(", body)
        # 关键节点 id 清单必须包含步骤条 / 分镜区 / 渲染区。
        for node_id in ("pi-steps", "pi-scenes", "pi-progress-stages", "pi-result"):
            self.assertIn(
                f"'{node_id}'", self.text,
                msg=f"首屏关键节点清单里缺少 #{node_id}",
            )
        self.assertIn("PI_FIRST_SCREEN_NODE_IDS", self.text)

    # ── ② piEnsureContainer 幂等懒建骨架 ────────────────────────────────
    def test_first_screen_lazily_creates_containers(self) -> None:
        """四件套②：缺失节点用 piEnsureContainer 惰性创建（index.html 零改动）。"""
        body = self._function_body("piEnsureFirstScreenNodes")
        self.assertIn("piEnsureContainer(", body,
                      msg="首屏入口必须在节点缺失时惰性创建骨架")

    def test_first_screen_skeleton_is_idempotent(self) -> None:
        """幂等：骨架创建前必须做 childElementCount / 已存在判断，避免堆叠。"""
        body = self._function_body("piEnsureFirstScreenSkeleton")
        self.assertIn("childElementCount", body,
                      msg="骨架空态必须先判断 childElementCount，避免重复堆叠")
        self.assertIn("piSafeNode(PI_FIRST_SCREEN_SKELETON_ID)", body)

    # ── ③ 入口外层 try 包裹 ─────────────────────────────────────────────
    def test_first_screen_entry_wrapped_in_try(self) -> None:
        """四件套③：首屏入口函数外层必须是 try/catch（异常不外泄到 boot）。"""
        body = self._function_body("piBootFirstScreen")
        self.assertIn("try {", body, msg="首屏入口必须整体 try 包裹")
        self.assertIn("} catch (err) {", body, msg="首屏入口必须有 catch 兜底")
        # 异常不得重新抛给 boot / 全局兜底。
        self.assertNotIn("throw err", body)
        self.assertNotIn("throw new", body)

    # ── ④ 异常降级骨架空态 ──────────────────────────────────────────────
    def test_first_screen_degrades_to_skeleton_on_error(self) -> None:
        """四件套④：异常时必须渲染骨架空态（可读中文文案），不能是纯白页。"""
        body = self._function_body("piBootFirstScreen")
        self.assertIn("piWriteFirstScreenSkeletonMessage", body,
                      msg="catch 分支必须写入骨架空态文案")
        self.assertIn("degraded: true", body,
                      msg="降级结果必须显式标记 degraded: true")
        # 空态文案必须是非空中文提示（不能是空串占位）。
        self.assertIn("PI_FIRST_SCREEN_SKELETON_TEXT", self.text)
        self.assertRegex(
            self.text,
            r"PI_FIRST_SCREEN_SKELETON_TEXT\s*=\s*\n?\s*'[^']*[\u4e00-\u9fff][^']*';",
            msg="骨架空态文案必须是可读中文提示",
        )

    def test_degraded_skeleton_renders_both_states(self) -> None:
        """骨架空态写入函数必须自带 try（兜底渲染自身绝不能再抛）。"""
        body = self._function_body("piWriteFirstScreenSkeletonMessage")
        self.assertIn("try {", body)
        self.assertIn("box.textContent", body)

    # ── 首屏渲染不依赖后端在线 ──────────────────────────────────────────
    def test_first_screen_render_precedes_health_probe(self) -> None:
        """首屏骨架必须在探活（``apiProbeHealth``）之前同步渲染。

        探活失败会 ``return`` 掉后面所有首屏加载器 —— 首屏骨架若排在探活之后，
        「后端未启动」时 Project IP 首屏就是纯白页。
        """
        boot_body = self._function_body("boot")
        idx_first_screen = boot_body.find("piBootFirstScreen()")
        idx_probe = boot_body.find("apiProbeHealth()")
        self.assertNotEqual(idx_first_screen, -1)
        self.assertNotEqual(idx_probe, -1)
        self.assertLess(
            idx_first_screen, idx_probe,
            msg="piBootFirstScreen() 必须在 apiProbeHealth() 之前调用（不依赖后端在线）",
        )

    def test_first_screen_is_sync_not_await(self) -> None:
        """首屏渲染入口是同步函数 —— 不能被 await/网络请求阻塞。"""
        self.assertNotIn("async function piBootFirstScreen()", self.text)
        body = self._function_body("piBootFirstScreenInner")
        self.assertNotIn("await ", body,
                         msg="首屏渲染不得 await 任何网络调用")

    # ── 全局兜底不得掩盖首屏渲染失败 ─────────────────────────────────────
    def test_fatal_fallback_not_used_as_first_screen_patch(self) -> None:
        """首屏入口不得借 renderFatalError 兜底把失败糊过去。

        失败要就地降级成骨架空态（对用户可见、可重试），而不是只留一条错误条。
        """
        body = self._function_body("piBootFirstScreen")
        self.assertNotIn("renderFatalError", body)


_FIRSTSCREEN_PROBE_JS = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync(process.env.APP_JS_PATH, 'utf8');

function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(), id: '', className: '', textContent: '',
    innerHTML: '', value: '', hidden: false, disabled: false, checked: false, type: '',
    style: {}, dataset: {}, files: null, parentElement: null, children: [], isConnected: true,
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {},
    appendChild(c) { this.children.push(c); if (c) c.parentElement = this; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() {}, insertBefore(c) { this.children.unshift(c); if (c) c.parentElement = this; return c; },
    addEventListener() {}, removeEventListener() {}, dispatchEvent() { return true; },
    querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; },
    focus() {}, click() {}, contains() { return false; },
    get firstChild() { return this.children[0] || null; },
    get childElementCount() { return this.children.length; },
    getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: 0 }; },
    scrollIntoView() {},
  };
  return el;
}

// 模拟 index.html 的 #pi-* 节点被裁剪/改名的情形：这些 id 一律 getElementById → null。
const MISSING = new Set((process.env.MISSING_IDS || '').split(',').filter(Boolean));
const els = new Map();
const createdIds = [];
const documentStub = {
  readyState: 'complete', head: makeEl('head'), body: makeEl('body'), documentElement: makeEl('html'),
  getElementById(id) {
    if (!id) return null;
    // 惰性创建（piEnsureContainer）现场造出来的节点已登记进 els → 优先返回，
    // 这正是本测试要断言的修复行为（「原先缺失，现在被补回来了」）。
    // index.html 里本来就不存在的 id（MISSING）在未被创建前一律返回 null。
    if (els.has(id)) return els.get(id);
    if (MISSING.has(id)) return null;
    const el = makeEl('div');
    el.id = id;
    els.set(id, el);
    return el;
  },
  createElement(tag) {
    const e = makeEl(tag);
    createdIds.push(e);
    // 惰性创建的节点 id 在赋值后才会写回，用 defineProperty 钩住：写入即登记到
    // els map，这样 node-by-id 查询能看到 piEnsureContainer 现场造出来的节点。
    let _id = '';
    Object.defineProperty(e, 'id', {
      get() { return _id; },
      set(v) { _id = v; if (v) els.set(v, e); },
      enumerable: true,
      configurable: true,
    });
    return e;
  },
  createTextNode: (t) => ({ nodeValue: t }),
  querySelector() { return null; }, querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
documentStub.documentElement.appendChild(documentStub.body);

const warns = [];
const consoleProxy = {
  log() {},
  warn: (...a) => warns.push(String(a.join(' '))),
  error: (...a) => warns.push(String(a.join(' '))),
};

const sandbox = {
  console: consoleProxy, document: documentStub,
  navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
  location: { href: 'http://127.0.0.1:8888/', origin: 'http://127.0.0.1:8888', search: '', pathname: '/', hash: '' },
  // 恢复 project-ip 模式（localStorage 里的 Studio 模式）
  localStorage: { getItem: (k) => (k === 'studio-mode' ? 'project-ip' : null), setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  // 后端不可用（探活必失败）—— 首屏骨架仍必须可见。
  fetch: () => Promise.reject(new Error('ECONNREFUSED')),
  setTimeout: () => 0, clearTimeout: () => {}, setInterval: () => 0, clearInterval: () => {},
  requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
  addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  alert() {}, confirm: () => true, prompt: () => '',
  Headers: class {}, FormData: class {}, Event: class {}, CustomEvent: class {}, ErrorEvent: class {},
};
sandbox.window = sandbox; sandbox.self = sandbox; sandbox.globalThis = sandbox;
vm.createContext(sandbox);

const out = { errors: [], rejections: [], createdPiIds: [], skeleton: null, steps: null, warnings: [] };
process.on('unhandledRejection', (r) => out.rejections.push(String((r && r.message) || r)));

try {
  vm.runInContext(code, sandbox, { filename: 'app.js' });
} catch (err) {
  out.errors.push(String((err && err.message) || err));
}

let ticks = 0;
const timer = setInterval(() => {
  ticks += 1;
  if (ticks < 8) return;
  clearInterval(timer);
  out.createdPiIds = createdIds.filter((e) => e.id && /^(pi-|view-project-ip)/.test(e.id)).map((e) => e.id);
  const skel = els.get('pi-firstscreen-skeleton');
  out.skeleton = skel ? { found: true, text: String(skel.textContent || '') } : { found: false, text: '' };
  const steps = els.get('pi-steps');
  out.steps = steps ? { found: true, childElementCount: steps.childElementCount } : { found: false };
  out.warnings = warns.slice(0, 10);
  console.log(JSON.stringify(out));
  process.exit(0);
}, 10);
"""


class ProjectIpFirstScreenBehaviourTest(unittest.TestCase):
    """T17a 行为回归：后端不可用 + #pi-* 节点缺失时，首屏骨架仍然渲染出来。

    用 Node 在最小 DOM stub 下真实执行整份 app.js：
    * fetch 一律 reject（模拟后端未启动，探活必失败）；
    * ``pi-steps`` / ``pi-scenes`` / ``pi-progress-stages`` / ``pi-result``
      的 ``getElementById`` 一律返回 null（模拟 index.html 节点被裁剪/改名）；
    * localStorage 里 studio-mode = ``project-ip``。

    断言：无未处理拒绝、关键容器被惰性创建、步骤胶囊有内容（不是空白首屏）。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.node = _node_path()
        if not cls.node:
            raise unittest.SkipTest("未找到 node，跳过 Project IP 首屏行为回归（需 Node 24）")
        cls.result = cls._run()

    @classmethod
    def _run(cls) -> dict:
        missing = ["pi-steps", "pi-scenes", "pi-scenes-empty", "pi-progress-stages", "pi-result"]
        env = dict(
            os.environ,
            APP_JS_PATH=str(APP_JS),
            MISSING_IDS=",".join(missing),
        )
        proc = subprocess.run(
            [cls.node, "-e", _FIRSTSCREEN_PROBE_JS],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        if proc.returncode != 0:
            raise AssertionError(
                "node 执行 app.js 首屏探针失败：\n"
                f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
            )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:  # pragma: no cover
            raise AssertionError(f"首屏探针无输出；stderr: {proc.stderr}")
        return json.loads(lines[-1])

    def test_no_top_level_error_when_pi_nodes_missing(self) -> None:
        """#pi-* 节点缺失时顶层求值仍不得抛错。"""
        self.assertEqual(
            self.result.get("errors"), [],
            msg=f"节点缺失导致 app.js 抛错：{self.result.get('errors')}",
        )

    def test_no_unhandled_rejection_when_backend_down(self) -> None:
        """后端不可用（fetch reject）时不得留下未处理拒绝。"""
        self.assertEqual(
            self.result.get("rejections"), [],
            msg=f"探活失败链路抛出了未处理拒绝：{self.result.get('rejections')}",
        )

    def test_missing_containers_are_lazily_created(self) -> None:
        """缺失的 #pi-* 关键容器必须被 piEnsureContainer 现场造出来。"""
        created = self.result.get("createdPiIds") or []
        for node_id in ("pi-steps", "pi-scenes", "pi-progress-stages", "pi-result"):
            self.assertIn(
                node_id, created,
                msg=f"缺失的 #{node_id} 没有被惰性创建；实际创建：{created}",
            )

    def test_first_screen_has_skeleton_content(self) -> None:
        """首屏必须可见三步骨架 —— 步骤胶囊有内容（不是空白页）。"""
        steps = self.result.get("steps") or {}
        self.assertTrue(steps.get("found"), msg="首屏缺少 #pi-steps 步骤胶囊容器")
        self.assertGreater(
            steps.get("childElementCount", 0), 0,
            msg="步骤胶囊容器是空的 —— 首屏仍是空白，骨架没有渲染出来",
        )

    def test_sources_contain_degraded_skeleton_message(self) -> None:
        """若走了降级分支，骨架空态文案必须是可读中文（非空串）。"""
        skeleton = self.result.get("skeleton") or {}
        if skeleton.get("found"):  # 走了降级分支
            text = (skeleton.get("text") or "").strip()
            self.assertTrue(text, msg="降级骨架存在但文案为空 —— 用户仍看到空白")
            self.assertRegex(text, r"[\u4e00-\u9fff]", msg="降级骨架文案必须是中文提示")


_DEGRADED_SKELETON_PROBE_JS = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync(process.env.APP_JS_PATH, 'utf8');

function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(), id: '', className: '', textContent: '',
    innerHTML: '', value: '', hidden: false, disabled: false, checked: false, type: '',
    style: {}, dataset: {}, files: null, parentElement: null, children: [], isConnected: true,
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {},
    appendChild(c) { this.children.push(c); if (c) c.parentElement = this; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() {},
    insertBefore(c, ref) {
      const i = this.children.indexOf(ref);
      if (i >= 0) this.children.splice(i, 0, c); else this.children.unshift(c);
      if (c) c.parentElement = this;
      return c;
    },
    addEventListener() {}, removeEventListener() {}, dispatchEvent() { return true; },
    querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; },
    focus() {}, click() {}, contains() { return false; },
    get firstChild() { return this.children[0] || null; },
    get childElementCount() { return this.children.length; },
    getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: 0 }; },
    scrollIntoView() {},
  };
  return el;
}

// 关键：模拟真实 index.html —— #view-project-ip 里本来就挂着 #pi-steps 子节点。
const els = new Map();
const view = makeEl('section'); view.id = 'view-project-ip';
const steps = makeEl('div'); steps.id = 'pi-steps';
view.appendChild(steps);
els.set('view-project-ip', view);
els.set('pi-steps', steps);

const documentStub = {
  readyState: 'complete', head: makeEl('head'), body: makeEl('body'), documentElement: makeEl('html'),
  getElementById(id) {
    if (!id) return null;
    if (els.has(id)) return els.get(id);
    const el = makeEl('div');
    el.id = id;
    els.set(id, el);
    return el;
  },
  createElement(tag) {
    const e = makeEl(tag);
    let _id = '';
    Object.defineProperty(e, 'id', {
      get() { return _id; },
      set(v) { _id = v; if (v) els.set(v, e); },
      enumerable: true, configurable: true,
    });
    return e;
  },
  createTextNode: (t) => ({ nodeValue: t }),
  querySelector() { return null; }, querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
documentStub.documentElement.appendChild(documentStub.body);

const warns = [];
const consoleProxy = {
  log() {},
  warn: (...a) => warns.push(String(a.join(' '))),
  error: (...a) => warns.push(String(a.join(' '))),
};

const sandbox = {
  console: consoleProxy, document: documentStub,
  navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
  location: { href: 'http://127.0.0.1:8888/', origin: 'http://127.0.0.1:8888', search: '', pathname: '/', hash: '' },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  fetch: () => Promise.reject(new Error('ECONNREFUSED')),
  setTimeout: () => 0, clearTimeout: () => {}, setInterval: () => 0, clearInterval: () => {},
  requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
  addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  alert() {}, confirm: () => true, prompt: () => '',
  Headers: class {}, FormData: class {}, Event: class {}, CustomEvent: class {}, ErrorEvent: class {},
};
sandbox.window = sandbox; sandbox.self = sandbox; sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(code, sandbox, { filename: 'app.js' });

const out = { errors: [], res: null, skeleton: { found: false, text: '', inView: false }, viewChildren: [] };
try {
  // 视图里已有 #pi-steps 子节点（childElementCount > 0）时强制走降级分支：
  // 让内部渲染体抛错 → piBootFirstScreen 的 catch 必须把骨架空态写进视图。
  out.res = vm.runInContext(`
    piBootFirstScreen._rendered = false;
    piBootFirstScreen._renderError = '';
    piBootFirstScreenInner = function () { throw new Error('模拟首屏渲染失败'); };
    JSON.stringify(piBootFirstScreen());
  `, sandbox);
} catch (err) {
  out.errors.push(String((err && err.message) || err));
}
out.res = JSON.parse(out.res || 'null');
const skel = els.get('pi-firstscreen-skeleton');
if (skel) {
  out.skeleton = {
    found: true,
    text: String(skel.textContent || ''),
    inView: view.children.indexOf(skel) >= 0,
  };
}
out.viewChildren = view.children.length;
out.warnings = warns.slice(0, 5);
console.log(JSON.stringify(out));
"""


class ProjectIpDegradedSkeletonWithChildrenTest(unittest.TestCase):
    """T17a 打回项回归：#view-project-ip 已有子节点时，降级路径仍必须写入骨架空态文案。

    打回缺陷：``piEnsureFirstScreenSkeleton()`` 见到 ``childElementCount > 0`` 就
    ``return null``，而真实 index.html 的 ``#view-project-ip`` 本来就含 ``#pi-steps``
    等节点 —— 于是降级文案永远写不进视图，页面仍是空白。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.node = _node_path()
        if not cls.node:
            raise unittest.SkipTest("未找到 node，跳过降级骨架回归（需 Node 24）")
        env = dict(os.environ, APP_JS_PATH=str(APP_JS))
        proc = subprocess.run(
            [cls.node, "-e", _DEGRADED_SKELETON_PROBE_JS],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
        if proc.returncode != 0:
            raise AssertionError(
                "node 执行降级骨架探针失败：\n"
                f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
            )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:  # pragma: no cover
            raise AssertionError(f"降级骨架探针无输出；stderr: {proc.stderr}")
        cls.result = json.loads(lines[-1])

    def test_degraded_branch_is_taken(self) -> None:
        """渲染体抛错时必须进入降级分支（ok:false / degraded:true）。"""
        res = self.result.get("res") or {}
        self.assertFalse(res.get("ok"), msg=f"未进入降级分支：{res}")
        self.assertTrue(res.get("degraded"), msg=f"降级标记缺失：{res}")

    def test_skeleton_rendered_inside_view_when_view_has_children(self) -> None:
        """视图已有子节点时，骨架空态必须仍然出现在视图内。"""
        skeleton = self.result.get("skeleton") or {}
        self.assertTrue(
            skeleton.get("found"),
            msg="视图已有子节点时骨架空态没被创建 —— 降级提示缺失，页面仍空白",
        )
        self.assertTrue(
            skeleton.get("inView"),
            msg="骨架空态存在但没挂进 #view-project-ip —— 用户看不到降级提示",
        )

    def test_degraded_skeleton_message_is_readable_chinese(self) -> None:
        """降级骨架文案必须是可读中文（非空串）。"""
        text = (self.result.get("skeleton") or {}).get("text", "").strip()
        self.assertTrue(text, msg="降级骨架文案为空 —— 用户仍看到空白")
        self.assertRegex(text, r"[\u4e00-\u9fff]", msg="降级骨架文案必须是中文提示")

class ProjectIpColdStyleScopeTest(unittest.TestCase):
    """T18a-1：styles.css 里 pi-* 冷调样式的作用域隔离（静态断言）。

    Project IP 视图用的是「深空曜石冷调」体系，VibeMotion 用的是黑金暖调体系。
    两套 token 同名（``--accent`` / ``--border`` / ``--fg`` ...），如果冷调
    ``pi-*`` 规则是游离（没有作用域前缀）的，切到 VibeMotion 后这些规则仍然
    命中——表现为「切模式后冷调残留 / 黑金被污染」。

    本类锁定四条：
      1. 所有 pi-* 选择器子句都必须落在 ``[data-studio-mode="project-ip"]`` 作用域内；
      2. VibeMotion 黑金 token（:root 里的 ``--gold: #e3b35a``）未被收窄/覆盖；
      3. 不存在「全局通配 / 裸元素」选择器去命中 project-ip 节点；
      4. 响应式 ``@media`` 里的 pi-* 选择器同样带作用域（否则小屏会反向泄漏）。
    """

    SCOPE = 'data-studio-mode="project-ip"'

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = STYLES_CSS.read_text(encoding="utf-8")
        cls.lines = cls.text.splitlines()

    # ── 工具：按大括号配平切出顶层规则块（含 @media 内嵌）─────────────
    @classmethod
    def _blocks(cls):
        """返回 [(selector_text, start_line)]；嵌套块会被剥离到最外层。"""
        out = []
        depth = 0
        selbuf = ""
        line = 1
        for idx, ch in enumerate(cls.text):
            if ch == "\n":
                line += 1
            elif ch == "{":
                if depth == 0:
                    out.append((selbuf, line))
                    selbuf = ""
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    selbuf = ""
            elif depth == 0:
                selbuf += ch
        return out

    @staticmethod
    def _clean(selector: str) -> str:
        return re.sub(r"/\*.*?\*/", "", selector, flags=re.S).strip()

    def _unscoped_pi_clauses(self):
        """返回所有「含 pi- 但没有作用域前缀」的选择器子句。"""
        offenders = []
        for sel, start_line in self._blocks():
            cleaned = self._clean(sel)
            if not cleaned or cleaned.startswith("@"):
                continue
            for part in cleaned.split(","):
                clause = part.strip()
                if "pi-" in clause and self.SCOPE not in clause:
                    offenders.append((start_line, clause))
        return offenders

    # ── ① 无游离的 pi-* 规则 ────────────────────────────────────────────
    def test_no_unscoped_pi_selectors(self) -> None:
        """styles.css 里不允许存在无作用域前缀的 pi-* 规则。"""
        offenders = self._unscoped_pi_clauses()
        self.assertEqual(
            offenders, [],
            msg=(
                "发现游离（无 data-studio-mode=\"project-ip\" 作用域）的 pi-* 规则，"
                "切回 VibeMotion 后会冷调残留：\n"
                + "\n".join(f"  line {ln}: {cl}..." for ln, cl in offenders[:20])
            ),
        )

    def test_project_ip_scope_selector_exists(self) -> None:
        """project-ip 作用域选择器必须真实存在（不能靠删除规则凑隔离）。"""
        self.assertIn(
            '[data-studio-mode="project-ip"]', self.text,
            msg="styles.css 缺少 [data-studio-mode=\"project-ip\"] 作用域块",
        )
        self.assertGreaterEqual(
            self.text.count('body[data-studio-mode="project-ip"]'), 50,
            msg="带 body 前缀的 project-ip 作用域规则数量异常偏少 —— 可能被删改",
        )

    def test_media_query_pi_selectors_are_scoped(self) -> None:
        """@media 内的 pi-* 选择器同样必须带作用域（防小屏反向泄漏）。"""
        inside_media = []
        depth = 0
        selbuf = ""
        for ch in self.text:
            if ch == "{":
                if depth == 0:
                    selbuf = ""
                depth += 1
            elif ch == "}":
                depth -= 1
            elif depth == 0:
                selbuf += ch
        with_media = re.findall(r"@media[^{]*\{(.*?)\n\}", self.text, flags=re.S)
        self.assertTrue(with_media, msg="styles.css 里没有 @media 块 —— 结构被改动")
        for block in with_media:
            for sel_line in re.findall(r"^\s*(.+?)\s*\{", block, flags=re.M):
                if "pi-" in sel_line and self.SCOPE not in sel_line:
                    inside_media.append(sel_line.strip())
        self.assertEqual(
            inside_media, [],
            msg=f"@media 内存在不带作用域的 pi-* 选择器：{inside_media[:10]}",
        )

    # ── ② VibeMotion 黑金主题不被污染 ───────────────────────────────────
    def test_vibemotion_gold_tokens_not_overridden_globally(self) -> None:
        """:root 里的黑金 token 必须仍是默认（并未被冷调值全局替换）。"""
        self.assertIn("--gold: #e3b35a;", self.text, msg="VibeMotion 黑金 --gold 被改掉了")
        self.assertIn("--bg: #080a0f;", self.text, msg="VibeMotion 黑金 --bg 被改掉了")
        # 冷调值必须只出现在作用域块里，不能出现在 :root 默认块。
        root_block = self.text.split(":root {", 1)[1].split("}", 1)[0]
        self.assertNotIn("#5E6AD2", root_block, msg=":root 默认块被塞进了冷调 accent")
        self.assertNotIn("#0B0D12", root_block, msg=":root 默认块被塞进了冷调 bg")

    def test_no_wildcard_selector_hits_project_ip_nodes(self) -> None:
        """不存在「全局通配 / 裸元素」选择器去命中 project-ip 节点（无全局覆盖）。"""
        offenders = []
        for sel, start_line in self._blocks():
            cleaned = self._clean(sel)
            if not cleaned or cleaned.startswith("@"):
                continue
            for part in cleaned.split(","):
                clause = part.strip().rstrip("{").strip()
                if clause in {"*", "body", "html, body", "body *"}:
                    offenders.append((start_line, clause))
        # 允许 * {} / body {} 存在（基础重置），但必须不含冷调 token 覆盖。
        for start_line, clause in offenders:
            block = self._block_body_at(start_line)
            self.assertNotIn(
                "--accent: #5E6AD2", block,
                msg=f"全局通配选择器 {clause!r} 里塞了冷调 token（line {start_line}）",
            )

    def _block_body_at(self, target_line: int) -> str:
        """按起始行号取回该规则块的 body 文本。"""
        depth = 0
        line = 1
        started = False
        buf = []
        for ch in self.text:
            if ch == "\n":
                line += 1
            if ch == "{":
                if depth == 0 and line == target_line:
                    started = True
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0 and started:
                    return "".join(buf)
            elif started and depth == 1:
                buf.append(ch)
        return ""

    # ── ③ 切回 vibemotion 后冷调不残留（结构保证）─────────────────────
    def test_cold_tokens_only_declared_under_scope(self) -> None:
        """冷调 token（--accent: #5E6AD2 等）只能声明在 project-ip 作用域块里。"""
        cold_markers = ("#5E6AD2", "#0B0D12", "#7C87E8", "#63B3ED")
        depth = 0
        line = 1
        cur_sel = ""
        selbuf = ""
        violations = []
        for ch in self.text:
            if ch == "\n":
                line += 1
            if ch == "{":
                if depth == 0:
                    cur_sel = self._clean(selbuf)
                    selbuf = ""
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    selbuf = ""
            elif depth == 0:
                selbuf += ch
        # 逐块扫描：任何含冷调色值的块，其选择器必须全部带 project-ip 作用域。
        for sel, start_line in self._blocks():
            cleaned = self._clean(sel)
            if not cleaned or cleaned.startswith("@"):
                continue
            body = self._block_body_at(start_line)
            if not any(marker in body for marker in cold_markers):
                continue
            for part in cleaned.split(","):
                clause = part.strip()
                if self.SCOPE not in clause:
                    violations.append((start_line, clause))
        self.assertEqual(
            violations, [],
            msg=(
                "冷调 token 声明出现在无作用域的选择器里 —— 切回 vibemotion 后会残留：\n"
                + "\n".join(f"  line {ln}: {cl}..." for ln, cl in violations[:20])
            ),
        )

    def test_pi_modal_backdrop_token_scope(self) -> None:
        """#ip-profile-modal 挂在 body 下（不在 #view-project-ip 内），
        它的冷调 token 声明必须挂 body[data-studio-mode] 作用域。"""
        self.assertRegex(
            self.text,
            r'body\[data-studio-mode="project-ip"\]\s+\.pi-modal-backdrop',
            msg=".pi-modal-backdrop 的冷调 token 声明缺少 body[data-studio-mode] 作用域",
        )



# ── T18a-2：模式切换真实生效（data-studio-mode + 互斥视图 + 骨架惰性补齐）──────
#
# 症状：点顶栏「Project IP 发布」后主题文字变了但视图没换 —— 三步流与 VibeMotion
# 主视图同时可见 / 都不见；根节点也没写 data-studio-mode，styles.css 的冷调 token
# 作用域（[data-studio-mode="project-ip"]）不生效。
#
# 修复：switchStudioMode → piSwitchStudioModeInner 写 html/body/#appShell 三处
# 属性，并统一走 piApplyWorkflowVisibility() 做互斥显隐（display + active 双写），
# 三步骨架缺失时 piEnsureSkeletonIdempotent() 用 childElementCount 幂等懒建。
# 本类用最小 DOM stub 真实执行 app.js 后断言 DOM/属性行为。

_MODE_SWITCH_PROBE_JS = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync(process.env.APP_JS_PATH, 'utf8');

// 可观测的最小 DOM：classList 只用 stub 级的 contains/toggle 第二参数不生效
// （模拟真实 DOMTokenList 缺失时的降级路径），但 className 可读可写。
function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(),
    id: '',
    className: '',
    textContent: '',
    innerHTML: '',
    value: '',
    hidden: false,
    disabled: false,
    checked: false,
    type: '',
    style: {},
    dataset: {},
    files: null,
    parentElement: null,
    children: [],
    isConnected: true,
    classList: {
      // 故意不实现 toggle(token, force)：走 app.js 的降级路径
      add() {},
      remove() {},
      toggle() {},
      contains() { return false; },
    },
    setAttribute() {},
    getAttribute() { return null; },
    removeAttribute() {},
    appendChild(c) { this.children.push(c); if (c) c.parentElement = this; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() {},
    insertBefore(c) { this.children.unshift(c); if (c) c.parentElement = this; return c; },
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() { return true; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    closest() { return null; },
    focus() {},
    click() {},
    contains() { return false; },
    get firstChild() { return this.children[0] || null; },
    get childElementCount() { return this.children.length; },
    getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: 0 }; },
    scrollIntoView() {},
  };
  return el;
}

const els = new Map();
const createdIds = [];
const documentStub = {
  readyState: 'complete',
  head: makeEl('head'),
  body: makeEl('body'),
  documentElement: makeEl('html'),
  getElementById(id) {
    if (!id) return null;
    if (!els.has(id)) {
      const el = makeEl('div');
      el.id = id;
      els.set(id, el);
    }
    return els.get(id);
  },
  createElement(tag) {
    const e = makeEl(tag);
    createdIds.push(e);
    let _id = '';
    Object.defineProperty(e, 'id', {
      get() { return _id; },
      set(v) { _id = v; if (v) els.set(v, e); },
      enumerable: true,
      configurable: true,
    });
    return e;
  },
  createTextNode: (t) => ({ nodeValue: t }),
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
  removeEventListener() {},
};
documentStub.documentElement.appendChild(documentStub.body);

const sandbox = {
  console: { log() {}, warn() {}, error() {} },
  document: documentStub,
  navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
  location: { href: 'http://127.0.0.1:8888/', origin: 'http://127.0.0.1:8888', search: '', pathname: '/', hash: '' },
  localStorage: { getItem: (k) => (k === 'studio-mode' ? process.env.START_MODE || '' : null), setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  fetch: () => Promise.reject(new Error('ECONNREFUSED')),
  setTimeout: () => 0, clearTimeout: () => {}, setInterval: () => 0, clearInterval: () => {},
  requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
  addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  alert() {}, confirm: () => true, prompt: () => '',
  Headers: class {}, FormData: class {}, Event: class {}, CustomEvent: class {}, ErrorEvent: class {},
};
sandbox.window = sandbox; sandbox.self = sandbox; sandbox.globalThis = sandbox;
vm.createContext(sandbox);

const out = { errors: [], rejections: [], snapshots: {}, createdPiIds: [], skeletonCounts: {} };
process.on('unhandledRejection', (r) => out.rejections.push(String((r && r.message) || r)));

try {
  vm.runInContext(code, sandbox, { filename: 'app.js' });
} catch (err) {
  out.errors.push(String((err && err.message) || err));
}

// VibeMotion 主视图节点（对应 index.html 的 .view 区块）——直接注入 stub，
// 但 document.querySelectorAll 在 app.js 里被用于 .view 收集，因此这里给它一个
// 最小实现（只响应 '.view'）。
const vibemotionIds = ['view-gallery', 'view-creator', 'view-extractor', 'view-skills', 'view-workspace', 'view-history'];
const vibemotionViews = vibemotionIds.map((id) => {
  const el = makeEl('section');
  el.id = id;
  el.className = 'view';
  els.set(id, el);
  return el;
});
const piViewNode = documentStub.getElementById('view-project-ip');
// 顶栏模式按钮 + 导航 tab：availability 回归 —— 非当前按钮的 inline style.display
// 一旦被写死为 'none' 就无恢复路径，用户点不到（模式切换变单行道 / 导航 tab 消失）。
const modeButtons = ['vibemotion', 'project-ip'].map((m) => {
  const btn = makeEl('button');
  btn.className = 'studio-mode-btn' + (m === 'vibemotion' ? ' active' : '');
  btn.dataset.mode = m;
  return btn;
});
const navTabs = ['gallery', 'creator', 'extractor', 'skills', 'workspace', 'history'].map((v) => {
  const btn = makeEl('button');
  btn.className = 'nav-tab' + (v === 'gallery' ? ' active' : '');
  btn.dataset.view = v;
  return btn;
});
documentStub.querySelectorAll = (sel) => {
  if (String(sel).indexOf('.view') === 0) {
    const all = vibemotionViews.slice();
    if (piViewNode) all.push(piViewNode);
    return all;
  }
  if (String(sel) === '.studio-mode-btn') return modeButtons.slice();
  if (String(sel) === '.nav-tab') return navTabs.slice();
  return [];
};
function hiddenByInline(node) {
  return Boolean(node && node.style && node.style.display === 'none');
}
documentStub.querySelector = (sel) => (documentStub.querySelectorAll(sel) || [])[0] || null;

function visible(node) {
  if (!node) return false;
  if (node.hidden) return false;
  const disp = node.style && node.style.display;
  if (disp === 'none') return false;
  const cls = String(node.className || '');
  return cls.split(/\s+/).includes('active') || disp === 'block';
}

function snapshot(name) {
  const piNode = documentStub.getElementById('view-project-ip');
  const modeBtnHidden = modeButtons.filter(hiddenByInline).map((b) => b.dataset.mode);
  const navTabHidden = navTabs.filter(hiddenByInline).map((b) => b.dataset.view);
  const vmVisible = vibemotionViews.filter(visible).map((n) => n.id);
  out.snapshots[name] = {
    documentElementMode: documentStub.documentElement.dataset.studioMode || '',
    bodyMode: documentStub.body.dataset.studioMode || '',
    piViewDisplay: piNode ? (piNode.style && piNode.style.display) || '' : '',
    piViewHidden: piNode ? Boolean(piNode.hidden) : true,
    piViewVisible: visible(piNode),
    piViewActiveClass: piNode ? String(piNode.className || '').split(/\s+/).includes('active') : false,
    vibemotionVisible: vmVisible,
    bothVisible: Boolean(visible(piNode) && vmVisible.length > 0),
    piStepsPresent: Boolean(documentStub.getElementById('pi-steps')),
    piStepImportPresent: Boolean(documentStub.getElementById('pi-step-import')),
    piStepScenesPresent: Boolean(documentStub.getElementById('pi-step-scenes')),
    piStepRenderPresent: Boolean(documentStub.getElementById('pi-step-render')),
    // 修复点 (1)：切到 project-ip 后 VibeMotion 模式按钮必须仍可点（不得 inline display:none）
    modeBtnHiddenByInline: modeBtnHidden,
    modeBtnVibemotionHidden: modeBtnHidden.indexOf('vibemotion') !== -1,
    modeBtnVibemotionActive: String(modeButtons[0].className || '').split(/\s+/).includes('active'),
    // 修复点 (2)：project-ip 下点导航 tab 不得把其余 tab inline display:none
    navTabHiddenByInline: navTabHidden,
  };
}

let ticks = 0;
const timer = setInterval(() => {
  ticks += 1;
  if (ticks < 6) return;
  clearInterval(timer);
  try {
    if (typeof sandbox.switchStudioMode === 'function') {
      sandbox.switchStudioMode('project-ip');
      snapshot('projectIp');
      sandbox.switchStudioMode('project-ip'); // 幂等：重复切换不得堆叠骨架
      snapshot('projectIpAgain');
      sandbox.switchStudioMode('vibemotion');
      snapshot('vibemotion');
      sandbox.switchStudioMode('project-ip');
      // 修复点 (2)：project-ip 下点导航 tab，其余 tab 不得被 inline display:none 写死
      if (typeof sandbox.piRequestViewSwitch === 'function') {
        sandbox.piRequestViewSwitch('creator');
      }
      snapshot('projectIpAfterNavClick');
      sandbox.switchStudioMode('vibemotion');
      // 切回后导航 tab 仍全部可点（无残留 inline display:none）
      snapshot('vibemotionAfterNavClick');
    }
  } catch (err) {
    out.errors.push('switch:' + String((err && err.message) || err));
  }
  out.createdPiIds = createdIds.filter((e) => e.id && /^pi-/.test(e.id)).map((e) => e.id);
  const steps = documentStub.getElementById('pi-steps');
  out.skeletonCounts.piStepsChildren = steps ? steps.childElementCount : -1;
  const view = documentStub.getElementById('view-project-ip');
  out.skeletonCounts.viewChildren = view ? view.childElementCount : -1;
  out.skeletonCounts.piStepsTagName = steps ? steps.tagName : '';
  console.log(JSON.stringify(out));
  process.exit(0);
}, 10);
"""


class ProjectIpStudioModeSwitchGuardTest(unittest.TestCase):
    """T18a-2：静态断言 —— 模式切换必须写 data-studio-mode 且互斥切视图。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = APP_JS.read_text(encoding="utf-8")
        cls.html = (ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")

    @classmethod
    def _function_body(cls, name: str) -> str:
        pattern = re.compile(rf"^(?:async\s+)?function\s+{re.escape(name)}\s*\(", re.M)
        match = pattern.search(cls.text)
        if not match:
            raise AssertionError(f"app.js 里找不到函数 {name}()")
        start = cls.text.index("{", match.end())
        depth = 0
        for idx in range(start, len(cls.text)):
            ch = cls.text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return cls.text[start:idx + 1]
        raise AssertionError(f"函数 {name}() 的大括号没有配平")

    # ── ① 属性写入：html / body / #appShell 三处 ────────────────────────
    def test_switch_writes_studio_mode_on_root_element(self) -> None:
        body = self._function_body("piSwitchStudioModeInner")
        self.assertIn("document.documentElement", body, msg="模式切换必须写根节点 data-studio-mode")
        self.assertIn("dataset.studioMode = next", body)
        self.assertIn("document.body.dataset.studioMode = next", body)

    def test_switch_mode_values_are_whitelisted(self) -> None:
        self.assertIn("PI_MODES = ['vibemotion', 'project-ip']", self.text)
        body = self._function_body("piSwitchStudioModeInner")
        self.assertIn("normalizeStudioMode(mode)", body)

    # ── ② 互斥视图切换 ──────────────────────────────────────────────────
    def test_switch_delegates_to_mutual_exclusion_helper(self) -> None:
        body = self._function_body("piSwitchStudioModeInner")
        self.assertIn("piApplyWorkflowVisibility()", body,
                      msg="切换必须走互斥显隐收口，不得只改属性不换视图")

    def test_mutual_exclusion_helper_hides_and_shows(self) -> None:
        body = self._function_body("piApplyWorkflowVisibility")
        self.assertIn("piSetNodeActive(piView, isProjectIp)", body)
        self.assertIn("piSetNodeActive(v, false)", body,
                      msg="VibeMotion 视图在 project-ip 下必须全部隐藏")
        self.assertIn("piApplyVisibleViews()", body,
                      msg="回到 vibemotion 必须恢复当前 VibeMotion 子视图")
        self.assertIn("try {", body, msg="互斥显隐必须 try 包裹，节点缺失不得打断切换")

    def test_vibemotion_view_list_excludes_pi_view(self) -> None:
        body = self._function_body("piSafeVibemotionViews")
        self.assertIn("'view-project-ip'", body,
                      msg="收集 VibeMotion 视图时必须排除 #view-project-ip 自身")

    def test_set_node_active_toggles_display(self) -> None:
        body = self._function_body("piSetNodeActive")
        self.assertIn("style.display", body,
                      msg="互斥必须同时写内联 display（脱离样式表也成立）")
        self.assertIn("'active'", body)

    # ── ③ 缺骨架时惰性补齐（四件套② + childElementCount 幂等）───────────
    def test_skeleton_lazy_create_is_idempotent(self) -> None:
        body = self._function_body("piEnsureSkeletonIdempotent")
        self.assertIn("piSafeNode(id)", body, msg="四件套①：必须先探测再创建")
        self.assertIn("piEnsureContainer(", body, msg="四件套②：缺失时惰性创建")
        self.assertIn("childElementCount", body, msg="幂等判断必须看 childElementCount")

    def test_skeleton_ids_match_app_js_references(self) -> None:
        body = self._function_body("piApplyWorkflowVisibility")
        self.assertIn("PI_SKELETON_TAGS", body)
        for node_id in ("pi-steps", "pi-step-import", "pi-step-scenes", "pi-step-render",
                        "pi-scenes", "pi-progress-stages", "pi-result"):
            self.assertIn(
                f"'{node_id}':", self.text,
                msg=f"PI_SKELETON_TAGS 里缺少 {node_id}（index.html 的 pi-* 骨架 id 契约）",
            )

    def test_index_html_skeleton_ids_consistent_with_app_js(self) -> None:
        """index.html 的 pi-* 三步流骨架节点 id 必须与 app.js 引用一致。"""
        for node_id in ("view-project-ip", "pi-steps", "pi-step-import", "pi-step-scenes",
                        "pi-step-render", "pi-scenes", "pi-scenes-empty",
                        "pi-progress-stages", "pi-result", "pi-repo-path", "pi-asset-input"):
            self.assertIn(f'id="{node_id}"', self.html,
                          msg=f"index.html 缺少 pi-* 骨架节点 #{node_id}（需在 app.js 侧补齐或对齐 id）")

    # ── ④ project-ip 模式下导航 tab 不得叠加 VibeMotion 视图 ─────────────
    def test_mode_button_toggle_is_class_only(self) -> None:
        """studio-mode-btn 只切类名/aria-selected，绝不写 inline display。"""
        body = self._function_body("piSwitchStudioModeInner")
        self.assertIn("piSetButtonActive(btn, active)", body,
                      msg="模式按钮必须走纯类名版本，不得用 piSetNodeActive 写 inline display")
        self.assertNotIn("piSetNodeActive(btn", body,
                         msg="piSetNodeActive 只服务 .view 容器，不得复用给按钮")

    def test_nav_tab_toggle_is_class_only(self) -> None:
        """nav-tab 只切类名，绝不写 inline display。"""
        body = self._function_body("piRequestViewSwitch")
        self.assertIn("piSetButtonActive(btn,", body,
                      msg="导航 tab 必须走纯类名版本")
        self.assertNotIn("piSetNodeActive(btn", body,
                         msg="piSetNodeActive 只服务 .view 容器，不得复用给导航 tab")

    def test_button_active_helper_never_writes_inline_display(self) -> None:
        """piSetButtonActive 必须是纯类名实现（不含 style.display 写入）。"""
        body = self._function_body("piSetButtonActive")
        self.assertIn("'active'", body)
        self.assertNotIn("style.display", body,
                         msg="按钮内联 display 无恢复路径，绝不允许写入")
        self.assertNotIn("node.style", body,
                         msg="piSetButtonActive 不应触碰 node.style")

    def test_set_node_active_still_for_view_containers(self) -> None:
        """piSetNodeActive（display 双写）必须仍然只作用于 .view 容器。"""
        body = self._function_body("piApplyWorkflowVisibility")
        self.assertIn("piSetNodeActive(piView, isProjectIp)", body)
        self.assertIn("style.display", self._function_body("piSetNodeActive"),
                      msg="视图容器仍需 display 双写（脱离样式表也成立互斥）")
        for name in ("piSwitchStudioModeInner", "piRequestViewSwitch"):
            self.assertNotIn("style.display", self._function_body(name),
                             msg=f"{name} 不得直接写 inline display")

    def test_switch_view_respects_project_ip_mutual_exclusion(self) -> None:
        body = self._function_body("switchView")
        self.assertIn("piRequestViewSwitch(viewName)", body,
                      msg="project-ip 模式下点导航 tab 必须先走互斥守卫")
        self.assertLess(
            body.index("piRequestViewSwitch(viewName)"),
            body.index("classList.add('active')") if "classList.add('active')" in body else len(body),
            msg="互斥守卫必须在给视图加 active 之前",
        )
        guard = self._function_body("piRequestViewSwitch")
        self.assertIn("piState.mode !== 'project-ip'", guard)


class ProjectIpStudioModeSwitchBehaviourTest(unittest.TestCase):
    """T18a-2 行为回归：切换模式后 data-studio-mode 与视图可见性互斥生效。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.node = _node_path()
        if not cls.node:
            raise unittest.SkipTest("未找到 node，跳过 T18a-2 模式切换行为回归（需 Node 24）")
        proc = subprocess.run(
            [cls.node, "-e", _MODE_SWITCH_PROBE_JS],
            cwd=str(ROOT),
            env=dict(os.environ, APP_JS_PATH=str(APP_JS), START_MODE="vibemotion"),
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0:
            raise AssertionError(
                "node 执行 app.js 模式切换探针失败：\n"
                + (proc.stderr or "")[-4000:]
                + (proc.stdout or "")[-2000:]
            )
        cls.result = json.loads((proc.stdout or "{}").strip().splitlines()[-1])

    def _snapshot(self, name: str) -> dict:
        snap = (self.result.get("snapshots") or {}).get(name)
        self.assertTrue(snap, msg=f"探针未产出 {name} 快照：{self.result}")
        return snap

    def test_no_errors_or_unhandled_rejections(self) -> None:
        self.assertEqual(self.result.get("errors"), [], msg="模式切换过程不得抛错")
        self.assertEqual(self.result.get("rejections"), [], msg="模式切换不得产生未处理拒绝")

    def test_project_ip_sets_data_studio_mode_attr(self) -> None:
        snap = self._snapshot("projectIp")
        self.assertEqual(snap["documentElementMode"], "project-ip",
                         msg="切到 Project IP 后根节点 data-studio-mode 必须是 project-ip")
        self.assertEqual(snap["bodyMode"], "project-ip",
                         msg="<body data-studio-mode> 必须同步为 project-ip")

    def test_project_ip_shows_pi_view_and_hides_vibemotion(self) -> None:
        snap = self._snapshot("projectIp")
        self.assertTrue(snap["piViewVisible"], msg="project-ip 下 pi-* 三步流视图必须可见")
        self.assertEqual(snap["vibemotionVisible"], [],
                         msg="project-ip 下 VibeMotion 视图必须全部隐藏（互斥）")
        self.assertFalse(snap["bothVisible"], msg="两模式视图不得同时可见")

    def test_project_ip_has_three_step_skeleton(self) -> None:
        snap = self._snapshot("projectIp")
        for key, node_id in (
            ("piStepsPresent", "pi-steps"),
            ("piStepImportPresent", "pi-step-import"),
            ("piStepScenesPresent", "pi-step-scenes"),
            ("piStepRenderPresent", "pi-step-render"),
        ):
            self.assertTrue(snap[key], msg=f"project-ip 首屏缺少三步骨架节点 #{node_id}")

    def test_back_to_vibemotion_flips_attr_and_visibility(self) -> None:
        snap = self._snapshot("vibemotion")
        self.assertEqual(snap["documentElementMode"], "vibemotion",
                         msg="切回 VibeMotion 后根节点 data-studio-mode 必须是 vibemotion")
        self.assertEqual(snap["bodyMode"], "vibemotion")
        self.assertFalse(snap["piViewVisible"], msg="vibemotion 下 pi-* 视图必须隐藏")
        self.assertTrue(snap["vibemotionVisible"],
                        msg="vibemotion 下至少有一个 VibeMotion 视图可见")
        self.assertFalse(snap["bothVisible"], msg="切回后两模式也不得同时可见")

    # ── 回归：按钮类元素不得被写死 inline display（可用性缺陷）────────────
    def test_mode_switch_keeps_vibemotion_button_clickable(self) -> None:
        """切到 Project IP 后，顶栏 VibeMotion 按钮不得被 inline display:none 锁死。"""
        snap = self._snapshot("projectIp")
        self.assertFalse(
            snap["modeBtnVibemotionHidden"],
            msg="project-ip 下 .studio-mode-btn[vibemotion] 被写了 inline display:none —— "
                "模式切换变单行道，用户无法切回 VibeMotion",
        )
        self.assertEqual(
            snap["modeBtnHiddenByInline"], [],
            msg="任何模式按钮都不应被写死 inline display（可见性交给 styles.css）",
        )

    def test_nav_tabs_keep_inline_display_in_project_ip(self) -> None:
        """project-ip 下点导航 tab，不得把其余 tab 写死 inline display:none。"""
        snap = self._snapshot("projectIpAfterNavClick")
        self.assertEqual(
            snap["navTabHiddenByInline"], [],
            msg="点导航 tab 后其余 .nav-tab 被写死 inline display:none（无恢复路径）",
        )

    def test_nav_tabs_restored_after_back_to_vibemotion(self) -> None:
        """切回 vibemotion 后所有导航 tab 仍可点（无残留 inline display:none）。"""
        snap = self._snapshot("vibemotionAfterNavClick")
        self.assertEqual(
            snap["navTabHiddenByInline"], [],
            msg="切回 vibemotion 后 .nav-tab 残留 inline display:none，导航栏残缺",
        )
        self.assertFalse(
            snap["modeBtnVibemotionHidden"],
            msg="切回 vibemotion 后模式按钮仍被 inline display:none 锁死",
        )

    def test_repeated_switch_is_idempotent(self) -> None:
        first = self._snapshot("projectIp")
        again = self._snapshot("projectIpAgain")
        self.assertEqual(first["piViewDisplay"], again["piViewDisplay"])
        self.assertEqual(self.result.get("skeletonCounts", {}).get("piStepsChildren", -1) >= 0, True,
                         msg="pi-steps 容器必须存在（缺失时幂等懒建）")



# ── T13d2a：IP 档案声纹克隆与试听接线（app.js）────────────────────────────────
#
# 背景：T13d（前端 IP 档案弹窗：CRUD、头像上传、克隆声纹与试听）在流水线里被
# 熔断停机后只拆出了 T13d1a / T13d1b / T13d2b，"克隆声纹与试听"（T13d2a）从未
# 交付。后端 POST /api/ip-profiles/{id}/clone-voice 与 /preview-voice 早在 T10b
# 就已落地，于是前端 #ip-profile-clone-voice / #ip-profile-preview-voice 成了
# 死按钮：声纹克隆不出来 → T13d2b 的提交门禁判「没有克隆成功的声纹」→
# /api/projects/plan 与 /api/projects/render 被全部拦死，整条 Project IP 链路
# 出不了片，且克隆出来的声纹 id 在渲染阶段也丢（plan 不带 voiceId）。
#
# 本组测试用最小 DOM stub 真实执行整份 app.js，断言接线已就位。

_VOICE_WIRING_PROBE_JS = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync(process.env.APP_JS_PATH, 'utf8');

function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(),
    id: '',
    className: '',
    textContent: '',
    innerHTML: '',
    value: '',
    hidden: false,
    disabled: false,
    checked: false,
    type: '',
    style: {},
    dataset: {},
    files: null,
    parentElement: null,
    children: [],
    isConnected: true,
    classList: {
      add(t) { const s = new Set(String(this._owner.className || '').split(/\s+/).filter(Boolean)); s.add(t); this._owner.className = [...s].join(' '); },
      remove(t) { const s = String(this._owner.className || '').split(/\s+/).filter((c) => c && c !== t); this._owner.className = s.join(' '); },
      toggle(t, on) { if (on) this.add(t); else this.remove(t); },
      contains(t) { return String(this._owner.className || '').split(/\s+/).includes(t); },
    },
    setAttribute() {},
    getAttribute() { return null; },
    removeAttribute() {},
    appendChild(c) { this.children.push(c); if (c) c.parentElement = this; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() {},
    insertBefore(c) { this.children.unshift(c); if (c) c.parentElement = this; return c; },
    insertAdjacentElement() {},
    closest() { return null; },
    addEventListener(ev, fn) { (this._listeners = this._listeners || {})[ev] = (this._listeners[ev] || []).concat(fn); },
    removeEventListener() {},
    dispatchEvent() { return true; },
    querySelector() { return null; },
    querySelectorAll() { return []; },
    focus() {},
    click() {},
    contains() { return false; },
    play() { return Promise.resolve(); },
    get firstChild() { return this.children[0] || null; },
    get childElementCount() { return this.children.length; },
    getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: 0 }; },
    scrollIntoView() {},
  };
  el.classList._owner = el;
  return el;
}

const els = new Map();
const documentStub = {
  readyState: 'complete',
  head: makeEl('head'),
  body: makeEl('body'),
  documentElement: makeEl('html'),
  getElementById(id) {
    if (!id) return null;
    if (!els.has(id)) {
      const el = makeEl('div');
      el.id = id;
      els.set(id, el);
    }
    return els.get(id);
  },
  createElement: makeEl,
  createTextNode: (t) => ({ nodeValue: t }),
  querySelector(sel) {
    const m = /^#([A-Za-z0-9_\-]+)$/.exec(String(sel));
    return m ? documentStub.getElementById(m[1]) : null;
  },
  querySelectorAll() { return []; },
  addEventListener() {},
  removeEventListener() {},
};
documentStub.documentElement.appendChild(documentStub.body);

const out = { errors: [], rejections: [], result: null, requests: [] };

const sandbox = {
  console,
  document: documentStub,
  navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
  location: { href: 'http://127.0.0.1:8888/', origin: 'http://127.0.0.1:8888', search: '', pathname: '/', hash: '' },
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  fetch: (url, init) => {
    out.requests.push({ url: String(url), method: (init && init.method) || 'GET' });
    return Promise.resolve({
      ok: true, status: 200,
      json: async () => ({ ok: true, job_id: 'job-voice-1', job: { id: 'job-voice-1' }, profiles: [] }),
      text: async () => '{}',
    });
  },
  setTimeout: () => 0,
  clearTimeout: () => {},
  setInterval: () => 0,
  clearInterval: () => {},
  requestAnimationFrame: () => 0,
  cancelAnimationFrame: () => {},
  addEventListener() {},
  removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  alert() {},
  confirm: () => true,
  prompt: () => '',
  Headers: class {},
  FormData: class { constructor() { this._parts = []; } append(k, v) { this._parts.push([k, v]); } },
  Event: class {},
  CustomEvent: class {},
  ErrorEvent: class {},
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;
vm.createContext(sandbox);

process.on('unhandledRejection', (err) => {
  out.rejections.push(String((err && err.message) || err));
});

try {
  vm.runInContext(code, sandbox, { filename: 'app.js' });
} catch (err) {
  out.errors.push('top:' + String((err && err.message) || err));
}

// app.js 的 const/let 是词法绑定，不会挂到 sandbox 全局上；
// 用 runInContext 在同一次求值的语境里读取它们。
function readInContext(expr) {
  return vm.runInContext(expr, sandbox);
}

out.result = {
  // 接线是否存在
  hasCloneFn: readInContext("typeof ipVoiceClone === 'function'"),
  hasPreviewFn: readInContext("typeof ipVoicePreview === 'function'"),
  hasBindFn: readInContext("typeof bindIpProfileVoice === 'function'"),
  hasManageBindFn: readInContext("typeof bindProjectIpManageButton === 'function'"),
  // 端点已接上吗
  srcHasCloneEndpoint: code.indexOf('/clone-voice') !== -1,
  srcHasPreviewEndpoint: code.indexOf('/preview-voice') !== -1,
  // 提交门禁：克隆成功（voice_id + voice_provider 齐全）必须放行
  gateWithClonedProfile: readInContext(`(function () {
    piState.profiles = [{ id: 'ip-a', display_name: 'A', handle: '@a',
      voice_id: 'vc_1', voice_provider: 'fish_audio', accent_color: '#4ECDC4' }];
    const sel = document.getElementById('pi-profile-select');
    sel.value = 'ip-a';
    return JSON.stringify(piEdgeTtsCheckSubmittable());
  })()`),
  resolvedProviderWhenCloned: readInContext(`(function () {
    piState.profiles = [{ id: 'ip-b', display_name: 'B', handle: '@b',
      voice_id: 'vc_2', voice_provider: 'minimax', accent_color: '#4ECDC4' }];
    const sel = document.getElementById('pi-profile-select');
    sel.value = 'ip-b';
    return String(piEdgeTtsResolveProvider());
  })()`),
  // 没克隆过：必须阻断，且不得把 edge_tts 当默认
  gateWithoutClone: readInContext(`(function () {
    piState.profiles = [{ id: 'ip-c', display_name: 'C', handle: '@c', accent_color: '#4ECDC4' }];
    const sel = document.getElementById('pi-profile-select');
    sel.value = 'ip-c';
    return JSON.stringify(piEdgeTtsCheckSubmittable());
  })()`),
  // 干声预校验：拒绝非音频扩展名 / 超限 / 空文件
  validateRejectsBadExt: readInContext("ipVoiceValidateSample({ name: 'a.txt', size: 100 })"),
  validateRejectsOversize: readInContext("ipVoiceValidateSample({ name: 'a.wav', size: 30 * 1024 * 1024 })"),
  validateRejectsEmpty: readInContext("ipVoiceValidateSample({ name: 'a.wav', size: 0 })"),
  validateAcceptsGood: readInContext("ipVoiceValidateSample({ name: 'a.wav', size: 1024 })"),
  // Provider 白名单不得含 edge_tts（系统音色不能克隆）
  providersWhitelist: readInContext('JSON.stringify(IP_VOICE_CLONE_PROVIDERS)'),
};
out.requestsCount = out.requests.length;
console.log(JSON.stringify(out));
"""


class ProjectIpVoiceCloneWiringTest(unittest.TestCase):
    """T13d2a：声纹克隆与试听必须真的接上（否则整条 Project IP 链路出不了片）。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.node = _node_path()
        if not cls.node:
            raise unittest.SkipTest("未找到 node，跳过声纹接线回归（需 Node 24）")
        cls.text = APP_JS.read_text(encoding="utf-8")
        proc = subprocess.run(
            [cls.node, "-e", _VOICE_WIRING_PROBE_JS],
            cwd=str(ROOT),
            env=dict(os.environ, APP_JS_PATH=str(APP_JS)),
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0:
            raise AssertionError(
                "node 执行 app.js 声纹接线探针失败：\n"
                + (proc.stderr or "")[-4000:]
                + (proc.stdout or "")[-2000:]
            )
        cls.out = json.loads((proc.stdout or "{}").strip().splitlines()[-1])
        cls.result = cls.out.get("result") or {}

    def test_no_errors_or_unhandled_rejections(self) -> None:
        self.assertEqual(self.out.get("errors"), [], msg="声纹接线不得引入顶层错误")
        self.assertEqual(self.out.get("rejections"), [], msg="声纹接线不得产生未处理拒绝")

    def test_clone_and_preview_entry_points_exist(self) -> None:
        self.assertTrue(self.result.get("hasCloneFn"), msg="缺少 ipVoiceClone：克隆按钮仍是死按钮")
        self.assertTrue(self.result.get("hasPreviewFn"), msg="缺少 ipVoicePreview：试听按钮仍是死按钮")
        self.assertTrue(self.result.get("hasBindFn"), msg="缺少 bindIpProfileVoice：交互未绑定")
        self.assertTrue(
            self.result.get("hasManageBindFn"),
            msg="缺少 bindProjectIpManageButton：#pi-profile-manage 仍是死按钮",
        )

    def test_endpoints_are_wired(self) -> None:
        self.assertTrue(
            self.result.get("srcHasCloneEndpoint"),
            msg="app.js 未调用 /clone-voice（前端从未接上后端克隆接口）",
        )
        self.assertTrue(
            self.result.get("srcHasPreviewEndpoint"),
            msg="app.js 未调用 /preview-voice（试听从未接上后端接口）",
        )

    def test_gate_allows_submit_when_clone_succeeded(self) -> None:
        """克隆成功（voice_id + voice_provider 齐全）后必须放行提交。"""
        gate = json.loads(self.result.get("gateWithClonedProfile") or "{}")
        self.assertTrue(
            gate.get("ok"),
            msg="已克隆成功却仍被提交门禁拦住 —— Project IP 永远出不了片：" + str(gate),
        )
        self.assertEqual(
            self.result.get("resolvedProviderWhenCloned"), "minimax",
            msg="提交应使用档案实际克隆成功的 provider，而不是 edge_tts",
        )

    def test_gate_blocks_without_clone_and_never_defaults_to_edge_tts(self) -> None:
        gate = json.loads(self.result.get("gateWithoutClone") or "{}")
        self.assertFalse(gate.get("ok"), msg="未克隆声纹时不应放行（避免静默回退系统音色）")
        self.assertTrue(gate.get("reason"), msg="阻断时必须给出可执行的中文提示")
        self.assertIn("克隆", gate.get("reason", ""))

    def test_sample_prevalidation_matches_server_rules(self) -> None:
        self.assertTrue(self.result.get("validateRejectsBadExt"))
        self.assertIn("WAV", self.result.get("validateRejectsBadExt") or "")
        self.assertIn("20MB", self.result.get("validateRejectsOversize") or "")
        self.assertIn("0 字节", self.result.get("validateRejectsEmpty") or "")
        self.assertIsNone(self.result.get("validateAcceptsGood"),
                          msg="合规干声必须通过前端预校验")

    def test_clone_provider_whitelist_excludes_edge_tts(self) -> None:
        """edge_tts 是系统音色回退、无法克隆，不能出现在克隆 Provider 白名单里。"""
        whitelist = json.loads(self.result.get("providersWhitelist") or "[]")
        self.assertNotIn("edge_tts", whitelist, msg="克隆白名单不得含 edge_tts")
        self.assertEqual(
            sorted(whitelist), ["elevenlabs", "fish_audio", "minimax"],
            msg="克隆 Provider 白名单应与服务端 VOICE_CLONE_PROVIDERS 对齐（去掉 edge_tts）",
        )

    # ── 静态结构断言：不依赖 Node 也能跑 ───────────────────────────────
    def test_sources_call_clone_and_preview_endpoints(self) -> None:
        for marker in (
            "/clone-voice", "/preview-voice",
            "ip-profile-clone-status", "ip-profile-voice-state",
            "ip-profile-preview-audio", "ip-profile-voice-sample-input",
            "ip-profile-voice-provider", "ip-profile-preview-text",
        ):
            self.assertIn(marker, self.text, f"app.js 缺少声纹接线标记：{marker}")

    def test_failure_path_never_fabricates_voice_id(self) -> None:
        """克隆失败分支不得写回 voice_id（读取失败不能被当成克隆成功）。"""
        body = self.text
        self.assertIn("ipVoiceHandleCloneFailure", body)
        self.assertIn("绝不写回任何 voice_id", body)

    def test_preview_text_limit_matches_server(self) -> None:
        self.assertIn("IP_VOICE_PREVIEW_MAX_CHARS = 500", self.text,
                      msg="试听文本上限需与服务端 PREVIEW_TEXT_MAX_CHARS 对齐")
        self.assertIn("IP_VOICE_SAMPLE_MAX_BYTES = 20 * 1024 * 1024", self.text,
                      msg="干声上限需与服务端 VOICE_SAMPLE_MAX_BYTES 对齐")


class VibeMotionAestheticPreviewWiringTest(unittest.TestCase):
    """T23b2 回归：4 套画风选择同步、原型/转场徽章与关键帧接触表交互。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.text = APP_JS.read_text(encoding="utf-8")
        cls.css = STYLES_CSS.read_text(encoding="utf-8")

    def test_four_canonical_styles_declared(self) -> None:
        block = self.text.split("const VM_PREMIUM_STYLES = [", 1)[1].split("];", 1)[0]
        for style_id in ("vox_magazine", "apple_minimal", "black_gold_cinema", "deep_space_tech"):
            self.assertIn(f"id: '{style_id}'", block)
        self.assertEqual(block.count("id: '"), 4, "高审美画风卡片必须恰好为 4 套")

    def test_endpoints_entrypoints_and_labels_present(self) -> None:
        self.assertIn("'/api/vibemotion/preview-stills'", self.text)
        self.assertIn("关键帧审美预览", self.text)
        for fn in (
            "ensureVmAestheticStudio",
            "selectVmAestheticStyle",
            "runVmKeyframePreview",
            "renderVmContactSheet",
            "vmShotBadgesHtml",
        ):
            self.assertIn(f"function {fn}", self.text)
        for key in ("kinetic_hero", "split_compare", "metric_spotlight", "bento_showcase",
                    "timeline_flow", "quote_cinema", "isometric_diagram", "visual_metaphor"):
            self.assertIn(key, self.text)

    def test_syncs_visual_style_state_fields(self) -> None:
        block = self.text.split("function selectVmAestheticStyle(styleId) {", 1)[1].split("\n}", 1)[0]
        for field in ("state.workspaceVisualStyle", "state.creatorVisualStyle", "state.extractorVisualStyle"):
            self.assertIn(field, block)

    def test_vm_css_scoped_and_no_pi_or_cold_leak(self) -> None:
        block = self.css.split("T23b1：VibeMotion", 1)[1]
        for cls_name in (".vm-style-grid", ".vm-style-card", ".vm-badge", ".vm-contact-sheet", ".vm-skeleton-card", ".vm-error-banner"):
            self.assertIn(cls_name, block)
        for cold in ("#5E6AD2", "#0B0D12"):
            self.assertNotIn(cold, block)
        # 新增 vm-* 规则绝不包含未作用域的 pi- 选择器
        self.assertNotIn("pi-card", block)
        self.assertNotIn("pi-panel", block)

    def test_node_behaviour_style_sync_and_preview_states(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("未找到 node，跳过行为回归")
        # 复用同一套最小 DOM stub 前半段，替换其结尾执行逻辑
        stub_prefix = _STUB_JS.split("try {\n  vm.runInContext(code", 1)[0]
        tail = r"""
(async () => {
  const out = { errors: [] };
  try {
    vm.runInContext(code, sandbox, { filename: 'app.js' });
    for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r));

    const st = vm.runInContext('state', sandbox);
    // 1. 选择画风同步 visualStyle 状态
    out.selectedOk = sandbox.selectVmAestheticStyle('vox_magazine');
    out.syncedStyles = [
      st.creatorVisualStyle,
      st.extractorVisualStyle,
      st.workspaceVisualStyle,
    ];
    out.gridHasActive = String(documentStub.getElementById('vmStyleGrid').innerHTML || '').indexOf('vox_magazine') !== -1;

    // 2. 徽章渲染
    out.badgesHtml = sandbox.vmShotBadgesHtml({ archetype: 'metric_spotlight', transitionIn: 'light-sweep' }, 0, false);

    // 3. 预览成功路径（捕获请求 URL / method / body）
    let captured = null;
    sandbox.fetch = async (url, init) => {
      captured = { url: String(url), method: init && init.method, body: JSON.parse((init && init.body) || '{}') };
      return {
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            { url: '/api/vibemotion/preview-stills/vm-preview-abcdef123456-f25.png', frame: 25, archetype: 'kinetic_hero' },
            { url: '/api/vibemotion/preview-stills/vm-preview-abcdef123456-f180.png', frame: 180, archetype: 'split_compare' },
          ],
        }),
      };
    };
    await sandbox.runVmKeyframePreview();
    out.captured = captured;
    out.successError = st.vmPreviewError || '';
    out.contactSheetHtml = String(documentStub.getElementById('vmContactSheet').innerHTML || '');

    // 4. 预览失败路径：明确错误 + 重试入口
    sandbox.fetch = async () => ({
      ok: false,
      status: 500,
      json: async () => ({ error: '第 25 帧 Remotion 渲染失败：退出码 1' }),
    });
    await sandbox.runVmKeyframePreview();
    out.failError = st.vmPreviewError || '';
    out.feedbackHtml = String(documentStub.getElementById('vmPreviewFeedback').innerHTML || '');
    out.loadingAfter = Boolean(st.vmPreviewLoading);
  } catch (err) {
    out.errors.push(String((err && err.stack) || err));
  }
  console.log('RESULT_JSON:' + JSON.stringify(out));
  process.exit(0);
})();
"""
        proc = subprocess.run(
            [node, "-e", stub_prefix + tail],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            env=dict(os.environ, APP_JS_PATH=str(APP_JS)),
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        marker = "RESULT_JSON:"
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith(marker)), None)
        self.assertIsNotNone(line, msg=f"缺少结果输出：{proc.stdout}\n{proc.stderr}")
        data = json.loads(line[len(marker):])
        self.assertEqual(data["errors"], [])
        self.assertTrue(data["selectedOk"])
        self.assertEqual(data["syncedStyles"], ["vox_magazine"] * 3)
        self.assertTrue(data["gridHasActive"])
        self.assertIn("指标聚焦", data["badgesHtml"])
        self.assertIn("光带扫掠", data["badgesHtml"])

        self.assertIsNotNone(data["captured"])
        self.assertTrue(data["captured"]["url"].endswith("/api/vibemotion/preview-stills"))
        self.assertEqual(data["captured"]["method"], "POST")
        self.assertEqual(data["captured"]["body"]["theme"], "vox_magazine")
        self.assertEqual(data["successError"], "")
        self.assertIn("vm-frame-card", data["contactSheetHtml"])
        self.assertIn("FRAME 180", data["contactSheetHtml"])

        self.assertIn("Remotion", data["failError"])
        self.assertIn("vm-error-banner", data["feedbackHtml"])
        self.assertIn("vmPreviewRetryBtn", data["feedbackHtml"])
        self.assertFalse(data["loadingAfter"])


if __name__ == "__main__":  # pragma: no cover
    sys.exit(unittest.main())
