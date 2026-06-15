/* AI测试平台 */

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
let deepseekOk = false;

// ==================== Utils ====================
const setStatus = (c, t) => { $('#status-dot').className = 'status-dot' + (c === 'busy' ? ' busy' : ''); $('#status-text').textContent = t; };
const fmtSize = b => b < 1048576 ? (b < 1024 ? b + 'B' : (b / 1024).toFixed(1) + 'KB') : (b / 1048576).toFixed(1) + 'MB';

function streamSSE(url, { method, body, onStage, onLog, onComplete, onError }) {
  const opts = method ? { method, body } : {};
  return fetch(url, opts).then(res => {
    if (!res.ok) {
      return res.text().then(t => {
        try { const d = JSON.parse(t); throw new Error(d.error || '请求失败'); }
        catch (e) { if (e.message !== '请求失败') throw new Error('服务器错误，请检查后端日志'); else throw e; }
      });
    }
    const reader = res.body.getReader(), decoder = new TextDecoder();
    let buf = '';
    const pump = () => reader.read().then(({ done, value }) => {
      if (done) return;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split('\n'); buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        try { const d = JSON.parse(line.slice(6));
          if (d.type === 'stage' && onStage) onStage(d);
          else if (d.type === 'log' && onLog) onLog(d.message);
          else if (d.type === 'complete' && onComplete) onComplete(d);
          else if (d.type === 'error' && onError) onError(d.message);
        } catch (_) {}
      }
      pump();
    });
    pump();
  }).catch(err => { if (onError) onError(err.message); });
}

// ==================== Init ====================
async function init() {
  // Main tabs
  $$('.main-tab').forEach(t => t.addEventListener('click', () => {
    $$('.main-tab').forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    $$('.main-panel').forEach(p => p.classList.toggle('active', p.id === 'mpanel-' + t.dataset.mtab));
  }));

  // API result tabs
  $$('.tab').forEach(t => t.addEventListener('click', () => {
    $$('.tab').forEach(x => x.classList.remove('active'));
    t.classList.add('active');
    $$('.rtab-panel').forEach(p => p.classList.toggle('active', p.id === 'rtab-' + t.dataset.rtab));
  }));

  // API test
  setupApiUpload();
  $('#btn-start').addEventListener('click', startPipeline);
  $('#btn-retry').addEventListener('click', () => { $('#pipeline-retry-actions').style.display = 'none'; startPipeline(); });
  $('#btn-retry-result').addEventListener('click', () => { $('#panel-results').style.display = 'none'; startPipeline(); });
  $('#btn-back-upload').addEventListener('click', () => { $('#panel-results').style.display = 'none'; $('#panel-upload').classList.add('active'); setStatus('ready', '文档已加载，点击开始测试'); });
  $('#btn-log-refresh').addEventListener('click', loadLogFiles);
  $('#log-file-select').addEventListener('change', () => { const f = $('#log-file-select').value; if (f) loadLogContent(f); });

  // Requirements
  setupReqUpload();
  $('#btn-req-generate').addEventListener('click', startReqGenerate);
  $('#btn-req-back').addEventListener('click', () => { $('#panel-req-result').style.display = 'none'; $('#panel-req-upload').classList.add('active'); });

  await checkConfig();
}

async function checkConfig() {
  try {
    const r = await fetch('/api/config'); const d = await r.json();
    deepseekOk = d.deepseek_configured;
    const ds = $('#deepseek-badge'), al = $('#allure-badge');
    ds.textContent = deepseekOk ? `DS: ${d.deepseek_key_masked || 'OK'}` : 'DS: 未配置';
    ds.style.color = deepseekOk ? 'var(--success)' : 'var(--error)';
    al.textContent = d.allure_available ? 'Allure: 已安装' : 'Allure: 未安装';
    al.style.color = d.allure_available ? 'var(--success)' : 'var(--warning)';
    if (deepseekOk) $('#btn-start').disabled = false;
  } catch (_) {}
}

// ==================== API Test Upload ====================
function setupApiUpload() {
  const z = $('#upload-zone'), inp = $('#file-input');
  z.addEventListener('click', () => inp.click());
  inp.addEventListener('change', e => { if (e.target.files[0]) doUploadApi(e.target.files[0]); });
  z.addEventListener('dragover', e => { e.preventDefault(); z.classList.add('drag-over'); });
  z.addEventListener('dragleave', () => z.classList.remove('drag-over'));
  z.addEventListener('drop', e => { e.preventDefault(); z.classList.remove('drag-over'); if (e.dataTransfer.files[0]) doUploadApi(e.dataTransfer.files[0]); });
}

