/**
 * Text-to-SQL Dashboard — Frontend Logic
 * SSE client, pipeline renderer, history management
 */

// ── State ────────────────────────────────────────────────────
let isRunning = false;
const stepTimers = {};
const history = JSON.parse(localStorage.getItem('tsql_history') || '[]');

// ── Init ─────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  checkHealth();
  loadSchema();
  renderHistory();

  // Enter key to submit
  document.getElementById('queryInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !isRunning) submitQuery();
  });
});

// ── Health check ─────────────────────────────────────────────
async function checkHealth() {
  try {
    const res = await fetch('/api/health');
    const data = await res.json();
    document.getElementById('statusDot').style.background = 'var(--green)';
    document.getElementById('statusText').textContent = `${data.model} · Online`;
  } catch {
    document.getElementById('statusDot').style.background = 'var(--red)';
    document.getElementById('statusText').textContent = 'Offline';
  }
}

// ── Load schema ──────────────────────────────────────────────
async function loadSchema() {
  try {
    const res = await fetch('/api/schema');
    const schema = await res.json();
    renderSchemaPanel(schema);
  } catch {
    document.getElementById('schemaPanel').innerHTML =
      '<div class="history-empty">Failed to load schema</div>';
  }
}

function renderSchemaPanel(schema) {
  const container = document.getElementById('schemaPanel');
  container.innerHTML = '';

  for (const [table, info] of Object.entries(schema)) {
    const card = document.createElement('div');
    card.className = 'schema-card';

    const header = document.createElement('div');
    header.className = 'schema-card__header';
    header.innerHTML = `
      <span>⊞ ${table}</span>
      <span class="schema-card__count">${info.row_count} rows</span>
    `;

    const colsDiv = document.createElement('div');
    colsDiv.className = 'schema-card__columns';
    info.columns.forEach(col => {
      const colEl = document.createElement('div');
      colEl.className = 'schema-col';
      colEl.innerHTML = `
        ${col.pk ? '<span class="schema-col__pk">PK</span>' : '<span style="width:16px;display:inline-block"></span>'}
        <span>${col.name}</span>
        <span class="schema-col__type">${col.type}</span>
      `;
      colsDiv.appendChild(colEl);
    });

    header.addEventListener('click', () => {
      colsDiv.classList.toggle('open');
    });

    card.appendChild(header);
    card.appendChild(colsDiv);
    container.appendChild(card);
  }
}

// ── History ──────────────────────────────────────────────────
function renderHistory() {
  const panel = document.getElementById('historyPanel');
  if (history.length === 0) {
    panel.innerHTML = '<div class="history-empty">No queries yet</div>';
    return;
  }

  panel.innerHTML = '';
  history.slice(0, 20).forEach(item => {
    const el = document.createElement('div');
    el.className = 'history-item';
    el.innerHTML = `
      <span class="history-item__icon">▸</span>
      <span>${escapeHtml(item.query)}</span>
    `;
    el.addEventListener('click', () => {
      document.getElementById('queryInput').value = item.query;
    });
    panel.appendChild(el);
  });
}

function addToHistory(query) {
  // Remove duplicate if exists
  const idx = history.findIndex(h => h.query === query);
  if (idx !== -1) history.splice(idx, 1);

  history.unshift({ query, timestamp: Date.now() });
  if (history.length > 50) history.pop();
  localStorage.setItem('tsql_history', JSON.stringify(history));
  renderHistory();
}

// ── Example queries ──────────────────────────────────────────
function useExample(el) {
  document.getElementById('queryInput').value = el.textContent.trim();
  submitQuery();
}

// ── Submit query ─────────────────────────────────────────────
async function submitQuery() {
  const input = document.getElementById('queryInput');
  const query = input.value.trim();
  if (!query || isRunning) return;

  isRunning = true;
  const btn = document.getElementById('queryBtn');
  btn.disabled = true;
  btn.textContent = 'Running...';

  // Hide welcome, show pipeline
  document.getElementById('welcomeState').classList.add('hidden');
  const pipeline = document.getElementById('pipelineSteps');
  pipeline.classList.remove('hidden');

  // Reset all steps
  resetPipeline();

  // Add to history
  addToHistory(query);

  // Start SSE
  try {
    const response = await fetch('/api/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }),
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop(); // keep incomplete line

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          try {
            const event = JSON.parse(line.slice(6));
            handlePipelineEvent(event);
          } catch (e) {
            // skip malformed
          }
        }
      }
    }
  } catch (err) {
    handlePipelineEvent({
      stage: 'error',
      status: 'error',
      data: { error: err.message },
    });
  }

  isRunning = false;
  btn.disabled = false;
  btn.textContent = 'Execute';
}

