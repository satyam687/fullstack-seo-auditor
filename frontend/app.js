/* SitePulse SEO Frontend Application (Vanilla ES6, zero build step) */

const API = '/api/v1';

const state = {
  view: 'dashboard',
  auditMode: 'url',
  projects: [],
  currentAudit: null,
  issueFilter: 'all',
};

const VIEW_META = {
  dashboard: ['Overview', 'Monitor technical SEO health, keyword movement, and WordPress API syncs.'],
  audit: ['SEO Auditor', 'Analyze live URLs, raw HTML markup, or built-in sample pages with actionable fixes.'],
  projects: ['Projects', 'Organize client domains, target focus keywords, and site-level audit histories.'],
  keywords: ['Keywords', 'Track target search terms, rank deltas, search volume, and difficulty.'],
  tools: ['SEO Tools', 'Generate copy-ready meta tags, JSON-LD schema, and test robots.txt crawl rules.'],
  integrations: ['Integrations & API', 'Configure PageSpeed Insights, GSC, WordPress REST sync, and PHP API keys.'],
};

/* ---------------- Helpers ---------------- */

function esc(value) {
  const div = document.createElement('div');
  div.textContent = value == null ? '' : String(value);
  return div.innerHTML;
}

function scoreTone(score) {
  if (score >= 80) return { color: '#059669', bg: '#ecfdf5', label: 'Good' };
  if (score >= 55) return { color: '#d97706', bg: '#fffbeb', label: 'Needs Work' };
  return { color: '#dc2626', bg: '#fef2f2', label: 'Critical' };
}

function severityBadge(sev) {
  const cls = sev === 'critical' ? 'badge-bad' : sev === 'warning' ? 'badge-warn' : sev === 'passed' ? 'badge-good' : 'badge-info';
  return `<span class="badge ${cls}">${esc(sev)}</span>`;
}

function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