async function doUploadApi(file) {
  if (!deepseekOk) { alert('DeepSeek API Key 未配置'); return; }
  const fd = new FormData(); fd.append('file', file);
  const r = await fetch('/api/apis/upload', { method: 'POST', body: fd });
  const d = await r.json();
  if (!d.ok) { alert(d.error); return; }
  $('#upload-zone').style.display = 'none';
  $('#upload-result').style.display = 'block';
  $('#upload-msg').textContent = `已加载 ${d.api_count} 个接口: ${d.names.join(', ')}`;
  const lr = await fetch('/api/apis/list'); const ld = await lr.json();
  if (ld.ok) $('#api-table-body').innerHTML = ld.apis.map(a =>
    `<tr><td><strong>${a.name}</strong></td><td>${a.display_name}</td><td class="td-url">${a.base_url}</td><td>${a.method}</td><td>${a.expected_cases}</td></tr>`).join('');
  $('#btn-start').disabled = false;
  setStatus('ready', '文档已加载，点击开始测试');
}

// ==================== API Pipeline ====================
function startPipeline() {
  $('#btn-start').disabled = true;
  $('#panel-upload').classList.remove('active');
  $('#panel-pipeline').style.display = 'block';
  $('#pipeline-log').textContent = '';
  setStatus('busy', '流水线执行中...');
  'generate review test report'.split(' ').forEach(s => {
    $(`#icon-${s}`).textContent = '○'; $(`#msg-${s}`).textContent = '';
  });
  const logEl = $('#pipeline-log'); let caseCounts = {};
  streamSSE('/api/pipeline/run', {
    onStage(d) {
      const icon = $(`#icon-${d.stage}`);
      if (d.status === 'running') { icon.textContent = '⟳'; icon.style.color = 'var(--accent)'; }
      else if (d.status === 'done') { icon.textContent = '✓'; icon.style.color = 'var(--success)'; }
      $(`#msg-${d.stage}`).textContent = d.message;
      if (d.case_counts) caseCounts = d.case_counts;
      if (d.stage === 'review' && d.results) showReviewCards(d.results);
    },
    onLog(msg) { logEl.textContent += msg + '\n'; logEl.scrollTop = logEl.scrollHeight; },
    onComplete(d) {
      const failed = !d.passed || !d.report_ok;
      setStatus('ready', d.passed ? '全部通过' : '存在失败');
      showApiResults(d, caseCounts);
      if (failed) $('#pipeline-retry-actions').style.display = 'flex';
    },
    onError(msg) {
      logEl.textContent += 'ERROR: ' + msg + '\n';
      $('#pipeline-retry-actions').style.display = 'flex';
      setStatus('ready', '流水线出错');
    },
  });
}

function showApiResults(d, caseCounts) {
  $('#panel-pipeline').style.display = 'none';
  $('#panel-results').style.display = 'block';
  const cls = d.passed && d.report_ok ? 'success' : 'error';
  $('#result-summary').className = `result-card ${cls}`;
  $('#result-summary').innerHTML = `<span class="result-icon">${d.passed && d.report_ok ? '✓' : '✗'}</span>
    共 ${d.total_cases} 个测试场景 | ${d.passed ? '全部通过' : '存在失败，可点击重新执行'} | 报告${d.report_ok ? '已生成' : '未生成'}`;
  $('#cases-table-body').innerHTML = Object.entries(caseCounts).map(([k, v]) => `<tr><td><strong>${k}</strong></td><td>${v}</td></tr>`).join('');
  loadFileTree();
  if (!d.passed || !d.report_ok) $('#result-retry-actions').style.display = 'flex';
  else $('#result-retry-actions').style.display = 'none';
  if (d.report_ok) { $('#btn-report-view').href = '/api/report/view/'; $('#btn-report-view').style.display = 'inline-block'; $('#report-frame').src = '/api/report/view/'; }
  loadLogFiles();
}

function showReviewCards(results) {
  $('#review-cards').innerHTML = results.map(r => {
    const sc = r.score >= 80 ? 'high' : r.score >= 60 ? 'mid' : 'low';
    return `<div class="review-card-item"><h4>${r.api}</h4><div class="review-score ${sc}">${r.score}</div><div class="review-issues">${r.case_count}场景 | ${r.errors.length}错 ${r.warnings.length}警</div></div>`;
  }).join('');
}

