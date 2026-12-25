/* VibeMotion Studio 视图渲染模块：脚本审查工坊、分段总纲编辑、五态进度看板与关键帧画廊 */
(function (global) {
  'use strict';

  const STATUS_LABELS = {
    queued: '排队中',
    generating: '生成代码中',
    repairing: '门禁自愈修复中',
    passed: '已通过',
    failed: '失败',
  };

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function renderThemes(container, themes, selectedId, onSelect) {
    if (!container) return;
    container.innerHTML = themes
      .map((t) => {
        const swatches = (t.swatches || [])
          .slice(0, 4)
          .map((c) => `<span class="vm-theme-swatch" style="background:${escapeHtml(c)}"></span>`)
          .join('');
        const cls = t.id === selectedId ? 'vm-theme-card is-selected' : 'vm-theme-card';
        return `
          <button type="button" class="${cls}" data-theme-id="${escapeHtml(t.id)}">
            <div class="vm-theme-swatches">${swatches}</div>
            <div class="vm-theme-name">${escapeHtml(t.name)}</div>
            <div class="vm-theme-desc">${escapeHtml(t.subtitle || '')}</div>
          </button>`;
      })
      .join('');

    container.querySelectorAll('[data-theme-id]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (typeof onSelect === 'function') onSelect(btn.getAttribute('data-theme-id'));
      });
    });
  }

  function renderScriptWorkshop(metaEl, sectionsEl, chatEl, badgeEl, session) {
    if (!session || !session.script) return;
    const sc = session.script;
    if (badgeEl) {
      const approved = session.status === 'approved';
      badgeEl.className = `vm-badge ${approved ? 'vm-badge-passed' : 'vm-badge-generating'}`;
      badgeEl.textContent = `v${session.version || 1} · ${approved ? '已确认锁定' : '审查对话中'}`;
    }

    if (metaEl) {
      metaEl.innerHTML = `
        <label class="vm-field">
          <span>视频标题</span>
          <input id="vm-script-title-edit" type="text" value="${escapeHtml(sc.title)}" />
        </label>
        <label class="vm-field">
          <span>开场抓手（Hook）</span>
          <input id="vm-script-hook-edit" type="text" value="${escapeHtml(sc.hook || '')}" />
        </label>
        <div class="vm-muted">核心脉络：${escapeHtml(sc.summary || '')}（预计 ${escapeHtml(sc.estimatedDurationSec || 60)} 秒）</div>`;
    }

    if (sectionsEl) {
      sectionsEl.innerHTML = (sc.sections || [])
        .map(
          (sec, idx) => `
        <div class="vm-script-section-card" data-sec-id="${escapeHtml(sec.id || `sec_${idx + 1}`)}">
          <div class="vm-form-grid" style="grid-template-columns: 1fr 110px; margin-bottom: 8px;">
            <label class="vm-field" style="margin-bottom:0;">
              <span>段落 ${idx + 1} 标题</span>
              <input class="vm-sec-title" type="text" value="${escapeHtml(sec.title)}" />
            </label>
            <label class="vm-field" style="margin-bottom:0;">
              <span>时长(秒)</span>
              <input class="vm-sec-dur" type="number" min="4" max="60" value="${escapeHtml(sec.durationSec || 15)}" />
            </label>
          </div>
          <label class="vm-field">
            <span>口播旁白</span>
            <textarea class="vm-sec-narration" rows="2">${escapeHtml(sec.narration)}</textarea>
          </label>
          <label class="vm-field" style="margin-bottom:0;">
            <span>画面建议</span>
            <input class="vm-sec-visual" type="text" value="${escapeHtml(sec.visualIdea || '')}" />
          </label>
        </div>`
        )
        .join('');
    }

    if (chatEl) {
      chatEl.innerHTML = (session.messages || [])
        .map((m) => {
          const roleCls = m.role === 'user' ? 'vm-chat-msg-user' : 'vm-chat-msg-assistant';
          const changesHtml =
            m.changes && m.changes.length
              ? `<ul class="vm-chat-changes">${m.changes.map((c) => `<li>${escapeHtml(c)}</li>`).join('')}</ul>`
              : '';
          return `
            <div class="vm-chat-msg ${roleCls}">
              <div>${escapeHtml(m.content)}</div>
              ${changesHtml}
            </div>`;
        })
        .join('');
      chatEl.scrollTop = chatEl.scrollHeight;
    }
  }

  function collectEditedScript(metaEl, sectionsEl, baseScript) {
    const titleInput = metaEl && metaEl.querySelector('#vm-script-title-edit');
    const hookInput = metaEl && metaEl.querySelector('#vm-script-hook-edit');
    const cards = sectionsEl ? Array.from(sectionsEl.querySelectorAll('.vm-script-section-card')) : [];
    const sections = cards.map((card, idx) => ({
      id: card.getAttribute('data-sec-id') || `sec_${idx + 1}`,
      title: (card.querySelector('.vm-sec-title') || {}).value || `第 ${idx + 1} 段`,
      durationSec: Number((card.querySelector('.vm-sec-dur') || {}).value) || 15,
      narration: (card.querySelector('.vm-sec-narration') || {}).value || '',
      visualIdea: (card.querySelector('.vm-sec-visual') || {}).value || '',
    }));
    return {
      ...(baseScript || {}),
      title: titleInput ? titleInput.value : (baseScript && baseScript.title) || '',
      hook: hookInput ? hookInput.value : (baseScript && baseScript.hook) || '',
      sections,
      fullNarration: sections.map((s) => s.narration.trim()).filter(Boolean).join('\n'),
    };
  }

  function renderPlanEditor(bibleEl, segmentsEl, plan) {
    if (!plan) return;
    const bible = plan.artBible || {};
    if (bibleEl) {
      bibleEl.innerHTML = `
        <div><strong>视觉主题：</strong>${escapeHtml(bible.themeId || '')}</div>
        <div><strong>叙事基调：</strong>${escapeHtml(bible.narrativeTone || '')}</div>
        <div><strong>色彩规范：</strong>${escapeHtml(bible.colorDirectives || '')}</div>
        <div><strong>排版法则：</strong>${escapeHtml(bible.typographyRule || '')}</div>
        <div style="grid-column: 1 / -1;"><strong>动效铁律：</strong>${escapeHtml(bible.motionRule || '')}</div>`;
    }

    if (segmentsEl) {
      segmentsEl.innerHTML = (plan.segments || [])
        .map(
          (seg) => `
        <div class="vm-segment-edit-card" data-segment-id="${escapeHtml(seg.id)}">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <strong>${escapeHtml(seg.id)}</strong>
            <span class="vm-muted">${escapeHtml(seg.transitionIn)} · ${Math.round((seg.durationInFrames || 0) / 30)}s</span>
          </div>
          <label class="vm-field">
            <span>段落标题</span>
            <input class="vm-seg-title" type="text" value="${escapeHtml(seg.title)}" />
          </label>
          <label class="vm-field">
            <span>原创视觉隐喻（全片互斥）</span>
            <input class="vm-seg-concept" type="text" value="${escapeHtml(seg.assignedVisualConcept)}" />
          </label>
          <label class="vm-field">
            <span>空间构图骨架</span>
            <input class="vm-seg-composition" type="text" value="${escapeHtml(seg.assignedComposition)}" />
          </label>
          <label class="vm-field" style="margin-bottom:0;">
            <span>物理动效机制</span>
            <input class="vm-seg-motion" type="text" value="${escapeHtml(seg.assignedMotion)}" />
          </label>
        </div>`
        )
        .join('');
    }
  }

  function collectEditedPlan(segmentsEl, basePlan) {
    const cloned = JSON.parse(JSON.stringify(basePlan));
    const cards = segmentsEl ? Array.from(segmentsEl.querySelectorAll('.vm-segment-edit-card')) : [];
    const byId = new Map(cards.map((c) => [c.getAttribute('data-segment-id'), c]));
    cloned.segments = (cloned.segments || []).map((seg) => {
      const card = byId.get(seg.id);
      if (!card) return seg;
      return {
        ...seg,
        title: (card.querySelector('.vm-seg-title') || {}).value || seg.title,
        assignedVisualConcept: (card.querySelector('.vm-seg-concept') || {}).value || seg.assignedVisualConcept,
        assignedComposition: (card.querySelector('.vm-seg-composition') || {}).value || seg.assignedComposition,
        assignedMotion: (card.querySelector('.vm-seg-motion') || {}).value || seg.assignedMotion,
      };
    });
    return cloned;
  }

  function renderProgressBoard(boardEl, job, onRetrySegment) {
    if (!boardEl || !job || !job.plan) return;
    const states = job.segmentStates || {};
    boardEl.innerHTML = (job.plan.segments || [])
      .map((seg) => {
        const st = states[seg.id] || {status: 'queued'};
        const code = st.status || 'queued';
        const label = STATUS_LABELS[code] || code;
        const errHtml =
          code === 'failed'
            ? `<div class="vm-muted" style="color:var(--vm-danger);">${escapeHtml((st.errors || []).join('；') || job.error || '校验失败')}</div>
               <button type="button" class="vm-btn vm-btn-secondary vm-retry-seg-btn" data-retry-seg="${escapeHtml(seg.id)}">重试该分段</button>`
            : '';
        return `
          <div class="vm-progress-item" data-progress-seg="${escapeHtml(seg.id)}">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${escapeHtml(seg.id)} · ${escapeHtml(seg.title)}</strong>
              <span class="vm-badge vm-badge-${escapeHtml(code)}">${escapeHtml(label)}</span>
            </div>
            <div class="vm-muted">${escapeHtml(seg.assignedVisualConcept || '')}</div>
            ${errHtml}
          </div>`;
      })
      .join('');

    boardEl.querySelectorAll('[data-retry-seg]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (typeof onRetrySegment === 'function') {
          onRetrySegment(btn.getAttribute('data-retry-seg'));
        }
      });
    });
  }

  function renderStillsGallery(galleryEl, stills, onRegenerate) {
    if (!galleryEl) return;
    const stamp = Date.now();
    galleryEl.innerHTML = (stills || [])
      .map(
        (s) => `
      <div class="vm-still-card" data-still-seg="${escapeHtml(s.segmentId)}">
        <div class="vm-still-frame">
          <img src="${escapeHtml(s.url)}?t=${stamp}" alt="${escapeHtml(s.title || s.segmentId)}" />
        </div>
        <div class="vm-still-body">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${escapeHtml(s.segmentId)} · ${escapeHtml(s.title || '')}</strong>
            <span class="vm-muted">第 ${escapeHtml(s.frame)} 帧</span>
          </div>
          <div class="vm-regen-drawer">
            <textarea class="vm-regen-notes" rows="2" placeholder="输入对本段的视觉修改意见（例如：构图改为对角线、增大主体留白）"></textarea>
            <button type="button" class="vm-btn vm-btn-secondary vm-regen-btn" data-regen-seg="${escapeHtml(s.segmentId)}">单段重新生成</button>
          </div>
        </div>
      </div>`
      )
      .join('');

    galleryEl.querySelectorAll('[data-regen-seg]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const segId = btn.getAttribute('data-regen-seg');
        const card = galleryEl.querySelector(`[data-still-seg="${segId}"]`);
        const notes = card && card.querySelector('.vm-regen-notes') ? card.querySelector('.vm-regen-notes').value : '';
        if (typeof onRegenerate === 'function') onRegenerate(segId, notes, btn);
      });
    });
  }

  function renderJobsHistory(container, jobs, onSelectJob) {
    if (!container) return;
    if (!jobs || !jobs.length) {
      container.innerHTML = '<div class="vm-muted">暂无历史任务</div>';
      return;
    }
    container.innerHTML = jobs
      .map(
        (j) => `
      <div class="vm-history-item">
        <div>
          <strong>${escapeHtml(j.topic || j.jobId)}</strong>
          <span class="vm-muted"> · ${escapeHtml(j.visualStyle || '')} · ${escapeHtml(j.status || '')}</span>
        </div>
        <button type="button" class="vm-btn vm-btn-ghost" data-load-job="${escapeHtml(j.jobId)}">查看</button>
      </div>`
      )
      .join('');

    container.querySelectorAll('[data-load-job]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (typeof onSelectJob === 'function') onSelectJob(btn.getAttribute('data-load-job'));
      });
    });
  }

  global.VibeMotionViews = {
    STATUS_LABELS,
    renderThemes,
    renderScriptWorkshop,
    collectEditedScript,
    renderPlanEditor,
    collectEditedPlan,
    renderProgressBoard,
    renderStillsGallery,
    renderJobsHistory,
  };
})(typeof window !== 'undefined' ? window : globalThis);