// ── Pipeline event handler ───────────────────────────────────
function handlePipelineEvent(event) {
  const { stage, status, data } = event;

  if (stage === 'end') return;
  if (stage === 'error') {
    showGlobalError(data?.error || 'Unknown error');
    return;
  }

  const stepEl = document.getElementById(`step-${stage}`);
  if (!stepEl) return;

  const bodyEl = document.getElementById(`body-${stage}`);
  const timeEl = document.getElementById(`time-${stage}`);

  // Track timing
  if (status === 'running') {
    stepTimers[stage] = Date.now();
    setStepState(stepEl, 'active');
    activateConnector(stage);
  }

  if (status === 'done' || status === 'error') {
    const elapsed = stepTimers[stage] ? ((Date.now() - stepTimers[stage]) / 1000).toFixed(2) : '—';
    if (timeEl) timeEl.textContent = `${elapsed}s`;
    setStepState(stepEl, status === 'error' ? 'error' : 'done');
  }

  // Render stage-specific content
  switch (stage) {
    case 'schema_discovery':
      if (status === 'done') renderSchemaDiscovery(bodyEl, data);
      break;
    case 'prompt_assembly':
      if (status === 'done') renderPromptAssembly(bodyEl, data);
      break;
    case 'llm_thinking':
      if (status === 'streaming') renderLLMStreaming(bodyEl, data);
      if (status === 'done') renderLLMDone(bodyEl, data);
      break;
    case 'sql_extraction':
      if (status === 'done') renderSQLExtraction(bodyEl, data);
      if (status === 'error') renderError(bodyEl, data);
      break;
    case 'sql_execution':
      if (status === 'done') renderSQLExecution(bodyEl, data);
      if (status === 'error') renderError(bodyEl, data);
      break;
    case 'complete':
      if (status === 'done') renderComplete(bodyEl, data);
      break;
  }
}

// ── Step state helpers ───────────────────────────────────────
function setStepState(el, state) {
  el.classList.remove('active', 'done', 'error');
  el.classList.add(state);
}

function activateConnector(stage) {
  const connMap = {
    schema_discovery: 'conn-1',
    prompt_assembly: 'conn-2',
    llm_thinking: 'conn-3',
    sql_extraction: 'conn-4',
    sql_execution: 'conn-5',
  };
  const id = connMap[stage];
  if (id) document.getElementById(id)?.classList.add('active');
}

function resetPipeline() {
  const steps = document.querySelectorAll('.pipeline-step');
  steps.forEach(s => {
    s.classList.remove('active', 'done', 'error');
    const body = s.querySelector('.pipeline-step__body');
    if (body) body.innerHTML = '';
    const time = s.querySelector('.step-time');
    if (time) time.textContent = '';
  });
  document.querySelectorAll('.pipeline-connector').forEach(c => c.classList.remove('active'));
}

// ── Renderers ────────────────────────────────────────────────
function renderSchemaDiscovery(el, data) {
  el.innerHTML = `
    <div class="tables-grid">
      ${data.tables.map((t, i) => `<div class="table-tag" style="animation-delay:${i * 0.08}s">${t}</div>`).join('')}
    </div>
  `;
}

function renderPromptAssembly(el, data) {
  const truncated = data.system_prompt.length > 400
    ? data.system_prompt.slice(0, 400) + '\n...'
    : data.system_prompt;
  el.innerHTML = `
    <div class="code-block code-block--prompt">${escapeHtml(truncated)}</div>
    <div style="margin-top:8px;font-size:0.7rem;color:var(--text-muted)">
      + User query: <span style="color:var(--text-primary)">"${escapeHtml(data.user_query)}"</span>
    </div>
  `;
}

function renderLLMStreaming(el, data) {
  el.innerHTML = `
    <div class="code-block code-block--streaming">${escapeHtml(data.accumulated)}<span class="cursor-blink"></span></div>
  `;
  // Auto-scroll
  const block = el.querySelector('.code-block');
  if (block) block.scrollTop = block.scrollHeight;
}

