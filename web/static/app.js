/* VibeMotion Studio 主入口：探活全量重放 + 脚本对话审查 + 分段总纲 + 轮询看板 + 单段重生成 */
(function (global) {
  'use strict';

  const Api = global.VibeMotionApi;
  const Views = global.VibeMotionViews;

  const state = {
    selectedTheme: 'deep_space_tech',
    themes: [],
    bgms: [],
    scriptSession: null,
    currentJob: null,
    renderedPlanJobId: null,
    renderedStillsKey: '',
    renderedVideoUrl: '',
    pollTimer: null,
  };

  function escapeOptionText(val) {
    return String(val == null ? '' : val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  const $ = (id) => document.getElementById(id);

  function show(id, visible) {
    const el = $(id);
    if (el) el.classList.toggle('vm-hidden', !visible);
  }

  function updateHealthUi(health) {
    const banner = $('vm-health-banner');
    const text = $('vm-health-text');
    const retryBtn = $('vm-health-retry-btn');
    const keyAlert = $('vm-apikey-alert');
    if (!banner || !text) return;

    banner.className = `vm-health-banner vm-health-${health.status}`;
    if (health.status === 'ready') {
      const pName = health.activeProviderName || '模型';
      text.textContent = health.deepseekConfigured
        ? `服务就绪 · 已配置 ${pName}`
        : '服务已连接 · 缺少模型密钥';
      if (retryBtn) retryBtn.classList.add('vm-hidden');
      if (keyAlert) keyAlert.classList.toggle('vm-hidden', Boolean(health.deepseekConfigured));
    } else if (health.status === 'error') {
      text.textContent = `连接异常：${health.error || '无法访问后端服务'}`;
      if (retryBtn) retryBtn.classList.remove('vm-hidden');
    } else {
      text.textContent = '正在探测服务状态…';
    }
  }

  function handleSelectTheme(tid) {
    if (!tid) return;
    state.selectedTheme = tid;
    Views.renderThemes($('vm-theme-grid'), state.themes, state.selectedTheme, handleSelectTheme);
  }

  async function loadInitialResources() {
    const [themes, bgms, jobs] = await Promise.all([
      Api.listThemes(),
      Api.listBgms(),
      Api.listJobs(),
    ]);
    state.themes = themes;
    state.bgms = bgms;

    Views.renderThemes($('vm-theme-grid'), themes, state.selectedTheme, handleSelectTheme);

    const bgmSelect = $('vm-bgm-select');
    if (bgmSelect) {
      bgmSelect.innerHTML =
        '<option value="">不使用背景音乐</option>' +
        bgms
          .map(
            (b) =>
              `<option value="${escapeOptionText(b.id)}">${escapeOptionText(b.title)} (${escapeOptionText((b.analysis && b.analysis.bpm) || '--')} BPM)</option>`
          )
          .join('');
      updateBgmControls();
    }

    Views.renderJobsHistory($('vm-jobs-history'), jobs, openExistingJob);
  }

  async function boot() {
    const health = await Api.checkHealth();
    updateHealthUi(health);
    if (health.status !== 'ready') {
      return;
    }
    try {
      await loadInitialResources();
    } catch (err) {
      updateHealthUi({
        status: 'error',
        deepseekConfigured: false,
        error: err && err.message ? err.message : '初始化接口加载失败',
      });
    }
  }

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function renderJobPanels(job, options) {
    const force = Boolean(options && options.force);
    state.currentJob = job;
    if (!job) return;
    show('vm-plan-panel', true);
    if (force || state.renderedPlanJobId !== job.jobId) {
      Views.renderPlanEditor($('vm-art-bible-card'), $('vm-segments-editor'), job.plan);
      state.renderedPlanJobId = job.jobId;
    }

    const hasProgress = Boolean(job.status && job.status !== 'planned');
    show('vm-progress-panel', hasProgress);
    if (hasProgress) {
      const summary = $('vm-job-status-summary');
      if (summary) summary.textContent = `任务 ${job.jobId} 状态：${job.status}${job.error ? `（${job.error}）` : ''}`;
      Views.renderProgressBoard($('vm-progress-board'), job, handleRegenerateSegment);
    }

    const hasStills = Boolean(job.stills && job.stills.length);
    show('vm-stills-panel', hasStills);
    if (hasStills) {
      const stillsKey = `${job.jobId}:${job.updatedAt || ''}:${job.stills.map((s) => `${s.segmentId}@${s.frame}`).join(',')}`;
      if (force || state.renderedStillsKey !== stillsKey) {
        Views.renderStillsGallery($('vm-stills-gallery'), job.stills, handleRegenerateSegment);
        state.renderedStillsKey = stillsKey;
      }
    } else {
      state.renderedStillsKey = '';
    }

    const hasVideo = Boolean(job.outputVideo && job.outputVideo.url);
    show('vm-video-stage', hasVideo);
    if (hasVideo) {
      const videoKey = `${job.outputVideo.url}:${job.updatedAt || ''}`;
      if (force || state.renderedVideoUrl !== videoKey) {
        const player = $('vm-video-player');
        const dl = $('vm-video-download');
        const url = `${job.outputVideo.url}?t=${Date.now()}`;
        if (player) player.src = url;
        if (dl) dl.href = url;
        state.renderedVideoUrl = videoKey;
      }
    } else {
      state.renderedVideoUrl = '';
    }
  }

  async function openExistingJob(jobId) {
    try {
      const job = await Api.getJob(jobId);
      renderJobPanels(job);
    } catch (err) {
      alert(err.message);
    }
  }

  // Step 1 -> Step 2: AI 生成初版脚本供人工审查
  async function handleGenerateScript() {
    const topic = ($('vm-topic-input') || {}).value || '';
    const duration = Number(($('vm-duration-input') || {}).value) || 60;
    const language = ($('vm-language-select') || {}).value || 'zh-CN';
    const extra = ($('vm-script-input') || {}).value || '';
    const btn = $('vm-generate-script-btn');
    const prevLabel = btn ? btn.textContent : '';
    if (btn) {
      btn.disabled = true;
      btn.textContent = '⏳ AI 正在撰写初版视频脚本…';
    }
    try {
      const session = await Api.createScript({
        topic,
        targetDurationSec: duration,
        visualStyle: state.selectedTheme,
        language,
        extraRequirements: extra,
      });
      state.scriptSession = session;
      show('vm-script-workshop-panel', true);
      Views.renderScriptWorkshop(
        $('vm-script-meta'),
        $('vm-script-sections'),
        $('vm-script-chat-history'),
        $('vm-script-version-badge'),
        session
      );
      const panel = $('vm-script-workshop-panel');
      if (panel && panel.scrollIntoView) panel.scrollIntoView({behavior: 'smooth', block: 'start'});
    } catch (err) {
      alert(err.message);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevLabel;
      }
    }
  }

  // Step 2: 人类多轮对话要求 AI 修改脚本
  async function handleSendScriptChat() {
    if (!state.scriptSession) return;
    const input = $('vm-script-chat-input');
    const msg = input ? input.value.trim() : '';
    if (!msg) return;
    const btn = $('vm-script-chat-send-btn');
    const prevLabel = btn ? btn.textContent : '';
    if (btn) {
      btn.disabled = true;
      btn.textContent = '⏳ AI 正在按你的意见修改脚本…';
    }
    try {
      const updated = await Api.chatReviseScript(state.scriptSession.sessionId, msg);
      state.scriptSession = updated;
      if (input) input.value = '';
      Views.renderScriptWorkshop(
        $('vm-script-meta'),
        $('vm-script-sections'),
        $('vm-script-chat-history'),
        $('vm-script-version-badge'),
        updated
      );
    } catch (err) {
      alert(err.message);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevLabel;
      }
    }
  }

  async function handleSaveScriptDirect() {
    if (!state.scriptSession) return;
    const edited = Views.collectEditedScript(
      $('vm-script-meta'),
      $('vm-script-sections'),
      state.scriptSession.script
    );
    try {
      const updated = await Api.updateScript(state.scriptSession.sessionId, edited);
      state.scriptSession = updated;
      Views.renderScriptWorkshop(
        $('vm-script-meta'),
        $('vm-script-sections'),
        $('vm-script-chat-history'),
        $('vm-script-version-badge'),
        updated
      );
    } catch (err) {
      alert(err.message);
    }
  }

  // Step 2 -> Step 3: 人工确认脚本后生成分段导演总纲
  async function handleApproveScriptAndPlan() {
    if (!state.scriptSession) return;
    const btn = $('vm-script-approve-btn');
    if (btn) btn.disabled = true;
    try {
      const edited = Views.collectEditedScript(
        $('vm-script-meta'),
        $('vm-script-sections'),
        state.scriptSession.script
      );
      await Api.updateScript(state.scriptSession.sessionId, edited);
      const approved = await Api.approveScript(state.scriptSession.sessionId);
      state.scriptSession = approved;
      Views.renderScriptWorkshop(
        $('vm-script-meta'),
        $('vm-script-sections'),
        $('vm-script-chat-history'),
        $('vm-script-version-badge'),
        approved
      );
      const bgmId = ($('vm-bgm-select') || {}).value || '';
      const job = await Api.createPlan({
        scriptSessionId: approved.sessionId,
        topic: approved.script.title,
        scriptText: approved.script.fullNarration,
        visualStyle: state.selectedTheme,
        bgmId: bgmId || null,
        language: approved.language || 'zh-CN',
      });
      renderJobPanels(job);
    } catch (err) {
      alert(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleDirectPlan() {
    const topic = ($('vm-topic-input') || {}).value || '';
    const scriptText = ($('vm-script-input') || {}).value || '';
    const bgmId = ($('vm-bgm-select') || {}).value || '';
    const language = ($('vm-language-select') || {}).value || 'zh-CN';
    const btn = $('vm-direct-plan-btn');
    if (btn) btn.disabled = true;
    try {
      const job = await Api.createPlan({
        topic,
        scriptText,
        visualStyle: state.selectedTheme,
        bgmId: bgmId || null,
        language,
      });
      renderJobPanels(job);
    } catch (err) {
      alert(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleStartGenerate() {
    if (!state.currentJob) return;
    const editedPlan = Views.collectEditedPlan($('vm-segments-editor'), state.currentJob.plan);
    const btn = $('vm-start-generate-btn');
    if (btn) btn.disabled = true;
    try {
      const job = await Api.startGenerate({
        jobId: state.currentJob.jobId,
        plan: editedPlan,
        renderVideo: true,
        exportStills: true,
      });
      renderJobPanels(job);
      startPolling(job.jobId);
    } catch (err) {
      alert(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function startPolling(jobId) {
    stopPolling();
    state.pollTimer = setInterval(async () => {
      try {
        const job = await Api.getJob(jobId);
        renderJobPanels(job);
        if (job.status === 'completed' || job.status === 'failed') {
          stopPolling();
          const jobs = await Api.listJobs();
          Views.renderJobsHistory($('vm-jobs-history'), jobs, openExistingJob);
        }
      } catch (_err) {
        stopPolling();
      }
    }, 2200);
  }

  async function handleRegenerateSegment(segmentId, notes, triggerBtn) {
    if (!state.currentJob) return;
    if (triggerBtn) triggerBtn.disabled = true;
    try {
      const res = await Api.regenerateSegment(state.currentJob.jobId, segmentId, notes || '');
      if (res && res.job) renderJobPanels(res.job, {force: true});
    } catch (err) {
      alert(err.message);
    } finally {
      if (triggerBtn) triggerBtn.disabled = false;
    }
  }

  async function handleRenderVideo() {
    if (!state.currentJob) return;
    const btn = $('vm-render-btn');
    if (btn) btn.disabled = true;
    try {
      const res = await Api.renderJob(state.currentJob.jobId);
      if (res && res.job) renderJobPanels(res.job);
    } catch (err) {
      alert(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function updateBgmControls() {
    const bgmId = ($('vm-bgm-select') || {}).value || '';
    const entry = state.bgms.find((b) => b.id === bgmId);
    const origBtn = $('vm-bgm-orig-btn');
    if (origBtn) origBtn.classList.toggle('vm-hidden', !(entry && entry.originalPath));
  }

  async function refreshBgmSelect(selectId) {
    const bgms = await Api.listBgms();
    state.bgms = bgms;
    const bgmSelect = $('vm-bgm-select');
    if (bgmSelect) {
      bgmSelect.innerHTML =
        '<option value="">不使用背景音乐</option>' +
        bgms
          .map(
            (b) =>
              `<option value="${escapeOptionText(b.id)}">${escapeOptionText(b.title)} (${escapeOptionText((b.analysis && b.analysis.bpm) || '--')} BPM)</option>`
          )
          .join('');
      if (selectId) bgmSelect.value = selectId;
    }
    updateBgmControls();
  }

  async function handleBgmUpload(event) {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    const statusEl = $('vm-bgm-upload-status');
    const sepBox = $('vm-bgm-separate-checkbox');
    const engSel = $('vm-bgm-engine-select');
    const separateVocals = sepBox ? Boolean(sepBox.checked) : true;
    const engine = engSel ? engSel.value : 'auto';
    if (statusEl) statusEl.textContent = separateVocals ? `⏳ 正在从「${file.name}」剥离人声提取纯伴奏并分析节拍…` : `⏳ 正在上传并分析「${file.name}」…`;

    const reader = new FileReader();
    reader.onload = async () => {
      const raw = String(reader.result || '');
      const base64 = raw.includes(',') ? raw.split(',')[1] : raw;
      try {
        const entry = await Api.uploadBgm({
          filename: file.name,
          dataBase64: base64,
          separateVocals,
          engine,
        });
        await refreshBgmSelect(entry && entry.id);
        if (statusEl) statusEl.textContent = `✓ 已入库：${entry.title}（${(entry.analysis && entry.analysis.bpm) || '--'} BPM）`;
      } catch (err) {
        if (statusEl) statusEl.textContent = `✗ 失败：${err.message}`;
        alert(err.message);
      } finally {
        event.target.value = '';
      }
    };
    reader.readAsDataURL(file);
  }

  async function handleSeparateCurrentBgm() {
    const bgmId = ($('vm-bgm-select') || {}).value || '';
    if (!bgmId) {
      alert('请先在下拉框中选择一首音乐');
      return;
    }
    const statusEl = $('vm-bgm-upload-status');
    const engSel = $('vm-bgm-engine-select');
    const btn = $('vm-bgm-separate-btn');
    if (btn) btn.disabled = true;
    if (statusEl) statusEl.textContent = '⏳ 正在剥离人声生成纯伴奏…';
    try {
      const entry = await Api.separateBgm(bgmId, engSel ? engSel.value : 'auto');
      await refreshBgmSelect(entry && entry.id);
      if (statusEl) statusEl.textContent = `✓ 已生成纯伴奏：${entry.title}`;
    } catch (err) {
      if (statusEl) statusEl.textContent = `✗ 分离失败：${err.message}`;
      alert(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  const DEFAULT_PROVIDER_PRESETS = [
    {id: 'deepseek', name: 'DeepSeek', badge: '推荐 · 性价比高', baseUrl: 'https://api.deepseek.com', defaultModel: 'deepseek-chat', models: ['deepseek-chat', 'deepseek-reasoner'], keyHint: 'sk-...'},
    {id: 'openai', name: 'ChatGPT (OpenAI)', badge: 'GPT-4o / 4.1', baseUrl: 'https://api.openai.com/v1', defaultModel: 'gpt-4o', models: ['gpt-4o', 'gpt-4o-mini', 'gpt-4.1'], keyHint: 'sk-proj-...'},
    {id: 'gemini', name: 'Gemini (Google)', badge: 'OpenAI 兼容接口', baseUrl: 'https://generativelanguage.googleapis.com/v1beta/openai', defaultModel: 'gemini-2.5-flash', models: ['gemini-2.5-flash', 'gemini-2.5-pro'], keyHint: 'AIza...'},
    {id: 'kimi', name: 'Kimi (Moonshot)', badge: '中文长文本强', baseUrl: 'https://api.moonshot.cn/v1', defaultModel: 'kimi-k2-0711-preview', models: ['kimi-k2-0711-preview', 'moonshot-v1-32k', 'moonshot-v1-128k'], keyHint: 'sk-...'},
    {id: 'qwen', name: '通义千问 (Qwen)', badge: '阿里云百炼', baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1', defaultModel: 'qwen-plus', models: ['qwen-plus', 'qwen-max', 'qwen-turbo'], keyHint: 'sk-...'},
    {id: 'zhipu', name: '智谱 GLM', badge: 'BigModel', baseUrl: 'https://open.bigmodel.cn/api/paas/v4', defaultModel: 'glm-4-plus', models: ['glm-4-plus', 'glm-4-flash'], keyHint: 'id.secret'},
    {id: 'custom', name: '自定义兼容接口', badge: '中转 / 本地 Ollama', baseUrl: '', defaultModel: '', models: [], keyHint: '填写你的 API Key'},
  ];

  const keyModalState = {
    presets: DEFAULT_PROVIDER_PRESETS,
    selectedProvider: 'deepseek',
  };

  function setApiKeyFeedback(message, isSuccess) {
    const box = $('vm-apikey-feedback');
    if (!box) return;
    if (!message) {
      box.classList.add('vm-hidden');
      box.textContent = '';
      return;
    }
    box.classList.remove('vm-hidden');
    box.classList.toggle('is-success', Boolean(isSuccess));
    box.textContent = message;
  }

  function renderProviderPicker(overrideBaseUrl, overrideModel) {
    const grid = $('vm-provider-grid');
    const chipsEl = $('vm-model-chips');
    const baseEl = $('vm-baseurl-input');
    const modelEl = $('vm-model-input');
    const keyEl = $('vm-apikey-input');
    const keyLabel = $('vm-apikey-label');
    const advEl = $('vm-advanced-endpoint');

    const presets = keyModalState.presets || DEFAULT_PROVIDER_PRESETS;
    const active = presets.find((p) => p.id === keyModalState.selectedProvider) || presets[0];

    if (grid) {
      grid.innerHTML = presets
        .map(
          (p) => `
        <button type="button" class="vm-provider-btn ${p.id === active.id ? 'is-selected' : ''}" data-provider-id="${p.id}">
          <strong>${p.name}</strong>
          <span>${p.badge || ''}</span>
        </button>`
        )
        .join('');
      grid.querySelectorAll('[data-provider-id]').forEach((btn) => {
        btn.addEventListener('click', () => {
          keyModalState.selectedProvider = btn.getAttribute('data-provider-id');
          renderProviderPicker();
        });
      });
    }

    if (keyLabel) keyLabel.textContent = `2. 输入 ${active.name} API Key`;
    if (keyEl) keyEl.placeholder = active.keyHint || 'sk-...';
    if (baseEl) baseEl.value = overrideBaseUrl !== undefined ? overrideBaseUrl : (active.baseUrl || '');
    const targetModel = overrideModel !== undefined ? overrideModel : (active.defaultModel || '');
    if (modelEl) modelEl.value = targetModel;
    if (advEl) advEl.open = active.id === 'custom';

    if (chipsEl) {
      const models = active.models || [];
      chipsEl.innerHTML = models
        .map(
          (m) =>
            `<button type="button" class="vm-model-chip ${m === targetModel ? 'is-selected' : ''}" data-model-name="${m}">${m}</button>`
        )
        .join('');
      chipsEl.querySelectorAll('[data-model-name]').forEach((chip) => {
        chip.addEventListener('click', () => {
          const m = chip.getAttribute('data-model-name');
          if (modelEl) modelEl.value = m;
          chipsEl.querySelectorAll('.vm-model-chip').forEach((c) => c.classList.toggle('is-selected', c === chip));
        });
      });
    }
  }

  async function openApiKeyModal() {
    show('vm-apikey-modal', true);
    const statusEl = $('vm-apikey-modal-status');
    const keyInput = $('vm-apikey-input');
    if (keyInput) keyInput.value = '';
    setApiKeyFeedback('', false);
    renderProviderPicker();

    if (statusEl) {
      statusEl.className = 'vm-badge vm-badge-queued';
      statusEl.textContent = '正在读取配置状态…';
    }
    try {
      const data = await Api.getConfigStatus();
      if (data && Array.isArray(data.presets) && data.presets.length) {
        keyModalState.presets = data.presets;
      }
      keyModalState.selectedProvider = (data && data.activeProvider) || 'deepseek';
      const configured = Boolean(data && (data.configured || (data.providers && data.providers.deepseek && data.providers.deepseek.configured)));
      renderProviderPicker(data.baseUrl, data.model);
      if (statusEl) {
        const preset = keyModalState.presets.find((p) => p.id === keyModalState.selectedProvider) || keyModalState.presets[0];
        statusEl.className = `vm-badge ${configured ? 'vm-badge-passed' : 'vm-badge-failed'}`;
        statusEl.textContent = configured
          ? `已保存密钥 · 当前服务商：${preset.name}（${data.model || preset.defaultModel}）`
          : '尚未配置 API Key，请选择下方服务商并填入密钥';
      }
      if (keyInput && configured) {
        keyInput.placeholder = '已保存（安全起见不回显明文；如需更换请粘贴新 Key，仅改模型可留空）';
      }
    } catch (err) {
      if (statusEl) {
        statusEl.className = 'vm-badge vm-badge-failed';
        statusEl.textContent = '状态读取失败（请看下方详细原因）';
      }
      setApiKeyFeedback(err.message, false);
    }
  }

  function closeApiKeyModal() {
    show('vm-apikey-modal', false);
  }

  async function handleSaveApiKey(clearMode) {
    const keyInput = $('vm-apikey-input');
    const baseInput = $('vm-baseurl-input');
    const modelInput = $('vm-model-input');
    const saveBtn = $('vm-apikey-save-btn');
    if (saveBtn) saveBtn.disabled = true;
    setApiKeyFeedback(clearMode ? '正在清除密钥…' : '正在保存配置…', true);
    try {
      const payload = clearMode
        ? {provider: keyModalState.selectedProvider, clear: true}
        : {
            provider: keyModalState.selectedProvider,
            apiKey: keyInput ? keyInput.value.trim() : '',
            baseUrl: baseInput ? baseInput.value.trim() : '',
            model: modelInput ? modelInput.value.trim() : '',
          };
      const res = await Api.saveApiKey(payload);
      setApiKeyFeedback(res.message || '配置已保存并立即生效', true);
      const health = await Api.checkHealth();
      updateHealthUi(health);
      if (!clearMode) {
        setTimeout(closeApiKeyModal, 550);
      } else {
        await openApiKeyModal();
      }
    } catch (err) {
      setApiKeyFeedback(err.message, false);
    } finally {
      if (saveBtn) saveBtn.disabled = false;
    }
  }

  function bindEvents() {
    const retryBtn = $('vm-health-retry-btn');
    if (retryBtn) retryBtn.addEventListener('click', boot);
    const openKeyBtn = $('vm-open-apikey-btn');
    if (openKeyBtn) openKeyBtn.addEventListener('click', openApiKeyModal);
    const alertKeyBtn = $('vm-alert-open-apikey-btn');
    if (alertKeyBtn) alertKeyBtn.addEventListener('click', openApiKeyModal);
    const closeKeyBtn = $('vm-apikey-close-btn');
    if (closeKeyBtn) closeKeyBtn.addEventListener('click', closeApiKeyModal);
    const cancelKeyBtn = $('vm-apikey-cancel-btn');
    if (cancelKeyBtn) cancelKeyBtn.addEventListener('click', closeApiKeyModal);
    const saveKeyBtn = $('vm-apikey-save-btn');
    if (saveKeyBtn) saveKeyBtn.addEventListener('click', () => handleSaveApiKey(false));
    const testKeyBtn = $('vm-apikey-test-btn');
    if (testKeyBtn) {
      testKeyBtn.addEventListener('click', async () => {
        const keyInput = $('vm-apikey-input');
        const baseInput = $('vm-baseurl-input');
        const modelInput = $('vm-model-input');
        testKeyBtn.disabled = true;
        setApiKeyFeedback('⏳ 正在向模型服务发送连通性测试…', true);
        try {
          const res = await Api.testApiKey({
            provider: keyModalState.selectedProvider,
            apiKey: keyInput ? keyInput.value.trim() : '',
            baseUrl: baseInput ? baseInput.value.trim() : '',
            model: modelInput ? modelInput.value.trim() : '',
          });
          setApiKeyFeedback(res.message || '连通性测试通过！', true);
        } catch (err) {
          setApiKeyFeedback(err.message, false);
        } finally {
          testKeyBtn.disabled = false;
        }
      });
    }
    const clearKeyBtn = $('vm-apikey-clear-btn');
    if (clearKeyBtn) clearKeyBtn.addEventListener('click', () => handleSaveApiKey(true));
    const toggleKeyBtn = $('vm-apikey-toggle-btn');
    if (toggleKeyBtn) {
      toggleKeyBtn.addEventListener('click', () => {
        const inp = $('vm-apikey-input');
        if (!inp) return;
        const showing = inp.type === 'text';
        inp.type = showing ? 'password' : 'text';
        toggleKeyBtn.textContent = showing ? '显示' : '隐藏';
      });
    }
    const genScriptBtn = $('vm-generate-script-btn');
    if (genScriptBtn) genScriptBtn.addEventListener('click', handleGenerateScript);
    const directPlanBtn = $('vm-direct-plan-btn');
    if (directPlanBtn) directPlanBtn.addEventListener('click', handleDirectPlan);
    const chatSendBtn = $('vm-script-chat-send-btn');
    if (chatSendBtn) chatSendBtn.addEventListener('click', handleSendScriptChat);
    const chatInput = $('vm-script-chat-input');
    if (chatInput) {
      chatInput.addEventListener('keydown', (ev) => {
        if ((ev.metaKey || ev.ctrlKey) && ev.key === 'Enter') {
          ev.preventDefault();
          handleSendScriptChat();
        }
      });
    }
    const saveScriptBtn = $('vm-script-save-btn');
    if (saveScriptBtn) saveScriptBtn.addEventListener('click', handleSaveScriptDirect);
    const approveBtn = $('vm-script-approve-btn');
    if (approveBtn) approveBtn.addEventListener('click', handleApproveScriptAndPlan);
    const startGenBtn = $('vm-start-generate-btn');
    if (startGenBtn) startGenBtn.addEventListener('click', handleStartGenerate);
    const renderBtn = $('vm-render-btn');
    if (renderBtn) renderBtn.addEventListener('click', handleRenderVideo);
    const bgmInput = $('vm-bgm-upload-input');
    if (bgmInput) bgmInput.addEventListener('change', handleBgmUpload);
    const bgmSelectEl = $('vm-bgm-select');
    if (bgmSelectEl) bgmSelectEl.addEventListener('change', updateBgmControls);
    const bgmSepBtn = $('vm-bgm-separate-btn');
    if (bgmSepBtn) bgmSepBtn.addEventListener('click', handleSeparateCurrentBgm);
    const bgmOrigBtn = $('vm-bgm-orig-btn');
    if (bgmOrigBtn) {
      bgmOrigBtn.addEventListener('click', () => {
        const bgmId = ($('vm-bgm-select') || {}).value || '';
        const audio = $('vm-bgm-audio');
        if (!audio || !bgmId) return;
        audio.dataset.bgmId = `${bgmId}:orig`;
        audio.src = `/api/bgm/${encodeURIComponent(bgmId)}/original`;
        audio.play().catch(() => {});
      });
    }
    const bgmPreviewBtn = $('vm-bgm-preview-btn');
    if (bgmPreviewBtn) {
      bgmPreviewBtn.addEventListener('click', () => {
        const bgmId = ($('vm-bgm-select') || {}).value || '';
        const audio = $('vm-bgm-audio');
        if (!audio) return;
        if (!bgmId) {
          alert('请先选择一首背景音乐');
          return;
        }
        if (!audio.paused && audio.dataset.bgmId === bgmId) {
          audio.pause();
          bgmPreviewBtn.textContent = '▶ 试听 BGM';
          return;
        }
        audio.dataset.bgmId = bgmId;
        audio.src = `/api/bgm/${encodeURIComponent(bgmId)}/audio`;
        audio.play().catch(() => {});
        bgmPreviewBtn.textContent = '❚❚ 暂停试听';
      });
    }
  }

  if (typeof document !== 'undefined') {
    document.addEventListener('DOMContentLoaded', () => {
      bindEvents();
      boot();
    });
  }
})(typeof window !== 'undefined' ? window : globalThis);
