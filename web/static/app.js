/* BeatTemplate Studio Frontend */
const ROLE_COLORS = {
  intro: '#63B3ED',
  build: '#4ECDC4',
  climax: '#F48C56',
  explain: '#8E9BFF',
  outro: '#E3B35A',
};

const SCENE_TYPE_LABELS = {
  hero: '片头开篇',
  flow: '流程推进',
  compare: '对比拆解',
  text: '金句总结',
};

const state = {
  view: 'gallery',
  bgms: [],
  templates: [],
  skills: [],
  themes: [],
  jobs: [],
  renders: [],
  rendersError: '',
  hasYtDlp: false,
  hasDemucs: false,
  creatorVisualStyle: 'auto',
  extractorVisualStyle: 'auto',
  workspaceVisualStyle: 'auto',
  extractMode: 'upload',
  selectedVideoFile: null,
  lastExtraction: null,
  genreFilter: 'all',
  selectedCreatorBgmId: null,
  activeTemplate: null,
  activeJobId: null,
  pollTimer: null,
  playingAudioUrl: null,
  rafId: null,
};

const audioEl = document.getElementById('globalAudio');

// ── Project IP 工作流状态（T13a：模式切换 + 步骤 1 项目分析与素材上传）──
const PI_MODE_STORAGE_KEY = 'studio-mode';
const PI_MODES = ['vibemotion', 'project-ip'];
/** 素材数量上限（与 server.py PROJECT_ASSET_MAX_COUNT 对齐） */
const PI_ASSET_MAX_COUNT = 5;
/** 单文件大小上限：20MB（与 server.py PROJECT_ASSET_MAX_BYTES 对齐） */
const PI_ASSET_MAX_BYTES = 20 * 1024 * 1024;
/** 前端扩展名白名单（与 server.py PROJECT_ASSET_EXTENSIONS 对齐） */
const PI_ASSET_EXTENSIONS = ['png', 'jpg', 'jpeg', 'webp', 'mp4', 'mov'];
// ── 步骤 2（T13b）：分镜审校 ────────────────────────────────────────────────
/** 旁白字数预算：每 3 秒 ≤45 字（与 project_director.NARRATION_CHARS_PER_3S 对齐） */
const PI_NARRATION_CHARS_PER_3S = 45;
/** 旁白预算时间窗口：3 秒 = 90 帧 @30fps（与 project_director.FPS 对齐） */
const PI_FRAMES_PER_3S = 90;
/** 大字标题字数上限（与 project_director.HEADLINE_MAX_CHARS 对齐） */
const PI_HEADLINE_MAX_CHARS = 14;
/** 5 幕中文标签，顺序与 project_director.SCENE_ORDER 一致 */
const PI_SCENE_KIND_LABELS = {
  hook: '痛点钩子',
  code_demo: '核心代码',
  architecture: '架构拆解',
  ui_showcase: '界面实拍',
  ip_outro: 'IP 收尾',
};
/** 可走单幕 patch 的字段白名单（与 server.py PROJECT_PATCH_FIELDS 对齐） */
const PI_PATCH_FIELDS = ['narration', 'headline', 'code_snippet'];
/** ui_showcase 截图 select 可绑定的图片扩展名（录屏不上屏） */
const PI_IMAGE_ASSET_EXTENSIONS = ['png', 'jpg', 'jpeg', 'webp'];
/** 站点内素材回读 url 前缀（与 server.py _validate_plan_asset_references 对齐） */
const PI_ASSET_URL_PREFIX = '/api/projects/assets/';

const piState = {
  // T15a：统一走 readStudioMode() 白名单校验（脏值一律回退 'vibemotion'）
  mode: readStudioMode(),
  brief: null,
  assets: [],
  plan: null,
  // T13b：步骤 2（分镜审校）状态
  profiles: [],
  voiceProvider: '',
  planLoading: false,
  currentJobId: null,
  // T13c：步骤 3（渲染提交 / 四阶段轮询）状态。
  // 轮询定时器刻意挂在模块级（piState）而非 DOM 上：switchStudioMode 只切
  // 视图显隐，绝不能打断在跑的渲染轮询。
  renderTimer: null,
  renderSubmitting: false,
  renderRatio: 0,
  renderResultUrl: '',
};

// ── 初始化兜底（T15a）：localStorage 白名单回退 + 全局异常渲染 ────────────────
/** 致命错误条节点 id（惰性创建，index.html / styles.css 零改动）。 */
const PI_FATAL_ERROR_BAR_ID = 'fatalErrorBar';
/** 致命错误条最多保留的条数：避免同一异常刷屏把页面顶掉。 */
const PI_FATAL_ERROR_MAX_ROWS = 3;
/**
 * 读取 Studio 模式并做白名单校验：非 'vibemotion' / 'project-ip' 一律回退
 * 'vibemotion'。脏值（非法字符串、JSON 串、数字、null）与 localStorage 不可用
 * 都不得让初始化崩溃——try 包裹与白名单校验是同一个约束的两面。
 * @returns {string} 'vibemotion' 或 'project-ip'
 */
function readStudioMode() {
  let raw = null;
  try {
    raw = localStorage.getItem(PI_MODE_STORAGE_KEY);
  } catch (err) {
    /* 隐私模式 / 无 localStorage：直接走白名单兜底 */
    return 'vibemotion';
  }
  const mode = typeof raw === 'string' ? raw.trim() : '';
  return PI_MODES.includes(mode) ? mode : 'vibemotion';
}

/**
 * 惰性创建并返回 #fatalErrorBar 容器。
 * index.html / styles.css 均不改动：节点不存在时用 DOM API 现场造一个，样式走
 * 内联（sticky 顶部 + 深色底 + 可点关闭），插在 #toastContainer 之前，避免与
 * 既有 toast 定位抢层。
 * @returns {HTMLElement|null}
 */
function ensureFatalErrorBar() {
  const doc = typeof document !== 'undefined' ? document : null;
  if (!doc || !doc.body) return null;
  let bar = doc.getElementById(PI_FATAL_ERROR_BAR_ID);
  if (bar) return bar;

  bar = doc.createElement('div');
  bar.id = PI_FATAL_ERROR_BAR_ID;
  bar.setAttribute('role', 'alert');
  bar.setAttribute('aria-live', 'assertive');
  bar.style.cssText = [
    'position:sticky',
    'top:0',
    'z-index:9999',
    'display:flex',
    'flex-direction:column',
    'gap:4px',
    'padding:10px 16px',
    'background:#3b1216',
    'border-bottom:1px solid #f48c56',
    'color:#ffdede',
    'font-size:13px',
    'line-height:1.5',
    'font-family:inherit',
  ].join(';');
  const toastBox = doc.getElementById('toastContainer');
  if (toastBox && toastBox.parentNode) {
    toastBox.parentNode.insertBefore(bar, toastBox);
  } else {
    doc.body.appendChild(bar);
  }
  return bar;
}

/**
 * 全局致命错误兜底渲染：把未捕获异常渲染成可读中文提示，而不是静默空白。
 * VibeMotion 工作流保持可用——只追加一条提示条，不隐藏任何既有视图，也不
 * 重定向 / 不阻塞事件循环。
 * @param {string} msg 可读错误文案
 * @param {string} [detail] 可选上下文（来源文件名 / 堆栈首行）
 */
function renderFatalError(msg, detail) {
  try {
    const bar = ensureFatalErrorBar();
    if (!bar) return;

    const text = String(msg == null ? '' : msg).trim() || '未知脚本错误';
    const extra = String(detail == null ? '' : detail).trim();
    const row = document.createElement('div');
    row.className = 'fatal-error-row';
    row.style.cssText = 'display:flex;gap:10px;align-items:flex-start;justify-content:space-between';

    const body = document.createElement('span');
    body.textContent = extra
      ? `⚠ 页面脚本异常：${text}（${extra}）`
      : `⚠ 页面脚本异常：${text}`;
    row.appendChild(body);

    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '关闭';
    close.style.cssText = 'flex:0 0 auto;cursor:pointer;background:transparent;'
      + 'border:1px solid currentColor;border-radius:4px;color:inherit;font:inherit;padding:0 8px';
    close.addEventListener('click', () => {
      row.remove();
      if (bar.querySelectorAll('.fatal-error-row').length === 0) bar.remove();
    });
    row.appendChild(close);
    bar.appendChild(row);

    // 只保留最近若干条：异常刷屏时把最早的挤掉，避免页面被顶下去。
    const rows = bar.querySelectorAll('.fatal-error-row');
    for (let i = 0; i < rows.length - PI_FATAL_ERROR_MAX_ROWS; i += 1) {
      rows[i].remove();
    }
  } catch (err) {
    /* 兜底渲染自身绝不能抛错，否则会再次触发全局 error 形成死循环 */
  }
}

/** 把错误对象 / 字符串归一成 {message, detail}，供 renderFatalError 展示。 */
function piFormatFatalPayload(reason) {
  if (reason instanceof Error) {
    const firstFrame = String(reason.stack || '').split('\n')[1] || '';
    return { message: reason.message || reason.name || '未知脚本错误', detail: firstFrame.trim() };
  }
  if (typeof reason === 'string') return { message: reason, detail: '' };
  try {
    return { message: JSON.stringify(reason), detail: '' };
  } catch (err) {
    return { message: String(reason), detail: '' };
  }
}

/**
 * 注册 window 级 error / unhandledrejection 监听（幂等，只挂一次）。
 * 幂等标记挂在函数对象自身（piInstallFatalErrorFallback._bound）而不是 `let`
 * 变量上：本函数会在文件顶部被调用，此时模块级 `let` 还处于 TDZ，读写它会
 * 直接抛 ReferenceError。
 */
function piInstallFatalErrorFallback() {
  if (piInstallFatalErrorFallback._bound) return;
  if (typeof window === 'undefined' || typeof window.addEventListener !== 'function') return;
  piInstallFatalErrorFallback._bound = true;

  window.addEventListener('error', (event) => {
    const err = event && event.error;
    if (err instanceof Error) {
      const { message, detail } = piFormatFatalPayload(err);
      renderFatalError(message, detail || (event && event.filename ? `来源 ${event.filename}` : ''));
      return;
    }
    // 资源加载失败也会走到这里：只处理带可读 message 的事件，避免噪音刷屏。
    if (event && event.message) {
      renderFatalError(event.message, event.filename ? `来源 ${event.filename}` : '');
    }
  });

  window.addEventListener('unhandledrejection', (event) => {
    const { message, detail } = piFormatFatalPayload(event && event.reason);
    renderFatalError(message, detail);
  });
}

// ── 模块级延后调用队列（TDZ 防回归）──────────────────────────────────────────
//
// 背景：本文件有若干「声明 + 立刻在模块顶层调用」的绑定入口（bindIpProfileModal /
// bindIpProfileAvatar / ipWrapModalOpen / …）。这些入口会同步读取**后面**才求值的
// 模块级 `const`（如 `IP_PROFILE_FIELD_ERRORS`、`ipAvatarState`、
// `IP_AVATAR_PLACEHOLDER_SRC`），于是页面一加载就抛：
//
//     Uncaught ReferenceError: Cannot access 'IP_PROFILE_FIELD_ERRORS'
//     before initialization
//         at ipEnsureProfileModal (...)
//
// 修复：所有这类入口一律先登记进本队列，等文件最末尾（全部 const/let 求值完毕）
// 再统一 flush。语义等价（仍是同步调用、仍幂等），但对声明顺序零依赖。

/** @type {Array<() => void>} 待执行的模块级绑定入口。 */
const piDeferredBindings = [];

/** 登记一个「所有模块级 const/let 求值之后」才允许执行的入口。幂等。 */
function piDeferUntilDeclarations(fn) {
  if (typeof fn !== 'function') return;
  if (piDeferredBindings.includes(fn)) return;
  piDeferredBindings.push(fn);
}

/** 依次执行已登记的入口；单个入口抛错只影响自身（不连坐其余绑定）。 */
function piRunDeferredBindings() {
  const pending = piDeferredBindings.splice(0, piDeferredBindings.length);
  pending.forEach((fn) => {
    try {
      fn();
    } catch (err) {
      // 任何单个绑定失败都要可读地留痕，但不能阻塞页面其余初始化。
      try {
        piDomWarn(`初始化绑定失败（${fn.name || 'anonymous'}）：${err && err.message}`);
      } catch (ignored) { /* 兜底自身绝不再抛 */ }
    }
  });
}

// 尽早注册：紧随兜底实现定义之后立刻挂载，早于其余模块级副作用与 boot()，
// 保证后续初始化阶段的未捕获异常都能渲染成可读提示而不是静默空白。
piInstallFatalErrorFallback();

// ── Utilities ────────────────────────────────────────────────────────────────

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

function fmtSec(sec) {
  const s = Number(sec || 0);
  const m = Math.floor(s / 60);
  const r = (s % 60).toFixed(1).padStart(4, '0');
  return m > 0 ? `${m}:${r}` : `${s.toFixed(1)}s`;
}

function toast(msg, duration = 3200) {
  const box = document.getElementById('toastContainer');
  const el = document.createElement('div');
  el.className = 'toast';
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.25s ease';
    setTimeout(() => el.remove(), 260);
  }, duration);
}

/** 统一提示入口：type ∈ 'error' | 'success' | 'info'（错误提示默认停留更久）。 */
function showToast(msg, type = 'info', duration = 0) {
  const text = String(msg ?? '').trim();
  if (!text) return;
  const box = document.getElementById('toastContainer');
  if (!box) return;
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.dataset.toastType = type;
  el.textContent = text;
  box.appendChild(el);
  const ttl = duration > 0 ? duration : (type === 'error' ? 5200 : 3200);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity 0.25s ease';
    setTimeout(() => el.remove(), 260);
  }, ttl);
}

// ── API 基址与统一请求封装（T14a）────────────────────────────────────────────
//
// 页面由 web/server.py 同源托管，因此 API 基址固定为空串：所有请求都发往
// 「当前页面的 origin」，绝不硬编码 http://127.0.0.1:8765 之类的主机/端口
// （换端口启动或反向代理时会连错后端）。
const API_BASE = '';

/** 单次请求超时（毫秒）：后端卡死时不能让 UI 永久转圈。 */
const API_TIMEOUT_MS = 10000;

/** 网络层失败（服务未启动 / 断网 / 超时）的统一中文提示。 */
const API_UNREACHABLE_MESSAGE = '无法连接后端，请运行 start_web.sh 启动服务';

/** 统一 toast 去重窗口（毫秒）：断网时多个并发请求只提示一次，避免刷屏。 */
const API_UNREACHABLE_TOAST_WINDOW_MS = 3000;

/** 上次弹出「无法连接后端」toast 的时间戳。 */
let lastUnreachableToastAt = 0;

/** 弹一次「无法连接后端」toast（窗口内去重）。 */
function apiToastUnreachableOnce() {
  const now = Date.now();
  if (now - lastUnreachableToastAt < API_UNREACHABLE_TOAST_WINDOW_MS) return;
  lastUnreachableToastAt = now;
  if (typeof showToast === 'function') showToast(API_UNREACHABLE_MESSAGE, 'error');
}

/** 把 (base, path) 拼成请求 URL：path 已是绝对 URL 时原样返回。 */
function apiResolveUrl(path, base = API_BASE) {
  const raw = String(path ?? '');
  if (/^https?:\/\//i.test(raw)) return raw;
  const prefix = String(base ?? '').replace(/\/+$/, '');
  if (!prefix) return raw.startsWith('/') || raw === '' ? raw : `/${raw}`;
  return `${prefix}${raw.startsWith('/') ? raw : `/${raw}`}`;
}

/**
 * 统一 fetch 封装：合成 API 基址、注入 10 秒 AbortController 超时，
 * 并在网络层失败（服务未启动 / 断网 / 超时）时统一弹出中文 toast。
 *
 * 注意：只在「fetch 本身抛错」（网络不可达、被 abort）时 toast；
 * HTTP 4xx/5xx 仍由调用方按业务语义处理（例如 422 字段级错误渲染）。
 * @param {string} path 相对路径（如 '/api/health'）或绝对 URL
 * @param {RequestInit} options 透传给 fetch 的选项
 * @param {string} base API 基址，默认同源 API_BASE
 */
async function apiFetch(path, options = {}, base = API_BASE) {
  const url = apiResolveUrl(path, base);
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), API_TIMEOUT_MS) : null;
  // silent：探活等场景静默失败（由调用方给出更具体的指引），不弹统一 toast。
  const { silent = false, ...init } = options;
  if (controller && !init.signal) init.signal = controller.signal;
  try {
    return await fetch(url, init);
  } catch (err) {
    const aborted = Boolean(err) && (err.name === 'AbortError' || err.code === 20);
    const wrapped = new Error(
      aborted
        ? `${API_UNREACHABLE_MESSAGE}（请求超时 ${API_TIMEOUT_MS / 1000} 秒）`
        : API_UNREACHABLE_MESSAGE,
    );
    wrapped.code = aborted ? 'API_TIMEOUT' : 'API_UNREACHABLE';
    wrapped.cause = err;
    if (!silent) apiToastUnreachableOnce();
    throw wrapped;
  } finally {
    if (timer) clearTimeout(timer);
  }
}

async function api(url, options = {}) {
  const res = await apiFetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // 项目接口统一返回 {error: 错误码, message: 中文诊断}：优先展示中文诊断，
    // 同时把错误码挂在 err.code 上，供调用方区分分支（既有 VibeMotion 行为不变）。
    const err = new Error(data.message || data.error || `请求失败 (${res.status})`);
    err.code = data.error || 'REQUEST_FAILED';
    err.status = res.status;
    throw err;
  }
  return data;
}

// ── Project IP：模式切换与步骤 1（T13a）──────────────────────────────────────

/** 归一化 Studio 模式：非法值一律回退到 vibemotion。 */
function normalizeStudioMode(mode) {
  return PI_MODES.includes(mode) ? mode : 'vibemotion';
}

// ── Project IP：DOM 存在性防御（T15b）────────────────────────────────────────
//
// 症状：切到 Project IP 模式时若 index.html 的某个 #pi-* 节点被裁剪/改名，三步
// 渲染链路里任何一处 getElementById(...) 直接取属性就会 throw，异常顺着
// init/boot 冒泡打断整条初始化链 —— 用户看到的是「整个页面空白」。
// 策略：每个挂载点先探测、缺失则惰性创建（DOM API 现场造，index.html 零改动），
// 造不出来就 toast 明示并 return，绝不让单点缺失拖死后半段渲染。

/** 步骤胶囊 / 分镜区 / 渲染区的关键容器 id（模式切换时统一体检）。 */
const PI_REQUIRED_CONTAINER_IDS = [
  'pi-steps',
  'pi-step-import',
  'pi-step-scenes',
  'pi-step-render',
  'pi-scenes',
  'pi-progress-stages',
  'pi-result',
];

/** 关键容器 id → 惰性创建时的标签名与样式类。 */
const PI_CONTAINER_SPEC = {
  'pi-steps': { tag: 'ol', className: 'pi-steps' },
  'pi-step-import': { tag: 'div', className: 'panel pi-panel' },
  'pi-step-scenes': { tag: 'div', className: 'panel pi-panel' },
  'pi-step-render': { tag: 'div', className: 'panel pi-panel' },
  'pi-scenes': { tag: 'div', className: 'pi-scenes-list' },
  'pi-scenes-empty': { tag: 'div', className: 'pi-scenes-empty empty-state' },
  'pi-progress': { tag: 'div', className: 'pi-progress' },
  'pi-progress-stages': { tag: 'div', className: 'pi-progress-stages' },
  'pi-result': { tag: 'div', className: 'pi-result' },
};

/** 安全取节点：document 不可用 / id 为空一律返回 null（绝不抛错）。 */
function piSafeNode(id) {
  if (typeof document === 'undefined' || !document) return null;
  const key = piText(id).trim();
  if (!key) return null;
  try {
    return document.getElementById(key) || null;
  } catch (err) {
    return null;
  }
}

/** 降级提示：优先 toast；toast 容器缺失时退到控制台，绝不再抛错。 */
function piDomWarn(message) {
  const text = piText(message).trim();
  if (!text) return;
  try {
    showToast(text, 'error');
    return;
  } catch (err) {
    /* showToast 内部节点缺失会抛错：降级到控制台告警，绝不二次中断渲染 */
  }
  try {
    if (typeof console !== 'undefined' && typeof console.warn === 'function') {
      console.warn(`[project-ip] ${text}`);
    }
  } catch (err) {
    /* 控制台都不可用：无路可走，静默 */
  }
}

/** Project IP 视图根惰性创建：返回既有节点或现场造的 section#view-project-ip。 */
function piEnsureViewRoot() {
  const existing = piSafeNode('view-project-ip');
  if (existing) return existing;
  if (typeof document === 'undefined' || !document || !document.body) return null;
  try {
    const view = document.createElement('section');
    view.id = 'view-project-ip';
    view.className = 'view';
    view.hidden = true;
    // 挂在 #appShell 内（若存在），否则挂 body，保证节点仍在脚本可控范围内
    const host = piSafeNode('appShell') || document.body;
    host.appendChild(view);
    return view;
  } catch (err) {
    return null;
  }
}

/**
 * 确保某个 Project IP 关键容器存在：存在即复用，缺失则惰性创建并挂到
 * #view-project-ip（其次 #appShell / body）。创建失败返回 null（调用方 return）。
 * @returns {Element|null}
 */
function piEnsureContainer(id, options = {}) {
  const existing = piSafeNode(id);
  if (existing) return existing;
  if (typeof document === 'undefined' || !document || !document.body) return null;
  const spec = PI_CONTAINER_SPEC[id] || {};
  try {
    const node = document.createElement(options.tag || spec.tag || 'div');
    node.id = id;
    node.className = options.className || spec.className || 'pi-fallback';
    const host = options.host || piEnsureViewRoot() || piSafeNode('appShell') || document.body;
    host.appendChild(node);
    return node;
  } catch (err) {
    return null;
  }
}

/**
 * 骨架 / 空态兜底：容器为空时写入明确中文文案，保证用户看到的不是空白。
 * @returns {boolean} 是否写入/已具备兜底内容
 */
function piEnsureSkeleton(container, message) {
  if (!container) return false;
  const text = piText(message).trim();
  try {
    if (container.childElementCount > 0) return true;
    const box = document.createElement('div');
    box.className = 'pi-skeleton-empty';
    box.dataset.piSkeleton = '1';
    box.textContent = text || '内容准备中…';
    container.appendChild(box);
    return true;
  } catch (err) {
    return false;
  }
}

/**
 * 切换 Studio 工作模式：写 body/#appShell 的 data-studio-mode 与 localStorage，
 * 仅切换 #view-project-ip 与 VibeMotion 主视图的显隐；不触碰任何轮询定时器。
 * T15b：整体 try 包裹 —— 节点缺失不得把 init 打断成空白页。
 */
function switchStudioMode(mode) {
  try {
    return piSwitchStudioModeInner(mode);
  } catch (err) {
    piDomWarn(`Project IP 模式切换异常，已降级为安全布局：${err && err.message ? err.message : err}`);
    return normalizeStudioMode(mode);
  }
}

/** 原生 DOMTokenList ✅ / 最小 DOM stub ❌：探测能否用第二参数批量切类。 */
function piSupportsClassListToggleForce() {
  try {
    if (typeof document === 'undefined' || !document || typeof document.createElement !== 'function') return false;
    const probe = document.createElement('div');
    if (!probe || !probe.classList || typeof probe.classList.toggle !== 'function') return false;
    probe.classList.toggle('pi-probe', true);
    return Boolean(probe.classList.contains && probe.classList.contains('pi-probe'));
  } catch (err) {
    return false;
  }
}

/**
 * 设置节点 active 类（互斥视图切换的唯一入口）。
 * 三路落点：原生 classList 批量切 → 降级 add/remove → 再降级写 className。
 * 关键：同时维护内联 display —— 视图互斥要能脱离样式表独立成立
 * （styles.css 只定义 .view{display:none} / .view.active{display:block}）。
 */
function piSetNodeActive(node, active) {
  if (!node) return false;
  const on = Boolean(active);
  try {
    if (piSupportsClassListToggleForce() && node.classList && typeof node.classList.toggle === 'function') {
      node.classList.toggle('active', on);
    } else if (node.classList && typeof node.classList.add === 'function'
      && typeof node.classList.remove === 'function') {
      if (on) node.classList.add('active');
      else node.classList.remove('active');
    } else {
      const rest = String(node.className || '').split(/\s+/).filter((c) => c && c !== 'active');
      if (on) rest.push('active');
      node.className = rest.join(' ');
    }
  } catch (err) {
    /* 类名切换失败不阻断：display 仍在下面兜底 */
  }
  try {
    if (!node.style) node.style = {};
    node.style.display = on ? 'block' : 'none';
  } catch (err) {
    /* style 不可写：退化为纯 class 语义（样式表 .view{display:none} 仍生效） */
  }
  return true;
}

/**
 * 设置「按钮类」节点（.studio-mode-btn / .nav-tab）的 active 类 —— 纯类名版本。
 * 关键：绝不写内联 display。内联 display 优先级最高且没有任何恢复路径，
 * 一旦把非当前按钮写成 display:none，用户就彻底点不到它（模式切换变单行道）。
 * 按钮可见性完全交给 styles.css；aria-selected 由调用方另行写入。
 */
function piSetButtonActive(node, active) {
  if (!node) return false;
  const on = Boolean(active);
  try {
    if (piSupportsClassListToggleForce() && node.classList && typeof node.classList.toggle === 'function') {
      node.classList.toggle('active', on);
    } else if (node.classList && typeof node.classList.add === 'function'
      && typeof node.classList.remove === 'function') {
      if (on) node.classList.add('active');
      else node.classList.remove('active');
    } else {
      const rest = String(node.className || '').split(/\s+/).filter((c) => c && c !== 'active');
      if (on) rest.push('active');
      node.className = rest.join(' ');
    }
  } catch (err) {
    /* 类名切换失败不阻断：按钮仍可见，仅高亮语义丢失 */
  }
  return true;
}

/** 取除 #view-project-ip 之外的「VibeMotion 主视图」节点清单（绝不含 pi 视图）。 */
function piSafeVibemotionViews() {
  const out = [];
  if (typeof document === 'undefined' || !document || typeof document.querySelectorAll !== 'function') return out;
  let nodes = [];
  try {
    nodes = document.querySelectorAll('.view') || [];
  } catch (err) {
    return out;
  }
  try {
    Array.prototype.forEach.call(nodes, (node) => {
      if (!node) return;
      if (String(node.id || '') === 'view-project-ip') return;
      out.push(node);
    });
  } catch (err) {
    /* 类数组不可遍历：返回已收集到的部分 */
  }
  return out;
}

/**
 * 恢复当前 VibeMotion 子视图：确保恰好 view-${state.view} 可见。
 * 仅在 vibemotion 模式下调用（切到 project-ip 时 VibeMotion 视图全部隐藏）。
 */
function piApplyVisibleViews() {
  if (piState.mode === 'project-ip') return false;
  if (typeof document === 'undefined' || !document || typeof document.getElementById !== 'function') return false;
  let target = null;
  try {
    target = document.getElementById(`view-${state.view}`);
  } catch (err) {
    target = null;
  }
  if (!target || String(target.id || '') === 'view-project-ip') return false;
  piSetNodeActive(target, true);
  return true;
}

/**
 * project-ip 模式下点导航 tab：不叠加 .active，只记下底层的 VibeMotion 子视图，
 * 切回 vibemotion 时 piApplyVisibleViews() 会把它恢复出来（互斥不破）。
 */
function piRequestViewSwitch(viewName) {
  if (piState.mode !== 'project-ip') return false;
  state.view = viewName;
  if (typeof document === 'undefined' || !document || typeof document.querySelectorAll !== 'function') return true;
  try {
    document.querySelectorAll('.nav-tab').forEach((btn) => {
      piSetButtonActive(btn, btn.dataset.view === viewName);
    });
  } catch (err) {
    /* 导航高亮失败不影响互斥语义 */
  }
  return true;
}

/** 懒建的三步骨架 id → 标签名映射（四件套②：缺失即造，不静默跳过）。 */
const PI_SKELETON_TAGS = {
  'pi-steps': 'ol',
  'pi-step-import': 'div',
  'pi-step-scenes': 'div',
  'pi-step-render': 'div',
  'pi-scenes': 'div',
  'pi-progress-stages': 'div',
  'pi-result': 'div',
};

/**
 * 幂等懒建三步骨架节点：已存在直接复用；缺失用 piEnsureContainer 现场造。
 * 幂等判断用容器 childElementCount —— 反复切换模式不得把骨架堆叠起来。
 * @returns {Element|null}
 */
function piEnsureSkeletonIdempotent(id) {
  const existing = piSafeNode(id);
  if (existing) {
    try {
      if (existing.childElementCount > 0) return existing;
    } catch (err) {
      /* childElementCount 读不到：仍复用既有节点，绝不重复堆叠 */
    }
    return existing;
  }
  const created = piEnsureContainer(id, { tag: PI_SKELETON_TAGS[id] || 'div' });
  return created || null;
}

/**
 * 视图可见性收口（T18a-2）：互斥切换 project-ip 三步流与 VibeMotion 主视图。
 * project-ip：pi 视图（含三步骨架）可见、VibeMotion 视图全部隐藏；
 * vibemotion：pi 视图隐藏、当前 VibeMotion 子视图恢复可见。
 * 外层 try 包裹：任一节点缺失 / 写属性抛错都不得打断模式切换。
 * @returns {boolean} 当前是否处于 project-ip 模式
 */
function piApplyWorkflowVisibility() {
  const isProjectIp = piState.mode === 'project-ip';
  try {
    const piView = piEnsureViewRoot();
    if (!piView) {
      piDomWarn('Project IP 视图容器缺失，无法显示三步工作流，请刷新页面重试');
    } else {
      piSetNodeActive(piView, isProjectIp);
      // 三步骨架逐个体检 / 幂等懒建：缺一个不影响其余区域。
      if (isProjectIp) {
        Object.keys(PI_SKELETON_TAGS).forEach((id) => {
          try {
            piEnsureSkeletonIdempotent(id);
          } catch (err) {
            piDomWarn(`三步骨架节点 #${id} 补齐失败：${err && err.message ? err.message : err}`);
          }
        });
      }
    }
  } catch (err) {
    piDomWarn(`Project IP 视图显隐切换失败：${err && err.message ? err.message : err}`);
  }
  try {
    // VibeMotion 视图在 project-ip 模式下全部隐藏（互斥，绝不与 pi 视图同时可见）。
    piSafeVibemotionViews().forEach((v) => piSetNodeActive(v, false));
    if (!isProjectIp) piApplyVisibleViews();
  } catch (err) {
    piDomWarn(`VibeMotion 视图显隐切换失败：${err && err.message ? err.message : err}`);
  }
  return isProjectIp;
}

/** switchStudioMode 的实现体（被 try 包裹，异常不外泄）。 */
function piSwitchStudioModeInner(mode) {
  const next = normalizeStudioMode(mode);
  piState.mode = next;
  // T18a-2：根节点也写一份 —— styles.css 的冷调 token 选择器 [data-studio-mode] 依赖它。
  const rootEl = document.documentElement || document.body;
  if (rootEl) rootEl.dataset.studioMode = next;
  if (document.body) document.body.dataset.studioMode = next;
  const shell = piSafeNode('appShell');
  if (shell) shell.dataset.studioMode = next;
  try {
    localStorage.setItem(PI_MODE_STORAGE_KEY, next);
  } catch (err) {
    /* 隐私模式下 localStorage 不可用：不阻断模式切换 */
  }

  document.querySelectorAll('.studio-mode-btn').forEach((btn) => {
    const active = btn.dataset.mode === next;
    piSetButtonActive(btn, active);
    try {
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    } catch (err) {
      /* 属性写不进不影响切换 */
    }
  });

  const isProjectIp = next === 'project-ip';
  // 视图根缺失时惰性创建（#view-project-ip）：否则「切到 Project IP 啥都不显示」= 整页空白。
  // piEnsureViewRoot() 与 piApplyWorkflowVisibility() 内部用的是同一个幂等入口。
  const piView = piEnsureViewRoot();
  if (!piView) piDomWarn('Project IP 视图容器缺失，无法显示三步工作流，请刷新页面重试');
  // T18a-2：互斥显隐统一收口 —— project-ip 三步流视图 ↔ VibeMotion 主视图，
  // 同一时刻只允许一方可见（display/active 双写，缺骨架时幂等懒建）。
  piApplyWorkflowVisibility();
  // 进入 Project IP：渲染三步外壳（步骤胶囊 / 分镜区 / 渲染区，各自独立 try）。
  if (isProjectIp) piRenderWorkflowShell();
  // 打开 Project IP 视图：拉取 IP 档案填充 #pi-profile-select（失败已在内部提示）。
  // 幂等：重复点同一个模式按钮不再重复请求（列表刷新由「IP 声纹库」弹窗负责）。
  if (isProjectIp && !(piSwitchStudioModeInner._profilesLoaded === next)) {
    piSwitchStudioModeInner._profilesLoaded = next;
    piLoadProfiles();
  } else if (!isProjectIp) {
    piSwitchStudioModeInner._profilesLoaded = '';
  }
  return next;
}

/** 取文件名的小写扩展名（不含点）；无扩展名返回空串。 */
function piFileExtension(name) {
  const raw = String(name ?? '');
  const dot = raw.lastIndexOf('.');
  if (dot <= 0 || dot === raw.length - 1) return '';
  return raw.slice(dot + 1).toLowerCase();
}