function renderLLMDone(el, data) {
  el.innerHTML = `
    <div class="code-block code-block--streaming">${escapeHtml(data.full_response)}</div>
    <div style="margin-top:8px;font-size:0.68rem;color:var(--text-muted)">
      LLM inference: <span style="color:var(--green)">${data.elapsed_seconds}s</span>
    </div>
  `;
}

function renderSQLExtraction(el, data) {
  el.innerHTML = `
    <div class="code-block code-block--sql">${highlightSQL(data.sql)}</div>
  `;
}

function renderSQLExecution(el, data) {
  if (data.rows.length === 0) {
    el.innerHTML = `
      <div style="text-align:center;padding:20px;color:var(--text-muted);font-size:0.75rem">
        Query returned 0 rows
      </div>
    `;
    return;
  }

  let html = `<div class="results-wrapper"><table class="results-table"><thead><tr>`;
  data.columns.forEach(col => {
    html += `<th>${escapeHtml(col)}</th>`;
  });
  html += `</tr></thead><tbody>`;

  data.rows.forEach(row => {
    html += '<tr>';
    data.columns.forEach(col => {
      html += `<td>${escapeHtml(String(row[col] ?? 'NULL'))}</td>`;
    });
    html += '</tr>';
  });

  html += `</tbody></table></div>`;
  html += `
    <div class="results-meta">
      <span class="results-meta__badge">${data.row_count} row${data.row_count !== 1 ? 's' : ''}</span>
      <span>Execution: ${data.execution_time_seconds}s</span>
    </div>
  `;

  el.innerHTML = html;
}

function renderComplete(el, data) {
  el.innerHTML = `
    <div style="font-size:0.78rem;color:var(--green);text-align:center;padding:8px 0">
      ✓ ${escapeHtml(data.summary)}
    </div>
  `;
}

function renderError(el, data) {
  el.innerHTML = `
    <div class="code-block code-block--error">${escapeHtml(data.error)}</div>
  `;
}

function showGlobalError(msg) {
  const container = document.getElementById('pipelineContainer');
  container.innerHTML += `
    <div class="pipeline-step error" style="opacity:1;transform:none">
      <div class="pipeline-step__header">
        <div class="step-icon" style="background:var(--red);border-color:var(--red);color:white">✕</div>
        <span class="step-label" style="color:var(--red)">Error</span>
      </div>
      <div class="pipeline-step__body" style="display:block">
        <div class="code-block code-block--error">${escapeHtml(msg)}</div>
      </div>
    </div>
  `;
}

// ── SQL highlighter (lightweight) ────────────────────────────
function highlightSQL(sql) {
  const keywords = [
    'SELECT', 'FROM', 'WHERE', 'JOIN', 'LEFT', 'RIGHT', 'INNER', 'OUTER',
    'ON', 'AND', 'OR', 'NOT', 'IN', 'AS', 'ORDER', 'BY', 'GROUP', 'HAVING',
    'LIMIT', 'OFFSET', 'UNION', 'ALL', 'DISTINCT', 'COUNT', 'SUM', 'AVG',
    'MAX', 'MIN', 'BETWEEN', 'LIKE', 'IS', 'NULL', 'ASC', 'DESC', 'CASE',
    'WHEN', 'THEN', 'ELSE', 'END', 'COALESCE', 'CAST', 'EXISTS', 'WITH',
    'OVER', 'PARTITION', 'ROUND', 'TOTAL', 'IFNULL',
  ];

  let escaped = escapeHtml(sql);

  // Highlight keywords
  keywords.forEach(kw => {
    const re = new RegExp(`\\b(${kw})\\b`, 'gi');
    escaped = escaped.replace(re, `<span style="color:var(--violet);font-weight:600">$1</span>`);
  });

  // Highlight strings
  escaped = escaped.replace(
    /('[^']*')/g,
    '<span style="color:var(--green)">$1</span>'
  );

  // Highlight numbers
  escaped = escaped.replace(
    /\b(\d+\.?\d*)\b/g,
    '<span style="color:var(--amber)">$1</span>'
  );

  return escaped;
}

// ── Utilities ────────────────────────────────────────────────
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}