let toastTimer;
function showToast(message, isError = false) {
  const el = document.getElementById('toast');
  el.textContent = message;
  el.className = `toast show${isError ? ' error' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 3200);
}

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}

async function copyText(text, label = 'Copied to clipboard') {
  try {
    await navigator.clipboard.writeText(text);
    showToast(label);
  } catch (_) {
    showToast('Copy failed — select manually', true);
  }
}

/* ---------------- Navigation ---------------- */

function switchView(view) {
  state.view = view;
  document.querySelectorAll('.view').forEach((el) => el.classList.remove('active'));
  document.getElementById(`view-${view}`).classList.add('active');
  document.querySelectorAll('.nav-item').forEach((btn) => btn.classList.toggle('active', btn.dataset.view === view));
  const [title, subtitle] = VIEW_META[view];
  document.getElementById('pageTitle').textContent = title;
  document.getElementById('pageSubtitle').textContent = subtitle;
  document.getElementById('sidebar').classList.remove('open');

  if (view === 'dashboard') loadDashboard();
  if (view === 'projects') loadProjects();
  if (view === 'keywords') loadKeywords();
  if (view === 'integrations') { loadIntegrations(); loadApiKeys(); }
}

document.querySelectorAll('.nav-item').forEach((btn) => {
  btn.addEventListener('click', () => switchView(btn.dataset.view));
});
document.querySelectorAll('[data-jump]').forEach((btn) => {
  btn.addEventListener('click', () => switchView(btn.dataset.jump));
});
document.getElementById('menuToggle').addEventListener('click', () => {
  document.getElementById('sidebar').classList.toggle('open');
});

/* ---------------- Shared Project Select Options ---------------- */

async function refreshProjectOptions() {
  try {
    state.projects = await apiFetch('/projects');
    const fill = (id, placeholder) => {
      const sel = document.getElementById(id);
      if (!sel) return;
      const cur = sel.value;
      sel.innerHTML = `<option value="">${placeholder}</option>` +
        state.projects.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
      if (cur) sel.value = cur;
    };
    fill('auditProject', 'No project');
    fill('kwProject', 'All / Unassigned');
    fill('kwFilterProject', 'All projects');
  } catch (err) {
    console.warn('Could not load projects', err);
  }
}

/* ---------------- Overview Dashboard ---------------- */

async function loadDashboard() {
  try {
    const data = await apiFetch('/dashboard');
    const k = data.kpis;
    const tone = scoreTone(k.avg_score);

    document.getElementById('kpiGrid').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Average SEO Score</div>
        <div class="kpi-value" style="color:${tone.color}">${k.avg_score}</div>
        <div class="kpi-meta">${tone.label} across ${k.total_audits} audit(s)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Critical Issues</div>
        <div class="kpi-value" style="color:${k.total_critical ? '#dc2626' : '#059669'}">${k.total_critical}</div>
        <div class="kpi-meta">${k.total_warnings} warning(s) · ${k.total_passed} passed</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Active Projects</div>
        <div class="kpi-value">${k.project_count}</div>
        <div class="kpi-meta">Managed domains &amp; sites</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Tracked Keywords</div>
        <div class="kpi-value">${k.keyword_count}</div>
        <div class="kpi-meta">Ranking &amp; volume tracked</div>
      </div>
    `;

    renderTrendChart(data.score_trend);

    const issuesEl = document.getElementById('topIssuesList');
    if (!data.top_issues.length) {
      issuesEl.innerHTML = '<div class="muted">No critical or warning issues found yet.</div>';
    } else {
      issuesEl.innerHTML = data.top_issues.map((i) => `
        <div class="top-issue-row">
          <div>
            ${severityBadge(i.severity)}
            <strong style="margin-left:6px">${esc(i.title)}</strong>
          </div>
          <span class="badge badge-neutral">${i.occurrences}×</span>
        </div>
      `).join('');
    }

    const body = document.getElementById('recentAuditsBody');
    if (!data.recent_audits.length) {
      body.innerHTML = '<tr><td colspan="7" class="muted">No audits yet. Run your first SEO audit!</td></tr>';
    } else {
      body.innerHTML = data.recent_audits.map((a) => {
        const t = scoreTone(a.overall_score);
        return `
          <tr>
            <td class="truncate-cell"><strong>${esc(a.page_title)}</strong><br><span class="muted">${esc(a.url)}</span></td>
            <td>${esc(a.target_keyword || '—')}</td>
            <td><span class="badge badge-neutral">${esc(a.source_type)}</span></td>
            <td><span class="score-pill" style="background:${t.bg};color:${t.color}">${a.overall_score}</span></td>
            <td><span class="badge badge-bad">${a.issue_counts.critical} crit</span> <span class="badge badge-warn">${a.issue_counts.warning} warn</span></td>
            <td class="muted">${formatDate(a.created_at)}</td>
            <td style="white-space:nowrap">
              <button class="btn btn-ghost btn-sm" onclick="openAudit(${a.id})">View</button>
              <button class="btn btn-danger btn-sm" onclick="deleteAudit(${a.id})">Delete</button>
            </td>
          </tr>
        `;
      }).join('');
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderTrendChart(points) {
  const container = document.getElementById('trendChart');
  if (!points || !points.length) {
    container.innerHTML = '<div class="muted">Run audits to see your SEO score trend.</div>';
    return;
  }
  const w = 520, h = 190, padL = 34, padR = 16, padT = 18, padB = 28;
  const innerW = w - padL - padR;
  const innerH = h - padT - padB;
  const stepX = points.length > 1 ? innerW / (points.length - 1) : 0;
  const coords = points.map((p, idx) => {
    const x = points.length > 1 ? padL + idx * stepX : padL + innerW / 2;
    const y = padT + innerH - (p.overall_score / 100) * innerH;
    return { x, y, ...p };
  });

  const gridLines = [0, 25, 50, 75, 100].map((v) => {
    const y = padT + innerH - (v / 100) * innerH;
    return `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3"/>
            <text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="#64748b" font-size="10">${v}</text>`;
  }).join('');

  const linePath = coords.map((c, i) => `${i === 0 ? 'M' : 'L'} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(' ');
  const areaPath = coords.length > 1
    ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${padT + innerH} L ${coords[0].x.toFixed(1)} ${padT + innerH} Z`
    : '';

  const dots = coords.map((c) => {
    const t = scoreTone(c.overall_score);
    return `<g>
      <circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="5" fill="${t.color}" stroke="#fff" stroke-width="2"/>
      <text x="${c.x.toFixed(1)}" y="${(c.y - 10).toFixed(1)}" text-anchor="middle" fill="#0f172a" font-size="10" font-weight="700">${c.overall_score}</text>
      <text x="${c.x.toFixed(1)}" y="${h - 8}" text-anchor="middle" fill="#64748b" font-size="9">#${c.id}</text>
    </g>`;
  }).join('');

  container.innerHTML = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="SEO score trend chart">
    <defs>
      <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#2563eb" stop-opacity="0.22"/>
        <stop offset="100%" stop-color="#2563eb" stop-opacity="0.01"/>
      </linearGradient>
    </defs>
    ${gridLines}
    ${areaPath ? `<path d="${areaPath}" fill="url(#areaGrad)"/>` : ''}
    ${coords.length > 1 ? `<path d="${linePath}" fill="none" stroke="#2563eb" stroke-width="2.5" stroke-linejoin="round"/>` : ''}
    ${dots}
  </svg>`;
}

/* ---------------- SEO Auditor ---------------- */

document.querySelectorAll('.seg-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    state.auditMode = btn.dataset.mode;
    document.querySelectorAll('.seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
    document.getElementById('fieldHtml').classList.toggle('hidden', state.auditMode !== 'html');
    document.getElementById('fieldSample').classList.toggle('hidden', state.auditMode !== 'sample');
    document.getElementById('auditUrl').placeholder =
      state.auditMode === 'url' ? 'https://example.com/landing-page' : 'Optional canonical URL for link analysis';
  });
});

document.getElementById('auditForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const btn = document.getElementById('runAuditBtn');
  btn.disabled = true;
  btn.textContent = 'Analyzing…';
  try {
    const payload = {
      mode: state.auditMode,
      url: document.getElementById('auditUrl').value.trim(),
      html: document.getElementById('auditHtml').value,
      sample_key: document.getElementById('auditSample').value,
      target_keyword: document.getElementById('auditKeyword').value.trim(),
      project_id: document.getElementById('auditProject').value ? Number(document.getElementById('auditProject').value) : null,
    };
    const res = await apiFetch('/audits', { method: 'POST', body: JSON.stringify(payload) });
    state.currentAudit = res;
    state.issueFilter = 'all';
    renderAuditReport(res);
    showToast(`Audit #${res.id} completed — Score ${res.report.scores.overall}/100`);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = 'Analyze Page';
  }
});

window.openAudit = async function (id) {
  try {
    const res = await apiFetch(`/audits/${id}`);
    state.currentAudit = res;
    state.issueFilter = 'all';
    switchView('audit');
    renderAuditReport(res);
  } catch (err) {
    showToast(err.message, true);
  }
};

window.deleteAudit = async function (id) {
  if (!confirm(`Delete audit #${id}?`)) return;
  try {
    await apiFetch(`/audits/${id}`, { method: 'DELETE' });
    showToast(`Audit #${id} deleted`);
    loadDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
};

function renderAuditReport(data) {
  const r = data.report;
  const s = r.scores;
  const t = scoreTone(s.overall);
  const radius = 56;
  const circ = 2 * Math.PI * radius;
  const dashOffset = circ - (s.overall / 100) * circ;

  const catLabels = [
    ['on_page', 'On-Page SEO'],
    ['technical', 'Technical SEO'],
    ['content', 'Content Quality'],
    ['social_schema', 'Social & Schema'],
    ['performance', 'Performance'],
  ];

  const kw = r.keyword_analysis || {};
  const kwHtml = kw.keyword
    ? `<div class="chip-list" style="margin-top:8px">
         <span class="chip"><strong>Keyword:</strong> ${esc(kw.keyword)}</span>
         <span class="chip">Matches: <strong>${kw.count}</strong> (${kw.density_pct}%)</span>
         <span class="chip">${kw.in_title ? '✓' : '✗'} Title</span>
         <span class="chip">${kw.in_h1 ? '✓' : '✗'} H1</span>
         <span class="chip">${kw.in_meta_description ? '✓' : '✗'} Meta Desc</span>
         <span class="chip">${kw.in_first_100_words ? '✓' : '✗'} Intro</span>
       </div>`
    : '<div class="muted">No focus keyword provided for this audit.</div>';

  const container = document.getElementById('auditReportContainer');
  container.classList.remove('hidden');
  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2>Audit Report #${data.id} — ${esc(r.meta.title || '(No title)')}</h2>
          <div class="muted">${esc(r.url)} · Source: ${esc(r.source_type)} · ${formatDate(data.created_at)}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <a class="btn btn-secondary btn-sm" href="${API}/audits/${data.id}/export?format=html" target="_blank">Export HTML</a>
          <a class="btn btn-secondary btn-sm" href="${API}/audits/${data.id}/export?format=csv">Export CSV</a>
          <a class="btn btn-secondary btn-sm" href="${API}/audits/${data.id}/export?format=json">Export JSON</a>
        </div>
      </div>

      <div class="report-hero">
        <div class="gauge-wrap">
          <svg width="144" height="144" viewBox="0 0 144 144">
            <circle cx="72" cy="72" r="${radius}" fill="none" stroke="#e2e8f0" stroke-width="12"/>
            <circle cx="72" cy="72" r="${radius}" fill="none" stroke="${t.color}" stroke-width="12"
              stroke-linecap="round" stroke-dasharray="${circ}" stroke-dashoffset="${dashOffset}"
              transform="rotate(-90 72 72)"/>
            <text x="72" y="70" text-anchor="middle" font-size="34" font-weight="800" fill="#0f172a">${s.overall}</text>
            <text x="72" y="90" text-anchor="middle" font-size="12" fill="#64748b">/ 100</text>
          </svg>
          <div class="gauge-label" style="color:${t.color}">${t.label}</div>
        </div>
        <div>
          <div class="cat-bars">
            ${catLabels.map(([key, label]) => {
              const val = s[key];
              const ct = scoreTone(val);
              return `<div class="cat-row">
                <span>${label}</span>
                <div class="progress-track"><div class="progress-fill" style="width:${val}%;background:${ct.color}"></div></div>
                <strong style="text-align:right;color:${ct.color}">${val}</strong>
              </div>`;
            }).join('')}
          </div>
          <div class="metric-strip">
            <div class="mini-stat"><strong>${r.metrics.word_count}</strong><span>Words (${r.metrics.reading_time_min}m read)</span></div>
            <div class="mini-stat"><strong>${r.metrics.flesch_score || '—'}</strong><span>Readability</span></div>
            <div class="mini-stat"><strong>${r.links.internal_count} / ${r.links.external_count}</strong><span>Int / Ext Links</span></div>
            <div class="mini-stat"><strong>${r.metrics.images_total - r.metrics.images_missing_alt}/${r.metrics.images_total}</strong><span>Images w/ ALT</span></div>
            <div class="mini-stat"><strong>${r.metrics.html_size_kb} KB</strong><span>HTML Size</span></div>
            <div class="mini-stat"><strong>${r.schema.count}</strong><span>JSON-LD Blocks</span></div>
          </div>
        </div>
      </div>
    </div>

    <div class="two-col">
      <div class="card">
        <div class="card-header"><h2>Google SERP Preview</h2></div>
        <div class="serp-preview">
          <div class="serp-url">${esc(r.serp_preview.breadcrumb)}</div>
          <div class="serp-title">${esc(r.serp_preview.title)}</div>
          <div class="serp-desc">${esc(r.serp_preview.description)}</div>
        </div>
        <div style="margin-top:16px">
          <strong style="font-size:13px">Keyword Placement</strong>
          ${kwHtml}
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h2>Top Content Terms &amp; Heading Outline</h2></div>
        <div class="chip-list" style="margin-bottom:14px">
          ${r.top_terms.map((tm) => `<span class="chip">${esc(tm.term)} <strong>${tm.count}</strong> (${tm.density_pct}%)</span>`).join('') || '<span class="muted">Not enough text.</span>'}
        </div>
        <div style="max-height:190px;overflow-y:auto">
          ${r.headings.map((h) => `<div class="heading-item" style="padding-left:${(h.level - 1) * 14}px"><span class="h-tag">${esc(h.tag)}</span><span>${esc(h.text || '(empty)')}</span></div>`).join('') || '<div class="muted">No heading tags found.</div>'}
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <h2>Findings (${r.issues.length})</h2>
        <div class="segmented" id="issueFilterBar">
          <button class="seg-btn active" data-sev="all">All (${r.issues.length})</button>
          <button class="seg-btn" data-sev="critical">Critical (${r.issue_counts.critical})</button>
          <button class="seg-btn" data-sev="warning">Warning (${r.issue_counts.warning})</button>
          <button class="seg-btn" data-sev="info">Info (${r.issue_counts.info})</button>
          <button class="seg-btn" data-sev="passed">Passed (${r.issue_counts.passed})</button>
        </div>
      </div>
      <div id="issuesList" class="stack-sm"></div>
    </div>

    <div class="two-col">
      <div class="card">
        <div class="card-header"><h2>Structured Data (JSON-LD)</h2></div>
        ${r.schema.blocks.length
          ? `<pre class="code-block">${esc(JSON.stringify(r.schema.blocks, null, 2))}</pre>`
          : '<div class="muted">No JSON-LD structured data detected on this page.</div>'}
      </div>
      <div class="card">
        <div class="card-header"><h2>Images (${r.images.length})</h2></div>
        <div class="table-wrap" style="max-height:260px;overflow-y:auto">
          <table>
            <thead><tr><th>Source</th><th>ALT Text</th><th>Loading</th></tr></thead>
            <tbody>
              ${r.images.map((img) => `<tr>
                <td class="truncate-cell">${esc(img.src)}</td>
                <td>${img.has_alt ? esc(img.alt) : '<span class="badge badge-warn">Missing</span>'}</td>
                <td class="muted">${esc(img.loading)}</td>
              </tr>`).join('') || '<tr><td colspan="3" class="muted">No images found.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  document.querySelectorAll('#issueFilterBar .seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.issueFilter = btn.dataset.sev;
      document.querySelectorAll('#issueFilterBar .seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
      renderIssuesList(r.issues);
    });
  });
  renderIssuesList(r.issues);
}