/** 字节数 → 可读体积（MB / KB）。 */
function piFormatBytes(bytes) {
  const size = Number(bytes || 0);
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(size / 1024))} KB`;
}

/**
 * 前端素材校验：返回 {ok, reason}。
 * 规则：扩展名白名单（png/jpg/jpeg/webp/mp4/mov）+ 单文件 ≤ 20MB + 总数 ≤ 5。
 */
function piValidateAssetFile(file, existingCount) {
  if (!file) return { ok: false, reason: '未选择文件' };
  const name = file.name || '未命名文件';
  const ext = piFileExtension(name);
  if (!ext) {
    return { ok: false, reason: `「${name}」缺少扩展名，仅支持 PNG / JPG / WebP / MP4 / MOV` };
  }
  if (!PI_ASSET_EXTENSIONS.includes(ext)) {
    return {
      ok: false,
      reason: `「${name}」类型不支持（.${ext}），仅支持 PNG / JPG / WebP / MP4 / MOV`,
    };
  }
  const size = Number(file.size || 0);
  if (size <= 0) {
    return { ok: false, reason: `「${name}」是空文件（0 字节），请重新导出素材` };
  }
  if (size > PI_ASSET_MAX_BYTES) {
    return {
      ok: false,
      reason: `「${name}」${piFormatBytes(size)} 超过单文件上限 20MB，请压缩后再上传`,
    };
  }
  if (existingCount >= PI_ASSET_MAX_COUNT) {
    return { ok: false, reason: `素材最多 ${PI_ASSET_MAX_COUNT} 个，已达上限` };
  }
  return { ok: true, reason: '' };
}

/** 渲染素材缩略列表（含空态切换）。 */
function renderProjectAssets() {
  const list = document.getElementById('pi-asset-list');
  const empty = document.getElementById('pi-asset-empty');
  if (!list) return;
  list.innerHTML = '';
  if (empty) empty.hidden = piState.assets.length > 0;
  piState.assets.forEach((asset) => {
    const li = document.createElement('li');
    li.className = 'pi-asset-item';

    const thumb = document.createElement('img');
    thumb.className = 'pi-asset-thumb';
    thumb.src = asset.url;
    thumb.alt = asset.filename || '素材';
    thumb.loading = 'lazy';
    thumb.addEventListener('error', () => {
      // 可预期缺失素材：本地降级为占位块，避免拖垮列表渲染
      thumb.remove();
    });
    li.appendChild(thumb);

    const name = document.createElement('span');
    name.className = 'pi-asset-name';
    name.textContent = asset.filename || '素材';
    li.appendChild(name);

    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'pi-asset-remove';
    remove.dataset.assetId = asset.asset_id || '';
    remove.title = '移出本次素材列表';
    remove.setAttribute('aria-label', `移出素材 ${asset.filename || ''}`);
    remove.textContent = '✕';
    remove.addEventListener('click', () => {
      piState.assets = piState.assets.filter((item) => item.asset_id !== asset.asset_id);
      renderProjectAssets();
    });
    li.appendChild(remove);
    list.appendChild(li);
  });
}

/** 逐个上传合法素材：POST /api/projects/assets（multipart，files 字段）。 */
async function piUploadAssetFiles(fileList) {
  const files = Array.from(fileList || []);
  if (!files.length) return;
  let uploaded = 0;
  for (const file of files) {
    const verdict = piValidateAssetFile(file, piState.assets.length);
    if (!verdict.ok) {
      showToast(verdict.reason, 'error');
      continue;
    }
    const form = new FormData();
    form.append('files', file, file.name);
    try {
      const data = await api('/api/projects/assets', { method: 'POST', body: form });
      const items = Array.isArray(data.assets) ? data.assets : [];
      items.forEach((item) => {
        if (!item || !item.asset_id) return;
        piState.assets.push({
          asset_id: item.asset_id,
          filename: item.filename || file.name,
          url: item.url || `/api/projects/assets/${item.asset_id}`,
        });
        uploaded += 1;
      });
      renderProjectAssets();
    } catch (err) {
      showToast(`素材上传失败：${err.message}`, 'error');
    }
  }
  if (uploaded > 0) {
    showToast(`已上传 ${uploaded} 个素材，共 ${piState.assets.length} 个`, 'success');
  }
}

/** 渲染 ProjectBrief 摘要卡片（项目名 / tagline / techStack 标签 / 亮点）。 */
function renderProjectBrief(brief) {
  const empty = document.getElementById('pi-analysis-empty');
  const body = document.getElementById('pi-analysis-body');
  const summary = document.getElementById('pi-analysis-summary');
  const tags = document.getElementById('pi-analysis-tags');
  const highlights = document.getElementById('pi-analysis-highlights');
  if (!body) return;
  if (!brief) {
    if (empty) empty.hidden = false;
    body.classList.add('hidden');
    body.hidden = true;
    return;
  }
  const name = brief.name || '未命名项目';
  const tagline = brief.tagline || '';
  const stack = Array.isArray(brief.tech_stack) ? brief.tech_stack.filter(Boolean) : [];
  if (summary) {
    summary.innerHTML = `<strong>${esc(name)}</strong>`;
    if (tagline) {
      const line = document.createElement('div');
      line.className = 'pi-analysis-tagline';
      line.textContent = tagline;
      summary.appendChild(line);
    }
  }
  if (tags) {
    tags.innerHTML = '';
    const items = stack.length ? stack : ['未识别到技术栈'];
    items.forEach((item) => {
      const chip = document.createElement('span');
      chip.className = 'pi-analysis-tag';
      chip.textContent = String(item);
      tags.appendChild(chip);
    });
  }
  if (highlights) {
    highlights.innerHTML = '';
    const lines = [];
    if (brief.root) lines.push(`仓库根目录：${brief.root}`);
    const stats = brief.stats && typeof brief.stats === 'object' ? brief.stats : {};
    if (stats.file_count != null) lines.push(`扫描文件数：${stats.file_count}`);
    if (stats.total_lines != null) lines.push(`代码行数：${stats.total_lines}`);
    if (brief.readme_excerpt) {
      lines.push(`README 摘要：${String(brief.readme_excerpt).slice(0, 160)}`);
    }
    lines.forEach((line) => {
      const li = document.createElement('li');
      li.textContent = line;
      highlights.appendChild(li);
    });
  }
  if (empty) empty.hidden = true;
  body.classList.remove('hidden');
  body.hidden = false;
}

/** 步骤 1 主入口：POST /api/projects/analyze {path}。 */
async function piAnalyzeProject() {
  const input = document.getElementById('pi-repo-path');
  const btn = document.getElementById('pi-analyze');
  const repoPath = String(input?.value || '').trim();
  if (!repoPath) {
    showToast('请先填写项目仓库的本机绝对路径', 'error');
    input?.focus();
    return;
  }
  if (btn) btn.disabled = true;
  try {
    const data = await api('/api/projects/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: repoPath }),
    });
    piState.brief = data.brief || null;
    renderProjectBrief(piState.brief);
    showToast(`项目分析完成：${piState.brief?.name || repoPath}`, 'success');
  } catch (err) {
    piState.brief = null;
    renderProjectBrief(null);
    showToast(`项目分析失败：${err.message}`, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

/** 绑定步骤 1 的交互（分析按钮 + 素材点击 / 拖放上传）。 */
function bindProjectIpStepOne() {
  const analyzeBtn = document.getElementById('pi-analyze');
  const repoInput = document.getElementById('pi-repo-path');
  analyzeBtn?.addEventListener('click', () => piAnalyzeProject());
  repoInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      piAnalyzeProject();
    }
  });

  const drop = document.getElementById('pi-asset-drop');
  const fileInput = document.getElementById('pi-asset-input');
  if (!drop) return;
  drop.addEventListener('click', (e) => {
    if (e.target === fileInput) return;
    fileInput?.click();
  });
  drop.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      fileInput?.click();
    }
  });
  drop.addEventListener('dragover', (e) => {
    e.preventDefault();
    drop.classList.add('dragover');
  });
  drop.addEventListener('dragleave', () => drop.classList.remove('dragover'));
  drop.addEventListener('drop', (e) => {
    e.preventDefault();
    drop.classList.remove('dragover');
    const files = e.dataTransfer?.files;
    if (files?.length) piUploadAssetFiles(files);
  });
  fileInput?.addEventListener('change', () => {
    if (fileInput.files?.length) piUploadAssetFiles(fileInput.files);
    fileInput.value = '';
  });
}

/** 绑定 Studio 模式切换器：两个按钮 + 启动时按 localStorage 恢复。 */
function bindStudioModeSwitch() {
  // T15b：init 入口整体 try —— 模式切换器节点缺失时不得把 bindEvents/boot 打断。
  try {
    document.querySelectorAll('.studio-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => switchStudioMode(btn.dataset.mode));
    });
  } catch (err) {
    piDomWarn(`模式切换按钮绑定失败：${err && err.message ? err.message : err}`);
  }
  // switchStudioMode 内部已 try 包裹 + 视图/容器惰性创建，这里再兜一层保险。
  try {
    switchStudioMode(piState.mode);
  } catch (err) {
    piDomWarn(`Studio 模式恢复失败，已使用默认布局：${err && err.message ? err.message : err}`);
  }
}
// ── Navigation ───────────────────────────────────────────────────────────────

function switchView(viewName) {
  // T18a-2：project-ip 模式下导航 tab 只记底层子视图，绝不把 VibeMotion 视图
  // 叠加显示到 pi 三步流旁边（互斥不破）。
  if (piRequestViewSwitch(viewName)) return;
  state.view = viewName;
  document.querySelectorAll('.view').forEach((v) => v.classList.remove('active'));
  piSetNodeActive(document.getElementById(`view-${viewName}`), true);
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.view === viewName);
  });

  if (viewName === 'creator') {
    renderCreatorWaveform();
  } else if (viewName === 'extractor') {
    populateBgmSelects();
  } else if (viewName === 'skills') {
    loadSkills().then(renderSkills);
  } else if (viewName === 'workspace') {
    renderWorkspace();
  } else if (viewName === 'history') {
    Promise.all([loadJobs(), loadRenders()]).then(renderHistory);
  }
}

// ── Audio Playback & Waveform Canvas ─────────────────────────────────────────

function toggleAudio(url, onUpdate) {
  if (!url) return;
  if (state.playingAudioUrl === url && !audioEl.paused) {
    audioEl.pause();
    updatePlayButtons();
    return;
  }
  if (state.playingAudioUrl !== url) {
    audioEl.src = url;
    state.playingAudioUrl = url;
  }
  audioEl.play().catch(() => toast('音频播放被浏览器拦截，请再点一次'));
  updatePlayButtons();
  startPlayheadLoop();
  if (onUpdate) onUpdate();
}

function seekAudioTo(url, ratio, duration) {
  if (!url || !duration) return;
  if (state.playingAudioUrl !== url) {
    audioEl.src = url;
    state.playingAudioUrl = url;
  }
  audioEl.currentTime = Math.max(0, Math.min(duration - 0.1, ratio * duration));
  audioEl.play().catch(() => {});
  updatePlayButtons();
  startPlayheadLoop();
}

function updatePlayButtons() {
  const playing = !audioEl.paused && state.playingAudioUrl;
  const creatorBgm = state.bgms.find((b) => b.id === state.selectedCreatorBgmId);
  const btnCreator = document.getElementById('btnCreatorPlay');
  if (btnCreator) {
    const isThis = playing && creatorBgm && state.playingAudioUrl === creatorBgm.audioUrl;
    btnCreator.textContent = isThis
      ? '❚❚ 暂停试听'
      : creatorBgm?.isAccompaniment
      ? '▶ 试听纯伴奏'
      : '▶ 试听当前音乐';
  }
  const btnCreatorOrig = document.getElementById('btnCreatorPlayOrig');
  if (btnCreatorOrig && creatorBgm?.originalAudioUrl) {
    const isOrig = playing && state.playingAudioUrl === creatorBgm.originalAudioUrl;
    btnCreatorOrig.textContent = isOrig ? '❚❚ 暂停原音' : '⇄ 对比原音';
  }
  const btnWs = document.getElementById('btnWsPlay');
  if (btnWs && state.activeTemplate) {
    const isThis = playing && state.playingAudioUrl === state.activeTemplate.bgm.audioUrl;
    btnWs.textContent = isThis ? '❚❚ 暂停模版 BGM' : '▶ 试听模版 BGM';
  }
  document.querySelectorAll('[data-play-url]').forEach((btn) => {
    const isThis = playing && btn.dataset.playUrl === state.playingAudioUrl;
    btn.textContent = isThis ? '❚❚ 暂停' : '▶ 试听';
  });
}

function startPlayheadLoop() {
  if (state.rafId) cancelAnimationFrame(state.rafId);
  const tick = () => {
    if (state.view === 'creator') renderCreatorWaveform();
    if (state.view === 'workspace') renderWorkspaceWaveform();
    if (!audioEl.paused) {
      state.rafId = requestAnimationFrame(tick);
    }
  };
  state.rafId = requestAnimationFrame(tick);
}

audioEl.addEventListener('ended', updatePlayButtons);
audioEl.addEventListener('pause', updatePlayButtons);

function drawWaveformCanvas(canvas, analysis, options = {}) {
  if (!canvas || !analysis) return;
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  const width = Math.max(300, Math.floor(rect.width || canvas.width));
  const height = Math.floor(canvas.height);
  canvas.width = width * dpr;
  canvas.height = height * dpr;
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);

  const duration = Math.max(1, Number(analysis.duration || 1));
  const waveform = analysis.waveform || [];
  const sections = options.slots || analysis.sections || [];
  const downbeats = analysis.downbeats || [];

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = '#06080d';
  ctx.fillRect(0, 0, width, height);

  // 1. 段落背景色带
  sections.forEach((sec, idx) => {
    const start = Number(sec.startSec || 0);
    const end = Number(sec.endSec || duration);
    const x0 = (start / duration) * width;
    const x1 = (end / duration) * width;
    const role = sec.musicalRole || sec.role || 'explain';
    const color = ROLE_COLORS[role] || '#E3B35A';

    ctx.fillStyle = `${color}18`;
    ctx.fillRect(x0, 0, Math.max(1, x1 - x0), height);

    // 顶部色条
    ctx.fillStyle = color;
    ctx.fillRect(x0, 0, Math.max(1, x1 - x0), 3);

    // 段落分隔线
    if (idx > 0) {
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.22)';
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(x0, 0);
      ctx.lineTo(x0, height);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // 段落标签
    if (!options.mini && x1 - x0 > 54) {
      ctx.fillStyle = color;
      ctx.font = '600 11px -apple-system, BlinkMacSystemFont, sans-serif';
      const label = sec.sceneType
        ? `#${idx + 1} ${SCENE_TYPE_LABELS[sec.sceneType] || sec.sceneType}`
        : (sec.label || role);
      ctx.fillText(label, x0 + 6, 18);
    }
  });

  // 2. 小节强拍刻度线
  if (!options.mini) {
    ctx.strokeStyle = 'rgba(227, 179, 90, 0.16)';
    ctx.lineWidth = 1;
    downbeats.forEach((t) => {
      const x = (t / duration) * width;
      ctx.beginPath();
      ctx.moveTo(x, height - 14);
      ctx.lineTo(x, height);
      ctx.stroke();
    });
  }

  // 3. 波形柱状图
  const midY = options.mini ? height * 0.54 : height * 0.58;
  const maxAmp = options.mini ? height * 0.38 : height * 0.33;
  const barCount = waveform.length || 1;
  const step = width / barCount;

  const isThisAudio = options.audioUrl && state.playingAudioUrl === options.audioUrl;
  const playRatio = isThisAudio ? audioEl.currentTime / duration : -1;

  for (let i = 0; i < barCount; i++) {
    const val = Math.max(0.06, Number(waveform[i] || 0));
    const h = val * maxAmp;
    const x = i * step;
    const ratio = i / barCount;
    const played = playRatio >= 0 && ratio <= playRatio;
    ctx.fillStyle = played ? '#F4CF83' : 'rgba(227, 179, 90, 0.52)';
    ctx.fillRect(x, midY - h, Math.max(1.2, step - 1.2), h * 2);
  }

  // 4. 播放游标
  if (playRatio >= 0 && playRatio <= 1) {
    const px = playRatio * width;
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(px, 0);
    ctx.lineTo(px, height);
    ctx.stroke();
  }
}

// ── Health & Initial Data ────────────────────────────────────────────────────

async function loadHealth() {
  const pills = document.getElementById('healthPills');
  try {
    const h = await api('/api/health');
    state.hasYtDlp = Boolean(h.hasYtDlp);
    state.hasDemucs = Boolean(h.hasDemucs);
    const optDemucs = document.getElementById('optDemucsEngine');
    if (optDemucs) {
      optDemucs.textContent = h.hasDemucs
        ? 'Demucs AI 棚级分离（已就绪 ✓）'
        : 'Demucs AI 棚级分离（未安装，需 pip install demucs）';
    }
    pills.innerHTML = `
      <span class="pill ${h.hasDeepSeekKey ? 'pill-ok' : 'pill-warn'}">
        ${h.hasDeepSeekKey ? '● DeepSeek 已就绪' : '○ 演示模式（未配 DeepSeek Key）'}
      </span>
      <span class="pill ${h.hasFfmpeg && h.hasRemotion ? 'pill-ok' : 'pill-warn'}">
        ${h.hasFfmpeg && h.hasRemotion ? '● 渲染管线就绪' : '○ 缺少渲染组件'}
      </span>
    `;
    const ytHint = document.getElementById('ytDlpHint');
    if (ytHint) {
      ytHint.textContent = h.hasYtDlp
        ? '✓ 已检测到 yt-dlp，支持 B站 / YouTube / 直链视频直接拆解'
        : '提示：直链 MP4 可直接解析；解析 B站/YouTube 链接需先安装 yt-dlp（brew install yt-dlp 或 .venv/bin/pip install yt-dlp）';
    }
  } catch {
    pills.innerHTML = `<span class="pill pill-warn">服务连接异常</span>`;
  }
}

async function loadBgms() {
  const data = await api('/api/bgm');
  state.bgms = data.items || [];
  if (!state.selectedCreatorBgmId && state.bgms.length > 0) {
    state.selectedCreatorBgmId = state.bgms[0].id;
  }
  renderCreatorBgmList();
  renderCreatorWaveform();
  populateBgmSelects();
}

async function loadTemplates() {
  const data = await api('/api/templates');
  state.templates = data.items || [];
  renderGenreFilters();
  renderTemplateGallery();
}

async function loadThemes() {
  const data = await api('/api/themes');
  state.themes = data.items || [];
  renderThemePickers();
  populateWorkspaceThemeSelect();
}

function renderThemePicker(containerId, currentValue, onSelect) {
  const box = document.getElementById(containerId);
  if (!box) return;
  box.innerHTML = state.themes
    .map((t) => {
      const active = t.id === currentValue;
      const dots = (t.swatches || [])
        .slice(0, 4)
        .map((c) => `<span class="theme-option-dot" style="background:${esc(c)}"></span>`)
        .join('');
      return `
        <button type="button" class="theme-option ${active ? 'active' : ''}" data-theme-id="${esc(t.id)}">
          <div class="theme-option-swatches">${dots}</div>
          <div class="theme-option-name">${esc(t.name)}</div>
          <div class="theme-option-sub">${esc(t.subtitle)}</div>
        </button>
      `;
    })
    .join('');

  box.querySelectorAll('[data-theme-id]').forEach((btn) => {
    btn.addEventListener('click', () => {
      onSelect(btn.dataset.themeId);
      renderThemePicker(containerId, btn.dataset.themeId, onSelect);
    });
  });
}

function renderThemePickers() {
  renderThemePicker('creatorThemePicker', state.creatorVisualStyle, (id) => {
    state.creatorVisualStyle = id;
    vmSyncFromExistingStylePicker(id);
  });
  renderThemePicker('extractorThemePicker', state.extractorVisualStyle, (id) => {
    state.extractorVisualStyle = id;
    vmSyncFromExistingStylePicker(id);
  });
  if (typeof renderVmStyleGrid === 'function') renderVmStyleGrid();
}

function populateWorkspaceThemeSelect() {
  state.workspaceVisualStyle = state.activeTemplate?.styleProfile?.visualStyle || 'auto';
  renderThemePicker('wsThemePicker', state.workspaceVisualStyle, (id) => {
    state.workspaceVisualStyle = id;
    vmSyncFromExistingStylePicker(id);
  });
  if (typeof renderVmStyleGrid === 'function') renderVmStyleGrid();
}

async function loadSkills() {
  const data = await api('/api/skills');
  state.skills = data.items || [];
  const badge = document.getElementById('skillsBadge');
  if (badge) badge.textContent = String(state.skills.length);
  populateWorkspaceSkillSelect();
}

async function loadJobs() {
  const data = await api('/api/jobs');
  state.jobs = data.items || [];
  document.getElementById('jobsBadge').textContent = String(state.jobs.length);
}

function populateBgmSelects() {
  const exSel = document.getElementById('extractBgmSelect');
  if (exSel) {
    const cur = exSel.value;
    exSel.innerHTML =
      `<option value="">默认：剥离原视频人声，提取纯伴奏并分析</option>` +
      `<option value="__raw__">保留原视频完整音轨（不剥离人声）</option>` +
      state.bgms
        .map((b) => `<option value="${esc(b.id)}">替换为：${esc(b.title)} (${b.analysis.bpm} BPM)</option>`)
        .join('');
    if (cur) exSel.value = cur;
  }
  const wsSel = document.getElementById('wsSwapBgmSelect');
  if (wsSel && state.activeTemplate) {
    wsSel.innerHTML = state.bgms
      .map(
        (b) =>
          `<option value="${esc(b.id)}" ${b.id === state.activeTemplate.bgm.id ? 'selected' : ''}>${esc(b.title)} (${b.analysis.bpm} BPM)</option>`
      )
      .join('');
  }
}

function populateWorkspaceSkillSelect() {
  const sel = document.getElementById('wsSkillSelect');
  if (!sel) return;
  const tplSkillId = state.activeTemplate?.skillId || '';
  sel.innerHTML =
    `<option value="none">不挂载额外 Skill（仅用模版）</option>` +
    state.skills
      .map(
        (s) =>
          `<option value="${esc(s.id)}" ${s.id === tplSkillId ? 'selected' : ''}>✦ ${esc(s.name)}（${esc(s.artTechnique?.drawingStyle || s.category)}）</option>`
      )
      .join('');
}

// ── 1. Template Gallery ──────────────────────────────────────────────────────

function renderGenreFilters() {
  const genres = ['all', ...new Set(state.templates.map((t) => t.category).filter(Boolean))];
  const wrap = document.getElementById('genreFilters');
  wrap.innerHTML = genres
    .map(
      (g) => `
      <button class="filter-pill ${state.genreFilter === g ? 'active' : ''}" data-genre="${esc(g)}">
        ${g === 'all' ? '全部风格' : esc(g)}
      </button>
    `
    )
    .join('');

  wrap.querySelectorAll('.filter-pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.genreFilter = btn.dataset.genre;
      renderGenreFilters();
      renderTemplateGallery();
    });
  });
}

function renderTemplateGallery() {
  const grid = document.getElementById('templateGrid');
  const filtered =
    state.genreFilter === 'all'
      ? state.templates
      : state.templates.filter((t) => t.category === state.genreFilter);

  document.getElementById('templateCountLabel').textContent = `共 ${filtered.length} 套音乐节拍模版`;

  if (!filtered.length) {
    grid.innerHTML = `<div class="empty-state"><p class="muted">暂无该分类模版，点击右上角「用音乐制作新模版」创建一个吧。</p></div>`;
    return;
  }

  grid.innerHTML = filtered
    .map((tpl) => {
      const a = tpl.bgm.analysis;
      const totalDur = Math.max(1, Number(a.duration || 1));
      const bars = (tpl.slots || [])
        .map((s) => {
          const pct = Math.max(8, (Number(s.targetDurationSec || 5) / totalDur) * 100);
          const color = ROLE_COLORS[s.musicalRole] || '#E3B35A';
          return `<div class="slot-bar" style="width:${pct}%;background:${color}" title="${esc(s.musicalLabel || s.musicalRole)} (${s.targetDurationSec}s)"></div>`;
        })
        .join('');

      return `
        <article class="template-card" data-tpl-id="${esc(tpl.id)}">
          <div class="card-top">
            <div>
              <span class="card-category">${esc(tpl.category || '音乐模版')}${tpl.aiEnhanced ? ' · AI 定制' : ''}</span>
              <h3 class="card-title">${esc(tpl.name)}</h3>
            </div>
            ${
              tpl.isStarter
                ? ''
                : `<button class="btn btn-danger-ghost btn-sm" data-delete-tpl="${esc(tpl.id)}" title="删除模版">✕</button>`
            }
          </div>

          <p class="card-desc">${esc(tpl.description)}</p>

          <div class="mini-wave-box">
            <div class="mini-wave-meta">
              <span>♪ <strong>${esc(tpl.bgm.title)}</strong></span>
              <span>${a.bpm} BPM · ${fmtSec(a.duration)}</span>
            </div>
            <canvas class="mini-wave-canvas" id="mini-wave-${esc(tpl.id)}" width="340" height="44"></canvas>
            <div class="slot-pills">${bars}</div>
          </div>

          <div class="card-stats">
            <span class="stat-chip">${tpl.slots.length} 幕强拍卡点</span>
            <span class="stat-chip">${esc(tpl.styleProfile.mediumPreference)}</span>
            ${tpl.skillName ? `<span class="stat-chip" style="color:var(--gold-bright)">✦ Skill: ${esc(tpl.skillName)}</span>` : `<span class="stat-chip">${esc(tpl.styleProfile.language)}</span>`}
          </div>

          <div class="card-actions">
            <button class="btn btn-ghost btn-sm" data-play-url="${esc(tpl.bgm.audioUrl)}">▶ 试听</button>
            <button class="btn btn-gold btn-sm" data-enter-tpl="${esc(tpl.id)}">进入模版直接创作 →</button>
          </div>
        </article>
      `;
    })
    .join('');

  // 绘制每张卡片的迷你波形
  filtered.forEach((tpl) => {
    const canvas = document.getElementById(`mini-wave-${tpl.id}`);
    drawWaveformCanvas(canvas, tpl.bgm.analysis, { mini: true, slots: tpl.slots });
  });

  grid.querySelectorAll('[data-play-url]').forEach((btn) => {
    btn.addEventListener('click', () => toggleAudio(btn.dataset.playUrl));
  });

  grid.querySelectorAll('[data-enter-tpl]').forEach((btn) => {
    btn.addEventListener('click', () => enterTemplateWorkspace(btn.dataset.enterTpl));
  });

  grid.querySelectorAll('[data-delete-tpl]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.dataset.deleteTpl;
      if (!confirm('确定要删除这个自定义模版吗？')) return;
      try {
        await api(`/api/templates/${id}`, { method: 'DELETE' });
        if (state.activeTemplate?.id === id) state.activeTemplate = null;
        await loadTemplates();
        toast('模版已删除');
      } catch (err) {
        toast(err.message);
      }
    });
  });

  updatePlayButtons();
}

// ── 2. Template Creator ──────────────────────────────────────────────────────

function renderCreatorBgmList() {
  const list = document.getElementById('bgmList');
  document.getElementById('bgmCountText').textContent = `${state.bgms.length} 首可用`;
  list.innerHTML = state.bgms
    .map((b) => {
      const selected = b.id === state.selectedCreatorBgmId;
      const canSeparate = !b.isPreset && !b.isAccompaniment;
      return `
        <div class="bgm-item ${selected ? 'selected' : ''}" data-select-bgm="${esc(b.id)}">
          <div style="min-width:0">
            <div class="bgm-item-title">
              ${b.isPreset ? '◈ ' : b.isAccompaniment ? '✂ ' : '↑ '}${esc(b.title)}
              ${b.isAccompaniment ? '<span class="badge-acc">纯伴奏</span>' : ''}
            </div>
            <div class="bgm-item-sub">${esc(b.genre)} · ${b.analysis.bpm} BPM · ${fmtSec(b.analysis.duration)}</div>
          </div>
          <div class="bgm-item-actions">
            ${
              canSeparate
                ? `<button type="button" class="btn btn-ghost btn-sm" data-sep-bgm="${esc(b.id)}" title="剥离人声，生成纯净伴奏并重新分析节拍">✂ 去人声</button>`
                : ''
            }
            <button type="button" class="btn btn-ghost btn-sm" data-play-url="${esc(b.audioUrl)}">▶ 试听</button>
          </div>
        </div>
      `;
    })
    .join('');

  list.querySelectorAll('[data-select-bgm]').forEach((item) => {
    item.addEventListener('click', (e) => {
      if (e.target.closest('[data-play-url]') || e.target.closest('[data-sep-bgm]')) return;
      state.selectedCreatorBgmId = item.dataset.selectBgm;
      renderCreatorBgmList();
      renderCreatorWaveform();
    });
  });

  list.querySelectorAll('[data-play-url]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      toggleAudio(btn.dataset.playUrl);
    });
  });

  list.querySelectorAll('[data-sep-bgm]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.stopPropagation();
      const id = btn.dataset.sepBgm;
      const engine = document.getElementById('bgmSepEngineSelect')?.value || 'auto';
      btn.disabled = true;
      btn.textContent = '分离中…';
      try {
        const data = await api(`/api/bgm/${id}/separate`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ engine }),
        });
        state.selectedCreatorBgmId = data.item.id;
        await loadBgms();
        const red = data.item.separation?.vocalReductionDb ?? 0;
        toast(`伴奏分割完成！人声衰减 ${red} dB，分析得 ${data.item.analysis.bpm} BPM`, 4200);
      } catch (err) {
        toast(`伴奏分离失败：${err.message}`, 4500);
        btn.disabled = false;
        btn.textContent = '✂ 去人声';
      }
    });
  });

  updatePlayButtons();
}

function renderCreatorWaveform() {
  const bgm = state.bgms.find((b) => b.id === state.selectedCreatorBgmId);
  if (!bgm) return;
  const a = bgm.analysis;
  document.getElementById('creatorBgmTitle').textContent = bgm.title;
  document.getElementById('creatorBgmTags').innerHTML = (a.moodTags || [])
    .map((t) => `<span class="tag-sm">${esc(t)}</span>`)
    .join('');
  document.getElementById('creatorBgmStats').innerHTML = `
    <span>${a.bpm} BPM</span>
    <span>·</span>
    <span>${fmtSec(a.duration)}</span>
    <span>·</span>
    <span>${a.sections.length} 个自然段落</span>
  `;

  const origBtn = document.getElementById('btnCreatorPlayOrig');
  const sepBanner = document.getElementById('creatorSepBanner');
  if (origBtn) origBtn.classList.toggle('hidden', !bgm.originalAudioUrl);
  if (sepBanner) {
    if (bgm.separation?.note) {
      sepBanner.classList.remove('hidden');
      sepBanner.textContent = `✂ ${bgm.separation.engineLabel}：${bgm.separation.note}`;
    } else {
      sepBanner.classList.add('hidden');
    }
  }

  const canvas = document.getElementById('creatorWaveformCanvas');
  drawWaveformCanvas(canvas, a, { audioUrl: bgm.audioUrl });

  document.getElementById('creatorSectionLegend').innerHTML = a.sections
    .map((s) => {
      const color = ROLE_COLORS[s.role] || '#E3B35A';
      return `
        <span class="legend-item">
          <span class="legend-dot" style="background:${color}"></span>
          ${esc(s.label)} (${fmtSec(s.startSec)}–${fmtSec(s.endSec)})
        </span>
      `;
    })
    .join('');

  updatePlayButtons();
}

async function handleBgmUpload(file) {
  if (!file) return;
  const separateVocals = Boolean(document.getElementById('bgmSeparateCheckbox')?.checked);
  const engine = document.getElementById('bgmSepEngineSelect')?.value || 'auto';
  const statusEl = document.getElementById('uploadStatus');
  statusEl.classList.remove('hidden');
  statusEl.textContent = separateVocals
    ? `正在从《${file.name}》分割纯伴奏（去人声）并分析真实节拍…`
    : `正在上传并分析《${file.name}》的真实节拍与能量曲线…`;
  try {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('title', file.name.replace(/\.[^.]+$/, ''));
    fd.append('separateVocals', separateVocals ? 'true' : 'false');
    fd.append('engine', engine);
    const data = await api('/api/bgm/upload', { method: 'POST', body: fd });
    state.selectedCreatorBgmId = data.item.id;
    await loadBgms();
    const sepMsg = data.item.separation
      ? `人声衰减 ${data.item.separation.vocalReductionDb} dB，`
      : '';
    toast(
      `伴奏准备完成：${sepMsg}${data.item.analysis.bpm} BPM，识别到 ${data.item.analysis.sections.length} 个段落`,
      4200
    );
  } catch (err) {
    toast(`处理失败：${err.message}`, 4800);
  } finally {
    statusEl.classList.add('hidden');
  }
}

// ── 3. Template Workspace (Direct Content Generation) ────────────────────────

function enterTemplateWorkspace(templateId) {
  const tpl = state.templates.find((t) => t.id === templateId);
  if (!tpl) return;
  state.activeTemplate = tpl;
  switchView('workspace');
}

function renderWorkspace() {
  const emptyEl = document.getElementById('workspaceEmpty');
  const activeEl = document.getElementById('workspaceActive');
  const tpl = state.activeTemplate;

  if (!tpl) {
    emptyEl.classList.remove('hidden');
    activeEl.classList.add('hidden');
    return;
  }

  emptyEl.classList.add('hidden');
  activeEl.classList.remove('hidden');

  const a = tpl.bgm.analysis;
  document.getElementById('wsCategory').textContent = `${tpl.category} · ${tpl.styleProfile.visualTheme}`;
  document.getElementById('wsTitle').textContent = tpl.name;
  document.getElementById('wsDescription').textContent = tpl.description;
  document.getElementById('wsBgmStats').innerHTML = `
    <span>♪ ${esc(tpl.bgm.title)}</span>
    <span>·</span>
    <span>${a.bpm} BPM</span>
    <span>·</span>
    <span>${tpl.slots.length} 幕强拍对齐</span>
  `;

  renderWorkspaceWaveform();
  populateBgmSelects();
  populateWorkspaceThemeSelect();
  populateWorkspaceSkillSelect();

  document.getElementById('wsSlotsStrip').innerHTML = tpl.slots
    .map((slot, idx) => {
      const color = ROLE_COLORS[slot.musicalRole] || '#E3B35A';
      return `
        <div class="slot-card" style="border-top-color:${color}">
          <div class="slot-head">
            <span class="slot-time">${fmtSec(slot.startSec)}–${fmtSec(slot.endSec)}</span>
            <span class="tag-sm">${SCENE_TYPE_LABELS[slot.sceneType] || slot.sceneType}</span>
          </div>
          <div class="slot-role">第 ${idx + 1} 幕 · ${esc(slot.musicalLabel || slot.musicalRole)}</div>
          <div class="slot-meta">约 ${slot.narrationWordBudget} 字 · ${esc(slot.composition)} / ${esc(slot.camera)}</div>
          <div class="slot-hint">${esc(slot.promptHint)}</div>
        </div>
      `;
    })
    .join('');

  updatePlayButtons();
}

function renderWorkspaceWaveform() {
  const tpl = state.activeTemplate;
  if (!tpl) return;
  const canvas = document.getElementById('wsWaveformCanvas');
  drawWaveformCanvas(canvas, tpl.bgm.analysis, {
    slots: tpl.slots,
    audioUrl: tpl.bgm.audioUrl,
  });
}

