/* VibeMotion Studio 前端 API 客户端与三态探活状态机（零 Project IP 残留） */
(function (global) {
  'use strict';

  const healthState = {
    status: 'unknown', // 'unknown' | 'error' | 'ready'
    deepseekConfigured: false,
    activeProvider: 'deepseek',
    activeProviderName: 'DeepSeek',
    error: '',
  };

  async function requestJson(url, options) {
    const method = (options && options.method) || 'GET';
    let resp;
    try {
      resp = await fetch(url, {
        headers: {'Content-Type': 'application/json', ...(options && options.headers ? options.headers : {})},
        ...options,
      });
    } catch (netErr) {
      const err = new Error(
        `网络请求失败（${method} ${url}）：${netErr && netErr.message ? netErr.message : '无法连接本地服务'}。请确认终端已启动 ./start_web.sh 且端口正常监听。`
      );
      err.status = 0;
      throw err;
    }

    let data = {};
    let rawText = '';
    try {
      rawText = await resp.text();
      data = rawText ? JSON.parse(rawText) : {};
    } catch (_err) {
      data = {};
    }

    if (!resp.ok) {
      let detail = data.error || (rawText ? rawText.slice(0, 180) : '');
      let hint = '';
      if (resp.status === 404) {
        hint = '（原因可能是后端仍在运行旧版进程，请在终端 Ctrl+C 停止旧服务并重新执行 ./start_web.sh）';
      } else if (resp.status === 503) {
        hint = '（请点击右上角「⚙ 配置 API Key」选择 AI 平台并填写密钥）';
      } else if (resp.status >= 500) {
        hint = '（服务端内部异常，请查看终端日志或检查配置/网络）';
      }
      const msg = `${method} ${url} 返回 HTTP ${resp.status}${detail ? `：${detail}` : ''}${hint}`;
      const err = new Error(msg);
      err.status = resp.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  async function checkHealth() {
    try {
      const data = await requestJson('/api/health', {method: 'GET'});
      healthState.status = 'ready';
      healthState.deepseekConfigured = Boolean(data.deepseekConfigured);
      healthState.activeProvider = data.activeProvider || 'deepseek';
      healthState.activeProviderName = data.activeProviderName || 'DeepSeek';
      healthState.error = '';
      return {...healthState};
    } catch (err) {
      healthState.status = 'error';
      healthState.deepseekConfigured = false;
      healthState.error = err.message || '服务连接失败';
      return {...healthState};
    }
  }

  function assertDeepseekReady() {
    if (healthState.status === 'ready' && !healthState.deepseekConfigured) {
      throw new Error('服务端尚未配置模型密钥，请先配置后重试。');
    }
  }

  function getHealthState() {
    return {...healthState};
  }

  async function getConfigStatus() {
    return requestJson('/api/config/status', {method: 'GET'});
  }

  async function saveApiKey(payload) {
    const data = await requestJson('/api/config/apikey', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    healthState.deepseekConfigured = Boolean(data.deepseekConfigured);
    return data;
  }

  async function testApiKey(payload) {
    return requestJson('/api/config/test', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    });
  }

  async function listThemes() {
    const data = await requestJson('/api/themes', {method: 'GET'});
    return data.themes || [];
  }

  async function listBgms() {
    const data = await requestJson('/api/bgm', {method: 'GET'});
    return data.bgms || [];
  }

  async function uploadBgm(payload) {
    const data = await requestJson('/api/bgm/upload', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.bgm;
  }

  async function separateBgm(bgmId, engine) {
    const data = await requestJson(`/api/bgm/${encodeURIComponent(bgmId)}/separate`, {
      method: 'POST',
      body: JSON.stringify({engine: engine || 'auto'}),
    });
    return data.bgm;
  }

  // Script Workshop: AI 生成视频脚本 -> 人类审查与对话修改 -> 确认锁定
  async function createScript(payload) {
    assertDeepseekReady();
    const data = await requestJson('/api/vibemotion/scripts', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.session;
  }

  async function getScript(sessionId) {
    const data = await requestJson(`/api/vibemotion/scripts/${encodeURIComponent(sessionId)}`, {
      method: 'GET',
    });
    return data.session;
  }

  async function chatReviseScript(sessionId, message) {
    assertDeepseekReady();
    const data = await requestJson(`/api/vibemotion/scripts/${encodeURIComponent(sessionId)}/chat`, {
      method: 'POST',
      body: JSON.stringify({message}),
    });
    return data.session;
  }

  async function updateScript(sessionId, script) {
    const data = await requestJson(`/api/vibemotion/scripts/${encodeURIComponent(sessionId)}`, {
      method: 'PUT',
      body: JSON.stringify({script}),
    });
    return data.session;
  }

  async function approveScript(sessionId) {
    const data = await requestJson(`/api/vibemotion/scripts/${encodeURIComponent(sessionId)}/approve`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    return data.session;
  }

  // VibeMotion Segmented Pipeline
  async function createPlan(payload) {
    assertDeepseekReady();
    const data = await requestJson('/api/vibemotion/plan', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.job;
  }

  async function startGenerate(payload) {
    assertDeepseekReady();
    const data = await requestJson('/api/vibemotion/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return data.job;
  }

  async function listJobs() {
    const data = await requestJson('/api/vibemotion/jobs', {method: 'GET'});
    return data.jobs || [];
  }

  async function getJob(jobId) {
    const data = await requestJson(`/api/vibemotion/jobs/${encodeURIComponent(jobId)}`, {
      method: 'GET',
    });
    return data.job;
  }

  async function getStills(jobId) {
    const data = await requestJson(`/api/vibemotion/jobs/${encodeURIComponent(jobId)}/stills`, {
      method: 'GET',
    });
    return data.stills || [];
  }

  async function regenerateSegment(jobId, segmentId, notes) {
    assertDeepseekReady();
    return requestJson(
      `/api/vibemotion/jobs/${encodeURIComponent(jobId)}/segments/${encodeURIComponent(segmentId)}/regenerate`,
      {
        method: 'POST',
        body: JSON.stringify({notes: notes || ''}),
      }
    );
  }

  async function renderJob(jobId) {
    return requestJson(`/api/vibemotion/jobs/${encodeURIComponent(jobId)}/render`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
  }

  global.VibeMotionApi = {
    checkHealth,
    getHealthState,
    assertDeepseekReady,
    getConfigStatus,
    saveApiKey,
    testApiKey,
    listThemes,
    listBgms,
    uploadBgm,
    separateBgm,
    createScript,
    getScript,
    chatReviseScript,
    updateScript,
    approveScript,
    createPlan,
    startGenerate,
    listJobs,
    getJob,
    getStills,
    regenerateSegment,
    renderJob,
  };
})(typeof window !== 'undefined' ? window : globalThis);