function renderIssuesList(allIssues) {
  const filtered = state.issueFilter === 'all'
    ? allIssues
    : allIssues.filter((i) => i.severity === state.issueFilter);
  const el = document.getElementById('issuesList');
  if (!filtered.length) {
    el.innerHTML = '<div class="muted">No findings in this severity bucket.</div>';
    return;
  }
  el.innerHTML = filtered.map((i, idx) => `
    <div class="issue-card ${esc(i.severity)}">
      <div class="issue-top">
        ${severityBadge(i.severity)}
        <span class="badge badge-neutral">${esc(i.category.replace('_', ' '))}</span>
        <strong>${esc(i.title)}</strong>
      </div>
      <div>${esc(i.message)}</div>
      ${i.recommendation ? `<div class="issue-fix"><strong>Fix:</strong> ${esc(i.recommendation)}</div>` : ''}
      ${i.snippet ? `<div style="margin-top:8px">
        <div class="code-header"><span>Example snippet</span><button class="btn btn-ghost btn-sm" data-copy-idx="${idx}">Copy</button></div>
        <pre class="code-block">${esc(i.snippet)}</pre>
      </div>` : ''}
    </div>
  `).join('');

  el.querySelectorAll('[data-copy-idx]').forEach((btn) => {
    btn.addEventListener('click', () => copyText(filtered[Number(btn.dataset.copyIdx)].snippet, 'Snippet copied'));
  });
}