function renderJobMonitor(job) {
  const panel = document.getElementById('jobMonitorPanel');
  panel.classList.remove('hidden');

  document.getElementById('jobMonitorTitle').textContent = `《${job.topic}》 · ${job.templateName}`;
  const badge = document.getElementById('jobStatusBadge');
  badge.className = `status-badge ${job.status}`;
  badge.textContent =
    job.status === 'completed'
      ? '已完成'
      : job.status === 'failed'
      ? '失败'
      : job.status === 'running'
      ? '生成中'
      : '排队中';

  document.getElementById('jobProgressFill').style.width = `${job.progress || 0}%`;
  document.getElementById('jobProgressMsg').textContent = job.message || '';
  document.getElementById('jobProgressPct').textContent = `${job.progress || 0}%`;

  const logsEl = document.getElementById('jobLogsList');
  logsEl.innerHTML = (job.logs || [])
    .map((l) => `<div>[${esc(l.time)}] ${esc(l.message)}</div>`)
    .join('');
  logsEl.scrollTop = logsEl.scrollHeight;

  const resultArea = document.getElementById('jobResultArea');
  const videoStage = document.getElementById('jobVideoStage');
  const scenesEl = document.getElementById('jobScenesList');

  if (job.status === 'completed' && job.result) {
    resultArea.classList.remove('hidden');
    if (job.result.videoUrl) {
      videoStage.classList.remove('hidden');
      const player = document.getElementById('jobVideoPlayer');
      if (player.dataset.src !== job.result.videoUrl) {
        player.src = job.result.videoUrl;
        player.dataset.src = job.result.videoUrl;
      }
      document.getElementById('jobVideoMeta').textContent = `${job.result.durationSeconds}s · ${job.result.bpm} BPM · ${job.result.shotCount} 个导演镜头`;
      const dl = document.getElementById('jobDownloadLink');
      dl.href = job.result.videoUrl;
      dl.download = job.result.outputFilename || 'explainer.mp4';
    } else {
      videoStage.classList.add('hidden');
    }

    scenesEl.innerHTML = (job.result.scenes || [])
      .map((s, idx) => {
        const ba = s.beatAlignment || {};
        return `
          <div class="scene-result-card">
            <div class="scene-result-head">
              <span class="scene-result-title">第 ${idx + 1} 幕 · ${esc(s.title)}</span>
              <span class="scene-result-beat">强拍 ${fmtSec(ba.actualStartSec)}–${fmtSec(ba.actualEndSec)}</span>
            </div>
            <p class="scene-result-text">${esc(s.narration)}</p>
            ${typeof vmShotBadgesHtml === 'function' ? vmShotBadgesHtml(s, idx, true) : ''}
          </div>
        `;
      })
      .join('');
    if (typeof renderVmJobShotBadges === 'function') renderVmJobShotBadges(job);
  } else {
    resultArea.classList.add('hidden');
  }
}

function startPollingJob(jobId) {
  state.activeJobId = jobId;
  if (state.pollTimer) clearInterval(state.pollTimer);

  const poll = async () => {
    try {
      const data = await api(`/api/jobs/${jobId}`);
      const job = data.job;
      renderJobMonitor(job);
      if (job.status === 'completed' || job.status === 'failed') {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        document.getElementById('btnGenerateVideo').disabled = false;
        loadJobs();
        if (job.status === 'completed') {
          toast('视频已按音乐节拍生成完成！');
        } else {
          toast(`生成失败：${job.error || '请查看日志'}`, 5000);
        }
      }
    } catch {
      // 暂时网络抖动忽略
    }
  };
  poll();
  state.pollTimer = setInterval(poll, 1600);
}

// ── 2.5 Video Extractor & Skill Library ──────────────────────────────────────

function renderExtractionResult(data) {
  state.lastExtraction = data;
  document.getElementById('extractResultEmpty').classList.add('hidden');
  document.getElementById('extractResultBody').classList.remove('hidden');

  const { template, skill, analysis } = data;
  const art = skill.artTechnique;
  const nar = skill.narrativeRules;
  const m = skill.metrics;

  document.getElementById('exResTitle').textContent = `${skill.name}（已同步入库模版 + Skill）`;
  const dl = document.getElementById('exResDownloadSkill');
  dl.href = `/api/skills/${skill.id}/download`;
  dl.download = `${skill.slug}-SKILL.md`;

  document.getElementById('exResKeyframes').innerHTML = (analysis.previewUrls || [])
    .map((u) => `<img src="${esc(u)}" alt="参考视频关键帧" loading="lazy" />`)
    .join('');

  document.getElementById('exResPalette').innerHTML =
    `<span class="muted-sm">提取色板：</span>` +
    (m.palette || [])
      .map((hex) => `<span class="swatch"><span class="swatch-dot" style="background:${esc(hex)}"></span>${esc(hex)}</span>`)
      .join('');

  document.getElementById('exResStats').innerHTML = `
    <span class="stat-chip">${m.bpm} BPM</span>
    <span class="stat-chip">${m.shotCount} 个切镜 · 均长 ${m.avgShotSec}s</span>
    <span class="stat-chip">节拍切镜重合 ${Math.round((m.beatSyncRatio || 0) * 100)}%</span>
    <span class="stat-chip">留白率 ${Math.round((m.negativeSpaceRatio || 0) * 100)}%</span>
    ${
      analysis.separation
        ? `<span class="stat-chip" style="color:var(--cyan)">✂ 纯伴奏已分离 (-${analysis.separation.vocalReductionDb} dB 人声)</span>`
        : ''
    }
  `;

  document.getElementById('exResCraftBox').innerHTML = `
    <div class="craft-row"><strong>学到的绘画流派：</strong>${esc(art.drawingStyle)}（推荐媒介：<code>${esc(art.medium)}</code>）</div>
    <div class="craft-row"><strong>分层上色画法：</strong>${esc(art.layeringStyle)}</div>
    <div class="craft-row"><strong>构图与留白法则：</strong>${esc(art.compositionGrammar)}</div>
    <div class="craft-row"><strong>绘制与运镜动画：</strong>${esc(art.animationGrammar)}</div>
    <div class="craft-row"><strong>开篇钩子与节奏：</strong>${esc(nar.hookFormula)}；${esc(nar.pacingRules)}</div>
    <div class="craft-prompt"><strong>已写入 Skill 的 SVG 绘画指令：</strong><br/>${esc(art.svgCraftPrompt)}</div>
  `;

  document.getElementById('exResEnterWorkspace').onclick = () => {
    enterTemplateWorkspace(template.id);
  };
}

function renderSkills() {
  const grid = document.getElementById('skillsGrid');
  if (!state.skills.length) {
    grid.innerHTML = `
      <div class="empty-state" style="grid-column:1/-1">
        <div class="empty-icon">✦</div>
        <h3>还没有提取过 Skill</h3>
        <p class="muted">点击右上角「从参考视频提取新 Skill」，上传一条参考视频即可同时学到它的绘画技法、构图留白与剪辑卡点规范。</p>
      </div>
    `;
    return;
  }

  grid.innerHTML = state.skills
    .map((sk) => {
      const art = sk.artTechnique || {};
      const m = sk.metrics || {};
      const frames = (sk.previewUrls || [])
        .map((u) => `<img src="${esc(u)}" alt="关键帧" loading="lazy" />`)
        .join('');
      const swatches = (m.palette || [])
        .map((hex) => `<span class="swatch"><span class="swatch-dot" style="background:${esc(hex)}"></span>${esc(hex)}</span>`)
        .join('');

      return `
        <article class="skill-card">
          <div class="card-top">
            <div>
              <span class="card-category">${esc(sk.category || '视频拆解 Skill')}${sk.aiEnhanced ? ' · AI 提炼' : ''}</span>
              <h3 class="card-title">${esc(sk.name)}</h3>
            </div>
            <button class="btn btn-danger-ghost btn-sm" data-delete-skill="${esc(sk.id)}" title="删除 Skill">✕</button>
          </div>
          <p class="card-desc">${esc(sk.description)}</p>
          ${frames ? `<div class="keyframes-grid">${frames}</div>` : ''}
          ${swatches ? `<div class="palette-row">${swatches}</div>` : ''}
          <div class="card-stats">
            <span class="stat-chip">${esc(art.drawingStyle || '')}</span>
            <span class="stat-chip">${m.bpm || 110} BPM</span>
            <span class="stat-chip">均镜 ${m.avgShotSec || 4}s</span>
            <span class="stat-chip">留白 ${Math.round((m.negativeSpaceRatio || 0.45) * 100)}%</span>
          </div>
          <details class="log-drawer">
            <summary>查看完整 SKILL.md 内容</summary>
            <pre class="skill-md-pre">${esc(sk.skillMarkdown || '')}</pre>
          </details>
          <div class="card-actions">
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-ghost btn-sm" data-copy-skill="${esc(sk.id)}">复制 SKILL.md</button>
              <a class="btn btn-ghost btn-sm" href="/api/skills/${esc(sk.id)}/download" download="${esc(sk.slug)}-SKILL.md">↓ 下载</a>
            </div>
            ${
              sk.templateId
                ? `<button class="btn btn-gold btn-sm" data-use-skill-tpl="${esc(sk.templateId)}">用关联模版创作 →</button>`
                : ''
            }
          </div>
        </article>
      `;
    })
    .join('');

  grid.querySelectorAll('[data-copy-skill]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const sk = state.skills.find((x) => x.id === btn.dataset.copySkill);
      if (!sk?.skillMarkdown) return;
      await navigator.clipboard.writeText(sk.skillMarkdown);
      toast('已复制完整 SKILL.md 到剪贴板！');
    });
  });

  grid.querySelectorAll('[data-use-skill-tpl]').forEach((btn) => {
    btn.addEventListener('click', () => enterTemplateWorkspace(btn.dataset.useSkillTpl));
  });

  grid.querySelectorAll('[data-delete-skill]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      if (!confirm('确定删除这个 Skill 吗？')) return;
      try {
        await api(`/api/skills/${btn.dataset.deleteSkill}`, { method: 'DELETE' });
        await loadSkills();
        renderSkills();
        toast('Skill 已删除');
      } catch (err) {
        toast(err.message);
      }
    });
  });
}

// ── 生成记录只读回读（T14b）───────────────────────────────────────────────────
//
// 数据来源两条：① GET /api/jobs（模版生成任务，含分镜与成片状态）；
// ② GET /api/renders（只读扫描 remotion/out 下的成片产物，文件名 + 大小）。
// 两条都走 apiFetch 封装（api() 内部即 apiFetch），因此服务未启动 / 断网 / 超时
// 会被统一转成 API_UNREACHABLE 错误，由本段渲染成「错误态 + 重试按钮」，
// 绝不与「列表为空」混淆。

/**
 * 惰性补齐成片只读列表容器 ``#renderList``（本任务仅允许改 app.js，
 * 故不预置 DOM：容器缺失时插入到 ``#view-history`` 的 ``#historyList`` 之后，幂等）。
 */
function ensureRenderListBox() {
  let box = document.getElementById('renderList');
  if (box) return box;
  const view = document.getElementById('view-history');
  if (!view) return null;
  box = document.createElement('div');
  box.id = 'renderList';
  box.className = 'history-list render-list';
  const anchor = document.getElementById('historyList');
  if (anchor && anchor.parentNode) {
    anchor.parentNode.insertBefore(box, anchor.nextSibling);
  } else {
    view.appendChild(box);
  }
  return box;
}

/** 拉取成片只读列表；失败时把错误挂到 state.rendersError，不抛给调用方。 */
async function loadRenders() {
  try {
    const data = await api('/api/renders');
    state.renders = Array.isArray(data.items) ? data.items : [];
    state.rendersError = '';
  } catch (err) {
    // 保留上一次成功的结果（若曾成功过）：错误态只影响提示，不丢已渲染内容
    state.rendersError = err?.message || '成片列表拉取失败';
  }
  return state.renders;
}

/** 渲染成片缩略 + 可播放 <video> 网格（空列表 / 请求失败两态文案严格区分）。 */
function renderRenders() {
  const box = document.getElementById('renderList');
  if (!box) return;
  box.innerHTML = '';

  if (state.rendersError) {
    // 请求失败态：错误文案 + 重试按钮（与「暂无生成记录」空态严格区分）
    box.innerHTML = `
      <div class="empty-state render-error-state">
        <p class="muted" style="color:var(--danger)">成片列表加载失败：${esc(state.rendersError)}</p>
        <button class="btn btn-gold btn-sm" type="button" id="btnRetryRenders">↻ 重试</button>
      </div>`;
    const retry = box.querySelector('#btnRetryRenders');
    if (retry) {
      retry.addEventListener('click', async () => {
        retry.disabled = true;
        retry.textContent = '正在重试…';
        state.rendersError = '';
        await loadRenders();
        renderRenders();
        if (state.rendersError) toast(state.rendersError);
      });
    }
    return;
  }

  if (!state.renders.length) {
    box.innerHTML = `<div class="empty-state"><p class="muted">暂无生成记录</p></div>`;
    return;
  }

  box.innerHTML = state.renders
    .map(
      (item) => `
      <div class="history-card render-card">
        <div class="history-top">
          <div>
            <div class="card-title">${esc(item.filename)}</div>
            <div class="muted-sm">${esc(item.sizeLabel || piFormatBytes(item.size))}</div>
          </div>
          <a class="btn btn-gold btn-sm" href="${esc(item.url)}" download="${esc(item.filename)}">↓ 下载 MP4</a>
        </div>
        <div class="history-video">
          <video controls preload="metadata" src="${esc(item.url)}#t=0.1" poster=""></video>
        </div>
      </div>`,
    )
    .join('');
}

// ── 4. Render History ────────────────────────────────────────────────────────

function renderHistory() {
  const list = document.getElementById('historyList');
  // 成片只读回读区与任务列表是两块独立数据：无论任务列表是否为空，
  // 成片区都要按自己的空态 / 错误态渲染（两者文案严格区分）。
  ensureRenderListBox();
  renderRenders();
  if (!state.jobs.length) {
    list.innerHTML = `<div class="empty-state"><p class="muted">暂无生成记录。去模版库选一个模版，输入主题即可开始生成。</p></div>`;
    return;
  }

  list.innerHTML = state.jobs
    .map((job) => {
      const videoUrl = job.result?.videoUrl;
      const statusText =
        job.status === 'completed'
          ? '已完成'
          : job.status === 'failed'
          ? '失败'
          : job.status === 'running'
          ? `生成中 ${job.progress}%`
          : '排队中';
      return `
        <div class="history-card">
          <div class="history-top">
            <div>
              <div class="card-title">${esc(job.topic)}</div>
              <div class="muted-sm">
                模版：${esc(job.templateName)} · ♪ ${esc(job.bgmTitle)} (${job.bpm} BPM)
                ${job.result ? `· ${job.result.durationSeconds}s · ${job.result.sceneCount} 幕` : ''}
              </div>
            </div>
            <div style="display:flex;align-items:center;gap:10px">
              <span class="status-badge ${esc(job.status)}">${statusText}</span>
              ${
                videoUrl
                  ? `<a class="btn btn-gold btn-sm" href="${esc(videoUrl)}" download="${esc(job.result.outputFilename)}">↓ 下载 MP4</a>`
                  : ''
              }
            </div>
          </div>
          ${
            videoUrl
              ? `<div class="history-video"><video controls preload="metadata" src="${esc(videoUrl)}"></video></div>`
              : job.error
              ? `<p class="muted-sm" style="color:var(--danger);margin-top:8px">${esc(job.error)}</p>`
              : ''
          }
        </div>
      `;
    })
    .join('');
}

// ── Event Bindings ───────────────────────────────────────────────────────────

function bindEvents() {
  document.getElementById('brandHome').addEventListener('click', () => switchView('gallery'));
  document.getElementById('btnGoCreator').addEventListener('click', () => switchView('creator'));
  document.getElementById('btnGoExtractor').addEventListener('click', () => switchView('extractor'));
  document.getElementById('btnSkillsToExtractor').addEventListener('click', () => switchView('extractor'));
  document.getElementById('btnEmptyToGallery').addEventListener('click', () => switchView('gallery'));
  document.getElementById('btnWsBack').addEventListener('click', () => switchView('gallery'));
  document.getElementById('btnRefreshJobs').addEventListener('click', () =>
    Promise.all([loadJobs(), loadRenders()]).then(renderHistory),
  );

  // Extract mode switch (upload vs URL)
  document.querySelectorAll('[data-extract-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.extractMode = btn.dataset.extractMode;
      document.querySelectorAll('[data-extract-mode]').forEach((b) => b.classList.toggle('active', b === btn));
      document.getElementById('extractUploadBox').classList.toggle('hidden', state.extractMode !== 'upload');
      document.getElementById('extractUrlBox').classList.toggle('hidden', state.extractMode !== 'url');
    });
  });

  // Video file dropzone
  const vDrop = document.getElementById('videoDropzone');
  const vInput = document.getElementById('videoFileInput');
  const setVideoFile = (file) => {
    state.selectedVideoFile = file;
    document.getElementById('videoFileLabel').textContent = file
      ? `已选择：${file.name} (${(file.size / 1024 / 1024).toFixed(1)} MB)`
      : '点击或拖拽上传参考视频';
  };
  vInput.addEventListener('change', () => {
    if (vInput.files?.[0]) setVideoFile(vInput.files[0]);
  });
  vDrop.addEventListener('dragover', (e) => {
    e.preventDefault();
    vDrop.classList.add('dragover');
  });
  vDrop.addEventListener('dragleave', () => vDrop.classList.remove('dragover'));
  vDrop.addEventListener('drop', (e) => {
    e.preventDefault();
    vDrop.classList.remove('dragover');
    if (e.dataTransfer?.files?.[0]) setVideoFile(e.dataTransfer.files[0]);
  });

  document.querySelectorAll('[data-fill-notes]').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.getElementById('extractNotesInput').value = chip.dataset.fillNotes;
    });
  });

  // Extract Video Form Submit
  document.getElementById('extractVideoForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = document.getElementById('btnExtractVideo');
    const status = document.getElementById('extractStatusText');
    const title = document.getElementById('extractTitleInput').value.trim();
    const userNotes = document.getElementById('extractNotesInput').value.trim();
    const rawBgmChoice = document.getElementById('extractBgmSelect').value;
    const separateVocals = rawBgmChoice !== '__raw__';
    const bgmOverrideId = rawBgmChoice === '__raw__' ? '' : rawBgmChoice;
    const sceneCount = document.getElementById('extractScenesSelect').value;

    btn.disabled = true;
    btn.textContent = '正在分离伴奏、拆解切镜与绘画技法…';
    status.textContent = '正在剥离原视频人声并分析纯伴奏节拍、切镜节奏与绘画技法…';

    try {
      let data;
      if (state.extractMode === 'upload') {
        if (!state.selectedVideoFile) throw new Error('请先选择或拖入一条参考视频文件');
        const fd = new FormData();
        fd.append('file', state.selectedVideoFile);
        fd.append('title', title);
        fd.append('userNotes', userNotes);
        fd.append('bgmOverrideId', bgmOverrideId);
        fd.append('separateVocals', separateVocals ? 'true' : 'false');
        fd.append('visualStyle', state.extractorVisualStyle || 'auto');
        if (sceneCount) fd.append('sceneCount', sceneCount);
        data = await api('/api/extract/upload', { method: 'POST', body: fd });
      } else {
        const url = document.getElementById('videoUrlInput').value.trim();
        if (!url) throw new Error('请粘贴参考视频链接');
        data = await api('/api/extract/url', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            url,
            title,
            userNotes,
            bgmOverrideId,
            separateVocals,
            visualStyle: state.extractorVisualStyle || 'auto',
            sceneCount: sceneCount || null,
          }),
        });
      }

      await Promise.all([loadBgms(), loadTemplates(), loadSkills()]);
      renderExtractionResult(data);
      toast(`拆解完成！已生成模版《${data.template.name}》与技能《${data.skill.name}》`);
    } catch (err) {
      toast(`拆解失败：${err.message}`, 5000);
    } finally {
      btn.disabled = false;
      btn.textContent = '✦ 拆解视频：生成模版 + 绘画 Skill';
      status.textContent = '同时提取音轨节拍、切镜节奏、配色板与绘画技法';
    }
  });

  // One-click Swap BGM inside Workspace
  document.getElementById('btnWsSwapBgm').addEventListener('click', async () => {
    if (!state.activeTemplate) return;
    const newBgmId = document.getElementById('wsSwapBgmSelect').value;
    if (!newBgmId || newBgmId === state.activeTemplate.bgm.id) {
      toast('请选择另一首背景音乐进行替换');
      return;
    }
    try {
      const data = await api(`/api/templates/${state.activeTemplate.id}/swap-bgm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bgmId: newBgmId }),
      });
      state.activeTemplate = data.item;
      await loadTemplates();
      renderWorkspace();
      toast(`已替换为《${data.item.bgm.title}》，并按新音乐强拍重新对齐！`);
    } catch (err) {
      toast(`替换失败：${err.message}`, 4000);
    }
  });

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });

  // Creator audio play & seek (+ A/B original comparison)
  document.getElementById('btnCreatorPlay').addEventListener('click', () => {
    const bgm = state.bgms.find((b) => b.id === state.selectedCreatorBgmId);
    if (bgm) toggleAudio(bgm.audioUrl);
  });

  document.getElementById('btnCreatorPlayOrig').addEventListener('click', () => {
    const bgm = state.bgms.find((b) => b.id === state.selectedCreatorBgmId);
    if (bgm?.originalAudioUrl) toggleAudio(bgm.originalAudioUrl);
  });

  document.getElementById('creatorWaveformCanvas').addEventListener('click', (e) => {
    const bgm = state.bgms.find((b) => b.id === state.selectedCreatorBgmId);
    if (!bgm) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = (e.clientX - rect.left) / rect.width;
    seekAudioTo(bgm.audioUrl, ratio, bgm.analysis.duration);
  });

  // Workspace audio play & seek
  document.getElementById('btnWsPlay').addEventListener('click', () => {
    if (state.activeTemplate) toggleAudio(state.activeTemplate.bgm.audioUrl);
  });

  document.getElementById('wsWaveformCanvas').addEventListener('click', (e) => {
    const tpl = state.activeTemplate;
    if (!tpl) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = (e.clientX - rect.left) / rect.width;
    seekAudioTo(tpl.bgm.audioUrl, ratio, tpl.bgm.analysis.duration);
  });

  // Drag & Drop BGM upload
  const dropzone = document.getElementById('uploadDropzone');
  const fileInput = document.getElementById('bgmFileInput');
  fileInput.addEventListener('change', () => {
    if (fileInput.files?.[0]) handleBgmUpload(fileInput.files[0]);
    fileInput.value = '';
  });
  dropzone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.classList.remove('dragover');
    const file = e.dataTransfer?.files?.[0];
    if (file) handleBgmUpload(file);
  });

  // Quick fill chips
  document.querySelectorAll('[data-fill-direction]').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.getElementById('topicDirectionInput').value = chip.dataset.fillDirection;
    });
  });

  document.querySelectorAll('[data-fill-topic]').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.getElementById('newTopicInput').value = chip.dataset.fillTopic;
    });
  });

  // Create Template Submit
  document.getElementById('createTemplateForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!state.selectedCreatorBgmId) {
      toast('请先选择或上传一首背景音乐');
      return;
    }
    const btn = document.getElementById('btnCreateTemplate');
    const hint = document.getElementById('createTemplateHint');
    btn.disabled = true;
    btn.textContent = 'AI 正在分析音乐并构建模版…';
    hint.textContent = '正在结合真实 BPM、强拍段落与主题方向生成可复用模版…';

    try {
      const payload = {
        bgmId: state.selectedCreatorBgmId,
        topicDirection: document.getElementById('topicDirectionInput').value.trim(),
        name: document.getElementById('templateNameInput').value.trim(),
        sceneCount: document.getElementById('templateScenesSelect').value || null,
        language: document.getElementById('templateLangSelect').value,
        visualStyle: state.creatorVisualStyle || 'auto',
        useAi: true,
      };
      const data = await api('/api/templates', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      await loadTemplates();
      toast(`模版《${data.item.name}》已生成并保存！`);
      enterTemplateWorkspace(data.item.id);
    } catch (err) {
      toast(`创建失败：${err.message}`, 4500);
    } finally {
      btn.disabled = false;
      btn.textContent = '✦ AI 分析音乐并生成模版';
      hint.textContent = '生成的模版将保存在本地，之后可无限次复用';
    }
  });

  // Generate Video from Template Submit
  document.getElementById('generateForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!state.activeTemplate) return;
    const topic = document.getElementById('newTopicInput').value.trim();
    if (topic.length < 2) {
      toast('请输入至少 2 个字的视频主题');
      return;
    }
    const skipRender = document.getElementById('skipRenderCheckbox').checked;
    const skillId = document.getElementById('wsSkillSelect')?.value || '';
    const visualStyle = state.workspaceVisualStyle || 'auto';
    const btn = document.getElementById('btnGenerateVideo');
    btn.disabled = true;

    try {
      const data = await api(`/api/templates/${state.activeTemplate.id}/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic, skipRender, skillId, visualStyle }),
      });
      renderJobMonitor(data.job);
      startPollingJob(data.job.id);
    } catch (err) {
      btn.disabled = false;
      toast(`启动生成失败：${err.message}`, 4500);
    }
  });

  window.addEventListener('resize', () => {
    if (state.view === 'creator') renderCreatorWaveform();
    if (state.view === 'workspace') renderWorkspaceWaveform();
  });

  // Project IP：Studio 模式切换器 + 步骤 1（项目分析 / 素材上传）+ 步骤 2（分镜审校）
  bindStudioModeSwitch();
  bindProjectIpStepOne();
  bindProjectIpStepTwo();
  bindProjectIpStepThree();
  bindIpProfileModal();
}

// ── Project IP：三步渲染外壳的节点体检（T15b）────────────────────────────────
//
// 三步渲染 = 步骤胶囊（#pi-steps）→ 分镜区（#pi-scenes / #pi-scenes-empty）
// → 渲染区（#pi-progress-stages / #pi-result）。每一步都先做存在性校验：
// 节点在就复用它并补齐空态；节点缺失就惰性创建；彻底造不出来就 toast 提示并
// 跳过该步 —— 任何一步失败都不允许 throw，也不允许影响其余两步的渲染。

/** 步骤胶囊兜底：缺失时惰性创建 #pi-steps 并写入三步占位胶囊。 */
function piEnsureStepCapsules() {
  const steps = piEnsureContainer('pi-steps');
  if (!steps) {
    piDomWarn('步骤胶囊容器缺失且无法创建，已跳过步骤条渲染（其余区域不受影响）');
    return null;
  }
  if (steps.childElementCount === 0) {
    const labels = ['导入项目', '审校分镜', '渲染成片'];
    labels.forEach((label, idx) => {
      try {
        const li = document.createElement('li');
        li.className = `pi-step-item${idx === 0 ? ' active' : ''}`;
        li.dataset.step = String(idx + 1);
        li.dataset.piSkeleton = '1';
        li.textContent = `${idx + 1}. ${label}`;
        steps.appendChild(li);
      } catch (err) {
        /* 单条胶囊失败不影响其余 */
      }
    });
  }
  return steps;
}

/** 分镜区兜底：缺失时惰性创建列表与空态节点，并保证空态文案可读。 */
function piEnsureScenesArea() {
  const list = piEnsureContainer('pi-scenes');
  if (!list) {
    piDomWarn('分镜区容器缺失且无法创建，已跳过分镜区渲染（其余区域不受影响）');
    return null;
  }
  let empty = piSafeNode('pi-scenes-empty');
  if (!empty) {
    empty = piEnsureContainer('pi-scenes-empty', { host: list.parentElement || undefined });
    if (empty) {
      try {
        empty.textContent = '还没有分镜：先选好比例与时长，点「生成分镜方案」';
      } catch (err) {
        /* 文案写不进去也不阻断 */
      }
    }
  }
  // 列表为空且没有卡片时，至少给出骨架/空态文案，避免巨大空白区。
  if (list.childElementCount === 0) {
    piEnsureSkeleton(list, '还没有分镜：先在步骤 1 分析项目，再点「生成分镜方案」');
  }
  return list;
}

/** 渲染区兜底：四阶段胶囊 + 进度条 + 结果区都要有明确骨架，不能是空白。 */
function piEnsureRenderArea() {
  const stageWrap = piEnsureContainer('pi-progress-stages');
  if (!stageWrap) {
    piDomWarn('渲染阶段胶囊容器缺失且无法创建，已跳过阶段条渲染（其余区域不受影响）');
  } else {
    piRenderEnsureStageChips();
  }
  const result = piEnsureContainer('pi-result');
  if (!result) {
    piDomWarn('渲染结果区容器缺失且无法创建，渲染完成后将只用提示条告知结果');
  } else if (result.childElementCount === 0) {
    piEnsureSkeleton(result, '尚未渲染：在步骤 3 点「渲染成片」生成成片 MP4');
  }
  const progress = piSafeNode('pi-progress');
  if (progress && progress.childElementCount === 0) {
    piEnsureSkeleton(progress, '等待开始：渲染进度会在这里实时更新');
  }
  return { stageWrap, result };
}

/**
 * Project IP 三步渲染外壳：模式切换到 project-ip 时调用（幂等）。
 * 每一步独立 try —— 步骤胶囊 / 分镜区 / 渲染区任意一个节点缺失都不会让
 * 其余区域空白，更不会把异常抛回 switchStudioMode 打断初始化。
 * @returns {{steps: Element|null, scenes: Element|null, render: object}|null}
 */
function piRenderWorkflowShell() {
  const out = { steps: null, scenes: null, render: null };
  try {
    out.steps = piEnsureStepCapsules();
  } catch (err) {
    piDomWarn(`步骤胶囊渲染失败，已跳过：${err && err.message ? err.message : err}`);
  }
  try {
    out.scenes = piEnsureScenesArea();
  } catch (err) {
    piDomWarn(`分镜区渲染失败，已跳过：${err && err.message ? err.message : err}`);
  }
  try {
    out.render = piEnsureRenderArea();
  } catch (err) {
    piDomWarn(`渲染区渲染失败，已跳过：${err && err.message ? err.message : err}`);
  }
  return out;
}

/** 关键容器体检结果（自测/验收用）：每个 id 是否存在（缺失不代表会崩溃）。 */
function piWorkflowShellReport() {
  return PI_REQUIRED_CONTAINER_IDS.map((id) => ({ id, present: Boolean(piSafeNode(id)) }));
}

// ── Project IP：首屏渲染入口（T17a）─────────────────────────────────────────
//
// 症状：Project IP 模式首屏渲染为空白。根因有两条：
//   1. boot() 里探活失败直接 `return`，首屏工作流渲染彻底没被触发（探活早退，
//      「重试成功」也只是半恢复 —— 首屏加载器从不重放）。修复留 T17b；
//   2. 首屏渲染入口本身没有「四件套」防御：一旦 index.html 的某个 #pi-* 节点被
//      裁剪/改名，getElementById(...).xxx 直接 throw，异常顺着 boot() 链路冒泡，
//      被全局 error / unhandledrejection 兜底接住 —— 页面只剩一条错误条，
//      三步工作流骨架整体不见，用户看到的就是「空白首屏」。
//
// 本段只处理「首屏渲染入口本身」，按四件套实现：
//   (1) piSafeNode 探测关键节点（#pi-steps / #pi-scenes / #pi-progress-stages …）
//   (2) 缺失时 piEnsureContainer 幂等懒建骨架（childElementCount 幂等判断）
//   (3) 入口函数外层 try 包裹（任何异常都不外泄到 boot）
//   (4) 异常时渲染骨架空态（可读中文文案 + 重试提示），绝不输出纯白页
//
// 关键约束：首屏渲染不得依赖后端在线 —— 探活之前的同步路径就要把骨架画出来。

/** 首屏必须可见的关键节点 id（缺失即懒建，绝不静默跳过）。 */
const PI_FIRST_SCREEN_NODE_IDS = [
  'view-project-ip',
  'pi-steps',
  'pi-step-import',
  'pi-step-scenes',
  'pi-step-render',
  'pi-scenes',
  'pi-progress-stages',
  'pi-result',
];

/** 首屏骨架空态的容器 id（异常兜底文案就写在这块里）。 */
const PI_FIRST_SCREEN_SKELETON_ID = 'pi-firstscreen-skeleton';

/** 首屏骨架空态文案（异常时保证用户看到的不是空白）。 */
const PI_FIRST_SCREEN_SKELETON_TEXT =
  '三步工作流骨架正在初始化…若长时间停留在本提示，请刷新页面重试（若仍空白，请检查浏览器控制台报错）。';

/**
 * 首屏骨架空态渲染：保证 #view-project-ip 里至少有一块可读文案。
 * 幂等：容器已有内容时不再叠加骨架，避免模式反复切换把骨架堆叠起来。
 * @returns {Element|null} 骨架节点（已存在或新建），造不出来返回 null
 */
function piEnsureFirstScreenSkeleton() {
  const view = piEnsureViewRoot();
  if (!view) return null;
  const existing = piSafeNode(PI_FIRST_SCREEN_SKELETON_ID);
  if (existing) {
    // 幂等复用：但若这块骨架已被登记成节点却没挂进视图（游离节点），必须补挂
    // —— 否则「视图内出现骨架空态文案」在真实页面上仍不成立。
    try {
      if (existing.parentElement !== view) view.insertBefore(existing, view.firstChild);
    } catch (mountErr) {
      /* 补挂失败不阻断：调用方仍能往 existing 写文案 */
    }
    return existing;
  }
  // 幂等：视图里已经有实质内容（#pi-steps / #pi-scenes 等，index.html 本就带）
  // 也不能提前放弃 —— 否则异常降级路径的骨架空态文案写不进视图，页面仍空白。
  const build = () => piEnsureContainer(PI_FIRST_SCREEN_SKELETON_ID, {
    host: view,
    className: 'pi-firstscreen-skeleton empty-state',
    tag: 'div',
  });
  try {
    if (view.childElementCount > 0) {
      // 已有其它子节点：骨架空态仍需显式可见，挂到视图最前面作为降级提示
      // （不覆盖已有节点）。文案由调用方随后写入。
      const box = build();
      if (box) {
        try {
          if (box.parentElement !== view) view.insertBefore(box, view.firstChild);
        } catch (dupErr) {
          /* 已在视图内：位置无关紧要，用户能看见即可 */
        }
      }
      return box;
    }
  } catch (err) {
    /* childElementCount 读不到：按「没有内容」处理，继续走默认路径造骨架 */
  }
  return build();
}

/** 往骨架空态写入文案（幂等，且绝不再抛错）。 */
function piWriteFirstScreenSkeletonMessage(message) {
  const box = piEnsureFirstScreenSkeleton();
  if (!box) return null;
  try {
    if (box.textContent && box.textContent.trim()) return box;
    box.textContent = piText(message).trim() || PI_FIRST_SCREEN_SKELETON_TEXT;
  } catch (err) {
    /* 文案写不进去也不阻断首屏其余渲染 */
  }
  return box;
}

/**
 * 首屏节点体检 + 幂等懒建：逐个 piSafeNode 探测，缺失就用 piEnsureContainer 造。
 * 单个节点失败绝不影响其余节点（每个节点独立 try）。
 * @returns {{present: string[], created: string[], missing: string[]}}
 */