// ==================== File Tree ====================
async function loadFileTree() {
  try {
    const r = await fetch('/api/files/tree'); const d = await r.json();
    if (!d.ok) return;
    const el = $('#file-tree'); if (el) el.innerHTML = renderTree(d.tree);
    $$('.tree-dir').forEach(el => el.classList.add('open'));
  } catch (_) {}
}
function renderTree(node, depth = 0) {
  if (node.type === 'file') return `<div class="tree-file" style="padding-left:${depth*20}px"><span class="tree-icon file">📄</span><a href="/api/files/download/${node.relpath||node.name}" class="tree-name">${node.name}</a><span class="tree-size">${fmtSize(node.size)}</span></div>`;
  return `<div class="tree-dir open" style="padding-left:${depth*20}px"><div class="tree-dir-header" onclick="this.parentElement.classList.toggle('open')"><span class="tree-arrow">▶</span><span class="tree-icon dir">📁</span><span class="tree-name">${node.name}/</span></div><div class="tree-children">${node.children.map(c=>renderTree(c,depth+1)).join('')}</div></div>`;
}

// ==================== Logs ====================
async function loadLogFiles() {
  try {
    const r = await fetch('/api/logs/list-all'); const d = await r.json();
    if (!d.ok || !d.logs || !d.logs.length) return;
    $('#log-file-select').innerHTML = d.logs.map(l => `<option value="${l.name}">${l.name} (${fmtSize(l.size)})</option>`).join('');
    loadLogContent(d.logs[0].name);
  } catch (_) {}
}
async function loadLogContent(fname) {
  try {
    const r = await fetch(`/api/logs/view/${fname}`); const d = await r.json();
    if (d.ok) { $('#log-file-content').textContent = d.content; $('#log-file-content').scrollTop = $('#log-file-content').scrollHeight; }
  } catch (_) {}
}

// ==================== Requirements Tab ====================
let reqFile = null;

function setupReqUpload() {
  const zone = $('#req-zone'), inp = $('#req-input');
  zone.addEventListener('click', () => inp.click());
  inp.addEventListener('change', e => { if (e.target.files[0]) { reqFile = e.target.files[0]; zone.classList.add('uploaded'); $('#req-zone-text').textContent = '✓ ' + reqFile.name; $('#btn-req-generate').disabled = false; }});
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('drag-over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('drag-over'));
  zone.addEventListener('drop', e => { e.preventDefault(); zone.classList.remove('drag-over'); if (e.dataTransfer.files[0]) { reqFile = e.dataTransfer.files[0]; zone.classList.add('uploaded'); $('#req-zone-text').textContent = '✓ ' + reqFile.name; $('#btn-req-generate').disabled = false; }});
}

async function startReqGenerate() {
  if (!deepseekOk || !reqFile) return;
  $('#btn-req-generate').disabled = true;
  $('#panel-req-upload').classList.remove('active');
  $('#panel-req-generating').style.display = 'block';
  $('#req-gen-log').textContent = '';
  setStatus('busy', 'AI 生成中...');

  const fd = new FormData(); fd.append('req', reqFile);
  $('#icon-req-gen').textContent = '⟳'; $('#icon-req-gen').style.color = 'var(--accent)';
  const logEl = $('#req-gen-log');
  streamSSE('/api/req/generate', {
    method: 'POST', body: fd,
    onStage(d) {
      $('#msg-req-gen').textContent = d.message;
      if (d.status === 'done') { $('#icon-req-gen').textContent = '✓'; $('#icon-req-gen').style.color = 'var(--success)'; }
    },
    onLog(msg) { logEl.textContent += msg + '\n'; logEl.scrollTop = logEl.scrollHeight; },
    onComplete(d) {
      setStatus('ready', `生成完成：${d.case_count} 个场景`);
      $('#panel-req-generating').style.display = 'none';
      $('#panel-req-result').style.display = 'block';
      $('#req-result-msg').textContent = `AI 已根据需求文档和项目 Skills 生成 ${d.case_count} 个测试场景`;
      $('#req-result-card').className = 'result-card success';
    },
    onError(msg) {
      logEl.textContent += 'ERROR: ' + msg + '\n';
      setStatus('ready', '生成失败');
      $('#btn-req-generate').disabled = false;
    },
  });
}

// ==================== Start ====================
init();