/* ---------------- Projects ---------------- */

async function loadProjects() {
  await refreshProjectOptions();
  const grid = document.getElementById('projectsGrid');
  if (!state.projects.length) {
    grid.innerHTML = '<div class="card muted">No projects yet. Create one above to organize audits.</div>';
    return;
  }
  grid.innerHTML = state.projects.map((p) => {
    const score = p.latest_score;
    const badge = score != null
      ? (() => { const t = scoreTone(score); return `<span class="score-pill" style="background:${t.bg};color:${t.color}">${score}</span>`; })()
      : '<span class="badge badge-neutral">No audit</span>';
    return `
      <div class="card" style="margin-bottom:0">
        <div class="card-header" style="margin-bottom:10px">
          <div>
            <h2>${esc(p.name)}</h2>
            <div class="muted">${esc(p.domain)}</div>
          </div>
          ${badge}
        </div>
        <div class="chip-list" style="margin-bottom:10px">
          <span class="chip">${p.audit_count} audit(s)</span>
          <span class="chip">${p.keyword_count} keyword(s)</span>
          ${p.focus_keyword ? `<span class="chip">Focus: <strong>${esc(p.focus_keyword)}</strong></span>` : ''}
        </div>
        <p class="muted" style="margin:0 0 12px">${esc(p.notes || 'No notes added.')}</p>
        <div style="display:flex;gap:8px">
          <button class="btn btn-secondary btn-sm" onclick="quickAuditProject('${esc(p.domain)}', '${esc(p.focus_keyword)}', ${p.id})">Audit URL</button>
          <button class="btn btn-danger btn-sm" onclick="deleteProject(${p.id})">Delete</button>
        </div>
      </div>
    `;
  }).join('');
}