function piEnsureFirstScreenNodes() {
  const present = [];
  const created = [];
  const missing = [];
  PI_FIRST_SCREEN_NODE_IDS.forEach((id) => {
    try {
      if (id === 'view-project-ip') {
        // 视图根走专用惰性创建（含 section + hidden 语义），失败则记为缺失。
        const view = piEnsureViewRoot();
        (view ? present : missing).push(id);
        return;
      }
      if (piSafeNode(id)) {
        present.push(id);
        return;
      }
      const node = piEnsureContainer(id);
      (node ? created : missing).push(id);
    } catch (err) {
      missing.push(id);
    }
  });
  return { present, created, missing };
}

/**
 * 入口的「真实实现体」：体检节点 → 渲染三步骨架 → 补骨架空态文案。
 * 被 piBootFirstScreen 的 try 包裹，异常一律由外层兜底成骨架空态。
 * @returns {{nodes: object, shell: object|null}}
 */
function piBootFirstScreenInner() {
  const nodes = piEnsureFirstScreenNodes();
  // 三步渲染外壳（步骤胶囊 / 分镜区 / 渲染区）——每步内部再独立 try。
  const shell = piRenderWorkflowShell();
  // 若三步骨架都没画出东西（例如容器造不出来），至少落一块可读空态。
  const hasShellContent = Boolean(
    shell && ((shell.steps && shell.steps.childElementCount > 0)
      || (shell.scenes && shell.scenes.childElementCount > 0)),
  );
  if (!hasShellContent) piWriteFirstScreenSkeletonMessage(PI_FIRST_SCREEN_SKELETON_TEXT);
  return { nodes, shell };
}

/**
 * Project IP 首屏渲染入口（T17a）：三步工作流骨架的首屏可见性由这里保证。
 *
 * 幂等：重复调用不会堆叠骨架（_rendered 标记 + 容器 childElementCount 判断）。
 * 不依赖后端在线：纯同步渲染，探活之前就能把三步工作流骨架画出来。
 * 外层 try 包裹：任何异常都被捕获并降级成骨架空态（绝不纯白，也不外泄给
 * 全局 error / unhandledrejection 兜底 —— 那会让用户只看到一条错误条）。
 * @returns {{ok: boolean, degraded: boolean, error?: string}}
 */
function piBootFirstScreen() {
  if (piBootFirstScreen._rendered) {
    // 已渲染过：只做一次幂等补齐（节点被外部移除时补回来），不重复写骨架。
    try {
      piEnsureFirstScreenNodes();
    } catch (err) {
      /* 幂等补齐失败不改变已渲染状态 */
    }
    return { ok: true, degraded: false };
  }
  try {
    piBootFirstScreenInner();
    piBootFirstScreen._rendered = true;
    return { ok: true, degraded: false };
  } catch (err) {
    // 兜底：渲染骨架空态而不是让页面空白，并留痕（不重新抛，避免打断 boot）。
    const message = err && err.message ? err.message : String(err);
    piBootFirstScreen._renderError = message;
    try {
      piWriteFirstScreenSkeletonMessage(
        `首屏骨架渲染降级：${message} —— 可先刷新页面重试，三步工作流将自动补齐。`,
      );
    } catch (ignored) {
      /* 兜底渲染本身绝不再抛，否则会再次触发全局 error 形成死循环 */
    }
    try {
      piDomWarn(`Project IP 首屏渲染降级为骨架空态：${message}`);
    } catch (ignored) {
      /* 提示失败不影响降级结果 */
    }
    return { ok: false, degraded: true, error: message };
  }
}

/**
 * Project IP 首屏加载器重放（T17b）：探活失败早退后，恢复成功时补齐首屏。
 *
 * 背景：`boot()` 里探活失败会直接 `return`，把后续所有首屏加载器都跳过。
 * 首屏骨架虽已在探活之前同步画过，但「后端不可用」期间的提示仍留在页面上，
 * 因此恢复成功时必须重放一次首屏加载器，否则用户看到的是「半恢复空页」：
 * 横幅消失了，页面却还是空壳。
 *
 * 幂等：内部调用的 `piBootFirstScreen()` 自带 `_rendered` 标记与
 * `childElementCount` 判断，重复触发不会叠加骨架、不会重复渲染。
 * 外层 try 包裹：重放失败也不得打断恢复流程（横幅已收起，不能再抛错）。
 * @returns {{replayed: boolean, ok: boolean, degraded: boolean}}
 */
function piReplayFirstScreenLoader() {
  let result = { ok: true, degraded: false };
  try {
    // 幂等重放：已渲染过时 piBootFirstScreen 只做节点补齐，不重复写骨架。
    if (typeof piBootFirstScreen === 'function') {
      result = piBootFirstScreen() || result;
    }
    // 骨架空态若文本为空，恢复后补一条可读提示，避免用户误以为还在加载。
    const skeleton = piSafeNode(PI_FIRST_SCREEN_SKELETON_ID);
    if (skeleton && !(skeleton.textContent || '').trim()) {
      piWriteFirstScreenSkeletonMessage(PI_FIRST_SCREEN_SKELETON_TEXT);
    }
  } catch (err) {
    const message = err && err.message ? err.message : String(err);
    result = { ok: false, degraded: true, error: message };
    try {
      piDomWarn(`探活恢复后首屏加载器重放失败：${message}`);
    } catch (ignored) {
      /* 提示失败不影响恢复流程 */
    }
  }
  return { replayed: true, ok: Boolean(result.ok), degraded: Boolean(result.degraded) };
}
// ── Project IP：步骤 2 分镜卡片渲染 / 编辑 / 单幕重生成（T13b）──────────────

/** 取字符串字段的安全文本（null/undefined/对象一律收敛成空串）。 */
function piText(value) {
  if (value === null || value === undefined) return '';
  return typeof value === 'string' ? value : String(value);
}

/** 旁白字数预算：ceil(durationInFrames / 90) * 45，与 project_director._narration_limit 同源。 */
function piNarrationLimit(durationInFrames) {
  const frames = Math.max(Number(durationInFrames) || 0, 1);
  const windows = Math.max(1, Math.ceil(frames / PI_FRAMES_PER_3S));
  return windows * PI_NARRATION_CHARS_PER_3S;
}

/** 5 幕中文标签：未知 kind 原样回显，绝不显示 undefined。 */
function piSceneKindLabel(kind) {
  const key = piText(kind);
  return PI_SCENE_KIND_LABELS[key] || key || '未命名幕';
}

/** 取 plan.scenes 的安全数组。 */
function piPlanScenes() {
  const plan = piState.plan;
  if (!plan || typeof plan !== 'object') return [];
  return Array.isArray(plan.scenes) ? plan.scenes : [];
}

/** 按 scene id 在 piState.plan.scenes 中定位下标；找不到返回 -1。 */
function piFindSceneIndex(sceneId) {
  return piPlanScenes().findIndex((scene) => scene && piText(scene.id) === piText(sceneId));
}

/** 从 plan 里取素材回读 url：`/api/projects/assets/{asset_id}`，非法则空串。 */
function piAssetUrlFromId(assetId) {
  const id = piText(assetId).trim();
  return id ? `${PI_ASSET_URL_PREFIX}${id}` : '';
}

/** 由回调 url 反推 asset_id（非站内 url 返回空串）。 */
function piAssetIdFromUrl(url) {
  const raw = piText(url).trim();
  if (!raw.startsWith(PI_ASSET_URL_PREFIX)) return '';
  return raw.slice(PI_ASSET_URL_PREFIX.length);
}

/**
 * 字数预算校验：给单个输入控件与统计 span 实时加 / 去 `.over-budget`。
 * narration 预算 = ceil(durationInFrames / 90) * 45 字；headline ≤ 14 字。
 */
function piApplyBudget(scene, elements) {
  if (!scene || !elements) return;
  const { headlineInput, narrationInput, headlineCount, narrationCount } = elements;

  if (headlineInput) {
    const headline = piText(scene.headline);
    const overHeadline = headline.length > PI_HEADLINE_MAX_CHARS;
    headlineInput.classList.toggle('over-budget', overHeadline);
    if (headlineCount) {
      headlineCount.textContent = `${headline.length}/${PI_HEADLINE_MAX_CHARS} 字`;
      headlineCount.classList.toggle('over-budget', overHeadline);
    }
  }

  if (narrationInput) {
    const narration = piText(scene.narration);
    const limit = piNarrationLimit(scene.durationInFrames);
    const overNarration = narration.length > limit;
    narrationInput.classList.toggle('over-budget', overNarration);
    if (narrationCount) {
      narrationCount.textContent = overNarration
        ? `${narration.length}/${limit} 字 · 超出 ${narration.length - limit} 字`
        : `${narration.length}/${limit} 字`;
      narrationCount.classList.toggle('over-budget', overNarration);
    }
  }
}

/** 取单张卡片上的 DOM 引用（用于实时校验与值收集）。 */
function piSceneCardElements(sceneId) {
  const list = document.getElementById('pi-scenes');
  if (!list) return null;
  const cards = Array.from(list.querySelectorAll('.pi-scene-card'));
  const card = cards.find((node) => node.dataset.sceneId === piText(sceneId)) || null;
  if (!card) return null;
  return {
    card,
    headlineInput: card.querySelector('[data-field="headline"]'),
    narrationInput: card.querySelector('[data-field="narration"]'),
    headlineCount: card.querySelector('[data-count="headline"]'),
    narrationCount: card.querySelector('[data-count="narration"]'),
    snippetInput: card.querySelector('[data-field="code_snippet"]'),
    assetSelect: card.querySelector('[data-field="asset"]'),
    regenBtn: card.querySelector('[data-action="regen-scene"]'),
  };
}

/** 构造 ui_showcase 卡片的截图下拉（选项来自 piState.assets 中的图片素材）。 */
function piBuildAssetSelect(scene) {
  const select = document.createElement('select');
  select.className = 'pi-select pi-scene-asset-select';
  select.dataset.field = 'asset';

  const payload = scene.payload && typeof scene.payload === 'object' ? scene.payload : {};
  const currentUrl = piText(payload.asset);

  const placeholder = document.createElement('option');
  placeholder.value = '';
  placeholder.textContent = '不绑定截图（渲染层走占位框）';
  select.appendChild(placeholder);

  let matched = false;
  piState.assets.forEach((asset) => {
    const assetId = piText(asset.asset_id);
    const filename = piText(asset.filename) || assetId;
    const ext = piFileExtension(filename);
    // 只有图片素材能上屏（与 server.py _bind_ui_asset 同源规则）
    if (!PI_IMAGE_ASSET_EXTENSIONS.includes(ext)) return;
    const option = document.createElement('option');
    option.value = piAssetUrlFromId(assetId);
    option.textContent = filename;
    if (currentUrl && option.value === currentUrl) matched = true;
    select.appendChild(option);
  });

  // plan 里的 asset 已不在当前素材列表（旧上传残留）：显式回显而不是悄悄丢掉
  if (currentUrl && !matched) {
    const stale = document.createElement('option');
    stale.value = currentUrl;
    stale.textContent = `${currentUrl.split('/').pop()}（已失效，请重新上传）`;
    select.appendChild(stale);
  }
  select.value = currentUrl || '';
  return select;
}

/** 渲染单张分镜卡片（含字段绑定、字数统计与重生成按钮）。 */
function renderPlanSceneCard(scene, index) {
  const card = document.createElement('div');
  card.className = 'pi-scene-card';
  card.dataset.sceneId = piText(scene.id);
  card.dataset.sceneKind = piText(scene.kind);

  // ── 卡片头部：序号 + kind 标签 + 时间轴信息 ────────────────────────────
  const head = document.createElement('div');
  head.className = 'pi-scene-head';

  const indexEl = document.createElement('span');
  indexEl.className = 'pi-scene-index';
  indexEl.textContent = String(index + 1);
  head.appendChild(indexEl);

  const tag = document.createElement('span');
  tag.className = 'pi-scene-tag';
  tag.dataset.sceneKind = piText(scene.kind);
  tag.textContent = `第 ${index + 1} 幕 · ${piSceneKindLabel(scene.kind)}`;
  head.appendChild(tag);

  const meta = document.createElement('span');
  meta.className = 'pi-scene-meta';
  const startFrame = Number(scene.startFrame) || 0;
  const durationInFrames = Number(scene.durationInFrames) || 0;
  meta.textContent = `帧 ${startFrame} → ${startFrame + durationInFrames} · ${durationInFrames} 帧（${(durationInFrames / 30).toFixed(1)}s）`;
  head.appendChild(meta);

  const regenBtn = document.createElement('button');
  regenBtn.type = 'button';
  regenBtn.className = 'btn btn-ghost btn-sm pi-scene-regen';
  regenBtn.dataset.action = 'regen-scene';
  regenBtn.dataset.sceneId = piText(scene.id);
  regenBtn.textContent = '↻ 重生成';
  regenBtn.title = '只重生成这一幕，帧布局与其余分镜保持不变';
  head.appendChild(regenBtn);
  card.appendChild(head);

  // ── 卡片主体：字段区 ──────────────────────────────────────────────────
  const body = document.createElement('div');
  body.className = 'pi-scene-body';

  const fields = document.createElement('div');
  fields.className = 'pi-scene-fields';

  // headline
  const headlineField = document.createElement('div');
  headlineField.className = 'pi-scene-field';
  const headlineLabel = document.createElement('label');
  headlineLabel.textContent = `大字标题（≤${PI_HEADLINE_MAX_CHARS} 字）`;
  headlineLabel.htmlFor = `pi-scene-headline-${piText(scene.id)}`;
  headlineField.appendChild(headlineLabel);

  const headlineInput = document.createElement('input');
  headlineInput.type = 'text';
  headlineInput.id = `pi-scene-headline-${piText(scene.id)}`;
  headlineInput.className = 'pi-input pi-scene-input';
  headlineInput.dataset.field = 'headline';
  headlineInput.maxLength = 40;
  headlineInput.placeholder = `≤${PI_HEADLINE_MAX_CHARS} 字大字标题`;
  headlineInput.value = piText(scene.headline);
  headlineField.appendChild(headlineInput);

  const headlineCount = document.createElement('span');
  headlineCount.className = 'pi-word-count';
  headlineCount.dataset.count = 'headline';
  headlineField.appendChild(headlineCount);
  fields.appendChild(headlineField);

  // narration
  const narrationField = document.createElement('div');
  narrationField.className = 'pi-scene-field';
  const narrationLabel = document.createElement('label');
  narrationLabel.textContent = '口播旁白';
  narrationLabel.htmlFor = `pi-scene-narration-${piText(scene.id)}`;
  narrationField.appendChild(narrationLabel);

  const narrationInput = document.createElement('textarea');
  narrationInput.id = `pi-scene-narration-${piText(scene.id)}`;
  narrationInput.className = 'pi-scene-textarea';
  narrationInput.dataset.field = 'narration';
  narrationInput.rows = 3;
  narrationInput.placeholder = '这一幕的口播词';
  narrationInput.value = piText(scene.narration);
  narrationField.appendChild(narrationInput);

  const narrationCount = document.createElement('span');
  narrationCount.className = 'pi-word-count';
  narrationCount.dataset.count = 'narration';
  narrationField.appendChild(narrationCount);
  fields.appendChild(narrationField);

  // code_demo：代码片段定位（index / language / filepath）
  let snippetRefs = null;
  if (piText(scene.kind) === 'code_demo') {
    const payload = scene.payload && typeof scene.payload === 'object' ? scene.payload : {};
    const snippet = payload.code_snippet && typeof payload.code_snippet === 'object'
      ? payload.code_snippet
      : {};
    const snippetField = document.createElement('div');
    snippetField.className = 'pi-scene-field';
    const snippetLabel = document.createElement('label');
    snippetLabel.textContent = '代码片段（语言 / 文件路径 / 片段序号）';
    snippetLabel.htmlFor = `pi-scene-snippet-${piText(scene.id)}`;
    snippetField.appendChild(snippetLabel);

    const snippetInput = document.createElement('textarea');
    snippetInput.id = `pi-scene-snippet-${piText(scene.id)}`;
    snippetInput.className = 'pi-scene-textarea';
    snippetInput.dataset.field = 'code_snippet';
    snippetInput.rows = 3;
    snippetInput.spellcheck = false;
    snippetInput.placeholder = 'language: python\nfilepath: pipeline/project_director.py\nindex: 0';
    snippetInput.value = [
      `language: ${piText(snippet.language) || 'text'}`,
      `filepath: ${piText(snippet.filepath)}`,
      `index: ${snippet.index === null || snippet.index === undefined ? '' : snippet.index}`,
    ].join('\n');
    snippetField.appendChild(snippetInput);

    const snippetHint = document.createElement('span');
    snippetHint.className = 'muted-sm';
    const snippetCount = Number(payload.snippetCount) || 0;
    snippetHint.textContent = snippetCount
      ? `仓库共识别到 ${snippetCount} 段可展示代码，index 从 0 开始`
      : '未识别到代码片段，可手工填写 language / filepath';
    snippetField.appendChild(snippetHint);
    fields.appendChild(snippetField);
    snippetRefs = { input: snippetInput, payload };
  }

  // ui_showcase：截图 select（选项来自 piState.assets）
  let assetSelect = null;
  if (piText(scene.kind) === 'ui_showcase') {
    const assetField = document.createElement('div');
    assetField.className = 'pi-scene-field';
    const assetLabel = document.createElement('label');
    assetLabel.textContent = '上屏截图（来自本次上传的图片素材）';
    assetLabel.htmlFor = `pi-scene-asset-${piText(scene.id)}`;
    assetField.appendChild(assetLabel);

    assetSelect = piBuildAssetSelect(scene);
    assetSelect.id = `pi-scene-asset-${piText(scene.id)}`;
    assetField.appendChild(assetSelect);

    const assetHint = document.createElement('span');
    assetHint.className = 'muted-sm';
    assetHint.textContent = piState.assets.length
      ? '录屏素材不会出现在这里：ui_showcase 只承接静态截图'
      : '还没有上传图片素材，先在上一步上传截图再回来绑定';
    assetField.appendChild(assetHint);
    fields.appendChild(assetField);
  }

  body.appendChild(fields);

  // 右侧缩略图（可预期缺失素材在卡片内 onError 占位回退）
  const thumb = document.createElement('div');
  thumb.className = 'pi-scene-thumb';
  const thumbUrl = piText(scene.kind) === 'ui_showcase'
    ? piText((scene.payload && scene.payload.asset) || '')
    : '';
  if (thumbUrl) {
    const img = document.createElement('img');
    img.src = thumbUrl;
    img.alt = `${piSceneKindLabel(scene.kind)}预览`;
    img.loading = 'lazy';
    img.addEventListener('error', () => {
      thumb.innerHTML = '';
      const fallback = document.createElement('div');
      fallback.className = 'pi-scene-thumb-empty';
      const icon = document.createElement('div');
      icon.className = 'empty-icon';
      icon.textContent = '🖼';
      fallback.appendChild(icon);
      const text = document.createElement('span');
      text.textContent = '截图加载失败，请重新上传素材';
      fallback.appendChild(text);
      thumb.appendChild(fallback);
    });
    thumb.appendChild(img);
  } else {
    const empty = document.createElement('div');
    empty.className = 'pi-scene-thumb-empty';
    const icon = document.createElement('div');
    icon.className = 'empty-icon';
    icon.textContent = '✦';
    empty.appendChild(icon);
    const text = document.createElement('span');
    text.textContent = piText(scene.kind) === 'ui_showcase'
      ? '未绑定截图'
      : '这一幕由代码渲染，无需素材';
    empty.appendChild(text);
    thumb.appendChild(empty);
  }
  body.appendChild(thumb);
  card.appendChild(body);

  // 卡片底栏
  const foot = document.createElement('div');
  foot.className = 'pi-scene-foot';
  const footHint = document.createElement('span');
  footHint.className = 'muted-sm';
  footHint.textContent = '文案改动即时生效，帧布局不可在此修改';
  foot.appendChild(footHint);
  card.appendChild(foot);

  // ── 字数统计与超预算标黄（首次渲染就要生效）────────────────────────────
  piApplyBudget(scene, { headlineInput, narrationInput, headlineCount, narrationCount });

  // ── 字段绑定：实时写回 piState.plan.scenes 并重新校验 ──────────────────
  const writeScene = (mutate) => {
    const idx = piFindSceneIndex(scene.id);
    if (idx < 0) return null;
    const target = piState.plan.scenes[idx];
    mutate(target);
    piApplyBudget(target, { headlineInput, narrationInput, headlineCount, narrationCount });
    return target;
  };

  headlineInput.addEventListener('input', () => {
    writeScene((target) => {
      target.headline = headlineInput.value;
    });
  });

  narrationInput.addEventListener('input', () => {
    writeScene((target) => {
      target.narration = narrationInput.value;
    });
  });

  if (snippetRefs) {
    // 代码片段是「language / filepath / index」三行的键值文本，逐行解析后
    // 合并写回 payload.code_snippet（保持与 patch 契约同样的字段形状）。
    snippetRefs.input.addEventListener('input', () => {
      const raw = snippetRefs.input.value;
      const parsed = {};
      raw.split('\n').forEach((line) => {
        const sep = line.indexOf(':');
        if (sep <= 0) return;
        const key = line.slice(0, sep).trim().toLowerCase();
        const value = line.slice(sep + 1).trim();
        if (key === 'language' && value) parsed.language = value;
        if (key === 'filepath') parsed.filepath = value;
        if (key === 'index') {
          if (value === '') parsed.index = null;
          else if (/^\d+$/.test(value)) parsed.index = Number(value);
        }
      });
      writeScene((target) => {
        const payload = target.payload && typeof target.payload === 'object' ? target.payload : {};
        const current = payload.code_snippet && typeof payload.code_snippet === 'object'
          ? payload.code_snippet
          : {};
        payload.code_snippet = { ...current, ...parsed };
        target.payload = payload;
      });
    });
  }

  if (assetSelect) {
    assetSelect.addEventListener('change', () => {
      const nextUrl = assetSelect.value;
      writeScene((target) => {
        const payload = target.payload && typeof target.payload === 'object' ? target.payload : {};
        payload.asset = nextUrl || null;
        target.payload = payload;
      });
      // 缩略图跟着当前绑定刷新（未绑定则回到占位框）
      thumb.innerHTML = '';
      if (nextUrl) {
        const img = document.createElement('img');
        img.src = nextUrl;
        img.alt = '界面实拍预览';
        img.addEventListener('error', () => {
          thumb.innerHTML = '';
          const fallback = document.createElement('div');
          fallback.className = 'pi-scene-thumb-empty';
          fallback.textContent = '截图加载失败，请重新上传素材';
          thumb.appendChild(fallback);
        });
        thumb.appendChild(img);
      } else {
        const empty = document.createElement('div');
        empty.className = 'pi-scene-thumb-empty';
        empty.textContent = '未绑定截图';
        thumb.appendChild(empty);
      }
    });
  }

  regenBtn.addEventListener('click', () => {
    piRegenerateScene(scene.id);
  });

  return card;
}

/** 渲染全部分镜卡片（空 plan 时切换空态）。 */
function renderSceneCards(plan) {
  // T15b：分镜列表缺失时惰性创建，造不出来就 toast 提示并 return（不 throw）。
  const list = piEnsureContainer('pi-scenes');
  if (!list) {
    piDomWarn('分镜区容器缺失且无法创建，分镜卡片无法渲染，请刷新页面重试');
    return;
  }
  const empty = piSafeNode('pi-scenes-empty');
  list.innerHTML = '';
  const scenes = plan && Array.isArray(plan.scenes) ? plan.scenes : [];
  if (!scenes.length) {
    if (empty) empty.hidden = false;
    // 空 plan：列表本身也要有明确空态文案，不能只是空白容器。
    piEnsureSkeleton(list, '还没有分镜：先在步骤 1 分析项目，再点「生成分镜方案」');
    return;
  }
  if (empty) empty.hidden = true;
  scenes.forEach((scene, index) => {
    if (!scene || typeof scene !== 'object') return;
    list.appendChild(renderPlanSceneCard(scene, index));
  });
}

/** 仅替换单张卡片 DOM（保持其余卡与时间轴不动）。 */
function piReplaceSceneCard(scene) {
  if (!scene || typeof scene !== 'object') return;
  const list = document.getElementById('pi-scenes');
  if (!list) return;
  const index = piFindSceneIndex(scene.id);
  const existing = Array.from(list.querySelectorAll('.pi-scene-card'))
    .find((node) => node.dataset.sceneId === piText(scene.id));
  const nextCard = renderPlanSceneCard(scene, index < 0 ? 0 : index);
  if (existing) {
    existing.replaceWith(nextCard);
  } else {
    list.appendChild(nextCard);
  }
}

/** 计划状态行（成功 / 失败文案），不打断用户编辑。 */
function piSetPlanStatus(message, kind = '') {
  const line = document.getElementById('pi-plan-status');
  if (!line) return;
  line.textContent = message || '';
  line.classList.remove('is-error', 'is-success');
  if (kind === 'error') line.classList.add('is-error');
  if (kind === 'success') line.classList.add('is-success');
}

/** 读取步骤 2 的选项区（比例 / 时长 / 声纹 Provider）。 */
function piCollectPlanOptions() {
  const aspect = piText(document.getElementById('pi-aspect')?.value).trim() || '9:16';
  const duration = piText(document.getElementById('pi-duration')?.value).trim() || '30s';
  return {
    aspect_ratio: aspect,
    duration,
    voice_provider: piState.voiceProvider || undefined,
  };
}

/** 收集 #pi-profile-select 的当前值。 */
function piSelectedProfileId() {
  const select = document.getElementById('pi-profile-select');
  return select ? piText(select.value).trim() : '';
}

/** GET /api/ip-profiles → 填充 #pi-profile-select（value=id，文本=displayName）。 */
async function piLoadProfiles() {
  const select = document.getElementById('pi-profile-select');
  if (!select) return;
  try {
    const data = await api('/api/ip-profiles');
    const profiles = Array.isArray(data.profiles) ? data.profiles : [];
    piState.profiles = profiles;
    const previous = select.value;
    select.innerHTML = '';
    if (!profiles.length) {
      const option = document.createElement('option');
      option.value = '';
      option.textContent = '（还没有 IP 档案，点右上角「IP 档案管理」创建）';
      select.appendChild(option);
      select.disabled = true;
      piSetPlanStatus('还没有可用的 IP 档案：先创建人设与声纹再生成分镜', 'error');
      return;
    }
    select.disabled = false;
    profiles.forEach((profile) => {
      const option = document.createElement('option');
      option.value = piText(profile.id);
      const name = piText(profile.display_name) || piText(profile.displayName) || piText(profile.id);
      option.textContent = profile.voice_id ? `${name} · 已有声纹` : `${name} · 未克隆声纹`;
      select.appendChild(option);
    });
    if (previous && profiles.some((profile) => piText(profile.id) === previous)) {
      select.value = previous;
    }
  } catch (err) {
    piSetPlanStatus(`IP 档案加载失败：${err.message}`, 'error');
  }
}

