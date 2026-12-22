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

async function api(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `请求失败 (${res.status})`);
  }
  return data;
}

// ── Navigation ───────────────────────────────────────────────────────────────

function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll('.view').forEach((v) => v.classList.remove('active'));
  document.getElementById(`view-${viewName}`)?.classList.add('active');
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
    loadJobs().then(renderHistory);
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
  });
  renderThemePicker('extractorThemePicker', state.extractorVisualStyle, (id) => {
    state.extractorVisualStyle = id;
  });
}

function populateWorkspaceThemeSelect() {
  state.workspaceVisualStyle = state.activeTemplate?.styleProfile?.visualStyle || 'auto';
  renderThemePicker('wsThemePicker', state.workspaceVisualStyle, (id) => {
    state.workspaceVisualStyle = id;
  });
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
          </div>
        `;
      })
      .join('');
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

// ── 4. Render History ────────────────────────────────────────────────────────

function renderHistory() {
  const list = document.getElementById('historyList');
  if (!state.jobs.length) {
    list.innerHTML = `<div class="empty-state"><p class="muted">还没有生成记录。去模版库选一个模版，输入主题即可开始生成。</p></div>`;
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
  document.getElementById('btnRefreshJobs').addEventListener('click', () => loadJobs().then(renderHistory));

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
}

// ── Boot ─────────────────────────────────────────────────────────────────────

async function boot() {
  bindEvents();
  await Promise.all([loadHealth(), loadThemes(), loadBgms(), loadTemplates(), loadSkills(), loadJobs()]);
}

boot();