window.quickAuditProject = function (domain, keyword, id) {
  switchView('audit');
  document.getElementById('auditUrl').value = domain;
  document.getElementById('auditKeyword').value = keyword || '';
  document.getElementById('auditProject').value = String(id);
};

window.deleteProject = async function (id) {
  if (!confirm('Delete this project? Linked audits will remain unassigned.')) return;
  try {
    await apiFetch(`/projects/${id}`, { method: 'DELETE' });
    showToast('Project deleted');
    loadProjects();
  } catch (err) {
    showToast(err.message, true);
  }
};

document.getElementById('projectForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await apiFetch('/projects', {
      method: 'POST',
      body: JSON.stringify({
        name: document.getElementById('projName').value.trim(),
        domain: document.getElementById('projDomain').value.trim(),
        focus_keyword: document.getElementById('projKeyword').value.trim(),
        notes: document.getElementById('projNotes').value.trim(),
      }),
    });
    e.target.reset();
    showToast('Project created');
    loadProjects();
  } catch (err) {
    showToast(err.message, true);
  }
});

/* ---------------- Keywords ---------------- */

async function loadKeywords() {
  await refreshProjectOptions();
  const filterPid = document.getElementById('kwFilterProject').value;
  try {
    const kws = await apiFetch(filterPid ? `/keywords?project_id=${filterPid}` : '/keywords');
    const body = document.getElementById('keywordsBody');
    if (!kws.length) {
      body.innerHTML = '<tr><td colspan="8" class="muted">No keywords tracked yet.</td></tr>';
      return;
    }
    body.innerHTML = kws.map((k) => {
      let delta = '<span class="muted">—</span>';
      if (k.current_rank != null && k.previous_rank != null) {
        const diff = k.previous_rank - k.current_rank;
        delta = diff > 0
          ? `<span class="badge badge-good">▲ +${diff}</span>`
          : diff < 0
            ? `<span class="badge badge-bad">▼ ${diff}</span>`
            : '<span class="badge badge-neutral">0</span>';
      }
      const dColor = k.difficulty >= 60 ? '#dc2626' : k.difficulty >= 35 ? '#d97706' : '#059669';
      return `<tr>
        <td><strong>${esc(k.keyword)}</strong><br><span class="muted">${esc(k.target_url || '')}</span></td>
        <td>${esc(k.project_name || '—')}</td>
        <td><strong>${k.current_rank != null ? `#${k.current_rank}` : '—'}</strong></td>
        <td>${delta}</td>
        <td>${Number(k.search_volume).toLocaleString()}</td>
        <td><span style="color:${dColor};font-weight:700">${k.difficulty}</span>/100</td>
        <td><span class="badge badge-info">${esc(k.intent)}</span></td>
        <td><button class="btn btn-danger btn-sm" onclick="deleteKeyword(${k.id})">Delete</button></td>
      </tr>`;
    }).join('');
  } catch (err) {
    showToast(err.message, true);
  }
}

window.deleteKeyword = async function (id) {
  try {
    await apiFetch(`/keywords/${id}`, { method: 'DELETE' });
    showToast('Keyword removed');
    loadKeywords();
  } catch (err) {
    showToast(err.message, true);
  }
};

document.getElementById('kwFilterProject').addEventListener('change', loadKeywords);

document.getElementById('keywordForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const rankVal = document.getElementById('kwRank').value;
    const prevVal = document.getElementById('kwPrevRank').value;
    const projVal = document.getElementById('kwProject').value;
    await apiFetch('/keywords', {
      method: 'POST',
      body: JSON.stringify({
        keyword: document.getElementById('kwText').value.trim(),
        target_url: document.getElementById('kwUrl').value.trim(),
        project_id: projVal ? Number(projVal) : null,
        current_rank: rankVal ? Number(rankVal) : null,
        previous_rank: prevVal ? Number(prevVal) : null,
        search_volume: Number(document.getElementById('kwVol').value || 0),
        difficulty: Number(document.getElementById('kwDiff').value || 0),
        intent: document.getElementById('kwIntent').value,
      }),
    });
    e.target.reset();
    showToast('Keyword added');
    loadKeywords();
  } catch (err) {
    showToast(err.message, true);
  }
});

/* ---------------- SEO Tools ---------------- */

function updateMetaSerpPreview() {
  const title = document.getElementById('mgTitle').value;
  const desc = document.getElementById('mgDesc').value;
  const url = document.getElementById('mgUrl').value || 'https://example.com/';
  document.getElementById('mgTitleCount').textContent = `${title.length} / 60`;
  document.getElementById('mgDescCount').textContent = `${desc.length} / 160`;
  document.getElementById('mgSerpPreview').innerHTML = `
    <div class="serp-url">${esc(url)}</div>
    <div class="serp-title">${esc(title.length > 60 ? title.slice(0, 60) + '…' : title)}</div>
    <div class="serp-desc">${esc(desc.length > 160 ? desc.slice(0, 158) + '…' : desc)}</div>
  `;
}

['mgTitle', 'mgDesc', 'mgUrl'].forEach((id) => {
  document.getElementById(id).addEventListener('input', updateMetaSerpPreview);
});
updateMetaSerpPreview();

document.getElementById('metaGenForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const res = await apiFetch('/tools/meta-generator', {
      method: 'POST',
      body: JSON.stringify({
        title: document.getElementById('mgTitle').value.trim(),
        description: document.getElementById('mgDesc').value.trim(),
        url: document.getElementById('mgUrl').value.trim(),
        schema_type: document.getElementById('mgSchema').value,
        site_name: document.getElementById('mgSite').value.trim(),
        image_url: document.getElementById('mgImage').value.trim(),
      }),
    });
    document.getElementById('mgOutput').textContent = res.full_snippet;
    document.getElementById('mgOutputWrap').classList.remove('hidden');
    showToast('Meta & JSON-LD snippet generated');
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById('copyMetaSnippet').addEventListener('click', () => {
  copyText(document.getElementById('mgOutput').textContent, 'Meta & Schema snippet copied');
});

document.getElementById('robotsForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const res = await apiFetch('/tools/robots-check', {
      method: 'POST',
      body: JSON.stringify({
        robots_content: document.getElementById('rbContent').value,
        user_agent: document.getElementById('rbAgent').value.trim(),
        path: document.getElementById('rbPath').value.trim(),
      }),
    });
    const el = document.getElementById('rbResult');
    el.classList.remove('hidden');
    el.innerHTML = `<div class="issue-card ${res.allowed ? 'passed' : 'critical'}">
      <div class="issue-top">${severityBadge(res.allowed ? 'passed' : 'critical')}<strong>${esc(res.summary)}</strong></div>
      <div class="muted">Rules parsed: ${res.rule_count} · Sitemaps declared: ${res.sitemaps.length ? esc(res.sitemaps.join(', ')) : 'None'}</div>
    </div>`;
  } catch (err) {
    showToast(err.message, true);
  }
});

/* ---------------- Integrations & API Keys ---------------- */

async function loadIntegrations() {
  try {
    const items = await apiFetch('/integrations');
    document.getElementById('integrationsGrid').innerHTML = items.map((item) => {
      const statusCls = item.last_status === 'connected' ? 'badge-good'
        : item.last_status === 'configured' ? 'badge-info'
        : item.last_status === 'not_configured' ? 'badge-neutral' : 'badge-warn';
      const fields = Object.entries(item.config || {}).map(([key, val]) => {
        if (typeof val === 'boolean') return '';
        const isSecret = /key|password|secret|token/i.test(key);
        return `<div class="field">
          <label>${esc(key.replace(/_/g, ' '))}</label>
          <input type="${isSecret ? 'password' : 'text'}" data-provider="${esc(item.provider)}" data-key="${esc(key)}" value="${esc(val)}" placeholder="${isSecret ? 'Leave masked to keep existing' : ''}">
        </div>`;
      }).join('');
      return `
        <div class="card" style="margin-bottom:0">
          <div class="card-header" style="margin-bottom:10px">
            <h2>${esc(item.display_name)}</h2>
            <span class="badge ${statusCls}">${esc(item.last_status.replace(/_/g, ' '))}</span>
          </div>
          <div class="stack-sm">${fields}</div>
          <div style="display:flex;gap:8px;margin-top:14px">
            <button class="btn btn-primary btn-sm" onclick="saveIntegration('${esc(item.provider)}')">Save</button>
            <button class="btn btn-secondary btn-sm" onclick="testIntegration('${esc(item.provider)}')">Test Connection</button>
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    showToast(err.message, true);
  }
}

window.saveIntegration = async function (provider) {
  const inputs = document.querySelectorAll(`input[data-provider="${provider}"]`);
  const config = {};
  inputs.forEach((inp) => { config[inp.dataset.key] = inp.value.trim(); });
  try {
    await apiFetch(`/integrations/${provider}`, {
      method: 'PUT',
      body: JSON.stringify({ enabled: true, config }),
    });
    showToast(`${provider.replace(/_/g, ' ')} settings saved`);
    loadIntegrations();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.testIntegration = async function (provider) {
  try {
    const res = await apiFetch(`/integrations/test/${provider}`, { method: 'POST' });
    showToast(res.message, !res.ok);
    loadIntegrations();
  } catch (err) {
    showToast(err.message, true);
  }
};

async function loadApiKeys() {
  try {
    const keys = await apiFetch('/api-keys');
    const body = document.getElementById('apiKeysBody');
    if (!keys.length) {
      body.innerHTML = '<tr><td colspan="4" class="muted">No API keys created yet.</td></tr>';
      return;
    }
    body.innerHTML = keys.map((k) => `<tr>
      <td><strong>${esc(k.name)}</strong></td>
      <td><code>${esc(k.key_prefix)}…</code></td>
      <td class="muted">${k.last_used_at ? formatDate(k.last_used_at) : 'Never'}</td>
      <td><button class="btn btn-danger btn-sm" onclick="revokeApiKey(${k.id})">Revoke</button></td>
    </tr>`).join('');
  } catch (err) {
    showToast(err.message, true);
  }
}

window.revokeApiKey = async function (id) {
  if (!confirm('Revoke this API key immediately?')) return;
  try {
    await apiFetch(`/api-keys/${id}`, { method: 'DELETE' });
    showToast('API key revoked');
    loadApiKeys();
  } catch (err) {
    showToast(err.message, true);
  }
};

document.getElementById('apiKeyForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const res = await apiFetch('/api-keys', {
      method: 'POST',
      body: JSON.stringify({ name: document.getElementById('apiKeyName').value.trim() }),
    });
    e.target.reset();
    const banner = document.getElementById('newKeyBanner');
    banner.classList.remove('hidden');
    banner.innerHTML = `<strong>Copy your API key now — it won't be shown again:</strong>
      <code>${esc(res.api_key)}</code>
      <button class="btn btn-ghost btn-sm" style="margin-top:8px" onclick="copyText('${esc(res.api_key)}', 'API key copied')">Copy Key</button>`;
    showToast('API key generated');
    loadApiKeys();
  } catch (err) {
    showToast(err.message, true);
  }
});

/* ---------------- Boot ---------------- */
refreshProjectOptions();
loadDashboard();