/** 步骤 2 主入口：POST /api/projects/plan 生成 5 幕分镜。 */
async function piGeneratePlan() {
  const btn = document.getElementById('pi-gen-plan');
  const brief = piState.brief;
  if (!brief) {
    showToast('请先在步骤 1 分析项目，拿到仓库洞察后再生成分镜', 'error');
    piSetPlanStatus('缺少项目分析结果：请先点「分析项目」', 'error');
    return;
  }
  const profileId = piSelectedProfileId();
  if (!profileId) {
    showToast('请先选择一个 IP 档案（人设 + 声纹）', 'error');
    piSetPlanStatus('缺少 IP 档案：请先创建或选择一个档案', 'error');
    return;
  }
  if (piState.planLoading) return;
  piState.planLoading = true;
  if (btn) btn.disabled = true;
  piSetPlanStatus('正在生成分镜方案…');
  try {
    const payload = {
      brief,
      asset_ids: piState.assets.map((asset) => piText(asset.asset_id)).filter(Boolean),
      ip_profile_id: profileId,
      options: piCollectPlanOptions(),
    };
    const data = await api('/api/projects/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const plan = data.plan && typeof data.plan === 'object' ? data.plan : null;
    if (!plan) {
      throw new Error('分镜服务未返回 plan 字段，请重试');
    }
    piState.plan = plan;
    renderSceneCards(plan);
    const scenes = piPlanScenes();
    const warnings = Array.isArray(plan.metadata?.warnings) ? plan.metadata.warnings.length : 0;
    const draftSource = plan.metadata?.draftSource || plan.metadata?.draft_source || 'rule';
    piSetPlanStatus(
      `已生成 ${scenes.length} 幕分镜（${draftSource === 'llm' ? 'DeepSeek 草案' : '规则草案'}${warnings ? ` · ${warnings} 处超预算` : ''}）`,
      warnings ? 'error' : 'success',
    );
    showToast(`分镜方案已生成：共 ${scenes.length} 幕`, 'success');
  } catch (err) {
    piState.plan = null;
    renderSceneCards(null);
    piSetPlanStatus(`分镜生成失败：${err.message}`, 'error');
    showToast(`分镜生成失败：${err.message}`, 'error');
  } finally {
    piState.planLoading = false;
    if (btn) btn.disabled = false;
  }
}

/** 由卡片当前值拼出单幕 patch（只用白名单字段）。 */
function piCollectScenePatch(scene) {
  const refs = piSceneCardElements(scene.id);
  const patch = {};
  if (refs?.headlineInput) patch.headline = refs.headlineInput.value;
  if (refs?.narrationInput) patch.narration = refs.narrationInput.value;
  if (refs?.snippetInput) {
    const parsed = {};
    refs.snippetInput.value.split('\n').forEach((line) => {
      const sep = line.indexOf(':');
      if (sep <= 0) return;
      const key = line.slice(0, sep).trim().toLowerCase();
      const value = line.slice(sep + 1).trim();
      if (key === 'language' && value) parsed.language = value;
      if (key === 'filepath') parsed.filepath = value;
      if (key === 'index') {
        if (value === '') parsed.index = null;
        else if (/^\d+$/.test(value)) parsed.index = Number(value);
      }
    });
    if (Object.keys(parsed).length) patch.code_snippet = parsed;
  }
  return PI_PATCH_FIELDS.reduce((acc, key) => {
    if (key in patch) acc[key] = patch[key];
    return acc;
  }, {});
}

/**
 * 单幕重生成：POST /api/projects/plan {plan, scene_id, patch, ip_profile_id}。
 * 成功后只替换该卡 DOM 与 piState 中对应 scene，其余卡与帧布局不动。
 */
async function piRegenerateScene(sceneId) {
  const id = piText(sceneId).trim();
  if (!id) return;
  const idx = piFindSceneIndex(id);
  if (idx < 0) {
    showToast(`未找到分镜幕：${id}`, 'error');
    return;
  }
  const scene = piState.plan.scenes[idx];
  const refs = piSceneCardElements(id);
  const btn = refs?.regenBtn;
  if (btn) btn.disabled = true;
  piSetPlanStatus(`正在重生成第 ${idx + 1} 幕…`);
  try {
    const patch = piCollectScenePatch(scene);
    const body = {
      plan: piState.plan,
      scene_id: id,
      patch,
      ip_profile_id: piSelectedProfileId() || undefined,
    };
    const data = await api('/api/projects/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const rebuilt = data.plan && typeof data.plan === 'object' ? data.plan : null;
    const rebuiltScenes = rebuilt && Array.isArray(rebuilt.scenes) ? rebuilt.scenes : [];
    const nextScene = rebuiltScenes.find((item) => item && piText(item.id) === id);
    if (!nextScene) {
      throw new Error('分镜服务未返回该幕的重生成结果');
    }
    // 只替换该幕：其它幕与帧布局（startFrame / durationInFrames / events）保持不动
    piState.plan.scenes[idx] = nextScene;
    if (rebuilt.metadata) piState.plan.metadata = rebuilt.metadata;
    piReplaceSceneCard(nextScene);
    piSetPlanStatus(
      `第 ${idx + 1} 幕已重生成（帧布局保持不变：${Number(nextScene.durationInFrames) || 0} 帧）`,
      'success',
    );
    showToast(`第 ${idx + 1} 幕已重生成`, 'success');
  } catch (err) {
    piSetPlanStatus(`单幕重生成失败：${err.message}`, 'error');
    showToast(`单幕重生成失败：${err.message}`, 'error');
  } finally {
    if (btn) btn.disabled = false;
  }
}

/** 绑定步骤 2 的交互：生成分镜按钮 + 重新生成分镜。 */
function bindProjectIpStepTwo() {
  const genBtn = document.getElementById('pi-gen-plan');
  genBtn?.addEventListener('click', () => piGeneratePlan());
  const regenAllBtn = document.getElementById('pi-regen-plan');
  regenAllBtn?.addEventListener('click', () => piGeneratePlan());
}

// ── Project IP：步骤 3 渲染提交 / 四阶段进度轮询 / 失败重试（T13c）──────────
// 轮询复用既有 VibeMotion 任务轮询（GET /api/jobs/{job_id}）的同款风格：
// setInterval + 终态 clearInterval。差别在于这里把定时器挂在 piState 上，
// 而不是 DOM 上：switchStudioMode 只切显隐，绝不清理它。
/** 渲染轮询间隔（2s，与后端四阶段回调节奏匹配） */
const PI_RENDER_POLL_MS = 2000;
/** 渲染阶段 → 进度条宽度（配音→0.1、音效→0.35、渲染→0.6、封包→0.95） */
const PI_RENDER_STAGE_PROGRESS = {
  配音: 0.1,
  音效: 0.35,
  渲染: 0.6,
  封包: 0.95,
  done: 1,
  queued: 0,
};
/** 阶段 → 进度条上的中文文案（未知阶段回落到「渲染中：xxx」） */
const PI_RENDER_STAGE_LABELS = {
  queued: '排队中：等待渲染资源',
  配音: '配音中：正在合成旁白',
  音效: '音效中：正在铺音效轨',
  渲染: '渲染中：Remotion 正在逐帧出图',
  封包: '封包中：正在拼接成片 MP4',
  done: '已完成',
};
/**
 * 进度条上的四个阶段胶囊（顺序与后端四阶段回调一致）。
 * index.html 里的 #pi-progress-stages 只预置了 analyze/script/voice/render 四个
 * 旧胶囊，与渲染四阶段（配音/音效/渲染/封包）对不上；本任务只允许改 app.js，
 * 因此这里按需把缺失的胶囊补进容器（幂等，重复调用不会重复插入）。
 */
const PI_RENDER_STAGE_STEPS = [
  { key: '配音', label: '合成配音' },
  { key: '音效', label: '铺设音效' },
  { key: '渲染', label: '渲染成片' },
  { key: '封包', label: '封包输出' },
];

/** 阶段 → 进度条宽度（0~1）；未知阶段回落到 fallback，绝不回退。 */
function piRenderStageRatio(stage, fallback = 0) {
  const key = piText(stage).trim();
  const ratio = PI_RENDER_STAGE_PROGRESS[key];
  if (typeof ratio !== 'number' || Number.isNaN(ratio)) return fallback;
  return ratio;
}

/** 取阶段文案（未知阶段给「渲染中：xxx」而不是空串）。 */
function piRenderStageLabel(stage) {
  const key = piText(stage).trim();
  return PI_RENDER_STAGE_LABELS[key] || (key ? `渲染中：${key}` : '渲染中');
}

/**
 * 确保 #pi-progress-stages 里存在渲染四阶段的胶囊（index.html 预置的旧胶囊
 * 与之无关，这里只补齐 data-pi-stage 标记的新胶囊，保持幂等）。
 */
function piRenderEnsureStageChips() {
  // T15b：阶段胶囊容器缺失时惰性创建；造不出来返回 null，调用方一律 return 不 throw。
  const wrap = piEnsureContainer('pi-progress-stages');
  if (!wrap) return null;
  PI_RENDER_STAGE_STEPS.forEach((step) => {
    if (wrap.querySelector(`[data-pi-stage="${step.key}"]`)) return;
    const chip = document.createElement('span');
    chip.className = 'pi-progress-step';
    chip.dataset.piStage = step.key;
    chip.textContent = step.label;
    wrap.appendChild(chip);
  });
  return wrap;
}

/** 标胶囊状态：当前阶段 active，之前的阶段 done（其余清空）。 */
function piRenderMarkStages(currentIdx) {
  const wrap = piRenderEnsureStageChips();
  if (!wrap) return;
  PI_RENDER_STAGE_STEPS.forEach((step, idx) => {
    const el = wrap.querySelector(`[data-pi-stage="${step.key}"]`);
    if (!el) return;
    el.classList.toggle('is-active', idx === currentIdx);
    el.classList.toggle('is-done', currentIdx >= 0 && idx < currentIdx);
  });
}

/**
 * 更新 #pi-progress 的进度条与阶段文案（进度单调不回退）。
 * @param {{stage?: string, message?: string}} info
 */
function piRenderUpdateProgress(info = {}) {
  const stage = piText(info.stage).trim();
  // T15b：进度区三个节点都走安全取法；单个缺失只跳过自身更新，不 throw。
  const fillEl = piSafeNode('pi-progress-fill');
  const stageEl = piSafeNode('pi-progress-stage');
  const pctEl = piSafeNode('pi-progress-pct');

  // 进度只增不减：后端四阶段回调乱序 / 轮询抖动都不会让进度条回退。
  const previous = Number(piState.renderRatio) || 0;
  const ratio = Math.min(1, Math.max(0, piRenderStageRatio(stage, previous)));
  const applied = Math.max(previous, ratio);
  piState.renderRatio = applied;

  const pct = Math.round(applied * 100);
  if (fillEl) fillEl.style.width = `${pct}%`;
  if (stageEl) stageEl.textContent = piText(info.message).trim() || piRenderStageLabel(stage);
  if (pctEl) pctEl.textContent = `${pct}%`;

  const currentIdx = PI_RENDER_STAGE_STEPS.findIndex((step) => step.key === stage);
  piRenderMarkStages(currentIdx);
}

/** 重置进度区到「等待开始」。 */
function piRenderResetProgress() {
  piState.renderRatio = 0;
  // T15b：节点缺失时安全跳过（piSafeNode 绝不抛错）。
  const fillEl = piSafeNode('pi-progress-fill');
  const stageEl = piSafeNode('pi-progress-stage');
  const pctEl = piSafeNode('pi-progress-pct');
  if (fillEl) fillEl.style.width = '0%';
  if (stageEl) stageEl.textContent = '等待开始';
  if (pctEl) pctEl.textContent = '0%';
  piRenderMarkStages(-1);
}

/** 渲染徽标（#pi-render-badge）文案与状态色。 */
function piRenderSetBadge(text, kind = '') {
  const badge = document.getElementById('pi-render-badge');
  if (!badge) return;
  badge.textContent = text;
  badge.classList.remove('running', 'failed', 'completed');
  if (kind) badge.classList.add(kind);
}

/** 渲染按钮的防重入开关：渲染期间（提交中 / 轮询中）禁用重复提交。 */
function piRenderSetBusy(busy) {
  const btn = document.getElementById('pi-start-render');
  if (!btn) return;
  const locked = Boolean(busy) || Boolean(piState.renderSubmitting);
  btn.disabled = locked;
  btn.setAttribute('aria-busy', locked ? 'true' : 'false');
}

/** 隐藏渲染结果区（每次重新提交前先收起上一轮结果）。 */
function piRenderHideResult() {
  const box = document.getElementById('pi-result');
  if (box) box.hidden = true;
  const video = document.getElementById('pi-video');
  if (video) {
    video.removeAttribute('src');
    if (typeof video.load === 'function') video.load();
  }
  const dl = document.getElementById('pi-download');
  if (dl) dl.removeAttribute('href');
  piState.renderResultUrl = '';
}

/**
 * 惰性创建失败诊断区（stage / message / 折叠 log_tail / 「重试」按钮）。
 * index.html 未预置这套节点，且本任务不允许改 index.html，所以在 app.js 里
 * 按需把它插到 #pi-progress 之后（幂等）。返回 { box, stageEl, msgEl, logWrap, logEl, retry }。
 */
function piRenderEnsureFailureBox() {
  let box = document.getElementById('pi-render-failure');
  if (!box) {
    const anchor = document.getElementById('pi-progress');
    const parent = anchor?.parentElement || document.getElementById('pi-step-render');
    if (!parent) return null;

    box = document.createElement('div');
    box.id = 'pi-render-failure';
    box.className = 'pi-render-failure';
    box.hidden = true;
    box.setAttribute('role', 'alert');

    const stageEl = document.createElement('div');
    stageEl.id = 'pi-render-failure-stage';
    stageEl.className = 'pi-render-failure-stage';
    box.appendChild(stageEl);

    const msgEl = document.createElement('div');
    msgEl.id = 'pi-render-failure-message';
    msgEl.className = 'pi-render-failure-message';
    box.appendChild(msgEl);

    const logWrap = document.createElement('details');
    logWrap.id = 'pi-render-log-wrap';
    logWrap.className = 'log-drawer pi-render-log-wrap';
    logWrap.hidden = true;
    const summary = document.createElement('summary');
    summary.textContent = '查看日志尾部（log_tail）';
    logWrap.appendChild(summary);
    const logEl = document.createElement('pre');
    logEl.id = 'pi-render-failure-log';
    logEl.className = 'pi-render-failure-log';
    logWrap.appendChild(logEl);
    box.appendChild(logWrap);

    const retry = document.createElement('button');
    retry.type = 'button';
    retry.id = 'pi-render-retry';
    retry.className = 'btn btn-gold btn-sm pi-render-retry';
    retry.textContent = '↻ 重试渲染';
    box.appendChild(retry);

    if (anchor && anchor.parentElement === parent) {
      anchor.insertAdjacentElement('afterend', box);
    } else {
      parent.appendChild(box);
    }
  }

  return {
    box,
    stageEl: document.getElementById('pi-render-failure-stage'),
    msgEl: document.getElementById('pi-render-failure-message'),
    logWrap: document.getElementById('pi-render-log-wrap'),
    logEl: document.getElementById('pi-render-failure-log'),
    retry: document.getElementById('pi-render-retry'),
  };
}

/** 隐藏失败诊断区（成功 / 重新提交时收起）。 */
function piRenderHideFailure() {
  const box = document.getElementById('pi-render-failure');
  if (!box) return;
  box.hidden = true;
  const stageEl = document.getElementById('pi-render-failure-stage');
  if (stageEl) stageEl.textContent = '';
  const msgEl = document.getElementById('pi-render-failure-message');
  if (msgEl) msgEl.textContent = '';
  const logEl = document.getElementById('pi-render-failure-log');
  if (logEl) logEl.textContent = '';
  const logWrap = document.getElementById('pi-render-log-wrap');
  if (logWrap) logWrap.hidden = true;
  const retry = document.getElementById('pi-render-retry');
  if (retry) retry.disabled = false;
}

/** 停止轮询定时器（重复提交 / 终态 / 卸载前统一走这里）。 */
function piRenderClearTimer() {
  if (piState.renderTimer) {
    clearInterval(piState.renderTimer);
    piState.renderTimer = null;
  }
}

/**
 * 展示失败诊断：stage + message + log_tail（折叠区）+「重试」按钮。
 * 不自动重试：重试只由用户点击 #pi-render-retry 触发。
 */
function piRenderShowFailure(job) {
  const error = job && typeof job.error === 'object' && job.error ? job.error : {};
  const stage = piText(error.stage).trim() || piText(job?.failedStage).trim() || '渲染';
  const message = piText(error.message).trim() || piText(job?.message).trim() || '渲染失败，请查看日志';
  // 服务端同时给 log_tail 与 logTail 两种驼峰，任一存在即用。
  const logTail = piText(error.log_tail).trim() || piText(error.logTail).trim();

  const refs = piRenderEnsureFailureBox();
  if (!refs || !refs.box) return;
  refs.box.hidden = false;
  if (refs.stageEl) refs.stageEl.textContent = `失败阶段：${stage}`;
  if (refs.msgEl) refs.msgEl.textContent = message;
  if (refs.logEl) refs.logEl.textContent = logTail;
  if (refs.logWrap) refs.logWrap.hidden = !logTail;
  if (refs.retry) refs.retry.disabled = false;

  piRenderSetBadge('渲染失败', 'failed');
  piRenderUpdateProgress({ stage, message: `失败（${stage}）：${message}` });
  showToast(`渲染失败（${stage}）：${message}`, 'error');
}

/**
 * 展示成功结果：mp4 直接可播放 + 可下载。
 * mp4_url 为空（后端跳过渲染的成功分支）时不给播放器，只提示文案。
 */
function piRenderShowResult(job) {
  const result = job && typeof job.result === 'object' && job.result ? job.result : {};
  const mp4Url = piText(result.mp4_url).trim() || piText(result.mp4Url).trim() || piText(result.mp4).trim();

  piRenderSetBadge('渲染完成', 'completed');
  piRenderUpdateProgress({ stage: 'done', message: '成片已生成，可直接播放或下载！' });

  const box = document.getElementById('pi-result');
  if (!box) return;
  box.hidden = false;

  const video = document.getElementById('pi-video');
  const down = document.getElementById('pi-download');
  const meta = document.getElementById('pi-result-meta');

  if (mp4Url) {
    piState.renderResultUrl = mp4Url;
    if (video) {
      if (video.dataset.src !== mp4Url) {
        video.src = mp4Url;
        video.dataset.src = mp4Url;
      }
      video.hidden = false;
    }
    if (down) {
      down.href = mp4Url;
      down.download = mp4Url.split('/').pop() || 'project.mp4';
      down.classList.remove('hidden');
    }
    if (meta) meta.textContent = piText(job?.message).trim() || '成片已生成，可直接播放或下载！';
    showToast('渲染完成：成片已生成', 'success');
    return;
  }

  // 无 mp4：不渲染假播放器，明确告诉用户本轮只产出音频与分镜。
  piState.renderResultUrl = '';
  if (video) video.hidden = true;
  if (down) {
    down.removeAttribute('href');
    down.classList.add('hidden');
  }
  if (meta) meta.textContent = piText(job?.message).trim() || '音频与分镜已生成（本次跳过渲染）';
}

/**
 * 渲染任务轮询：2s 一次的 GET /api/jobs/{job_id}（与 startPollingJob 同款风格）。
 * 终态（completed / failed）停止轮询并恢复提交按钮。
 */
function piRenderStartPolling(jobId) {
  piRenderClearTimer();
  piState.currentJobId = jobId;
  piRenderSetBusy(true);

  const poll = async () => {
    try {
      const data = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
      const job = data.job || {};
      const status = piText(job.status).trim();

      if (status === 'failed') {
        piRenderClearTimer();
        piState.renderSubmitting = false;
        piRenderSetBusy(false);
        piRenderShowFailure(job);
        return;
      }

      if (status === 'completed' || status === 'done') {
        piRenderClearTimer();
        piState.renderSubmitting = false;
        piRenderSetBusy(false);
        piRenderShowResult(job);
        return;
      }

      // running / queued：刷新阶段文案与进度条（按钮保持禁用）。
      piRenderUpdateProgress({
        stage: job.stage || 'queued',
        message: piText(job.message).trim() || undefined,
      });
    } catch (err) {
      // 网络抖动只是暂时现象：不清进度、不放弃轮询；但 404 说明任务已失效，
      // 必须停下以免前端永远转圈，并给出可执行提示。
      if (err && err.status === 404) {
        piRenderClearTimer();
        piState.renderSubmitting = false;
        piRenderSetBusy(false);
        piRenderShowFailure({
          error: {
            stage: '轮询',
            message: `任务 ${jobId} 不存在或已被清理：请重新点击「渲染成片」提交`,
            log_tail: '',
          },
        });
      }
    }
  };

  poll();
  piState.renderTimer = setInterval(poll, PI_RENDER_POLL_MS);
}

/**
 * 步骤 3 主入口：POST /api/projects/render 提交渲染任务。
 * 先校验 plan 存在（否则 toast + 不提交），提交成功后启动四阶段轮询。
 */
async function piRenderSubmit() {
  // 防重入：提交中 / 轮询中一律不接受重复点击。
  if (piState.renderSubmitting || piState.renderTimer) return;

  const plan = piState.plan;
  if (!plan || !Array.isArray(plan.scenes) || !plan.scenes.length) {
    showToast('请先在步骤 2 生成分镜方案，再提交渲染', 'error');
    piRenderSetBadge('待渲染');
    return;
  }

  const bgmToggle = document.getElementById('pi-bgm-toggle');
  const profileId = piSelectedProfileId();
  const options = { bgm: bgmToggle ? Boolean(bgmToggle.checked) : true };

  // 先清掉上一轮定时器 / 结果 / 失败区，再置 busy（避免按钮闪现可点）。
  piRenderClearTimer();
  piRenderHideResult();
  piRenderHideFailure();
  piRenderResetProgress();
  piState.renderSubmitting = true;
  piRenderSetBusy(true);
  piRenderSetBadge('渲染中', 'running');
  piRenderUpdateProgress({ stage: 'queued', message: '任务已提交，准备启动项目渲染…' });

  try {
    const payload = { plan, options };
    if (profileId) payload.ip_profile_id = profileId;
    const data = await api('/api/projects/render', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const jobId = piText(data.job_id).trim() || piText(data.job?.id).trim();
    if (!jobId) {
      throw new Error('渲染任务未返回 job_id，请在服务端日志中确认任务是否创建成功');
    }
    piState.currentJobId = jobId;
    piRenderStartPolling(jobId);
  } catch (err) {
    // 服务端错误（plan 校验失败 / API Key 缺失 / 仓库路径无效）一律显式暴露，
    // 不静默降级成「假成功」。
    piState.renderSubmitting = false;
    piRenderSetBusy(false);
    piRenderSetBadge('渲染失败', 'failed');
    piRenderShowFailure({
      error: {
        stage: '提交渲染',
        message: piText(err?.message).trim() || '渲染任务提交失败',
        log_tail: '',
      },
    });
  }
}

/** 点击「重试」：重新 POST render 提交（不自动重试，只由用户点击触发）。 */
function piRenderRetry() {
  if (piState.renderSubmitting || piState.renderTimer) return undefined;
  return piRenderSubmit();
}

/** 绑定步骤 3 的交互：#pi-start-render 提交 + 「重试」按钮重试。 */
function bindProjectIpStepThree() {
  const startBtn = document.getElementById('pi-start-render');
  startBtn?.addEventListener('click', () => piRenderSubmit());
  // 失败诊断区惰性创建后才有 #pi-render-retry，这里用事件委托兜住两种时机。
  const step = document.getElementById('pi-step-render');
  step?.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    if (!target.closest('#pi-render-retry')) return;
    event.preventDefault();
    piRenderRetry();
  });
  // 卸载 / 关页前清掉轮询定时器，避免页面销毁后仍在发请求。
  window.addEventListener('beforeunload', () => piRenderClearTimer());
}



// ── 后端连通性探活与横幅（T14a）──────────────────────────────────────────────
//
// index.html 锁定不改，因此横幅节点在失败时惰性创建并插到顶栏 .topbar 末尾；
// 探活成功（或后端恢复）时立即移除，避免误报常驻。

/** 惰性创建/复用的横幅节点 id（便于测试与验收断言）。 */
const BACKEND_BANNER_ID = 'backendBanner';

/** 最近一次探活结果：null 表示尚未探活。 */
let backendReachable = null;

/** 一次性注入横幅内联样式（styles.css 不在本任务可改范围，保证横幅始终可见）。 */
function backendBannerStyleOnce() {
  if (document.getElementById('backendBannerStyle')) return;
  const style = document.createElement('style');
  style.id = 'backendBannerStyle';
  style.textContent = `
    #backendBanner {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      margin: 0;
      padding: 10px 16px;
      background: rgba(180, 45, 45, 0.92);
      color: #fff;
      font-size: 13px;
      line-height: 1.5;
      position: relative;
      z-index: 20;
    }
    #backendBanner .backend-banner-dot { color: #ffd7d7; }
    #backendBanner .backend-banner-text { font-weight: 700; }
    #backendBanner .backend-banner-hint code {
      background: rgba(255, 255, 255, 0.18);
      border-radius: 4px;
      padding: 1px 5px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }
  `;
  (document.head || document.body).appendChild(style);
}

/** 惰性创建 #backendBanner 并挂到顶栏；找不到 .topbar 时挂到 body 顶部。 */
function backendBannerEnsure() {
  let banner = document.getElementById(BACKEND_BANNER_ID);
  if (banner) return banner;
  backendBannerStyleOnce();
  banner = document.createElement('div');
  banner.id = BACKEND_BANNER_ID;
  banner.setAttribute('role', 'alert');
  banner.dataset.state = 'down';
  banner.innerHTML = `
    <span class="backend-banner-dot" aria-hidden="true">●</span>
    <span class="backend-banner-text">后端未启动</span>
    <span class="backend-banner-hint">
      请在项目根目录运行 <code>bash start_web.sh</code>（或 <code>./start_web.sh</code>）启动服务，
      然后刷新本页面；服务默认监听 http://127.0.0.1:8765。
    </span>
    <button type="button" class="btn btn-ghost btn-sm" id="backendBannerRetry">重新检测</button>
  `;
  const host = document.querySelector('.topbar') || document.body;
  host.appendChild(banner);
  const retry = banner.querySelector('#backendBannerRetry');
  if (retry) {
    retry.addEventListener('click', async () => {
      retry.disabled = true;
      const health = await apiProbeHealth();
      if (health) {
        // T17b：后端恢复 —— 横幅已被移除，必须重放被探活早退跳过的首屏加载器，
        // 否则用户看到的是「半恢复空页」（横幅没了，三步工作流依旧空白）。
        // 重放统一收口在 backendRecoverFirstScreenLoaders 里（幂等，不重复渲染）。
        await backendRecoverFirstScreenLoaders();
      } else if (retry.isConnected) {
        retry.disabled = false;
      }
    });
  }
  return banner;
}

/** 探活失败：显示「后端未启动」横幅（不静默空白）。 */
function backendBannerShow() {
  backendReachable = false;
  backendBannerEnsure();
}

/** 探活成功：移除横幅。 */
function backendBannerHide() {
  backendReachable = true;
  const banner = document.getElementById(BACKEND_BANNER_ID);
  if (banner) banner.remove();
}

/**
 * 探活恢复后的首屏补载（T17b）：重放首屏加载器 + 补拉首屏数据。
 *
 * `boot()` 探活失败会直接早退，跳过 `loadHealth/loadThemes/...` 一整组加载器。
 * 恢复成功后必须把这一步补上，并且**先**重放 Project IP 首屏加载器
 * （`piReplayFirstScreenLoader`，幂等），保证三步工作流骨架与提示文案可见。
 * 每个加载器独立 try：单个接口失败不影响其余首屏区域的恢复。
 * @returns {Promise<{replayed: boolean}>}
 */
async function backendRecoverFirstScreenLoaders() {
  let replay = { replayed: false };
  try {
    if (typeof piReplayFirstScreenLoader === 'function') replay = piReplayFirstScreenLoader();
  } catch (err) {
    /* 重放本身已自带 try；这里再兜一层，恢复流程绝不因首屏渲染中断 */
  }
  const loaders = [
    ['loadHealth', loadHealth],
    ['loadThemes', loadThemes],
    ['loadBgms', loadBgms],
    ['loadTemplates', loadTemplates],
    ['loadSkills', loadSkills],
    ['loadJobs', loadJobs],
    ['loadRenders', loadRenders],
  ];
  for (const [name, fn] of loaders) {
    if (typeof fn !== 'function') continue;
    try {
      await fn();
    } catch (err) {
      // 单个加载器失败不阻断其余区域（横幅已收起，静默留痕即可）。
      // 提示自身也要 try：piDomWarn 若抛错会打断整个恢复循环。
      try {
        piDomWarn(`探活恢复后首屏加载器 ${name} 失败：${err && err.message ? err.message : err}`);
      } catch (ignored) {
        /* 提示失败不影响其余加载器补载 */
      }
    }
  }
  return replay;
}

/**
 * 页面初始化探活：GET /api/health。
 * 失败（服务未启动 / 断网 / 超时）时显示横幅，且不重复弹错误 toast
 * （横幅本身就是可执行的启动指引，避免与各 load 的错误提示刷屏）。
 * @returns {Promise<object|null>} 探活成功返回 health 响应体，失败返回 null
 */
async function apiProbeHealth() {
  try {
    // 探活静默：失败时由横幅给出可执行指引，不再弹一次 toast 刷屏。
    const res = await apiFetch('/api/health', { method: 'GET', silent: true });
    if (!res.ok) {
      backendBannerShow();
      return null;
    }
    const data = await res.json().catch(() => null);
    if (!data || data.ok === false) {
      backendBannerShow();
      return null;
    }
    backendBannerHide();
    return data;
  } catch (err) {
    backendBannerShow();
    return null;
  }
}

// ── Boot ─────────────────────────────────────────────────────────────────────
//
// 注意：boot() 的调用点必须留在文件最末尾（见文件底部的 `boot();`）。
// 本文件中 IP 档案弹窗（T13d1a）以及头像 / 声纹 / Key 配置等模块的 `const`
// 声明都排在 bindEvents() 之后，而 bindEvents() 会同步调用
// bindIpProfileModal() → ipEnsureProfileModal()。若在这些声明之前就调用
// boot()，就会踩进 TDZ 抛
// 「Cannot access 'IP_PROFILE_FIELD_ERRORS' before initialization」。

async function boot() {
  bindEvents();
  // T17a：首屏骨架先行 —— 纯同步渲染、不依赖后端在线。
  // 探活早退（下面 `return`）会把后续所有首屏加载器跳过，因此三步工作流骨架
  // 必须在探活之前就画出来，否则「后端未启动」时 Project IP 首屏就是纯白页。
  piBootFirstScreen();
  // 探活先行：后端未启动时立刻显示 #backendBanner 启动指引，而不是静默空白。
  const health = await apiProbeHealth();
  if (!health) {
    const pills = document.getElementById('healthPills');
    // T17b：早退分支保留可执行指引（点顶栏横幅「重新检测」或运行 start_web.sh）。
    // 恢复成功时 backendBannerRetry 会调 backendRecoverFirstScreenLoaders()
    // 重放首屏加载器（含 Project IP 首屏渲染），并让 loadHealth 覆盖这行提示。
    if (pills) {
      pills.innerHTML = '<span class="pill pill-warn">服务连接异常 · 点击上方横幅「重新检测」</span>';
    }
    return;
  }
  await Promise.all([
    loadHealth(),
    loadThemes(),
    loadBgms(),
    loadTemplates(),
    loadSkills(),
    loadJobs(),
    loadRenders(),
  ]);
}

// ── IP 档案弹窗：列表 / 表单 CRUD / 422 字段级错误（T13d1a）───────────────────
//
// 边界：本段只做「人设字段 CRUD + 列表渲染 + 422 fields 中文红字」。
// 头像上传（POST /api/ip-profiles/{id}/avatar）见 T13d1b，
// 声纹克隆与试听（clone-voice / preview-voice）见 T13d2a / T13d2b。
//
// DOM 约定：弹窗与字段节点在 index.html 已预置，但这里仍按「存在性优先、
// 缺失惰性创建」处理，避免节点被裁剪/改名后脚本直接抛错。

/** 弹窗状态：currentId 为空串表示「新建」，非空表示「编辑既有档案」。 */
const ipProfileState = {
  profiles: [],
  currentId: '',
  loading: false,
  saving: false,
};

/** 表单字段 → 输入框 id（顺序即渲染/校验顺序）。 */
const IP_PROFILE_FIELD_INPUTS = [
  ['display_name', 'ip-profile-display-name'],
  ['handle', 'ip-profile-handle'],
  ['tagline', 'ip-profile-tagline'],
  ['catchphrase', 'ip-profile-catchphrase'],
  ['cta', 'ip-profile-cta'],
  ['accent_color', 'ip-profile-accent-color'],
];

/** 表单字段 → 错误提示节点 id（对应 index.html 里 .pi-field-error 容器）。 */
const IP_PROFILE_FIELD_ERRORS = [
  ['display_name', 'ip-profile-display-name-error'],
  ['handle', 'ip-profile-handle-error'],
  ['tagline', 'ip-profile-tagline-error'],
  ['catchphrase', 'ip-profile-catchphrase-error'],
  ['cta', 'ip-profile-cta-error'],
  ['accent_color', 'ip-profile-accent-color-error'],
];

/** 字段错误容器 id → 输入框 id（惰性创建错误节点时用来找落点）。 */
const IP_PROFILE_ERROR_INPUT_IDS = {
  'ip-profile-display-name-error': 'ip-profile-display-name',
  'ip-profile-handle-error': 'ip-profile-handle',
  'ip-profile-tagline-error': 'ip-profile-tagline',
  'ip-profile-catchphrase-error': 'ip-profile-catchphrase',
  'ip-profile-cta-error': 'ip-profile-cta',
  'ip-profile-accent-color-error': 'ip-profile-accent-color',
};

/** 默认主色（与 pipeline/ip_profile.DEFAULT_ACCENT_COLOR 对齐）。 */
const IP_PROFILE_DEFAULT_ACCENT = '#4ECDC4';

/** 取字段错误容器 id（用于 422 fields 逐字段映射）。 */
function ipFieldErrorId(field) {
  const hit = IP_PROFILE_FIELD_ERRORS.find(([key]) => key === field);
  return hit ? hit[1] : null;
}

/**
 * 惰性补齐弹窗必需 DOM（仅在节点缺失时创建）。
 * 已有节点（index.html 预置）一律原样复用，绝不重建覆盖。
 */
function ipEnsureProfileModal() {
  const modal = document.getElementById('ip-profile-modal');
  if (!modal) return null;
  const body = modal.querySelector('.pi-modal-body') || modal;

  // 列表容器
  if (!document.getElementById('ip-profile-list')) {
    const list = document.createElement('div');
    list.className = 'pi-profile-list';
    list.id = 'ip-profile-list';
    body.appendChild(list);
  }
  // 「新建档案」按钮
  if (!document.getElementById('ip-profile-new')) {
    const host = modal.querySelector('.pi-profile-list-col .panel-title-row') || modal.querySelector('.pi-modal-head') || modal;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn btn-ghost btn-sm';
    btn.id = 'ip-profile-new';
    btn.textContent = '＋ 新建档案';
    host.appendChild(btn);
  }
  // 字段级错误容器
  IP_PROFILE_FIELD_ERRORS.forEach(([, errId]) => {
    if (document.getElementById(errId)) return;
    const input = document.getElementById(IP_PROFILE_ERROR_INPUT_IDS[errId] || '');
    const host = (input && input.parentElement) || modal;
    const box = document.createElement('div');
    box.className = 'pi-field-error';
    box.id = errId;
    host.appendChild(box);
  });
  // 提交 / 重置 / 删除按钮
  const actionHost = modal.querySelector('.pi-profile-form-actions') || body;
  if (!document.getElementById('ip-profile-save')) {
    const save = document.createElement('button');
    save.type = 'button';
    save.className = 'btn btn-gold';
    save.id = 'ip-profile-save';
    save.textContent = '保存档案';
    actionHost.appendChild(save);
  }
  if (!document.getElementById('ip-profile-reset')) {
    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'btn btn-ghost';
    reset.id = 'ip-profile-reset';
    reset.textContent = '清空表单';
    actionHost.appendChild(reset);
  }
  if (!document.getElementById('ip-profile-delete')) {
    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'btn btn-danger-ghost';
    del.id = 'ip-profile-delete';
    del.textContent = '删除此档案';
    del.hidden = true;
    actionHost.appendChild(del);
  }
  return modal;
}

/** 清空所有字段级错误提示（提交前 / 切换档案时调用）。 */
function ipClearProfileErrors() {
  IP_PROFILE_FIELD_ERRORS.forEach(([, errId]) => {
    const box = document.getElementById(errId);
    if (box) box.textContent = '';
  });
  ['ip-profile-save-hint', 'ip-profile-avatar-error', 'ip-profile-voice-error'].forEach((id) => {
    const box = document.getElementById(id);
    if (box) box.textContent = '';
  });
}

/**
 * 渲染 422 VALIDATION_FAILED 的字段级中文红字。
 * * ``fields`` 为 ``{字段名: 中文文案}``，逐字段写入对应 .pi-field-error 容器；
 * * 无法映射到具体输入框的字段（如 avatar_file / voice_id / id）累加到 save-hint，
 *   保证任何错误都不会被静默吞掉。
 * @returns {number} 已渲染的字段数量。
 */
function ipRenderProfileFieldErrors(fields, fallbackMessage = '') {
  ipClearProfileErrors();
  const orphans = [];
  const entries = fields && typeof fields === 'object' ? Object.entries(fields) : [];
  entries.forEach(([field, message]) => {
    const text = piText(message).trim();
    if (!text) return;
    const errId = ipFieldErrorId(field);
    const box = errId ? document.getElementById(errId) : null;
    if (box) {
      box.textContent = text;
      // 无障碍：把错误节点与输入框关联（不改变既有 DOM 结构）
      const inputId = IP_PROFILE_ERROR_INPUT_IDS[errId];
      if (inputId) box.setAttribute('data-for', inputId);
    } else {
      orphans.push(text);
    }
  });
  const hint = document.getElementById('ip-profile-save-hint');
  if (hint) {
    if (orphans.length) hint.textContent = orphans.join('；');
    else if (!entries.length && fallbackMessage) hint.textContent = fallbackMessage;
  }
  return entries.length;
}

/** 把档案字段写入输入框（空值即清空，颜色缺失回落默认色）。 */
function ipFillProfileForm(profile) {
  const source = profile && typeof profile === 'object' ? profile : {};
  IP_PROFILE_FIELD_INPUTS.forEach(([field, inputId]) => {
    const input = document.getElementById(inputId);
    if (!input) return;
    if (field === 'accent_color') {
      input.value = piText(source.accent_color) || IP_PROFILE_DEFAULT_ACCENT;
    } else {
      input.value = piText(source[field]);
    }
  });
  const picker = document.getElementById('ip-profile-accent-color-picker');
  const textInput = document.getElementById('ip-profile-accent-color');
  if (picker && textInput) picker.value = piText(textInput.value).toLowerCase();
}

/** 从表单读出档案载荷（字段名与 pipeline/ip_profile.py 的 JSON 键一一对应）。 */
function ipCollectProfileForm() {
  const payload = {};
  IP_PROFILE_FIELD_INPUTS.forEach(([field, inputId]) => {
    const input = document.getElementById(inputId);
    payload[field] = input ? piText(input.value).trim() : '';
  });
  if (!payload.accent_color) payload.accent_color = IP_PROFILE_DEFAULT_ACCENT;
  return payload;
}

/** 更新「当前编辑对象」标识：标题 / id 胶囊 / 删除按钮显隐。 */
function ipSyncProfileFormMeta() {
  const id = ipProfileState.currentId;
  const title = document.getElementById('ip-profile-form-title');
  if (title) title.textContent = id ? '编辑 IP 档案' : '新建 IP 档案';
  const pill = document.getElementById('ip-profile-current-id');
  if (pill) pill.textContent = id || '未保存';
  const del = document.getElementById('ip-profile-delete');
  if (del) del.hidden = !id;
}

/** 清空表单 → 进入「新建」态（同时清掉残留错误提示）。 */
function ipResetProfileForm() {
  ipProfileState.currentId = '';
  ipFillProfileForm({});
  ipClearProfileErrors();
  ipSyncProfileFormMeta();
  ipRenderProfileList();
  const hint = document.getElementById('ip-profile-save-hint');
  if (hint) hint.textContent = '填写人设字段后点击「保存档案」';
}

/** 把既有档案载入表单 → 进入「编辑」态。 */
function ipLoadProfileIntoForm(profile) {
  if (!profile || typeof profile !== 'object') return;
  ipProfileState.currentId = piText(profile.id);
  ipFillProfileForm(profile);
  ipClearProfileErrors();
  ipSyncProfileFormMeta();
  ipRenderProfileList();
  const hint = document.getElementById('ip-profile-save-hint');
  if (hint) {
    hint.textContent = profile.voice_id ? '已载入档案（已有声纹）' : '已载入档案（尚未克隆声纹）';
  }
}

/** 渲染档案列表：条目点击载入表单编辑，空列表显示 #ip-profile-empty。 */
function ipRenderProfileList() {
  const list = document.getElementById('ip-profile-list');
  const empty = document.getElementById('ip-profile-empty');
  if (!list) return;
  const profiles = Array.isArray(ipProfileState.profiles) ? ipProfileState.profiles : [];
  list.innerHTML = '';
  if (empty) empty.hidden = profiles.length > 0;
  profiles.forEach((profile) => {
    const id = piText(profile.id);
    const item = document.createElement('button');
    item.type = 'button';
    item.className = 'pi-profile-item';
    item.dataset.profileId = id;
    if (id && id === ipProfileState.currentId) item.classList.add('active');

    const name = document.createElement('span');
    name.className = 'pi-profile-item-name';
    name.textContent = piText(profile.display_name) || piText(profile.displayName) || id || '（未命名档案）';
    const meta = document.createElement('span');
    meta.className = 'pi-profile-item-meta';
    const handle = piText(profile.handle);
    const voice = profile.voice_id ? '已有声纹' : '未克隆声纹';
    meta.textContent = handle ? `${handle} · ${voice}` : voice;

    item.appendChild(name);
    item.appendChild(meta);
    item.addEventListener('click', () => ipLoadProfileIntoForm(profile));
    list.appendChild(item);
  });
}

/**
 * GET /api/ip-profiles → 刷新弹窗列表。
 * 失败时明确 toast 报错（不静默降级成空列表）。
 */
async function ipRefreshProfileList(options = {}) {
  const { silent = false } = options;
  if (ipProfileState.loading) return;
  ipProfileState.loading = true;
  try {
    const data = await api('/api/ip-profiles');
    const profiles = Array.isArray(data.profiles) ? data.profiles : [];
    ipProfileState.profiles = profiles;
    piState.profiles = profiles;
    // 当前编辑对象若已被外部删除，回落到「新建」态，避免表单指向幽灵档案。
    if (ipProfileState.currentId && !profiles.some((p) => piText(p.id) === ipProfileState.currentId)) {
      ipProfileState.currentId = '';
      ipSyncProfileFormMeta();
    }
    ipRenderProfileList();
  } catch (err) {
    if (!silent) showToast(`IP 档案列表加载失败：${err.message}`, 'error');
  } finally {
    ipProfileState.loading = false;
  }
}

/** 打开弹窗（移除 hidden）并刷新列表。 */
async function ipOpenProfileModal() {
  const modal = ipEnsureProfileModal();
  if (!modal) {
    showToast('页面缺少 IP 档案弹窗容器（#ip-profile-modal），请刷新页面重试', 'error');
    return;
  }
  modal.hidden = false;
  ipSyncProfileFormMeta();
  await ipRefreshProfileList();
}

/** 关闭弹窗（加回 hidden）。 */
function ipCloseProfileModal() {
  const modal = document.getElementById('ip-profile-modal');
  if (modal) modal.hidden = true;
}

/**
 * 保存档案：无 id → POST /api/ip-profiles；有 id → PUT /api/ip-profiles/{id}。
 * 422 VALIDATION_FAILED 时按 response.fields 逐字段渲染中文红字；
 * 成功刷新列表 + toast 提示（创建后切到「编辑」态，方便接着传头像/声纹）。
 */
async function ipSubmitProfile() {
  if (ipProfileState.saving) return;
  const saveBtn = document.getElementById('ip-profile-save');
  const hint = document.getElementById('ip-profile-save-hint');
  if (saveBtn) saveBtn.disabled = true;
  ipProfileState.saving = true;
  // 提交前清掉上一轮的错误提示，避免旧红字与本次结果混淆。
  ipClearProfileErrors();
  const editingId = ipProfileState.currentId;
  const payload = ipCollectProfileForm();
  const url = editingId ? `/api/ip-profiles/${encodeURIComponent(editingId)}` : '/api/ip-profiles';
  const method = editingId ? 'PUT' : 'POST';
  try {
    // 这里刻意不走 api()：需要拿到 422 响应体里的 fields 做字段级错误渲染。
    const res = await apiFetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    let data = {};
    try {
      data = await res.json();
    } catch (err) {
      data = {};
    }
    if (!res.ok) {
      const code = piText(data.error) || `REQUEST_FAILED(${res.status})`;
      const message = piText(data.message) || `保存失败（HTTP ${res.status}）`;
      if (res.status === 422 && data.fields && typeof data.fields === 'object') {
        const count = ipRenderProfileFieldErrors(data.fields, message);
        showToast(count ? `保存失败：有 ${count} 个字段需要修正` : `保存失败：${message}`, 'error');
        return;
      }
      if (hint) hint.textContent = `${code}：${message}`;
      showToast(`保存失败：${message}`, 'error');
      return;
    }
    const saved = data.profile && typeof data.profile === 'object' ? data.profile : null;
    if (saved) {
      ipProfileState.currentId = piText(saved.id) || ipProfileState.currentId;
      ipFillProfileForm(saved);
      ipSyncProfileFormMeta();
    }
    await ipRefreshProfileList();
    await piLoadProfiles();
    if (hint) hint.textContent = editingId ? '档案已更新' : '档案已创建';
    showToast(editingId ? 'IP 档案已更新' : 'IP 档案已创建', 'success');
  } catch (err) {
    // 网络层失败（断网 / 服务未起）也要明确报错，不静默假成功。
    if (hint) hint.textContent = `网络异常：${err.message}`;
    showToast(`保存失败：${err.message}`, 'error');
  } finally {
    ipProfileState.saving = false;
    if (saveBtn) saveBtn.disabled = false;
  }
}

/** 删除当前档案：confirm 确认 → DELETE /api/ip-profiles/{id} → 刷新列表。 */
async function ipDeleteProfile() {
  const id = ipProfileState.currentId;
  if (!id) {
    showToast('当前没有选中任何 IP 档案，无法删除', 'error');
    return;
  }
  const current = (ipProfileState.profiles || []).find((p) => piText(p.id) === id);
  const label = piText(current && current.display_name) || id;
  const ok = window.confirm(`确认删除 IP 档案「${label}」？删除后头像与声纹素材会一并移除，且不可恢复。`);
  if (!ok) return;
  const delBtn = document.getElementById('ip-profile-delete');
  if (delBtn) delBtn.disabled = true;
  try {
    const res = await apiFetch(`/api/ip-profiles/${encodeURIComponent(id)}`, { method: 'DELETE' });
    if (!res.ok) {
      let data = {};
      try {
        data = await res.json();
      } catch (err) {
        data = {};
      }
      const message = piText(data.message) || `删除失败（HTTP ${res.status}）`;
      showToast(`删除失败：${message}`, 'error');
      return;
    }
    ipProfileState.currentId = '';
    ipFillProfileForm({});
    ipSyncProfileFormMeta();
    await ipRefreshProfileList();
    await piLoadProfiles();
    showToast(`IP 档案「${label}」已删除`, 'success');
  } catch (err) {
    showToast(`删除失败：${err.message}`, 'error');
  } finally {
    if (delBtn) delBtn.disabled = false;
  }
}

/** 主色文本输入框 ↔ 取色器双向同步（均为既有 DOM，缺失时自动跳过）。 */
function ipBindAccentColorSync() {
  const textInput = document.getElementById('ip-profile-accent-color');
  const picker = document.getElementById('ip-profile-accent-color-picker');
  if (!textInput || !picker) return;
  textInput.addEventListener('input', () => {
    const value = piText(textInput.value).trim();
    if (/^#[0-9A-Fa-f]{6}$/.test(value)) picker.value = value.toLowerCase();
  });
  picker.addEventListener('input', () => {
    textInput.value = piText(picker.value).toUpperCase();
  });
}

/** 绑定 IP 档案弹窗事件（打开 / 关闭 / 新建 / 保存 / 重置 / 删除）。 */
function bindIpProfileModal() {
  // 幂等：boot() 与文件末尾兜底都会调一次，避免同一按钮绑两组监听。
  if (bindIpProfileModal._bound) return;
  bindIpProfileModal._bound = true;
  ipEnsureProfileModal();

  const openBtn = document.getElementById('btn-ip-profiles');
  openBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipOpenProfileModal();
  });

  const closeBtn = document.getElementById('ip-profile-modal-close');
  closeBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipCloseProfileModal();
  });

  // 点击遮罩（仅当落点就是遮罩本身）或按 Esc 关闭弹窗。
  const modal = document.getElementById('ip-profile-modal');
  modal?.addEventListener('click', (event) => {
    if (event.target === modal) ipCloseProfileModal();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    const host = document.getElementById('ip-profile-modal');
    if (host && !host.hidden) ipCloseProfileModal();
  });

  const newBtn = document.getElementById('ip-profile-new');
  newBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipResetProfileForm();
  });

  const saveBtn = document.getElementById('ip-profile-save');
  saveBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipSubmitProfile();
  });

  const resetBtn = document.getElementById('ip-profile-reset');
  resetBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipResetProfileForm();
  });

  const delBtn = document.getElementById('ip-profile-delete');
  delBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipDeleteProfile();
  });

  // 编辑输入时立刻清掉该字段的旧红字（避免「改完还红着」的错觉）。
  IP_PROFILE_FIELD_INPUTS.forEach(([field, inputId]) => {
    const input = document.getElementById(inputId);
    if (!input) return;
    input.addEventListener('input', () => {
      const errId = ipFieldErrorId(field);
      const box = errId ? document.getElementById(errId) : null;
      if (box) box.textContent = '';
    });
  });

  ipBindAccentColorSync();
  ipSyncProfileFormMeta();
}

piDeferUntilDeclarations(bindIpProfileModal);

// ── IP 档案头像上传与预览（T13d1b）───────────────────────────────────────────
//
// 边界：本段只负责「头像文件选择 → 前端预校验 → multipart 上传 → 预览刷新」。
// T13d1a 的档案 CRUD / 422 字段级错误逻辑一律复用，不重写。
//
// 服务端契约（web/server.py handle_upload_ip_profile_avatar）：
//   POST /api/ip-profiles/{profile_id}/avatar
//   multipart/form-data，part 名固定为 ``file``（文件名需带 PNG/JPG/WebP 扩展名）。
//   成功 → 200 {avatar_file, avatarFile, profile}。服务端已做 5MB 流式截断与魔数校验，
//   前端这层预校验只是「别把明显不合规的文件发出去」，绝不假成功。

/** 头像允许的 MIME 类型（与 index.html input[accept] 与服务端白名单对齐）。 */
const IP_AVATAR_MIME_TYPES = ['image/png', 'image/jpeg', 'image/jpg', 'image/webp'];
/** 头像允许的扩展名（部分系统 file.type 为空，按扩展名兜底判断）。 */
const IP_AVATAR_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.webp'];
/** 头像大小上限：5MB（与服务端 AVATAR_MAX_BYTES 一致）。 */
const IP_AVATAR_MAX_BYTES = 5 * 1024 * 1024;
/** 头像预览的失败占位图：内联 SVG，离线可用（不依赖任何外部请求）。 */
const IP_AVATAR_PLACEHOLDER_SRC = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
  + '<rect width="64" height="64" rx="32" fill="#1f2530"/>'
  + '<circle cx="32" cy="24" r="11" fill="#4a5568"/>'
  + '<path d="M12 56c0-11 9-18 20-18s20 7 20 18z" fill="#4a5568"/>'
  + '</svg>',
)}`;

/** 头像上传状态：uploading 期间禁用按钮，避免连点发多个请求。 */
const ipAvatarState = {
  uploading: false,
  previewUrl: '',
};

/**
 * 惰性补齐头像相关 DOM，并返回 {input, img, placeholder, btn, error, preview}。
 * index.html 已预置同名节点时原样复用；缺失时才创建（防节点被裁剪后脚本炸）。
 */
function ipEnsureAvatarNodes() {
  const modal = document.getElementById('ip-profile-modal');
  const existingInput = document.getElementById('ip-profile-avatar-input');
  const existingPreview = document.getElementById('ip-profile-avatar-preview');

  // 弹窗与预览/文件选择都在：直接复用既有节点（index.html 预置形态）。
  if (existingInput && existingPreview) {
    let img = document.getElementById('ip-profile-avatar-img');
    if (!img) {
      img = document.createElement('img');
      img.id = 'ip-profile-avatar-img';
      img.className = 'pi-avatar-img';
      img.alt = 'IP 头像预览';
      img.hidden = true;
      existingPreview.appendChild(img);
    }
    let placeholder = document.getElementById('ip-profile-avatar-placeholder');
    if (!placeholder) {
      placeholder = document.createElement('span');
      placeholder.id = 'ip-profile-avatar-placeholder';
      placeholder.className = 'pi-avatar-placeholder';
      placeholder.textContent = '头像';
      existingPreview.appendChild(placeholder);
    }
    const fallbackHost = existingInput.parentElement || modal || document.body;
    let btn = document.getElementById('ip-profile-avatar-btn');
    if (!btn) {
      btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-ghost btn-sm pi-upload-btn';
      btn.id = 'ip-profile-avatar-btn';
      btn.textContent = '上传头像（≤5MB）';
      fallbackHost.appendChild(btn);
    }
    let error = document.getElementById('ip-profile-avatar-error');
    if (!error) {
      error = document.createElement('div');
      error.className = 'pi-field-error';
      error.id = 'ip-profile-avatar-error';
      fallbackHost.appendChild(error);
    }
    return { input: existingInput, img, placeholder, btn, error, preview: existingPreview };
  }

  // 弹窗都不存在：无从挂载，交给调用方 toast 报错（不假成功）。
  if (!modal) return null;
  const host = modal.querySelector('.pi-asset-upload-row')
    || modal.querySelector('.pi-modal-body')
    || modal;

  let preview = existingPreview;
  if (!preview) {
    preview = document.createElement('div');
    preview.className = 'pi-avatar-preview';
    preview.id = 'ip-profile-avatar-preview';
    host.appendChild(preview);
  }
  let img = document.getElementById('ip-profile-avatar-img');
  if (!img) {
    img = document.createElement('img');
    img.id = 'ip-profile-avatar-img';
    img.className = 'pi-avatar-img';
    img.alt = 'IP 头像预览';
    img.hidden = true;
    preview.appendChild(img);
  }
  let placeholder = document.getElementById('ip-profile-avatar-placeholder');
  if (!placeholder) {
    placeholder = document.createElement('span');
    placeholder.id = 'ip-profile-avatar-placeholder';
    placeholder.className = 'pi-avatar-placeholder';
    placeholder.textContent = '头像';
    preview.appendChild(placeholder);
  }
  let input = existingInput;
  if (!input) {
    input = document.createElement('input');
    input.type = 'file';
    input.id = 'ip-profile-avatar-input';
    input.className = 'pi-file-input';
    input.hidden = true;
    input.accept = IP_AVATAR_EXTENSIONS.join(',');
    host.appendChild(input);
  }
  let btn = document.getElementById('ip-profile-avatar-btn');
  if (!btn) {
    btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn btn-ghost btn-sm pi-upload-btn';
    btn.id = 'ip-profile-avatar-btn';
    btn.textContent = '上传头像（≤5MB）';
    host.appendChild(btn);
  }
  let error = document.getElementById('ip-profile-avatar-error');
  if (!error) {
    error = document.createElement('div');
    error.className = 'pi-field-error';
    error.id = 'ip-profile-avatar-error';
    host.appendChild(error);
  }
  return { input, img, placeholder, btn, error, preview };
}

/** 写头像错误提示（红字容器 + toast，不静默吞错）。 */
function ipSetAvatarError(message) {
  const text = piText(message);
  const box = document.getElementById('ip-profile-avatar-error');
  if (box) box.textContent = text;
  if (text) showToast(text, 'error');
}

/** 清空头像错误提示。 */
function ipClearAvatarError() {
  const box = document.getElementById('ip-profile-avatar-error');
  if (box) box.textContent = '';
}

/** 取文件扩展名（小写，带点）；无扩展名返回空串。 */
function ipAvatarExtension(name) {
  const value = piText(name);
  const dot = value.lastIndexOf('.');
  return dot > 0 ? value.slice(dot).toLowerCase() : '';
}

/**
 * 前端预校验头像文件：类型（仅 PNG/JPG/WebP）与大小（≤5MB）。
 * @returns {string} 通过时返回空串，否则返回中文错误提示。
 */
function ipValidateAvatarFile(file) {
  if (!file) return '请选择要上传的头像文件';
  const mime = piText(file.type).toLowerCase();
  const extension = ipAvatarExtension(file.name);
  // file.type 可能为空（部分系统不识别），此时按扩展名兜底判断；
  // 两者都缺失时无法判定类型，按不合规拒绝（不把未知文件发给服务端）。
  if (!mime && !extension) {
    return '无法识别头像文件类型（缺少扩展名与 MIME），仅支持 PNG / JPG / WebP';
  }
  const mimeOk = mime ? IP_AVATAR_MIME_TYPES.includes(mime) : true;
  const extensionOk = extension ? IP_AVATAR_EXTENSIONS.includes(extension) : mimeOk;
  if (!mimeOk || !extensionOk) {
    return `头像仅支持 PNG / JPG / WebP 格式，当前文件为 ${piText(file.name) || '（无文件名）'}`;
  }
  const size = Number(file.size) || 0;
  if (size <= 0) return '头像文件内容为空（0 字节），请重新选择';
  if (size > IP_AVATAR_MAX_BYTES) {
    const mb = (size / (1024 * 1024)).toFixed(2);
    return `头像文件过大：${mb}MB，上限 5MB，请压缩后重试`;
  }
  return '';
}

/**
 * 渲染头像预览：有可用 url 显示 img，否则回退占位图。
 * @param {string} url 头像 url（objectURL / 服务端返回地址 / 占位图 dataURL）。
 */
function ipRenderAvatarPreview(url) {
  const img = document.getElementById('ip-profile-avatar-img');
  const placeholder = document.getElementById('ip-profile-avatar-placeholder');
  const source = piText(url);
  if (!img) {
    if (placeholder) placeholder.hidden = false;
    return;
  }
  if (!source) {
    img.hidden = true;
    img.removeAttribute('src');
    if (placeholder) placeholder.hidden = false;
    return;
  }
  // 加载失败（如服务端文件已被删）→ 回退占位图，避免破图。
  img.onerror = () => {
    img.onerror = null;
    img.hidden = true;
    img.removeAttribute('src');
    if (placeholder) placeholder.hidden = false;
  };
  img.src = source;
  img.hidden = false;
  if (placeholder) placeholder.hidden = true;
}

/**
 * 由档案对象推导头像预览地址。
 * 优先服务端返回的 avatar_url / avatarUrl；其次本次上传的本地 objectURL。
 */
function ipAvatarUrlFromProfile(profile) {
  const source = profile && typeof profile === 'object' ? profile : {};
  return piText(source.avatar_url) || piText(source.avatarUrl) || ipAvatarState.previewUrl;
}

/** 同步「当前编辑档案」的头像预览（切档案 / 上传成功后调用）。 */
function ipSyncAvatarPreview(profile) {
  const source = profile && typeof profile === 'object'
    ? profile
    : (ipProfileState.profiles || []).find((p) => piText(p.id) === ipProfileState.currentId);
  const url = ipAvatarUrlFromProfile(source);
  ipRenderAvatarPreview(url || '');
}

/**
 * 上传头像主流程：
 *  1. 未选文件 → toast 提示，不发请求；
 *  2. 预校验类型/大小不通过 → toast 中文提示 + 清空选择，不发请求；
 *  3. 档案尚无 id（未保存）→ toast「请先保存档案」，不发请求；
 *  4. POST /api/ip-profiles/{id}/avatar（multipart，part 名 ``file``）；
 *  5. 成功 → 刷新列表 + 表单 + 预览；失败 → 明确 toast 服务端中文诊断。
 */
async function ipUploadProfileAvatar() {
  const nodes = ipEnsureAvatarNodes();
  if (!nodes) {
    showToast('页面缺少 IP 档案弹窗容器（#ip-profile-modal），请刷新页面重试', 'error');
    return;
  }
  const { input, btn } = nodes;
  ipClearAvatarError();
  const file = input && input.files && input.files[0] ? input.files[0] : null;
  if (!file) {
    ipSetAvatarError('请先选择头像文件（PNG / JPG / WebP，≤5MB）');
    return;
  }
  // 预校验不通过：明确提示并清空选择，绝不把明显不合规的文件发给服务端。
  const problem = ipValidateAvatarFile(file);
  if (problem) {
    ipSetAvatarError(problem);
    ipResetAvatarInput(input);
    return;
  }
  const profileId = ipProfileState.currentId;
  if (!profileId) {
    ipSetAvatarError('请先保存档案，再上传头像');
    ipResetAvatarInput(input);
    return;
  }
  if (ipAvatarState.uploading) return;
  ipAvatarState.uploading = true;
  if (btn) btn.disabled = true;
  const form = new FormData();
  // part 名固定为 file：服务端 handle_upload_ip_profile_avatar 只认这个名字。
  form.append('file', file, file.name);
  try {
    const res = await apiFetch(`/api/ip-profiles/${encodeURIComponent(profileId)}/avatar`, {
      method: 'POST',
      body: form,
    });
    let data = {};
    try {
      data = await res.json();
    } catch (err) {
      data = {};
    }
    if (!res.ok) {
      const message = piText(data.message) || `头像上传失败（HTTP ${res.status}）`;
      ipSetAvatarError(message);
      return;
    }
    // 本次上传的文件立即可预览：objectURL 不依赖服务端是否提供头像静态路由。
    if (ipAvatarState.previewUrl && typeof URL !== 'undefined' && URL.revokeObjectURL) {
      URL.revokeObjectURL(ipAvatarState.previewUrl);
    }
    try {
      ipAvatarState.previewUrl = URL.createObjectURL(file);
    } catch (err) {
      ipAvatarState.previewUrl = '';
    }
    const saved = data.profile && typeof data.profile === 'object' ? data.profile : null;
    if (saved) {
      ipProfileState.currentId = piText(saved.id) || ipProfileState.currentId;
      ipFillProfileForm(saved);
      ipSyncProfileFormMeta();
    }
    const avatarName = piText(data.avatar_file) || piText(data.avatarFile);
    if (saved && avatarName && !piText(saved.avatar_file)) saved.avatar_file = avatarName;
    ipRenderAvatarPreview(ipAvatarUrlFromProfile(saved));
    await ipRefreshProfileList();
    await piLoadProfiles();
    // 刷新列表后把当前档案的头像预览再同步一次（避免列表重建把预览重置）。
    ipSyncAvatarPreview(saved);
    ipClearAvatarError();
    showToast('头像已上传', 'success');
  } catch (err) {
    // 网络层失败也要明确报错，并回退占位图（不留破图）。
    ipSetAvatarError(`头像上传失败：${err.message}`);
    ipRenderAvatarPreview(ipAvatarState.previewUrl || IP_AVATAR_PLACEHOLDER_SRC);
  } finally {
    ipAvatarState.uploading = false;
    if (btn) btn.disabled = false;
    ipResetAvatarInput(input);
  }
}

/** 清空 file input 的已选值（避免同一文件再次选择时 change 不触发）。 */
function ipResetAvatarInput(input) {
  if (!input) return;
  try {
    input.value = '';
  } catch (err) {
    /* 某些浏览器不允许置空，忽略即可 */
  }
}

/** 绑定头像上传事件（按钮触发 file input、change 即上传）。幂等。 */
function bindIpProfileAvatar() {
  if (bindIpProfileAvatar._bound) return;
  bindIpProfileAvatar._bound = true;
  const nodes = ipEnsureAvatarNodes();
  if (!nodes) return;
  const { input, btn } = nodes;
  btn?.addEventListener('click', (event) => {
    event.preventDefault();
    if (ipAvatarState.uploading) return;
    // 未保存档案也允许先选文件（选完再提示「请先保存档案」），保持提示路径单一。
    if (input) input.click();
  });
  input?.addEventListener('change', () => {
    ipUploadProfileAvatar();
  });
  ipSyncAvatarPreview(null);
}

piDeferUntilDeclarations(bindIpProfileAvatar);

// 头像预览随「切换 / 清空档案」联动：这里用包装（wrap）而不是改 T13d1a 的函数体，
// 保证 T13d1a 的保存 / 删除 / 错误渲染逻辑一行不动。
function ipWrapProfileFormSync() {
  if (ipWrapProfileFormSync._bound) return;
  ipWrapProfileFormSync._bound = true;
  if (typeof ipResetProfileForm === 'function') {
    const originalReset = ipResetProfileForm;
    ipResetProfileForm = function wrappedIpResetProfileForm(...args) {
      const result = originalReset.apply(this, args);
      // 清空表单 → 清掉上一张头像的本地预览，回到占位图（不留视觉误导）。
      if (ipAvatarState.previewUrl && typeof URL !== 'undefined' && URL.revokeObjectURL) {
        URL.revokeObjectURL(ipAvatarState.previewUrl);
      }
      ipAvatarState.previewUrl = '';
      ipClearAvatarError();
      ipRenderAvatarPreview('');
      return result;
    };
  }
  if (typeof ipLoadProfileIntoForm === 'function') {
    const originalLoad = ipLoadProfileIntoForm;
    ipLoadProfileIntoForm = function wrappedIpLoadProfileIntoForm(profile, ...rest) {
      const result = originalLoad.call(this, profile, ...rest);
      ipClearAvatarError();
      // 切到另一档案：本地 objectURL 不再对应当前档案，先清掉再按档案同步。
      if (ipAvatarState.previewUrl && typeof URL !== 'undefined' && URL.revokeObjectURL) {
        URL.revokeObjectURL(ipAvatarState.previewUrl);
      }
      ipAvatarState.previewUrl = '';
      ipSyncAvatarPreview(profile && typeof profile === 'object' ? profile : null);
      return result;
    };
  }
}

piDeferUntilDeclarations(ipWrapProfileFormSync);

// 打开弹窗后也同步一次头像预览（既有 ipOpenProfileModal 同样用包装方式挂尾钩子）。
function ipWrapModalOpen() {
  if (ipWrapModalOpen._bound) return;
  ipWrapModalOpen._bound = true;
  if (typeof ipOpenProfileModal !== 'function') return;
  const originalOpen = ipOpenProfileModal;
  ipOpenProfileModal = async function wrappedIpOpenProfileModal(...args) {
    const result = await originalOpen.apply(this, args);
    ipEnsureAvatarNodes();
    ipSyncAvatarPreview(null);
    return result;
  };
}

piDeferUntilDeclarations(ipWrapModalOpen);

// ── Edge-TTS 显式回退开关（T13d2b）───────────────────────────────────────────
//
// 背景：pipeline/project_runner.py 在克隆 Provider 失败时会原样上抛
// VoiceCloneError（绝不静默回退 Edge-TTS），要求用户显式改用 edge_tts 后
// 重新提交。这里的复选框就是这个「显式」动作的唯一入口。
//
// 硬约束（本段存在的全部理由）：
// * 渲染 plan 提交的 voice_provider 仅当用户显式勾选本复选框时才允许为
//   'edge_tts'；
// * 未勾选（默认）时一律使用档案中实际克隆成功的 provider；克隆未成功时宁可
//   留空交由后端明确报错，也绝不静默提交 'edge_tts'；
// * 复选框状态变化即 toast + 文案提示其「临时性质」。
//
// 无侵入：T13c 的 piRenderSubmit / T13b 的 piCollectPlanOptions 函数体一行
// 未改 —— 统一用「包装（wrap）挂尾钩子」在提交前对 payload 做后置校正。

/** Edge-TTS 显式回退状态。 */
const piEdgeTtsState = {
  // 用户是否已手动交互过复选框（决定提示语气）。
  touched: false,
};

/** 复选框 / 提示文案的 DOM id。 */
const PI_EDGE_TTS_TOGGLE_ID = 'pi-edge-tts-fallback';
const PI_EDGE_TTS_HINT_ID = 'pi-edge-tts-hint';
const PI_EDGE_TTS_CLONE_HINT_ID = 'ip-profile-clone-edge-hint';

/** 复选框文案：同时表达「克隆失败」+「临时」两重语义。 */
const PI_EDGE_TTS_TOGGLE_LABEL = '克隆失败？临时用 Edge-TTS 试跑';

/** Edge-TTS 的 provider 名（必须由用户显式勾选才允许提交）。 */
const PI_EDGE_TTS_PROVIDER = 'edge_tts';

/** 读取 #pi-profile-select 当前选中的档案对象（找不到返回 null）。 */
function piEdgeTtsSelectedProfile() {
  const profileId = (typeof piSelectedProfileId === 'function') ? piSelectedProfileId() : '';
  const profiles = Array.isArray(piState.profiles) ? piState.profiles : [];
  if (!profileId) return null;
  const hit = profiles.find((item) => piText(item && item.id).trim() === profileId);
  return hit && typeof hit === 'object' ? hit : null;
}

/**
 * 取档案中「实际克隆成功的 provider」。
 * 判定顺序：profile.voice_provider → profile.voiceProvider；
 * 只有 voice_id 而 provider 不明时返回空串 —— 绝不能把「provider 未知」说成
 * Edge-TTS，那会退化成静默回退。
 * @param {object|null} profile
 * @returns {string} provider 名；空串表示拿不到真实 provider。
 */
function piEdgeTtsProfileProvider(profile) {
  if (!profile || typeof profile !== 'object') return '';
  const explicit = piText(profile.voice_provider).trim()
    || piText(profile.voiceProvider).trim();
  return explicit ? explicit.toLowerCase() : '';
}

/**
 * 取档案里「是否真的克隆成功过声纹」的证据：``voice_id`` 非空。
 * 用于区分「压根没克隆」与「克隆过但 provider 未记录」两种提示语气。
 * @param {object|null} profile
 * @returns {boolean}
 */
function piEdgeTtsProfileHasVoiceId(profile) {
  if (!profile || typeof profile !== 'object') return false;
  return Boolean(piText(profile.voice_id).trim() || piText(profile.voiceId).trim());
}

/** 复选框是否被用户显式勾选。 */
function piEdgeTtsExplicitlyChecked() {
  const box = document.getElementById(PI_EDGE_TTS_TOGGLE_ID);
  return Boolean(box && box.checked);
}

/**
 * 解析本次提交应使用的 voice_provider（本任务的核心约束）。
 * @returns {string} 非空 provider 名；空串表示「不应提交 voice_provider 字段」。
 */
function piEdgeTtsResolveProvider() {
  // ① 显式勾选 → 唯一允许产出 edge_tts 的分支。
  if (piEdgeTtsExplicitlyChecked()) return PI_EDGE_TTS_PROVIDER;
  // ② 未勾选 → 一律用档案中实际克隆成功的 provider（可能为空）。
  const real = piEdgeTtsProfileProvider(piEdgeTtsSelectedProfile());
  if (!real || real === PI_EDGE_TTS_PROVIDER) return '';
  return real;
}

/** 提示文案：说明当前状态与「临时性质」。 */
function piEdgeTtsHintText() {
  if (piEdgeTtsExplicitlyChecked()) {
    return '⚠ 已勾选：本次提交会临时改用 Edge-TTS 系统音色（不会使用你的克隆声纹），仅用于试跑；克隆恢复后请取消勾选。';
  }
  const profile = piEdgeTtsSelectedProfile();
  const real = piEdgeTtsProfileProvider(profile);
  if (real && real !== PI_EDGE_TTS_PROVIDER) {
    return `当前使用档案实际克隆成功的声纹（${real}）；克隆失败时可临时勾选上面的复选框用 Edge-TTS 试跑。`;
  }
  if (piEdgeTtsProfileHasVoiceId(profile)) {
    // 有 voice_id 但没有 provider 记录：不能凭空猜 Provider（更不能猜成 edge_tts），
    // 明确要求重新克隆一次让服务端记录 provider。
    return '当前档案已有声纹 id，但服务端未记录它是哪个服务商克隆的：请到「IP 档案管理」里重新点击一次「克隆声纹」补全记录（不会重新计费克隆），或勾选上面的复选框临时用 Edge-TTS 试跑。';
  }
  return '当前档案还没有克隆成功的声纹：请先在 IP 档案里克隆声纹，或勾选上面的复选框临时用 Edge-TTS 试跑。';
}

/** 刷新提示文案（复选框状态变化 / 档案切换后调用）。 */
function piEdgeTtsSyncHint() {
  const hint = document.getElementById(PI_EDGE_TTS_HINT_ID);
  if (hint) hint.textContent = piEdgeTtsHintText();
  const box = document.getElementById(PI_EDGE_TTS_TOGGLE_ID);
  const wrap = box ? box.closest('.pi-edge-tts-wrap') : null;
  if (wrap) wrap.classList.toggle('is-armed', piEdgeTtsExplicitlyChecked());
}

/**
 * 惰性创建渲染选项区的 Edge-TTS 复选框 + 提示文案 + 克隆按钮旁说明。
 * index.html 未预置这些节点且本任务不允许改它，所以按需插入（幂等）。
 * @returns {{box: (HTMLElement|null), hint: (HTMLElement|null)}}
 */
function piEdgeTtsEnsureToggle() {
  let box = document.getElementById(PI_EDGE_TTS_TOGGLE_ID);
  let hint = document.getElementById(PI_EDGE_TTS_HINT_ID);

  if (!box) {
    const host = document.querySelector('#pi-step-render .pi-render-options')
      || document.getElementById('pi-step-render');
    if (host) {
      const wrap = document.createElement('div');
      wrap.className = 'pi-edge-tts-wrap';

      const label = document.createElement('label');
      label.className = 'toggle-inline pi-toggle pi-edge-tts-toggle';
      label.setAttribute('for', PI_EDGE_TTS_TOGGLE_ID);

      box = document.createElement('input');
      box.type = 'checkbox';
      box.id = PI_EDGE_TTS_TOGGLE_ID;
      // 默认不勾选：未显式勾选时任何路径都不允许提交 edge_tts。
      box.checked = false;
      label.appendChild(box);

      const text = document.createElement('span');
      text.textContent = PI_EDGE_TTS_TOGGLE_LABEL;
      label.appendChild(text);
      wrap.appendChild(label);

      hint = document.createElement('div');
      hint.id = PI_EDGE_TTS_HINT_ID;
      hint.className = 'muted-sm pi-edge-tts-hint';
      wrap.appendChild(hint);

      // 插到「渲染成片」主按钮之前：选项区里先勾选项、再点提交。
      const startBtn = document.getElementById('pi-start-render');
      if (startBtn && startBtn.parentElement === host) {
        startBtn.insertAdjacentElement('beforebegin', wrap);
      } else {
        host.appendChild(wrap);
      }

      box.addEventListener('change', () => {
        piEdgeTtsState.touched = true;
        piEdgeTtsSyncHint();
        if (box.checked) {
          showToast('已启用 Edge-TTS 临时试跑：本次提交会用系统音色，不是你的克隆声纹', 'info');
        } else {
          const real = piEdgeTtsProfileProvider(piEdgeTtsSelectedProfile());
          showToast(
            `已关闭 Edge-TTS 临时试跑：恢复使用档案实际克隆的声纹（${real || '未克隆成功，提交会被后端明确拦截'}）`,
            'info',
          );
        }
      });
    }
  }

  // 克隆按钮旁的说明文案（克隆失败 → 可去步骤 3 勾 Edge-TTS 临时试跑）。
  if (!document.getElementById(PI_EDGE_TTS_CLONE_HINT_ID)) {
    const cloneBtn = document.getElementById('ip-profile-clone-voice');
    const cloneHost = cloneBtn && cloneBtn.parentElement ? cloneBtn.parentElement : null;
    if (cloneHost) {
      const line = document.createElement('div');
      line.id = PI_EDGE_TTS_CLONE_HINT_ID;
      line.className = 'muted-sm pi-edge-tts-clone-hint';
      line.textContent = '克隆失败？到步骤 3「渲染成片」勾选「克隆失败？临时用 Edge-TTS 试跑」即可临时用系统音色试跑（不会覆盖你的克隆声纹）。';
      if (cloneBtn && cloneBtn.parentElement === cloneHost) {
        cloneBtn.insertAdjacentElement('afterend', line);
      } else {
        cloneHost.appendChild(line);
      }
    }
  }

  piEdgeTtsSyncHint();
  return { box, hint };
}

/**
 * 后置校正 payload：把 voice_provider 收敛到「仅显式勾选才允许 edge_tts」。
 * 就地修改并返回同一对象（便于透传）。
 * @param {object} payload 即将 POST 的请求体
 * @returns {object} 校正后的 payload
 */
function piEdgeTtsCorrectPayload(payload) {
  const body = payload && typeof payload === 'object' ? payload : {};
  const resolved = piEdgeTtsResolveProvider();

  // options.voice_provider（/api/projects/plan 的字段）
  if (body.options && typeof body.options === 'object') {
    if (resolved) {
      body.options.voice_provider = resolved;
    } else {
      // 未勾选且拿不到真实 provider：删掉字段，交给后端明确报错（不静默 edge_tts）。
      delete body.options.voice_provider;
    }
  }

  // plan.audio.voiceProvider / voice_provider（/api/projects/render 的字段）
  const audio = body.plan && typeof body.plan === 'object' ? body.plan.audio : null;
  if (audio && typeof audio === 'object') {
    if (resolved) {
      audio.voiceProvider = resolved;
      if ('voice_provider' in audio) audio.voice_provider = resolved;
    } else {
      // 未勾选时清除 audio 上的 edge_tts，避免「没勾也照样用系统音色」。
      const current = piText(audio.voiceProvider).trim().toLowerCase()
        || piText(audio.voice_provider).trim().toLowerCase();
      if (current === PI_EDGE_TTS_PROVIDER) {
        delete audio.voiceProvider;
        delete audio.voice_provider;
      }
    }
  }

  return body;
}

/**
 * 包装提交入口挂尾钩子，在真正发请求前校正 payload。
 * * piCollectPlanOptions（步骤 2 plan 提交）：返回前校正 voice_provider；
 * * api 层：只针对 /api/projects/plan 与 /api/projects/render 两个 body 做
 *   校正，避免影响其他接口。
 */
function piEdgeTtsWrapSubmitters() {
  if (piEdgeTtsWrapSubmitters._bound) return;
  piEdgeTtsWrapSubmitters._bound = true;

  // ① piCollectPlanOptions：返回值是最轻的切入点（不改函数体）。
  if (typeof piCollectPlanOptions === 'function') {
    const originalCollect = piCollectPlanOptions;
    piCollectPlanOptions = function wrappedPiCollectPlanOptions(...args) {
      const options = originalCollect.apply(this, args);
      if (options && typeof options === 'object') {
        piEdgeTtsCorrectPayload({ options });
      }
      return options;
    };
  }

  // ② api()：对 /api/projects/plan 与 /api/projects/render 的 body 做后置校正
  //    （piRenderSubmit 内部构造 payload 后直接调用 api，不便于插入其函数体）。
  if (typeof api === 'function' && !api.__piEdgeTtsWrapped) {
    const originalApi = api;
    const wrappedApi = function wrappedPiEdgeTtsApi(url, options = {}) {
      const target = piText(url);
      const isTarget = target.startsWith('/api/projects/plan')
        || target.startsWith('/api/projects/render');
      if (isTarget && options && typeof options.body === 'string') {
        try {
          const body = JSON.parse(options.body);
          if (body && typeof body === 'object') {
            piEdgeTtsCorrectPayload(body);
            options = { ...options, body: JSON.stringify(body) };
          }
        } catch (err) {
          // body 不是合法 JSON：原样提交，由后端明确报错（不吞错）。
        }
      }
      return originalApi(url, options);
    };
    wrappedApi.__piEdgeTtsWrapped = true;
    api = wrappedApi;
  }
}

/** 绑定：惰性建节点 + 包提交入口 + 档案切换刷新提示（幂等）。 */
function bindProjectIpEdgeTtsFallback() {
  if (bindProjectIpEdgeTtsFallback._bound) return;
  bindProjectIpEdgeTtsFallback._bound = true;
  piEdgeTtsEnsureToggle();
  piEdgeTtsWrapSubmitters();

  // 档案切换 → 提示文案与提交 provider 都要跟着变（同样用包装挂尾钩子）。
  if (typeof piLoadProfiles === 'function') {
    const originalLoadProfiles = piLoadProfiles;
    piLoadProfiles = async function wrappedPiLoadProfiles(...args) {
      const result = await originalLoadProfiles.apply(this, args);
      piEdgeTtsSyncHint();
      return result;
    };
  }
  const select = document.getElementById('pi-profile-select');
  if (select) select.addEventListener('change', () => piEdgeTtsSyncHint());
}

piDeferUntilDeclarations(bindProjectIpEdgeTtsFallback);

/**
 * 提交前的硬门禁：未勾选 Edge-TTS 且档案没有「实际克隆成功的 provider」时，
 * 必须**阻断提交**并给出可执行提示。
 *
 * 为什么不能用「删掉 voice_provider 字段」来阻断：
 * ``pipeline/project_director._normalize_options`` 里
 * ``_text(opts.get("voice_provider")) or DEFAULT_VOICE_PROVIDER``，而
 * ``DEFAULT_VOICE_PROVIDER = "edge_tts"`` —— 删字段等于静默回退 Edge-TTS，
 * 正是本任务明令禁止的「静默降级」。
 * @returns {{ok: boolean, reason: string, real: string}}
 */
function piEdgeTtsCheckSubmittable() {
  const profile = piEdgeTtsSelectedProfile();
  const real = piEdgeTtsProfileProvider(profile);
  const resolved = piEdgeTtsResolveProvider();
  if (resolved) return { ok: true, reason: '', real };
  let reason = '';
  if (real && real !== PI_EDGE_TTS_PROVIDER) {
    reason = '';
  } else if (piEdgeTtsProfileHasVoiceId(profile)) {
    // 有 voice_id 却拿不到 provider：绝不猜，也不静默删字段（后端会兜底成
    // edge_tts）。要求用户重跑一次克隆把 provider 记录补上。
    reason = '当前 IP 档案已克隆声纹，但服务端未记录它的服务商（provider）：'
      + '请到「IP 档案管理」里重新点击一次「克隆声纹」补全记录后再提交；'
      + '若只想先试跑，请勾选步骤 3 的「克隆失败？临时用 Edge-TTS 试跑」。';
  } else {
    reason = '当前 IP 档案还没有克隆成功的声纹：请先在「IP 档案管理」里克隆声纹；'
      + '若只想先试跑，请勾选步骤 3 的「克隆失败？临时用 Edge-TTS 试跑」再提交。';
  }
  return { ok: false, reason, real };
}

/** 阻断提交：toast + 失败诊断区，文案可直接照做。 */
function piEdgeTtsBlockSubmit(reason) {
  const message = reason || '未勾选 Edge-TTS 临时试跑，且档案没有克隆成功的声纹，已阻止提交';
  showToast(message, 'error');
  if (typeof piSetPlanStatus === 'function') piSetPlanStatus(message, 'error');
  if (typeof piRenderShowFailure === 'function') {
    piRenderShowFailure({
      error: { stage: '提交渲染', message, log_tail: '' },
    });
  }
  piEdgeTtsSyncHint();
}

// 用包装把「阻断提交」挂到两个真实出口上（不改 T13b / T13c 函数体）。
function piEdgeTtsApplySubmitGuard() {
  if (piEdgeTtsApplySubmitGuard._bound) return;
  piEdgeTtsApplySubmitGuard._bound = true;

  // ① api 层：/api/projects/plan 与 /api/projects/render 未通过门禁一律不发出。
  if (typeof api === 'function' && !api.__piEdgeTtsGuarded) {
    const inner = api;
    const guarded = async function guardedPiEdgeTtsApi(url, options = {}) {
      const target = piText(url);
      const isTarget = target.startsWith('/api/projects/plan')
        || target.startsWith('/api/projects/render');
      if (isTarget) {
        const verdict = piEdgeTtsCheckSubmittable();
        if (!verdict.ok) {
          piEdgeTtsBlockSubmit(verdict.reason);
          // 抛出带可执行中文文案的错误：既有 catch 分支会原样展示，不假成功。
          const err = new Error(verdict.reason);
          err.code = 'VOICE_PROVIDER_MISSING';
          throw err;
        }
      }
      return inner(url, options);
    };
    guarded.__piEdgeTtsGuarded = true;
    api = guarded;
  }
}

piDeferUntilDeclarations(piEdgeTtsApplySubmitGuard);

// ── 云端声纹 Key 配置状态展示（T16b-1）───────────────────────────────────────
//
// 位置：IP 声纹库弹窗（T13d1a 交付的 #ip-profile-modal 渲染体）内的追加区块。
//
// 硬约束：
// * Key 配置状态只通过 ``apiFetch`` 调 ``GET /api/voice-keys`` 回读，接口只回
//   布尔值 —— 本段**绝不回显任何明文 Key**，也不回显环境变量名；
// * 只展示白名单内的三个 Provider（fish_audio / minimax / elevenlabs），与后端
//   ``VOICE_KEY_PROVIDERS`` 封闭白名单一一对应；出现未知 Provider 一律忽略；
// * 读取失败时给出明确中文错误提示（绝不静默降级成「未配置」误导用户）；
// * DOM 全部惰性创建（先 getElementById 再 createElement），沿用现有
//   pi-* / pill / 弹窗样式类 —— index.html / styles.css 零改动；
// * 弹窗打开时的自动刷新用「包装（wrap）挂尾钩子」实现，T13d1a / T13d1b 已交付
//   的函数体一行不动（与既有的 ipWrapModalOpen 同理，尾钩子可叠加）。

/** Key 配置区容器 id（惰性创建）。 */
const VOICE_KEY_PANEL_ID = 'ip-profile-voice-key-panel';
/** Key 配置区三行 Provider 状态节点 id 前缀。 */
const VOICE_KEY_ROW_PREFIX = 'ip-profile-voice-key-row-';
/** Key 配置区状态提示节点 id（错误 / 加载中 / 刷新时间）。 */
const VOICE_KEY_STATUS_ID = 'ip-profile-voice-key-status';

/**
 * 允许展示的 Provider 白名单（顺序即渲染顺序）。
 * 与 web/server.py 的 ``VOICE_KEY_PROVIDERS`` 严格对齐：接口只按这份封闭名单
 * 回布尔值，前端也只按这份名单渲染，绝不接受 / 展示名单之外的键。
 */
const VOICE_KEY_PROVIDERS = [
  { key: 'fish_audio', label: 'FishAudio', applyHint: 'https://fish.audio' },
  { key: 'minimax', label: 'MiniMax', applyHint: 'https://platform.minimaxi.com' },
  { key: 'elevenlabs', label: 'ElevenLabs', applyHint: 'https://elevenlabs.io' },
];

/** 状态徽标文案（验收点：必须出现「已配置 / 未配置」两串中文文案）。 */
const VOICE_KEY_CONFIGURED_TEXT = '已配置';
const VOICE_KEY_MISSING_TEXT = '未配置';
/** 读取失败时的徽标文案：与「未配置」严格区分，避免把故障误报成「Key 丢了」。 */
const VOICE_KEY_FAILED_TEXT = '读取失败';
/** 保存成功 / 失败的提示文案前缀（T16b-2：保存交互必须给出可读中文提示）。 */
const VOICE_KEY_SAVE_OK_TEXT = '保存成功';
const VOICE_KEY_SAVE_FAILED_TEXT = '保存失败';
/** 每行密码输入框 / 保存按钮的 id 前缀（与白名单 Provider 一一对应）。 */
const VOICE_KEY_INPUT_PREFIX = 'ip-profile-voice-key-input-';
const VOICE_KEY_SAVE_PREFIX = 'ip-profile-voice-key-save-';

/**
 * Key 配置状态：``status`` 里只存布尔值，永远不存 Key 明文。
 * ``loaded`` 区分「还没查过（状态未知）」与「查过但未配置」。
 */
const voiceKeyState = {
  loaded: false,
  loading: false,
  failed: '',
  status: {},
  updatedAt: '',
};

/** 安全取节点（复用 T15b 的 piSafeNode，缺失时降级为 null 而非抛错）。 */
function vkSafeNode(id) {
  try {
    if (typeof piSafeNode === 'function') return piSafeNode(id);
    return document.getElementById(id);
  } catch (err) {
    return null;
  }
}

/** 取 IP 声纹库弹窗容器（缺失时返回 null，由调用方给出可读提示）。 */
function vkProfileModal() {
  return vkSafeNode('ip-profile-modal');
}

/**
 * 惰性创建「云端声纹 Key 配置」区块并返回容器节点。
 *
 * 幂等：已存在 ``#ip-profile-voice-key-panel`` 时原样复用（不重复堆叠），
 * 并且只在弹窗内缺失该区块时才新建 —— 保证 index.html 零改动。
 * @returns {HTMLElement|null} 区块容器；弹窗不存在时返回 null
 */
function vkEnsureKeyPanel() {
  try {
    const modal = vkProfileModal();
    if (!modal) return null;
    const existing = vkSafeNode(VOICE_KEY_PANEL_ID);
    if (existing) return existing;

    const panel = document.createElement('section');
    panel.id = VOICE_KEY_PANEL_ID;
    panel.className = 'pi-voice-key-panel';

    const head = document.createElement('div');
    head.className = 'panel-title-row';
    const title = document.createElement('h4');
    title.textContent = '云端声纹 Key 配置';
    head.appendChild(title);
    panel.appendChild(head);

    const hint = document.createElement('div');
    hint.className = 'muted-sm pi-voice-key-hint';
    hint.textContent = '状态由服务端回读，只显示是否已配置；填写后可保存，输入框不回显已有 Key。';
    panel.appendChild(hint);

    // 三行 Provider：状态徽标 + 状态文案（输入框 / 保存按钮留给后续任务）。
    VOICE_KEY_PROVIDERS.forEach((provider) => {
      const row = document.createElement('div');
      row.id = `${VOICE_KEY_ROW_PREFIX}${provider.key}`;
      row.className = 'pi-voice-key-row';
      row.dataset.provider = provider.key;

      const name = document.createElement('span');
      name.className = 'pi-voice-key-name';
      name.textContent = provider.label;
      row.appendChild(name);

      const badge = document.createElement('span');
      badge.className = 'pill pill-muted pi-voice-key-badge';
      badge.textContent = '检查中';
      row.appendChild(badge);

      const state = document.createElement('span');
      state.className = 'muted-sm pi-voice-key-state';
      state.textContent = '状态未知（打开弹窗后自动刷新）';
      row.appendChild(state);

      // 每行补全：密码型输入框（type=password，值绝不回显）+ 保存按钮。
      const input = document.createElement('input');
      input.id = `${VOICE_KEY_INPUT_PREFIX}${provider.key}`;
      input.type = 'password';
      input.className = 'pi-input pi-voice-key-input';
      input.autocomplete = 'off';
      input.spellcheck = false;
      input.placeholder = `${provider.label} API Key（保存后不回显）`;
      input.setAttribute('aria-label', `${provider.label} API Key`);
      row.appendChild(input);

      const save = document.createElement('button');
      save.id = `${VOICE_KEY_SAVE_PREFIX}${provider.key}`;
      save.type = 'button';
      save.className = 'btn btn-gold btn-sm pi-voice-key-save';
      save.textContent = '保存';
      save.dataset.provider = provider.key;
      save.addEventListener('click', () => { vkSaveProviderKey(provider.key); });
      row.appendChild(save);

      panel.appendChild(row);
    });

    const status = document.createElement('div');
    status.id = VOICE_KEY_STATUS_ID;
    status.className = 'pi-status-line';
    status.setAttribute('aria-live', 'polite');
    panel.appendChild(status);

    // 追加到弹窗内容区尾部，不覆盖既有 DOM 结构。
    const body = modal.querySelector('.pi-modal-body') || modal;
    body.appendChild(panel);
    return panel;
  } catch (err) {
    if (typeof piDomWarn === 'function') {
      piDomWarn(`云端声纹 Key 配置区创建失败：${piText(err && err.message)}`);
    }
    return null;
  }
}

/**
 * 归一化 ``GET /api/voice-keys`` 响应：只保留白名单 Provider 的布尔值。
 * 任何字符串（Key 明文 / 环境变量名）都不会被保留 —— 本段只认 ``true``。
 * @param {object} data 接口响应体
 * @returns {object} ``{fish_audio: bool, minimax: bool, elevenlabs: bool}``
 */
function vkNormalizeStatus(data) {
  const source = data && typeof data === 'object' ? data : {};
  const status = {};
  VOICE_KEY_PROVIDERS.forEach((provider) => {
    status[provider.key] = source[provider.key] === true;
  });
  return status;
}

/**
 * 渲染三行 Provider 的配置状态（已配置 / 未配置）。
 * 只写状态文案与徽标颜色，**不写任何明文 Key**。
 *
 * 三态必须分开建模（否则「读取失败」会被误读成「未配置」）：
 *   loaded=false 且 failed='' → 检查中（状态未知）
 *   loaded=false 且 failed!='' → 读取失败（明确报错，绝不冒充「未配置」）
 *   loaded=true  → 已配置 / 未配置
 * @param {object} status ``vkNormalizeStatus`` 的结果
 * @param {boolean} loaded 是否已成功回读过
 */
function vkRenderKeyStatuses(status, loaded) {
  const failed = piText(voiceKeyState.failed);
  VOICE_KEY_PROVIDERS.forEach((provider) => {
    const row = vkSafeNode(`${VOICE_KEY_ROW_PREFIX}${provider.key}`);
    if (!row) return;
    const badge = row.querySelector('.pi-voice-key-badge');
    const stateNode = row.querySelector('.pi-voice-key-state');
    const configured = Boolean(status && status[provider.key] === true);
    if (!loaded && failed) {
      if (badge) {
        badge.className = 'pill pill-muted pi-voice-key-badge';
        badge.textContent = VOICE_KEY_FAILED_TEXT;
      }
      if (stateNode) stateNode.textContent = `${provider.label} 配置状态读取失败，请重试`;
      return;
    }
    if (!loaded) {
      if (badge) {
        badge.className = 'pill pill-muted pi-voice-key-badge';
        badge.textContent = '检查中';
      }
      if (stateNode) stateNode.textContent = '状态未知（打开弹窗后自动刷新）';
      return;
    }
    if (badge) {
      badge.className = `pill pi-voice-key-badge ${configured ? 'pill-ok' : 'pill-warn'}`;
      badge.textContent = configured ? VOICE_KEY_CONFIGURED_TEXT : VOICE_KEY_MISSING_TEXT;
    }
    if (stateNode) {
      stateNode.textContent = configured
        ? `${provider.label} 已配置：可直接用该 Provider 克隆声纹`
        : `${provider.label} 未配置：到 ${provider.applyHint} 申请后配置再克隆`;
    }
  });
}

/** 写 Key 配置区的状态提示行（加载中 / 失败诊断 / 最近刷新时间）。 */
function vkSetKeyStatus(message, tone = '') {
  const box = vkSafeNode(VOICE_KEY_STATUS_ID);
  if (!box) return;
  box.textContent = piText(message);
  box.className = tone ? `pi-status-line is-${tone}` : 'pi-status-line';
}

/**
 * 刷新云端声纹 Key 配置状态：``apiFetch`` → ``GET /api/voice-keys``。
 *
 * 失败时明确报错（状态行中文诊断 + toast），绝不静默把「读取失败」显示成
 * 「未配置」—— 那会让用户误以为 Key 丢了。
 * @param {object} options ``{silent: boolean}`` 静默模式只更新状态行
 * @returns {Promise<object|null>} 归一化后的状态；失败返回 null
 */
async function vkRefreshKeyStatus(options = {}) {
  const { silent = false } = options;
  if (voiceKeyState.loading) return null;
  vkEnsureKeyPanel();
  voiceKeyState.loading = true;
  vkSetKeyStatus('正在读取云端声纹 Key 配置状态…');
  try {
    const res = await apiFetch('/api/voice-keys', { method: 'GET', silent });
    let data = {};
    try {
      data = await res.json();
    } catch (err) {
      data = {};
    }
    if (!res.ok) {
      const code = piText(data.error) || `REQUEST_FAILED(${res.status})`;
      const message = piText(data.message) || `读取云端声纹 Key 配置状态失败（HTTP ${res.status}）`;
      voiceKeyState.failed = `${code}：${message}`;
      voiceKeyState.loaded = false;
      vkRenderKeyStatuses({}, false);
      vkSetKeyStatus(`云端声纹 Key 配置状态读取失败 —— ${code}：${message}`, 'error');
      if (!silent) showToast(`云端声纹 Key 配置状态读取失败：${message}`, 'error');
      return null;
    }
    voiceKeyState.status = vkNormalizeStatus(data);
    voiceKeyState.loaded = true;
    voiceKeyState.failed = '';
    voiceKeyState.updatedAt = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    vkRenderKeyStatuses(voiceKeyState.status, true);
    vkSetKeyStatus(`云端声纹 Key 配置状态已刷新（${voiceKeyState.updatedAt}）`, 'success');
    return voiceKeyState.status;
  } catch (err) {
    // 网络层失败（服务未起 / 断网 / 超时）同样明确报错，不静默假成功。
    const reason = piText(err && err.message) || '未知网络错误';
    voiceKeyState.failed = reason;
    voiceKeyState.loaded = false;
    vkRenderKeyStatuses({}, false);
    vkSetKeyStatus(`云端声纹 Key 配置状态读取失败：${reason}`, 'error');
    return null;
  } finally {
    voiceKeyState.loading = false;
  }
}
/** 保存成功后统一 toast 文案（中文，明确到 Provider）。 */
function vkSaveSuccessMessage(label) {
  return `${label} 的 API Key ${VOICE_KEY_SAVE_OK_TEXT}（已写入服务端配置）`;
}

/**
 * 提取后端语义化错误文案（``error`` 码 + ``message`` + ``fields`` 明细）。
 * 后端 PUT /api/voice-keys 失败时会返回可执行中文提示，这里原样带给用户，
 * **绝不回显用户提交的 Key 明文**（后端也不会回传）。
 * @param {object} data 响应体
 * @param {number} status HTTP 状态码
 * @returns {string} 可读中文错误文案
 */
function vkBackendErrorText(data, status) {
  const source = data && typeof data === 'object' ? data : {};
  const code = piText(source.error) || `REQUEST_FAILED(${status})`;
  const message = piText(source.message) || `保存失败（HTTP ${status}）`;
  const fieldsDetail = [];
  const fields = source.fields && typeof source.fields === 'object' ? source.fields : null;
  if (fields) {
    Object.keys(fields).forEach((key) => {
      const detail = piText(fields[key]);
      if (detail) fieldsDetail.push(detail);
    });
  }
  const suffix = fieldsDetail.length ? `（${fieldsDetail.join('；')}）` : '';
  return `${code}：${message}${suffix}`;
}

/**
 * 保存某个 Provider 的 API Key：``apiFetch`` → ``PUT /api/voice-keys``。
 *
 * 成功：中文 toast 成功提示 → 清空密码输入框 → 重新 GET /api/voice-keys 刷新徽标；
 * 失败：把后端语义化错误文案原样展示（toast + 状态行），不改动输入框内容；
 * 全程**不回显任何明文 Key**（输入框 type=password，成功后置空）。
 * @param {string} providerKey 白名单内的 Provider key
 * @returns {Promise<boolean>} 是否保存成功
 */
async function vkSaveProviderKey(providerKey) {
  const provider = VOICE_KEY_PROVIDERS.find((item) => item.key === providerKey);
  if (!provider) {
    // 非白名单 Provider 一律拒绝（与后端封闭白名单同口径），不发请求。
    showToast(`${VOICE_KEY_SAVE_FAILED_TEXT}：不支持的 Provider`, 'error');
    return false;
  }
  const input = vkSafeNode(`${VOICE_KEY_INPUT_PREFIX}${provider.key}`);
  const saveBtn = vkSafeNode(`${VOICE_KEY_SAVE_PREFIX}${provider.key}`);
  const rawKey = input ? piText(input.value) : '';
  // 前置校验：与后端 VOICE_KEY_MIN_LENGTH 同口径，避免无意义的往返。
  if (!rawKey) {
    const msg = `${provider.label} 的 API Key 不能为空`;
    vkSetKeyStatus(`${VOICE_KEY_SAVE_FAILED_TEXT} —— ${msg}`, 'error');
    showToast(`${VOICE_KEY_SAVE_FAILED_TEXT}：${msg}`, 'error');
    if (input) input.focus();
    return false;
  }
  if (saveBtn) saveBtn.disabled = true;
  vkSetKeyStatus(`正在保存 ${provider.label} 的 API Key…`);
  try {
    const res = await apiFetch('/api/voice-keys', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider: provider.key, api_key: rawKey }),
    });
    let data = {};
    try {
      data = await res.json();
    } catch (err) {
      data = {};
    }
    if (!res.ok) {
      const detail = vkBackendErrorText(data, res.status);
      vkSetKeyStatus(`${VOICE_KEY_SAVE_FAILED_TEXT} —— ${detail}`, 'error');
      showToast(`${VOICE_KEY_SAVE_FAILED_TEXT}：${detail}`, 'error');
      return false;
    }
    // 成功：明文立即从输入框抹掉（绝不回显），再重新回读状态刷新徽标。
    if (input) input.value = '';
    vkSetKeyStatus(vkSaveSuccessMessage(provider.label), 'success');
    showToast(vkSaveSuccessMessage(provider.label), 'success');
    await vkRefreshKeyStatus({ silent: true });
    return true;
  } catch (err) {
    const reason = piText(err && err.message) || '未知网络错误';
    vkSetKeyStatus(`${VOICE_KEY_SAVE_FAILED_TEXT}：${reason}`, 'error');
    showToast(`${VOICE_KEY_SAVE_FAILED_TEXT}：${reason}`, 'error');
    return false;
  } finally {
    if (saveBtn) saveBtn.disabled = false;
  }
}

/**
 * 弹窗打开时自动刷新 Key 配置状态。
 * 不 await：刷新失败只影响区块内提示，不阻塞 T13d1a 的列表加载链路。
 */
function vkRefreshKeyStatusOnOpen() {
  try {
    vkEnsureKeyPanel();
    vkRefreshKeyStatus({ silent: true });
  } catch (err) {
    if (typeof piDomWarn === 'function') {
      piDomWarn(`云端声纹 Key 配置状态刷新失败：${piText(err && err.message)}`);
    }
  }
}

/**
 * 用包装（wrap）把自动刷新挂到既有弹窗打开逻辑尾部。
 * 幂等：重复调用只会绑一次；不改 T13d1a / T13d1b 的函数体。
 * 注意：既有的 ipWrapModalOpen 已经包过一层 —— 继续包装可叠加尾钩子。
 */
function vkWrapModalOpen() {
  if (vkWrapModalOpen._bound) return;
  vkWrapModalOpen._bound = true;
  if (typeof ipOpenProfileModal !== 'function') return;
  const originalOpen = ipOpenProfileModal;
  ipOpenProfileModal = async function wrappedIpOpenProfileModal(...args) {
    const result = await originalOpen.apply(this, args);
    vkRefreshKeyStatusOnOpen();
    return result;
  };
}

piDeferUntilDeclarations(vkWrapModalOpen);

// ── IP 档案声纹克隆与试听（T13d2a）───────────────────────────────────────────
//
// 背景：后端 POST /api/ip-profiles/{id}/clone-voice 与 /preview-voice 早在
// T10b 就已交付（异步 job + 轮询），但前端一直没有任何接线 —— 弹窗里的
// #ip-profile-clone-voice / #ip-profile-preview-voice 是死按钮，声纹永远克隆
// 不出来。而 T13d2b 的提交门禁要求「档案有实际克隆成功的 provider」，于是
// 整条 Project IP 链路在提交阶段被拦死（永远提示「还没有克隆成功的声纹」）。
// 本段就是补上这唯一缺失的一环：干声上传 → 克隆 job 轮询 → 写回声纹 → 试听。
//
// 硬约束（与后端契约严格对齐，绝不静默降级）：
// * 克隆失败时按 error.code 展示后端给的中文修复指引，**绝不写回任何 voice_id**，
//   也不把 provider 记成「已克隆成功」；
// * 干声与试听文本在前端做预校验（格式 / 大小 / 字数），但最终以服务端校验为准；
// * 试听走 POST /preview-voice 返回的 audio_url 播放，失败同样原样暴露；
// * Provider 白名单与服务端 VOICE_CLONE_PROVIDERS 对齐，且不含 edge_tts
//   （系统音色不能克隆，绝不允许假装克隆成功）。

/** 干声允许的扩展名（与服务端 VOICE_SAMPLE_EXTENSIONS 对齐）。 */
const IP_VOICE_SAMPLE_EXTENSIONS = ['.wav', '.mp3', '.m4a'];
/** 干声大小上限：20MB（与服务端 VOICE_SAMPLE_MAX_BYTES 对齐）。 */
const IP_VOICE_SAMPLE_MAX_BYTES = 20 * 1024 * 1024;
/** 试听文本字数上限（与服务端 PREVIEW_TEXT_MAX_CHARS 对齐）。 */
const IP_VOICE_PREVIEW_MAX_CHARS = 500;
/** 可克隆的 Provider 白名单（与服务端 VOICE_CLONE_PROVIDERS 对齐，不含 edge_tts）。 */
const IP_VOICE_CLONE_PROVIDERS = ['fish_audio', 'minimax', 'elevenlabs'];
/** 试听默认台词（用户没填时用它，避免空文本被服务端 422 打回）。 */
const IP_VOICE_PREVIEW_DEFAULT_TEXT = '这个项目，我先替你们用过一遍了。';
/** 声纹任务轮询间隔（与项目渲染轮询同款风格）。 */
const IP_VOICE_POLL_MS = 1600;

/** 声纹相关的 DOM 节点 id（index.html 已预置，缺失时全部安全降级）。 */
const IP_VOICE_NODE_IDS = {
  sampleInput: 'ip-profile-voice-sample-input',
  providerSelect: 'ip-profile-voice-provider',
  cloneBtn: 'ip-profile-clone-voice',
  cloneStatus: 'ip-profile-clone-status',
  voiceError: 'ip-profile-voice-error',
  voiceState: 'ip-profile-voice-state',
  previewBtn: 'ip-profile-preview-voice',
  previewText: 'ip-profile-preview-text',
  previewAudio: 'ip-profile-preview-audio',
};

/** 声纹状态：克隆/试听各自的在途标记与轮询定时器（互不干扰）。 */
const ipVoiceState = {
  cloning: false,
  previewing: false,
  cloneTimer: null,
  previewTimer: null,
};

/** 安全取节点（复用 piSafeNode：缺失时返回 null，绝不抛错）。 */
function ipVoiceNode(key) {
  if (typeof piSafeNode === 'function') return piSafeNode(IP_VOICE_NODE_IDS[key]);
  return document.getElementById(IP_VOICE_NODE_IDS[key]);
}

/** 把声纹错误显示到 #ip-profile-voice-error（同时清空状态行，避免两处互相矛盾）。 */
function ipVoiceSetError(message) {
  const box = ipVoiceNode('voiceError');
  if (box) box.textContent = piText(message);
}

/** 把克隆进度/结果写到 #ip-profile-clone-status（tone: '' | 'success' | 'error'）。 */
function ipVoiceSetStatus(message, tone = '') {
  const box = ipVoiceNode('cloneStatus');
  if (!box) return;
  box.textContent = piText(message);
  box.classList.remove('is-success', 'is-error', 'success', 'error');
  if (tone === 'success') box.classList.add('is-success');
  if (tone === 'error') box.classList.add('is-error');
}

/**
 * 刷新「当前声纹」状态行 + 试听按钮可用性。
 * @param {object|null} profile 当前档案（null 表示未保存的新建档案）
 */
function ipVoiceSyncState(profile) {
  const stateBox = ipVoiceNode('voiceState');
  const previewBtn = ipVoiceNode('previewBtn');
  const voiceId = piText(profile && profile.voice_id).trim();
  const provider = piText(profile && profile.voice_provider).trim();
  if (stateBox) {
    if (voiceId) {
      stateBox.textContent = provider
        ? `已克隆声纹：${provider}（voice_id=${voiceId}）`
        : `已克隆声纹（voice_id=${voiceId}，Provider 未记录）`;
    } else {
      stateBox.textContent = '尚未克隆声纹';
    }
  }
  if (previewBtn) {
    // 没有声纹且没有记录 provider 时，试听无从下手：按钮置灰并给出可执行提示。
    const usable = Boolean(voiceId) || Boolean(provider);
    previewBtn.disabled = !usable || ipVoiceState.previewing;
    previewBtn.title = usable ? '' : '请先上传干声并克隆声纹后再试听';
  }
}

/** 干声文件前端预校验（与服务端规则对齐；返回中文问题描述或 null）。 */
function ipVoiceValidateSample(file) {
  if (!file) return '请先选择干声文件（WAV / MP3 / M4A，≤20MB）';
  const name = piText(file.name).trim();
  if (!name) return '干声文件缺少文件名，请重新选择';
  const dot = name.lastIndexOf('.');
  const extension = dot >= 0 ? name.slice(dot).toLowerCase() : '';
  if (!IP_VOICE_SAMPLE_EXTENSIONS.includes(extension)) {
    return `声音克隆仅支持 WAV / MP3 / M4A 格式，当前文件类型为 ${extension || '（无扩展名）'}`;
  }
  const size = Number(file.size) || 0;
  if (size <= 0) return '上传的干声文件内容为空（0 字节），请重新录音或导出';
  if (size > IP_VOICE_SAMPLE_MAX_BYTES) {
    return `干声文件过大：${Math.round(size / 1024 / 1024)} MB，上限 20MB，请压缩或裁剪后重试`;
  }
  return null;
}

/** 取用户选择的 Provider（白名单校验；非法值回落到第一个可用项）。 */
function ipVoiceSelectedProvider() {
  const select = ipVoiceNode('providerSelect');
  const raw = piText(select && select.value).trim().toLowerCase();
  if (IP_VOICE_CLONE_PROVIDERS.includes(raw)) return raw;
  return IP_VOICE_CLONE_PROVIDERS[0];
}

/** 清空干声选择的已选值（避免同一文件再次选择时 change 不触发）。 */
function ipVoiceResetSampleInput() {
  const input = ipVoiceNode('sampleInput');
  if (!input) return;
  try {
    input.value = '';
  } catch (err) {
    /* 某些浏览器不允许置空，忽略即可 */
  }
}

/** 停掉克隆轮询并恢复按钮可用性。 */
function ipVoiceClearCloneTimer() {
  if (ipVoiceState.cloneTimer) {
    clearInterval(ipVoiceState.cloneTimer);
    ipVoiceState.cloneTimer = null;
  }
  ipVoiceState.cloning = false;
  const btn = ipVoiceNode('cloneBtn');
  if (btn) btn.disabled = false;
}

/** 停掉试听轮询并恢复按钮可用性。 */
function ipVoiceClearPreviewTimer() {
  if (ipVoiceState.previewTimer) {
    clearInterval(ipVoiceState.previewTimer);
    ipVoiceState.previewTimer = null;
  }
  ipVoiceState.previewing = false;
  ipVoiceSyncState(ipVoiceCurrentProfile());
}

/** 取当前正在编辑的档案对象（未保存时返回 null）。 */
function ipVoiceCurrentProfile() {
  const id = ipProfileState.currentId;
  if (!id) return null;
  const list = Array.isArray(ipProfileState.profiles) ? ipProfileState.profiles : [];
  const hit = list.find((item) => piText(item && item.id) === id);
  return hit && typeof hit === 'object' ? hit : null;
}

/**
 * 把克隆结果写回当前档案对象（仅内存 + 刷新列表/状态，落盘由后端完成）。
 * 关键：只写后端明确返回的 voice_id / provider，绝不伪造。
 */
function ipVoiceApplyCloneResult(voiceId, provider) {
  const id = ipProfileState.currentId;
  const list = Array.isArray(ipProfileState.profiles) ? ipProfileState.profiles : [];
  const hit = list.find((item) => piText(item && item.id) === id);
  if (hit) {
    hit.voice_id = piText(voiceId).trim() || null;
    if (IP_VOICE_CLONE_PROVIDERS.includes(piText(provider).trim().toLowerCase())) {
      hit.voice_provider = piText(provider).trim().toLowerCase();
    }
  }
  ipRenderProfileList();
  ipVoiceSyncState(hit || null);
  return hit || null;
}

/** 克隆任务失败：原样展示后端中文修复指引（按 error.code 归类），不写回任何 voice_id。 */
function ipVoiceHandleCloneFailure(job) {
  const err = job && typeof job.error === 'object' && job.error ? job.error : null;
  const code = piText((err && err.code) || (job && job.errorCode)).trim();
  const message = piText((err && err.message) || (job && job.error)).trim()
    || '声纹克隆失败，请稍后重试';
  const hints = {
    MISSING_API_KEY: '请先在弹窗的「云端声纹 Key 配置」区填写对应服务商的 API Key，再重新克隆。',
    AUTH_FAILED: 'Key 无效或已过期：请重新生成 Key 并保存后再试。',
    AUDIO_TOO_SHORT: '干声过短：请上传 15 秒以上的清晰人声（建议 15~60 秒）。',
    LOW_SNR: '干声信噪比过低：请在安静环境重新录制，避免背景音乐与杂音。',
    FALLBACK_REQUIRED: '当前 Provider 不支持克隆声纹，请改用 FishAudio / MiniMax / ElevenLabs。',
    INVALID_PROVIDER: '服务商不被支持：请重新选择 FishAudio / MiniMax / ElevenLabs。',
    INVALID_AUDIO: '干声文件不合规：请上传真实的 WAV / MP3 / M4A 人声。',
  };
  const hint = hints[code] || '';
  const detail = hint && !message.includes(hint) ? `${message}；${hint}` : message;
  ipVoiceSetError(detail);
  ipVoiceSetStatus(`克隆失败：${detail}`, 'error');
  showToast(`声纹克隆失败：${detail}`, 'error');
}

/** 轮询克隆任务：completed → 写回声纹并启用试听；failed → 展示修复指引。 */
function ipVoiceStartClonePolling(jobId) {
  if (ipVoiceState.cloneTimer) {
    clearInterval(ipVoiceState.cloneTimer);
    ipVoiceState.cloneTimer = null;
  }
  const poll = async () => {
    try {
      const data = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
      const job = data.job && typeof data.job === 'object' ? data.job : {};
      const status = piText(job.status).trim();

      if (status === 'failed') {
        ipVoiceClearCloneTimer();
        ipVoiceHandleCloneFailure(job);
        return;
      }
      if (status === 'completed' || status === 'done') {
        ipVoiceClearCloneTimer();
        const result = job.result && typeof job.result === 'object' ? job.result : {};
        const voiceId = piText(result.voice_id).trim();
        const provider = piText(result.provider).trim();
        if (!voiceId) {
          // 后端返回成功但没有 voice_id：绝不伪造，按失败处理。
          ipVoiceHandleCloneFailure({
            error: {
              code: 'PROVIDER_ERROR',
              message: '服务端未返回可用的 voice_id，请稍后重试或更换服务商',
            },
          });
          return;
        }
        ipVoiceSetError('');
        ipVoiceApplyCloneResult(voiceId, provider);
        ipVoiceSetStatus(`声纹克隆完成（${provider || '已记录'}）`, 'success');
        showToast('声纹克隆完成，已写入 IP 档案', 'success');
        // 刷新档案列表：后端已把 voice_id / voice_provider 落盘，同步「已有声纹」标记。
        try {
          await ipRefreshProfileList({ silent: true });
          if (typeof piLoadProfiles === 'function') await piLoadProfiles();
          ipVoiceSyncState(ipVoiceCurrentProfile());
        } catch (err) {
          /* 刷新失败不影响已完成的克隆：状态行已就地更新 */
        }
        return;
      }
      // running / queued：刷新进度文案（按钮保持禁用）。
      const progress = Number(job.progress);
      const label = piText(job.message).trim() || '正在克隆声纹…';
      ipVoiceSetStatus(Number.isFinite(progress) ? `${label}（${progress}%）` : label);
    } catch (err) {
      if (err && err.status === 404) {
        ipVoiceClearCloneTimer();
        ipVoiceHandleCloneFailure({
          error: {
            code: 'PROVIDER_ERROR',
            message: `声纹克隆任务 ${jobId} 不存在或已被清理：请重新点击「克隆声纹」`,
          },
        });
      }
      // 其他网络抖动：保持轮询，等待下一次。
    }
  };
  poll();
  ipVoiceState.cloneTimer = setInterval(poll, IP_VOICE_POLL_MS);
}

/** 点击「克隆声纹」：预校验 → multipart POST → 轮询 job。 */
async function ipVoiceClone() {
  if (ipVoiceState.cloning) return;
  ipVoiceSetError('');
  const profileId = ipProfileState.currentId;
  if (!profileId) {
    ipVoiceSetError('请先保存档案，再克隆声纹（声纹要写回档案，未保存无法归属）');
    ipVoiceSetStatus('请先保存档案', 'error');
    return;
  }
  const input = ipVoiceNode('sampleInput');
  const file = input && input.files && input.files[0] ? input.files[0] : null;
  const problem = ipVoiceValidateSample(file);
  if (problem) {
    ipVoiceSetError(problem);
    ipVoiceSetStatus(problem, 'error');
    ipVoiceResetSampleInput();
    return;
  }
  const provider = ipVoiceSelectedProvider();
  const btn = ipVoiceNode('cloneBtn');
  ipVoiceState.cloning = true;
  if (btn) btn.disabled = true;
  ipVoiceSetStatus(`正在上传干声到 ${provider} 克隆声纹…`);

  const form = new FormData();
  // part 名固定为 file + provider：服务端 handle_clone_voice 只认这两个名字。
  form.append('file', file, file.name);
  form.append('provider', provider);
  try {
    const res = await apiFetch(`/api/ip-profiles/${encodeURIComponent(profileId)}/clone-voice`, {
      method: 'POST',
      body: form,
    });
    let data = {};
    try {
      data = await res.json();
    } catch (err) {
      data = {};
    }
    if (!res.ok) {
      // 服务端错误（422 干声不合规 / 404 档案不存在 / 502 Provider 失败）原样展示。
      const message = piText(data.message) || `声纹克隆提交失败（HTTP ${res.status}）`;
      ipVoiceClearCloneTimer();
      ipVoiceSetError(message);
      ipVoiceSetStatus(`克隆失败：${message}`, 'error');
      showToast(`声纹克隆失败：${message}`, 'error');
      return;
    }
    const jobId = piText(data.job_id).trim() || piText(data.job && data.job.id).trim();
    if (!jobId) {
      ipVoiceClearCloneTimer();
      ipVoiceSetError('声纹克隆任务未返回 job_id，请在服务端日志中确认任务是否创建成功');
      return;
    }
    ipVoiceResetSampleInput();
    ipVoiceStartClonePolling(jobId);
  } catch (err) {
    ipVoiceClearCloneTimer();
    const message = piText(err && err.message).trim() || '声纹克隆请求失败';
    ipVoiceSetError(message);
    ipVoiceSetStatus(`克隆失败：${message}`, 'error');
    showToast(`声纹克隆失败：${message}`, 'error');
  }
}

/** 点击「试听当前声纹」：POST /preview-voice → 轮询 → 播放 audio_url。 */
async function ipVoicePreview() {
  if (ipVoiceState.previewing) return;
  ipVoiceSetError('');
  const profileId = ipProfileState.currentId;
  if (!profileId) {
    ipVoiceSetError('请先保存档案，再试听声纹');
    return;
  }
  const profile = ipVoiceCurrentProfile();
  const voiceId = piText(profile && profile.voice_id).trim();
  const recorded = piText(profile && profile.voice_provider).trim().toLowerCase();
  const provider = IP_VOICE_CLONE_PROVIDERS.includes(recorded)
    ? recorded
    : ipVoiceSelectedProvider();
  if (!voiceId) {
    ipVoiceSetError('当前档案还没有克隆成功的声纹：请先上传干声并点击「克隆声纹」');
    return;
  }
  const textInput = ipVoiceNode('previewText');
  const rawText = piText(textInput && textInput.value).trim();
  const text = rawText || IP_VOICE_PREVIEW_DEFAULT_TEXT;
  if (text.length > IP_VOICE_PREVIEW_MAX_CHARS) {
    ipVoiceSetError(
      `试听文本过长：${text.length} 字，上限 ${IP_VOICE_PREVIEW_MAX_CHARS} 字，请精简后重试`,
    );
    return;
  }
  ipVoiceState.previewing = true;
  ipVoiceSyncState(profile);
  try {
    const data = await api(`/api/ip-profiles/${encodeURIComponent(profileId)}/preview-voice`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, provider, voice_id: voiceId }),
    });
    const jobId = piText(data.job_id).trim() || piText(data.job && data.job.id).trim();
    if (!jobId) {
      ipVoiceClearPreviewTimer();
      ipVoiceSetError('试听任务未返回 job_id，请稍后重试');
      return;
    }
    ipVoiceStartPreviewPolling(jobId);
  } catch (err) {
    ipVoiceClearPreviewTimer();
    const message = piText(err && err.message).trim() || '试听合成失败';
    ipVoiceSetError(message);
    showToast(`试听合成失败：${message}`, 'error');
  }
}

/** 轮询试听任务：completed → 把 audio_url 塞进 <audio> 播放。 */
function ipVoiceStartPreviewPolling(jobId) {
  if (ipVoiceState.previewTimer) {
    clearInterval(ipVoiceState.previewTimer);
    ipVoiceState.previewTimer = null;
  }
  const poll = async () => {
    try {
      const data = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
      const job = data.job && typeof data.job === 'object' ? data.job : {};
      const status = piText(job.status).trim();
      if (status === 'failed') {
        ipVoiceClearPreviewTimer();
        const message = piText(job.error).trim() || '试听合成失败，请稍后重试';
        ipVoiceSetError(message);
        showToast(`试听合成失败：${message}`, 'error');
        return;
      }
      if (status === 'completed' || status === 'done') {
        ipVoiceClearPreviewTimer();
        const result = job.result && typeof job.result === 'object' ? job.result : {};
        const audioUrl = piText(result.audio_url).trim();
        if (!audioUrl) {
          ipVoiceSetError('试听任务未返回 audio_url，请稍后重试');
          return;
        }
        const audio = ipVoiceNode('previewAudio');
        if (!audio) {
          ipVoiceSetError('页面缺少试听播放器（#ip-profile-preview-audio），请刷新页面重试');
          return;
        }
        audio.src = audioUrl;
        try {
          const played = audio.play();
          if (played && typeof played.catch === 'function') played.catch(() => {});
        } catch (err) {
          /* 自动播放被浏览器拦截：用户仍可点播放器手动播放 */
        }
        ipVoiceSetError('');
        ipVoiceSetStatus('试听音频已生成，正在播放…', 'success');
        return;
      }
      const label = piText(job.message).trim() || '正在合成试听音频…';
      ipVoiceSetStatus(label);
    } catch (err) {
      if (err && err.status === 404) {
        ipVoiceClearPreviewTimer();
        ipVoiceSetError(`试听任务 ${jobId} 不存在或已被清理，请重新点击「试听当前声纹」`);
      }
    }
  };
  poll();
  ipVoiceState.previewTimer = setInterval(poll, IP_VOICE_POLL_MS);
}

/** 绑定声纹克隆与试听交互（幂等）。 */
function bindIpProfileVoice() {
  if (bindIpProfileVoice._bound) return;
  bindIpProfileVoice._bound = true;

  const cloneBtn = ipVoiceNode('cloneBtn');
  cloneBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipVoiceClone();
  });

  const previewBtn = ipVoiceNode('previewBtn');
  previewBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    ipVoicePreview();
  });

  // 选了干声就清掉上一次的红字，避免「换好文件还红着」的错觉。
  const sampleInput = ipVoiceNode('sampleInput');
  sampleInput?.addEventListener('change', () => {
    ipVoiceSetError('');
  });

  // Provider 下拉默认值兜底：index.html 缺失该节点时按白名单首项渲染状态。
  const select = ipVoiceNode('providerSelect');
  if (select && !IP_VOICE_CLONE_PROVIDERS.includes(piText(select.value).trim().toLowerCase())) {
    select.value = IP_VOICE_CLONE_PROVIDERS[0];
  }

  // 弹窗打开 / 表单切换档案时同步声纹状态（包装挂尾钩子，不改既有函数体）。
  if (typeof ipLoadProfileIntoForm === 'function') {
    const originalLoad = ipLoadProfileIntoForm;
    ipLoadProfileIntoForm = function wrappedIpLoadProfileIntoForm(profile, ...rest) {
      const result = originalLoad.call(this, profile, ...rest);
      ipVoiceClearCloneTimer();
      ipVoiceClearPreviewTimer();
      ipVoiceSetError('');
      ipVoiceSetStatus('');
      ipVoiceSyncState(profile && typeof profile === 'object' ? profile : null);
      return result;
    };
  }
  if (typeof ipResetProfileForm === 'function') {
    const originalReset = ipResetProfileForm;
    ipResetProfileForm = function wrappedIpResetProfileForm(...args) {
      const result = originalReset.apply(this, args);
      ipVoiceClearCloneTimer();
      ipVoiceClearPreviewTimer();
      ipVoiceSetError('');
      ipVoiceSetStatus('');
      ipVoiceSyncState(null);
      return result;
    };
  }
  if (typeof ipOpenProfileModal === 'function') {
    const originalOpen = ipOpenProfileModal;
    ipOpenProfileModal = async function wrappedIpOpenProfileModal(...args) {
      const result = await originalOpen.apply(this, args);
      ipVoiceSyncState(ipVoiceCurrentProfile());
      return result;
    };
  }

  ipVoiceSyncState(ipVoiceCurrentProfile());
}

piDeferUntilDeclarations(bindIpProfileVoice);

// Project IP 头部「IP 档案管理」按钮：此前没有任何监听（死按钮），
// 用户只能绕道顶栏「IP 声纹库」进弹窗。这里补上接线（幂等）。
function bindProjectIpManageButton() {
  if (bindProjectIpManageButton._bound) return;
  bindProjectIpManageButton._bound = true;
  const btn = document.getElementById('pi-profile-manage');
  if (!btn) return;
  btn.addEventListener('click', (event) => {
    event.preventDefault();
    ipOpenProfileModal();
  });
}

piDeferUntilDeclarations(bindProjectIpManageButton);

// ── 启动（必须位于所有模块级 const/let 声明之后，避免 TDZ）────────────────────
// 先把延后的模块级绑定入口跑完（此刻所有 const/let 均已求值，绝无 TDZ），
// 再进 boot()。顺序很重要：boot() → bindEvents() 依赖这些绑定已就位。
// ── VibeMotion 高审美画风选择与关键帧审美预览（T23b2）────────────────────────
// 4 套精调电影级画风 ↔ visualStyle 状态双向同步；archetype / transitionIn 徽章；
// 调用 POST /api/vibemotion/preview-stills 渲染多镜 Contact Sheet（含加载骨架、
// 明确中文错误诊断与一键重试）。全部 DOM 操作做存在性探测与幂等惰性创建。
const VM_PREMIUM_STYLES = [
  {
    id: 'vox_magazine',
    name: 'Vox 杂志科普',
    meta: '暖纸朱砂 · 杂志衬线',
    desc: '复古暖纸肌理与墨黑衬线大字，朱砂红点睛，适合人文与商业科普',
    swatches: ['#F6F1E7', '#FFFDF8', '#D93B22', '#B87A1E'],
    isLight: true,
  },
  {
    id: 'apple_minimal',
    name: 'Apple 极简白',
    meta: '纯净柔白 · 精密留白',
    desc: '纯净柔白与碳黑无衬线字体，钴蓝微光点睛，克制而精密的产品级质感',
    swatches: ['#F7F8FA', '#FFFFFF', '#2563EB', '#0EA5E9'],
    isLight: true,
  },
  {
    id: 'black_gold_cinema',
    name: '黑金电影',
    meta: '深黑鎏金 · 影院仪式感',
    desc: '深邃黑场搭配香槟金高光与胶片颗粒，大画幅电影叙事与仪式感首选',
    swatches: ['#0C0A07', '#241B10', '#E8BC66', '#F6E2B3'],
    isLight: false,
  },
  {
    id: 'deep_space_tech',
    name: '深空科技',
    meta: '深空蓝青 · 未来算力',
    desc: '深空蓝黑底与青蓝流体光网，通透玻璃拟态，硬核科技与 AI 主题首选',
    swatches: ['#060D1F', '#10254A', '#38BDF8', '#22D3EE'],
    isLight: false,
  },
];

const VM_STYLE_ALIAS_MAP = {
  'vox_magazine': 'vox_magazine',
  'vox-editorial': 'vox_magazine',
  'apple_minimal': 'apple_minimal',
  'minimal-white': 'apple_minimal',
  'black_gold_cinema': 'black_gold_cinema',
  'black-gold': 'black_gold_cinema',
  'deep_space_tech': 'deep_space_tech',
  'cyber-studio': 'deep_space_tech',
};

const VM_ARCHETYPE_LABELS = {
  kinetic_hero: '开场大字',
  split_compare: '双栏对照',
  metric_spotlight: '指标聚焦',
  bento_showcase: 'Bento 矩阵',
  timeline_flow: '时间流线',
  quote_cinema: '电影金句',
  isometric_diagram: '等轴架构',
  visual_metaphor: '意象隐喻',
};

const VM_TRANSITION_LABELS = {
  'mask-wipe': '遮罩擦除',
  'zoom-through': '对穿推进',
  'light-sweep': '光带扫掠',
  'cross-slide': '错位对滑',
};

const VM_ARCHETYPE_FALLBACK_ORDER = [
  'kinetic_hero', 'split_compare', 'metric_spotlight', 'bento_showcase',
  'timeline_flow', 'quote_cinema', 'isometric_diagram', 'visual_metaphor',
];

const VM_TRANSITION_FALLBACK_ORDER = ['mask-wipe', 'zoom-through', 'light-sweep', 'cross-slide'];
const VM_PREVIEW_TIMEOUT_MS = 240000;

function vmSafeEl(id) {
  if (typeof document === 'undefined' || !document || typeof document.getElementById !== 'function') return null;
  try {
    return document.getElementById(id) || null;
  } catch (err) {
    return null;
  }
}

function vmCanonicalStyleId(value) {
  if (typeof value !== 'string') return '';
  const key = value.trim();
  return VM_STYLE_ALIAS_MAP[key] || '';
}

function vmCurrentStyleId() {
  return (
    vmCanonicalStyleId(state.vmAestheticStyle) ||
    vmCanonicalStyleId(state.workspaceVisualStyle) ||
    'black_gold_cinema'
  );
}

function vmArchetypeLabel(value) {
  if (typeof value !== 'string' || !value.trim()) return '';
  return VM_ARCHETYPE_LABELS[value.trim()] || '';
}

function vmTransitionLabel(value) {
  if (typeof value !== 'string' || !value.trim()) return '';
  const norm = value.trim().toLowerCase().replace(/_/g, '-');
  return VM_TRANSITION_LABELS[norm] || '';
}

/** 分镜构图原型 / 转场徽章 HTML（仅使用 vm-* 类，不触碰 pi-*）。 */
function vmShotBadgesHtml(shot, index = 0, withFallback = false) {
  const item = shot && typeof shot === 'object' ? shot : {};
  const arche = (item.archetype && vmArchetypeLabel(item.archetype)) ||
    (withFallback ? VM_ARCHETYPE_LABELS[VM_ARCHETYPE_FALLBACK_ORDER[Math.abs(index) % VM_ARCHETYPE_FALLBACK_ORDER.length]] : '');
  const trans = (item.transitionIn && vmTransitionLabel(item.transitionIn)) ||
    (withFallback ? VM_TRANSITION_LABELS[VM_TRANSITION_FALLBACK_ORDER[Math.abs(index) % VM_TRANSITION_FALLBACK_ORDER.length]] : '');
  const badges = [];
  if (arche) {
    badges.push(`<span class="vm-badge vm-badge-archetype" data-archetype="${esc(item.archetype || '')}">构图 · ${esc(arche)}</span>`);
  }
  if (trans) {
    badges.push(`<span class="vm-badge vm-badge-transition" data-transition="${esc(item.transitionIn || '')}">转场 · ${esc(trans)}</span>`);
  }
  if (!badges.length) return '';
  return `<div class="vm-shot-badges">${badges.join('')}</div>`;
}

/** 渲染多镜关键帧接触表（Contact Sheet）。 */
function renderVmContactSheet(items) {
  const box = vmSafeEl('vmContactSheet');
  if (!box) return;
  const list = Array.isArray(items) ? items.filter((it) => it && it.url) : [];
  if (!list.length) {
    box.innerHTML = '';
    return;
  }
  box.innerHTML = list
    .map((item, idx) => {
      const archeLabel = vmArchetypeLabel(item.archetype) || '镜头关键帧';
      const frameNo = typeof item.frame === 'number' ? item.frame : idx;
      const url = `${item.url}${item.url.includes('?') ? '&' : '?'}v=${frameNo}`;
      return `
        <article class="vm-frame-card" data-frame="${esc(String(frameNo))}">
          <a class="vm-frame-thumb-link" href="${esc(url)}" target="_blank" rel="noopener" title="在新窗口查看原始尺寸关键帧">
            <img class="vm-frame-thumb" src="${esc(url)}" loading="lazy" alt="第 ${esc(String(frameNo))} 帧 · ${esc(archeLabel)}" />
          </a>
          <div class="vm-frame-caption">
            <span class="vm-badge vm-badge-archetype">${esc(archeLabel)}</span>
            <span class="vm-frame-tag">FRAME ${esc(String(frameNo))}</span>
          </div>
        </article>`;
    })
    .join('');
}

/** 渲染加载骨架 / 错误横幅（带重试按钮）/ 状态栏文案。 */
function renderVmPreviewFeedback() {
  const feedback = vmSafeEl('vmPreviewFeedback');
  const statusEl = vmSafeEl('vmPreviewStatus');
  const btn = vmSafeEl('vmPreviewStillsBtn');
  const loading = Boolean(state.vmPreviewLoading);
  const errorText = state.vmPreviewError || '';

  if (btn) {
    btn.disabled = loading;
    btn.textContent = loading ? '正在渲染关键帧…' : '🎬 关键帧审美预览';
  }
  if (statusEl) {
    statusEl.classList.remove('loading', 'error', 'success');
    if (loading) {
      statusEl.classList.add('loading');
      statusEl.textContent = `正在按「${VM_PREMIUM_STYLES.find((s) => s.id === vmCurrentStyleId())?.name || ''}」渲染多镜关键帧（每帧真实调用 Remotion 出图，约需 15~40 秒）…`;
    } else if (errorText) {
      statusEl.classList.add('error');
      statusEl.textContent = '关键帧预览生成失败，可点击右侧按钮重试';
    } else if (Array.isArray(state.vmPreviewItems) && state.vmPreviewItems.length) {
      statusEl.classList.add('success');
      statusEl.textContent = `已生成 ${state.vmPreviewItems.length} 张关键帧静帧，点击缩略图可查看原图。`;
    } else {
      statusEl.textContent = '基于当前导演分镜抽取最多 6 个代表原型镜头，真实渲染 1080p 关键帧供审美把关。';
    }
  }

  if (!feedback) return;
  if (loading) {
    feedback.innerHTML = `<div class="vm-skeleton-grid">${Array.from({ length: 6 })
      .map(() => '<div class="vm-skeleton-card" aria-hidden="true"></div>')
      .join('')}</div>`;
    return;
  }
  if (errorText) {
    feedback.innerHTML = `
      <div class="vm-error-banner" role="alert">
        <span>关键帧预览失败：${esc(errorText)}</span>
        <button type="button" class="btn btn-ghost btn-sm" id="vmPreviewRetryBtn">↻ 重新生成预览</button>
      </div>`;
    const retry = vmSafeEl('vmPreviewRetryBtn');
    if (retry && retry.dataset && retry.dataset.vmRetryBound !== '1') {
      retry.dataset.vmRetryBound = '1';
      retry.addEventListener('click', () => {
        runVmKeyframePreview();
      });
    }
    return;
  }
  feedback.innerHTML = '';
}

/** 惰性创建并挂载关键帧审美预览面板（幂等、节点缺失安全兜底）。 */
function ensureVmAestheticStudio() {
  let section = vmSafeEl('vmAestheticStudio');
  if (section && section.dataset && section.dataset.vmBuilt === '1') return section;
  if (typeof document === 'undefined' || !document || !document.body) return section || null;

  try {
    if (!section) {
      section = document.createElement('section');
      section.id = 'vmAestheticStudio';
      section.className = 'vm-aesthetic-panel';
      section.setAttribute('data-vm-preview-root', '1');
    }
    section.innerHTML = `
      <div class="vm-aesthetic-head">
        <div>
          <h3 class="vm-aesthetic-title">电影级画风与关键帧审美预览</h3>
          <p class="vm-aesthetic-subtitle">四套精调视觉主题共享 Cinema Motion Engine：8 套全屏构图原型、电影转场与流体光网实时切换。</p>
        </div>
      </div>
      <div class="vm-style-grid" id="vmStyleGrid"></div>
      <div id="vmJobShotBadges"></div>
      <div class="vm-preview-actions">
        <button type="button" class="btn btn-gold btn-lg" id="vmPreviewStillsBtn">🎬 关键帧审美预览</button>
        <span class="vm-preview-status" id="vmPreviewStatus"></span>
      </div>
      <div id="vmPreviewFeedback"></div>
      <div class="vm-contact-sheet" id="vmContactSheet"></div>
    `;

    if (!section.dataset || section.dataset.vmBuilt !== '1') {
      const workspace = vmSafeEl('view-workspace');
      const monitor = vmSafeEl('jobMonitorPanel');
      let mounted = false;
      if (workspace && monitor && typeof workspace.insertBefore === 'function') {
        workspace.insertBefore(section, monitor);
        mounted = true;
      } else if (workspace && typeof workspace.appendChild === 'function') {
        workspace.appendChild(section);
        mounted = true;
      }
      if (!mounted && document.body && typeof document.body.appendChild === 'function') {
        document.body.appendChild(section);
      }
      if (section.dataset) section.dataset.vmBuilt = '1';
    }

    const btn = vmSafeEl('vmPreviewStillsBtn');
    if (btn && btn.dataset && btn.dataset.vmBound !== '1') {
      btn.dataset.vmBound = '1';
      btn.addEventListener('click', () => {
        runVmKeyframePreview();
      });
    }
    renderVmStyleGrid();
    renderVmPreviewFeedback();
    if (Array.isArray(state.vmPreviewItems) && state.vmPreviewItems.length) {
      renderVmContactSheet(state.vmPreviewItems);
    }
    return section;
  } catch (err) {
    return section || null;
  }
}

function renderVmStyleGrid() {
  const box = vmSafeEl('vmStyleGrid');
  if (!box) return;
  const current = vmCurrentStyleId();
  box.innerHTML = VM_PREMIUM_STYLES
    .map((style) => {
      const active = style.id === current;
      const swatches = style.swatches
        .map((color) => `<span class="vm-style-swatch" style="background:${esc(color)}"></span>`)
        .join('');
      return `
        <button type="button" class="vm-style-card ${active ? 'active' : ''} ${style.isLight ? 'is-light-card' : ''}" data-vm-style-id="${esc(style.id)}" aria-pressed="${active ? 'true' : 'false'}">
          <div class="vm-style-swatches">${swatches}</div>
          <div class="vm-style-name">${esc(style.name)}</div>
          <div class="vm-style-desc">${esc(style.desc)}</div>
          <div class="vm-style-meta"><span>${esc(style.meta)}</span><span>${active ? '● 当前画风' : '选择 →'}</span></div>
        </button>`;
    })
    .join('');

  if (typeof box.querySelectorAll === 'function') {
    const cards = box.querySelectorAll('[data-vm-style-id]') || [];
    Array.from(cards).forEach((card) => {
      if (!card || typeof card.addEventListener !== 'function') return;
      card.addEventListener('click', () => {
        const id = card.dataset ? card.dataset.vmStyleId : card.getAttribute('data-vm-style-id');
        selectVmAestheticStyle(id);
      });
    });
  }
}

/** 旧主题选择器变更时同步 4 套卡片高亮态（不反向覆盖旧选择器值）。 */
function vmSyncFromExistingStylePicker(styleId) {
  const canonical = vmCanonicalStyleId(styleId);
  state.vmAestheticStyle = canonical || '';
  renderVmStyleGrid();
}

/** 选择 4 套高审美画风之一：同步全部 visualStyle 状态与既有选择器。 */
function selectVmAestheticStyle(styleId) {
  const canonical = vmCanonicalStyleId(styleId);
  if (!VM_PREMIUM_STYLES.some((s) => s.id === canonical)) return false;

  state.vmAestheticStyle = canonical;
  state.creatorVisualStyle = canonical;
  state.extractorVisualStyle = canonical;
  state.workspaceVisualStyle = canonical;

  try {
    renderThemePicker('creatorThemePicker', state.creatorVisualStyle, (id) => {
      state.creatorVisualStyle = id;
      vmSyncFromExistingStylePicker(id);
    });
    renderThemePicker('extractorThemePicker', state.extractorVisualStyle, (id) => {
      state.extractorVisualStyle = id;
      vmSyncFromExistingStylePicker(id);
    });
    renderThemePicker('wsThemePicker', state.workspaceVisualStyle, (id) => {
      state.workspaceVisualStyle = id;
      vmSyncFromExistingStylePicker(id);
    });
  } catch (err) {
    /* 旧选择器节点异常不影响核心状态同步 */
  }
  renderVmStyleGrid();
  return true;
}

/** 把最近一次 VibeMotion 任务的镜头原型/转场摘要同步进徽章条。 */
function renderVmJobShotBadges(job) {
  const host = vmSafeEl('vmJobShotBadges');
  if (!host || !job || !job.result) return;
  const scenes = Array.isArray(job.result.scenes) ? job.result.scenes : [];
  if (!scenes.length) return;
  host.innerHTML = `
    <div class="vm-shot-badges" style="margin-top:14px">
      <span class="vm-shot-badges-title">当前分镜构图编排：</span>
      ${scenes
        .slice(0, 12)
        .map(
          (s, idx) =>
            `<span class="vm-badge vm-badge-archetype">${esc((s.archetype && vmArchetypeLabel(s.archetype)) || VM_ARCHETYPE_LABELS[VM_ARCHETYPE_FALLBACK_ORDER[idx % VM_ARCHETYPE_FALLBACK_ORDER.length]])}</span>`,
        )
        .join('')}
    </div>`;
}

/** 自带长超时的预览请求（Remotion 出图远慢于普通 10s 接口，不走默认 10s 截断）。 */
async function vmFetchPreviewStills(payload, timeoutMs = VM_PREVIEW_TIMEOUT_MS) {
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  let timedOut = false;
  const timer = controller && typeof setTimeout === 'function'
    ? setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, timeoutMs)
    : null;

  try {
    const path = '/api/vibemotion/preview-stills';
    const url = typeof apiResolveUrl === 'function' ? apiResolveUrl(path, API_BASE) : path;
    const init = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    };
    if (controller) init.signal = controller.signal;
    const res = await fetch(url, init);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = data.error || data.message || `请求失败（HTTP ${res.status}）`;
      const err = new Error(msg);
      err.status = res.status;
      err.code = data.code || 'PREVIEW_REQUEST_FAILED';
      throw err;
    }
    return data;
  } catch (err) {
    if (err && err.code && String(err.code).indexOf('PREVIEW_') === 0) throw err;
    if (timedOut || (err && err.name === 'AbortError')) {
      throw new Error(`关键帧渲染超时（超过 ${Math.round(timeoutMs / 1000)} 秒），请减少预览帧数或稍后重试。`);
    }
    if (err && typeof err.message === 'string' && err.message.indexOf('请求失败') === 0) throw err;
    throw new Error('无法连接后端预览服务，请确认 Web 服务已启动且可访问。');
  } finally {
    if (timer && typeof clearTimeout === 'function') clearTimeout(timer);
  }
}

/** 「关键帧审美预览」主流程：加载态 → 请求 → Contact Sheet 或明确错误 + 重试。 */
async function runVmKeyframePreview() {
  if (state.vmPreviewLoading) return;
  ensureVmAestheticStudio();

  const theme = vmCurrentStyleId();
  state.vmPreviewLoading = true;
  state.vmPreviewError = '';
  renderVmPreviewFeedback();

  try {
    const data = await vmFetchPreviewStills({ theme, frames: [25, 180, 360, 540, 720, 900] });
    const items = Array.isArray(data.items) ? data.items.filter((it) => it && it.url) : [];
    if (!items.length) {
      throw new Error('后端未返回任何有效关键帧图片，请检查导演分镜文件是否存在。');
    }
    state.vmPreviewItems = items;
    state.vmPreviewError = '';
    const host = vmSafeEl('vmJobShotBadges');
    if (host) {
      host.innerHTML = `
        <div class="vm-shot-badges" style="margin-top:14px">
          <span class="vm-shot-badges-title">本次抽检镜头原型：</span>
          ${items.map((it) => `<span class="vm-badge vm-badge-archetype">${esc(vmArchetypeLabel(it.archetype) || '镜头原型')}</span>`).join('')}
        </div>`;
    }
    renderVmContactSheet(items);
  } catch (err) {
    state.vmPreviewItems = [];
    state.vmPreviewError = (err && err.message) || '未知渲染错误';
    const box = vmSafeEl('vmContactSheet');
    if (box) box.innerHTML = '';
  } finally {
    state.vmPreviewLoading = false;
    renderVmPreviewFeedback();
  }
}

function vmBindAestheticStudio() {
  try {
    ensureVmAestheticStudio();
    renderVmStyleGrid();
    renderVmPreviewFeedback();
  } catch (err) {
    /* 首屏绑定失败不影响其余模块 */
  }
}

piDeferUntilDeclarations(vmBindAestheticStudio);

piRunDeferredBindings();
boot();
