/* =========================================================================
   ServerPulse // Telemetria Compacta — main.js
   Consome exclusivamente a API do projeto:
     - GET {API_URL}/api/info        → info de hardware (JSON único)
     - GET {API_URL}/api/uso         → stream SSE em tempo real
     - GET {API_URL}/api/uso/atual   → fallback (JSON único, polling)
   Funções permanecem globais (window) para os handlers inline do HTML.
   ========================================================================= */

/* -------------------------------------------------------------------------
   1. Configuração da API — URL e token consumidos pelo site.
   Rotas:  /api/info         → info de hardware
           /api/uso          → stream SSE em tempo real
           /api/uso/atual    → amostra recente (polling)
           /api/diretorios   → estrutura de pastas/arquivos
           /api/requiriments → ambiente e requisitos para LLMs
   Obs.: dentro do Colab a API responde em http://127.0.0.1:7171
         (presets no drawer). Aqui no navegador usamos a URL externa.
   ------------------------------------------------------------------------- */
const API_URL = "https://api.dixavado.dpdns.org";
const API_LOCAL_COLAB = "http://127.0.0.1:7171";
const TOKEN = "lG1tZ8QUqcyYso8DM53Vi7yY2TzqCLWV";

const ENDPOINTS = {
  INFO: '/api/info',
  USO_STREAM: '/api/uso',
  USO_ATUAL: '/api/uso/atual',
  DIRETORIOS: '/api/diretorios',
  REQUIRIMENTS: '/api/requiriments'
};

/* -------------------------------------------------------------------------
   2. Dados iniciais (payloads reais) & constantes
   ------------------------------------------------------------------------- */
const INITIAL_INFO = {
  coletado_em: '2026-12-14T21:37:35.587860+00:00',
  ram: { total_gb: 12.67 },
  cpu: { modelo: 'Intel(R) Xeon(R) CPU @ 2.20GHz', nucleos_fisicos: 1, threads: 2 },
  gpu: [],
  armazenamento: { '/': { total_gb: 107.72 } }
};

const INITIAL_SAMPLES = [
  { seq: 78, coletado_em: '2026-12-14T21:37:34.660457+00:00', ram: { usado_gb: 1.36, livre_gb: 11.31, percentual: 10.7 }, cpu: { percentual: 2.5, por_thread: [3.0, 2.0] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 80, coletado_em: '2026-12-14T21:37:38.662675+00:00', ram: { usado_gb: 1.33, livre_gb: 11.34, percentual: 10.5 }, cpu: { percentual: 41.1, por_thread: [24.8, 57.5] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 81, coletado_em: '2026-12-14T21:37:40.663786+00:00', ram: { usado_gb: 1.33, livre_gb: 11.34, percentual: 10.5 }, cpu: { percentual: 2.2, por_thread: [3.0, 1.5] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 83, coletado_em: '2026-12-14T21:37:44.666046+00:00', ram: { usado_gb: 1.33, livre_gb: 11.34, percentual: 10.5 }, cpu: { percentual: 2.5, por_thread: [2.0, 3.0] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 84, coletado_em: '2026-12-14T21:37:46.667154+00:00', ram: { usado_gb: 1.33, livre_gb: 11.34, percentual: 10.5 }, cpu: { percentual: 2.5, por_thread: [2.5, 2.5] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 86, coletado_em: '2026-12-14T21:37:50.669365+00:00', ram: { usado_gb: 1.35, livre_gb: 11.32, percentual: 10.7 }, cpu: { percentual: 54.8, por_thread: [57.3, 52.2] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 87, coletado_em: '2026-12-14T21:37:52.670389+00:00', ram: { usado_gb: 1.35, livre_gb: 11.32, percentual: 10.7 }, cpu: { percentual: 2.2, por_thread: [2.5, 2.0] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 88, coletado_em: '2026-12-14T21:37:54.671479+00:00', ram: { usado_gb: 1.35, livre_gb: 11.32, percentual: 10.7 }, cpu: { percentual: 2.8, por_thread: [2.0, 3.5] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } },
  { seq: 91, coletado_em: '2026-12-14T21:38:00.674962+00:00', ram: { usado_gb: 1.35, livre_gb: 11.32, percentual: 10.7 }, cpu: { percentual: 3.0, por_thread: [3.0, 3.0] }, gpu: [], armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } } }
];

const CIRCUMFERENCE = 2 * Math.PI * 22; // r=22 => 138.23

/* -------------------------------------------------------------------------
   3. Estado global da aplicação
   ------------------------------------------------------------------------- */
const appState = {
  url: API_URL,
  token: TOKEN,
  pollMs: 2000,
  timerId: null,
  isSimulating: false,
  streamActive: false,   // true quando o SSE /api/uso está conectado
  hoverPaused: false,
  activeTab: 'table',
  activePage: 'overview', // aba/página ativa (tab view)
  showCpu: true,
  showRam: true,
  simSeq: 91,
  packetsCount: 0,
  info: { ...INITIAL_INFO },
  samples: []
};

// AbortController do stream SSE ativo (para poder desconectar).
let streamController = null;

/* -------------------------------------------------------------------------
   4. Helpers de DOM & UI
   ------------------------------------------------------------------------- */
function $id(id) {
  return document.getElementById(id);
}

function showToast(msg) {
  const el = $id('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove('show'), 2200);
}

function setGauge(circleId, textId, pct, displayTxt) {
  const circle = $id(circleId);
  const txt = $id(textId);
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  const offset = CIRCUMFERENCE - (clamped / 100) * CIRCUMFERENCE;
  circle.style.strokeDashoffset = offset.toFixed(2);
  txt.textContent = displayTxt ?? `${Math.round(clamped)}%`;
}

function formatUtcTime(iso) {
  if (!iso) return '--:--:--';
  try {
    const d = new Date(iso);
    return d.toISOString().substring(11, 19);
  } catch {
    return iso.slice(11, 19);
  }
}

function updateStatusPill(type, label) {
  const pill = $id('status-pill');
  const txt = $id('status-text');
  pill.className = 'pill ' + (type === 'live' ? 'pill-live' : type === 'err' ? 'pill-err' : 'pill-sim');
  txt.textContent = label;
}

/* -------------------------------------------------------------------------
   5. Render — Hardware Info (/api/info)
   ------------------------------------------------------------------------- */
function renderInfo(info) {
  if (!info) return;
  appState.info = info;

  const cpuModelEl = $id('info-cpu-model');
  cpuModelEl.textContent = info.cpu?.modelo || 'Desconhecido';
  cpuModelEl.title = info.cpu?.modelo || '';

  $id('info-cores').textContent =
    `${info.cpu?.nucleos_fisicos ?? 1} Core / ${info.cpu?.threads ?? 2} Threads`;

  const ramTot = Number(info.ram?.total_gb ?? 12.67);
  $id('info-ram').textContent = `${ramTot.toFixed(2)} GB`;
  $id('kpi-ram-total').textContent = `/ ${ramTot.toFixed(2)} GB`;

  const diskTot = Number(info.armazenamento?.['/']?.total_gb ?? 107.72);
  $id('info-disk').textContent = `${diskTot.toFixed(2)} GB`;
  $id('kpi-disk-total').textContent = `/ ${diskTot.toFixed(2)} GB`;

  if (Array.isArray(info.gpu) && info.gpu.length > 0) {
    $id('info-gpu').textContent = info.gpu[0].nome || `${info.gpu.length} GPU(s)`;
    $id('gpu-slot-pill').textContent = `GPU: ${info.gpu.length}`;
    $id('kpi-gpu-status').textContent = 'GPU Ativa';
  } else {
    $id('info-gpu').textContent = 'CPU Only (gpu: [])';
    $id('gpu-slot-pill').textContent = 'GPU: 0';
    $id('kpi-gpu-status').textContent = 'Sem GPU';
  }
}

/* -------------------------------------------------------------------------
   6. Render — Telemetria (SSE /api/uso ou /api/uso/atual)
   ------------------------------------------------------------------------- */
function ingestSample(sample, latencyMs = null) {
  if (!sample) return;
  appState.packetsCount++;
  appState.samples.push(sample);
  if (appState.samples.length > 30) appState.samples.shift();

  // Mantém a sequência da simulação coerente com o último seq real recebido.
  if (Number.isFinite(sample.seq)) {
    appState.simSeq = Math.max(appState.simSeq, Number(sample.seq));
  }

  if (latencyMs !== null) {
    $id('latency-val').textContent = `${latencyMs} ms`;
  }

  $id('seq-val').textContent = sample.seq ?? '--';
  $id('kpi-pkt-count').textContent = appState.packetsCount;
  $id('kpi-clock').textContent = formatUtcTime(sample.coletado_em);

  // CPU
  const cpuPct = Number(sample.cpu?.percentual ?? 0);
  const threads = Array.isArray(sample.cpu?.por_thread) ? sample.cpu.por_thread : [];
  setGauge('gauge-cpu', 'gauge-cpu-txt', cpuPct, `${cpuPct.toFixed(0)}%`);
  $id('kpi-cpu-val').textContent = `${cpuPct.toFixed(1)}%`;
  $id('kpi-cpu-threads-mini').textContent =
    threads.map((v, i) => `T${i}: ${Number(v).toFixed(0)}%`).join(' | ');

  const cpuBadge = $id('cpu-badge');
  const alertBox = $id('health-alert');
  const alertMsg = $id('health-msg');

  if (cpuPct > 70) {
    cpuBadge.textContent = 'ALTA';
    cpuBadge.style.color = '#fb7185';
    alertBox.classList.add('warn');
    alertMsg.textContent = `Pico de processamento detectado (${cpuPct.toFixed(1)}%).`;
  } else if (cpuPct > 35) {
    cpuBadge.textContent = 'ATIVO';
    cpuBadge.style.color = '#c084fc';
    alertBox.classList.remove('warn');
    alertMsg.textContent = `Carga moderada em execução (${cpuPct.toFixed(1)}%).`;
  } else {
    cpuBadge.textContent = 'IDLE';
    cpuBadge.style.color = '#34d399';
    alertBox.classList.remove('warn');
    alertMsg.textContent = 'Sistema operando dentro dos limites nominais.';
  }

  // RAM
  const ramPct = Number(sample.ram?.percentual ?? 0);
  const ramUsed = Number(sample.ram?.usado_gb ?? 0);
  const ramFree = Number(sample.ram?.livre_gb ?? 0);
  const ramTot = Number(appState.info.ram?.total_gb ?? (ramUsed + ramFree));
  setGauge('gauge-ram', 'gauge-ram-txt', ramPct, `${ramPct.toFixed(0)}%`);
  $id('ram-pct-pill').textContent = `${ramPct.toFixed(1)}%`;
  $id('kpi-ram-used').textContent = ramUsed.toFixed(2);
  $id('kpi-ram-free').textContent = `${ramFree.toFixed(2)} GB`;
  $id('bar-ram-seg').style.width = `${Math.min(100, ramPct)}%`;

  $id('mem-ratio-txt').textContent = `${ramUsed.toFixed(2)} / ${ramTot.toFixed(2)} GB`;
  $id('mem-used-bar').style.width = `${Math.min(100, ramPct)}%`;
  $id('mem-used-lbl').textContent = `Usado: ${ramPct.toFixed(1)}%`;
  $id('mem-free-lbl').textContent = `Livre: ${(100 - ramPct).toFixed(1)}%`;

  // Storage
  const disk = sample.armazenamento?.['/'] || {};
  const diskPct = Number(disk.percentual ?? 0);
  const diskUsed = Number(disk.usado_gb ?? 0);
  const diskFree = Number(disk.livre_gb ?? 0);
  setGauge('gauge-disk', 'gauge-disk-txt', diskPct, `${diskPct.toFixed(1)}%`);
  $id('disk-pct-pill').textContent = `${diskPct.toFixed(1)}%`;
  $id('kpi-disk-used').textContent = diskUsed.toFixed(2);
  $id('kpi-disk-free').textContent = `${diskFree.toFixed(2)} GB`;
  $id('bar-disk-seg').style.width = `${Math.max(1.5, Math.min(100, diskPct))}%`;

  // Render sub-visualizações
  renderSparkline();
  renderThreadsBreakdown(threads);
  renderMainChart();
  if (!appState.hoverPaused) renderLogViews();
}

function renderSparkline() {
  const svg = $id('spark-cpu');
  const poly = svg.querySelector('polyline');
  const data = appState.samples.slice(-15).map(s => Number(s.cpu?.percentual ?? 0));
  if (data.length < 2) return;
  const pts = data.map((val, idx) => {
    const x = (idx / (data.length - 1)) * 120;
    const y = 17 - (Math.min(100, Math.max(0, val)) / 100) * 15;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  poly.setAttribute('points', pts);
}

function renderThreadsBreakdown(threads) {
  const container = $id('threads-breakdown');
  if (!threads.length) {
    container.innerHTML = '<div class="thread-empty">Sem dados de thread</div>';
    return;
  }
  container.innerHTML = threads.map((val, idx) => {
    const v = Number(val);
    const color = v > 50 ? 'linear-gradient(90deg, #9333ea, #f43f5e)' : 'linear-gradient(90deg, #6b21a8, #a855f7)';
    return `
      <div class="thread-row">
        <div class="thread-row-top">
          <span class="thread-core-label">Core 0 • <strong>Thread #${idx}</strong></span>
          <span class="thread-val">${v.toFixed(1)}%</span>
        </div>
        <div class="thread-bar-bg">
          <div class="thread-bar-fg" style="width:${Math.min(100, v)}%; background:${color};"></div>
        </div>
      </div>
    `;
  }).join('');
}

/* -------------------------------------------------------------------------
   7. Gráfico SVG multi-série com tooltip hover
   ------------------------------------------------------------------------- */
function renderMainChart() {
  const svg = $id('main-chart-svg');
  const samples = appState.samples;
  const W = 600, H = 185;
  const padL = 30, padR = 10, padT = 12, padB = 20;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  if (!samples.length) return;

  const cpuVals = samples.map(s => Number(s.cpu?.percentual ?? 0));
  const ramVals = samples.map(s => Number(s.ram?.percentual ?? 0));

  // Stats bar
  const cpuAvg = cpuVals.reduce((a, b) => a + b, 0) / cpuVals.length;
  const cpuMax = Math.max(...cpuVals);
  const ramAvg = ramVals.reduce((a, b) => a + b, 0) / ramVals.length;

  $id('stat-cpu-avg').textContent = `${cpuAvg.toFixed(1)}%`;
  $id('stat-cpu-max').textContent = `${cpuMax.toFixed(1)}%`;
  $id('cpu-peak-mini').textContent = `Pico: ${cpuMax.toFixed(1)}%`;
  $id('stat-ram-avg').textContent = `${ramAvg.toFixed(1)}%`;
  $id('stat-samples').textContent = `${samples.length}/30`;

  // Grid lines (0%, 25%, 50%, 75%, 100%)
  let gridHtml = '';
  [0, 25, 50, 75, 100].forEach(pct => {
    const y = padT + plotH - (pct / 100) * plotH;
    gridHtml += `
      <line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#1f1f2d" stroke-width="1" />
      <text x="${padL - 5}" y="${y + 3}" fill="#646478" font-family="monospace" font-size="9" text-anchor="end">${pct}%</text>
    `;
  });

  const getCoords = (arr) => arr.map((v, i) => {
    const x = padL + (samples.length === 1 ? plotW / 2 : (i / (samples.length - 1)) * plotW);
    const y = padT + plotH - (Math.min(100, Math.max(0, v)) / 100) * plotH;
    return { x, y, v };
  });

  const cpuPts = getCoords(cpuVals);
  const ramPts = getCoords(ramVals);

  let seriesHtml = `
    <defs>
      <linearGradient id="cpuAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#a855f7" stop-opacity="0.38" />
        <stop offset="100%" stop-color="#a855f7" stop-opacity="0.0" />
      </linearGradient>
      <linearGradient id="ramAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.22" />
        <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.0" />
      </linearGradient>
    </defs>
  `;

  if (appState.showRam && ramPts.length > 1) {
    const lineD = ramPts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const areaD = `${lineD} L${ramPts[ramPts.length - 1].x.toFixed(1)},${padT + plotH} L${ramPts[0].x.toFixed(1)},${padT + plotH} Z`;
    seriesHtml += `<path d="${areaD}" fill="url(#ramAreaGrad)" />`;
    seriesHtml += `<path d="${lineD}" fill="none" stroke="#38bdf8" stroke-width="1.6" stroke-dasharray="4 3" />`;
  }

  if (appState.showCpu && cpuPts.length > 1) {
    const lineD = cpuPts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const areaD = `${lineD} L${cpuPts[cpuPts.length - 1].x.toFixed(1)},${padT + plotH} L${cpuPts[0].x.toFixed(1)},${padT + plotH} Z`;
    seriesHtml += `<path d="${areaD}" fill="url(#cpuAreaGrad)" />`;
    seriesHtml += `<path d="${lineD}" fill="none" stroke="#a855f7" stroke-width="2" />`;
    cpuPts.forEach(p => {
      seriesHtml += `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="2.2" fill="#c084fc" />`;
    });
  }

  // X-axis timestamps & interactive hover slices
  let interactHtml = '';
  const sliceW = plotW / Math.max(1, samples.length);
  samples.forEach((s, i) => {
    const x = cpuPts[i].x;
    if (i === 0 || i === samples.length - 1 || i % Math.ceil(samples.length / 5) === 0) {
      interactHtml += `<text x="${x}" y="${H - 5}" fill="#646478" font-family="monospace" font-size="8.5" text-anchor="middle">${formatUtcTime(s.coletado_em)}</text>`;
    }
    interactHtml += `
      <rect x="${x - sliceW / 2}" y="${padT}" width="${sliceW}" height="${plotH}" fill="transparent"
            onmousemove="showChartTooltip(evt, ${i}, ${x})" onmouseleave="hideChartTooltip()" />
    `;
  });

  svg.innerHTML = gridHtml + seriesHtml + interactHtml;
}

function showChartTooltip(evt, idx, svgX) {
  const s = appState.samples[idx];
  if (!s) return;
  const tip = $id('chart-tooltip');
  const stage = $id('chart-stage');
  const rect = stage.getBoundingClientRect();
  const relX = evt.clientX - rect.left;
  const relY = evt.clientY - rect.top;

  tip.innerHTML = `
    <div class="tooltip-title">SEQ #${s.seq} • ${formatUtcTime(s.coletado_em)}</div>
    <div>CPU: <strong>${Number(s.cpu?.percentual ?? 0).toFixed(1)}%</strong> (${(s.cpu?.por_thread || []).join('%, ')}%)</div>
    <div>RAM: <strong>${Number(s.ram?.percentual ?? 0).toFixed(1)}%</strong> (${Number(s.ram?.usado_gb ?? 0).toFixed(2)} GB)</div>
  `;
  tip.style.display = 'block';
  tip.style.left = `${Math.min(rect.width - 175, Math.max(8, relX + 10))}px`;
  tip.style.top = `${Math.max(8, relY - 48)}px`;
}

function hideChartTooltip() {
  $id('chart-tooltip').style.display = 'none';
}

function toggleSeries(key) {
  if (key === 'cpu') {
    appState.showCpu = !appState.showCpu;
    $id('toggle-cpu').classList.toggle('muted', !appState.showCpu);
  } else {
    appState.showRam = !appState.showRam;
    $id('toggle-ram').classList.toggle('muted', !appState.showRam);
  }
  renderMainChart();
}

/* -------------------------------------------------------------------------
   8. Log de telemetria & inspetor JSON
   ------------------------------------------------------------------------- */
function renderLogViews() {
  const tbody = $id('log-tbody');
  const recent = [...appState.samples].reverse().slice(0, 12);

  tbody.innerHTML = recent.map(s => {
    const th = Array.isArray(s.cpu?.por_thread)
      ? `[${s.cpu.por_thread.map(v => Number(v).toFixed(1)).join(', ')}]`
      : '[]';
    const d = s.armazenamento?.['/'] || {};
    return `
      <tr>
        <td class="table-seq">#${s.seq}</td>
        <td class="table-ts">${s.coletado_em}</td>
        <td class="table-cpu">${Number(s.cpu?.percentual ?? 0).toFixed(1)}%</td>
        <td class="table-threads">${th}</td>
        <td>${Number(s.ram?.usado_gb ?? 0).toFixed(2)} GB</td>
        <td class="table-rampct">${Number(s.ram?.percentual ?? 0).toFixed(1)}%</td>
        <td class="table-disk">${Number(d.usado_gb ?? 0).toFixed(2)} GB (${Number(d.percentual ?? 0).toFixed(1)}%)</td>
      </tr>
    `;
  }).join('');

  const latest = recent[0] || {};
  $id('json-view').textContent = JSON.stringify(latest, null, 2);
}

function switchLogTab(tab) {
  appState.activeTab = tab;
  $id('tab-table-btn').classList.toggle('active', tab === 'table');
  $id('tab-json-btn').classList.toggle('active', tab === 'json');
  $id('table-view').classList.toggle('hidden', tab !== 'table');
  $id('json-view').classList.toggle('active', tab === 'json');
}

function setHoverPause(paused) {
  appState.hoverPaused = paused;
  $id('hover-pause-badge').style.display = paused ? 'inline-flex' : 'none';
  if (!paused) renderLogViews();
}

function copyLatestJson() {
  const latest = appState.samples[appState.samples.length - 1] || {};
  const str = JSON.stringify(latest, null, 2);
  const ta = document.createElement('textarea');
  ta.value = str;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand('copy');
  document.body.removeChild(ta);
  showToast('Payload JSON copiado para a área de transferência!');
}

/* -------------------------------------------------------------------------
   9. Cliente de rede — SSE (stream) + polling fallback + simulação
   ------------------------------------------------------------------------- */
async function fetchWithTimeout(endpoint) {
  const controller = new AbortController();
  const id = setTimeout(() => controller.abort(), 4500);
  const t0 = performance.now();
  const res = await fetch(`${appState.url}${endpoint}`, {
    headers: { 'Authorization': `Bearer ${appState.token}` },
    signal: controller.signal
  });
  clearTimeout(id);
  const ms = Math.round(performance.now() - t0);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const json = await res.json();
  return { json, ms };
}

// Desconecta o stream SSE atual (se houver).
function stopStream() {
  if (streamController) {
    streamController.abort();
    streamController = null;
  }
}

// Consome o stream SSE de /api/uso em tempo real (com Bearer token).
// Usa fetch + ReadableStream porque EventSource não permite header Authorization.
async function startStream() {
  stopStream();
  appState.isSimulating = false;
  appState.streamActive = true;
  updateStatusPill('live', 'STREAM');
  $id('kpi-endpoint-short').textContent = 'SSE /api/uso';

  const controller = new AbortController();
  streamController = controller;
  const t0 = performance.now();
  let firstPacket = true;

  try {
    const res = await fetch(`${appState.url}${ENDPOINTS.USO_STREAM}`, {
      headers: { 'Authorization': `Bearer ${appState.token}` },
      signal: controller.signal
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    if (!res.body) throw new Error('Stream sem body');

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');

      // Eventos SSE são separados por linha em branco; cada um tem "data: {...}"
      let sep;
      while ((sep = buffer.indexOf('\n\n')) !== -1) {
        const event = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        const dataLine = event.split('\n').find(l => l.startsWith('data:'));
        if (!dataLine) continue;
        try {
          const sample = JSON.parse(dataLine.slice(5).trim());
          const latency = firstPacket ? Math.round(performance.now() - t0) : null;
          firstPacket = false;
          ingestSample(sample, latency);
        } catch {
          console.warn('[ServerPulse] Evento SSE inválido:', dataLine);
        }
      }
    }
    throw new Error('Stream encerrado pelo servidor');
  } catch (err) {
    if (controller.signal.aborted) {
      // Abortamento proposital (troca de modo) — sem fallback.
      console.info('[ServerPulse] Stream interrompido.');
      return;
    }
    console.warn('[ServerPulse] Falha no stream, usando polling:', err.message);
    appState.streamActive = false;
    startPolling();
  }
}

// Polling de /api/uso/atual — fallback automático quando o SSE falha.
function startPolling() {
  appState.streamActive = false;
  updateStatusPill('live', 'POLLING');
  $id('kpi-endpoint-short').textContent = 'GET /api/uso/atual';
  startTimer();
  pollTick();
}

async function pollTick() {
  if (appState.streamActive) return; // stream já alimenta os dados

  if (appState.isSimulating) {
    const simMs = Math.floor(14 + Math.random() * 18);
    ingestSample(generateRealisticPacket(), simMs);
    return;
  }

  try {
    const { json, ms } = await fetchWithTimeout(ENDPOINTS.USO_ATUAL);
    updateStatusPill('live', 'ONLINE');
    ingestSample(json, ms);
  } catch (err) {
    console.warn('[ServerPulse] Falha ao buscar uso:', err.message);
    activateSimulation(false);
  }
}

function generateRealisticPacket() {
  appState.simSeq += 1;
  const isSpike = Math.random() < 0.24;
  const t0 = isSpike ? +(22 + Math.random() * 38).toFixed(1) : +(1.8 + Math.random() * 2.2).toFixed(1);
  const t1 = isSpike ? +(22 + Math.random() * 38).toFixed(1) : +(1.8 + Math.random() * 2.2).toFixed(1);
  const cpuPct = +((t0 + t1) / 2).toFixed(1);

  const ramUsed = +(1.33 + Math.random() * 0.04).toFixed(2);
  const ramTot = Number(appState.info.ram?.total_gb ?? 12.67);
  const ramFree = +(ramTot - ramUsed).toFixed(2);
  const ramPct = +((ramUsed / ramTot) * 100).toFixed(1);

  return {
    seq: appState.simSeq,
    coletado_em: new Date().toISOString(),
    ram: { usado_gb: ramUsed, livre_gb: ramFree, percentual: ramPct },
    cpu: { percentual: cpuPct, por_thread: [t0, t1] },
    gpu: [],
    armazenamento: { '/': { usado_gb: 0.12, livre_gb: 107.58, percentual: 0.1 } }
  };
}

function activateSimulation(manual = false) {
  stopStream();
  appState.streamActive = false;
  appState.isSimulating = true;
  updateStatusPill('sim', manual ? 'SIMULAÇÃO' : 'AUTO-SIM');
  $id('kpi-endpoint-short').textContent = 'GET /api/uso/atual';
  ingestSample(generateRealisticPacket(), 18);
  if (manual) showToast('Modo simulação ativado com dados base.');
}

// Conecta à API: busca /api/info, pega uma amostra imediata e abre o stream.
async function connectLive() {
  stopStream();
  appState.isSimulating = false;
  updateStatusPill('sim', 'CONECTANDO');
  try {
    const infoRes = await fetchWithTimeout(ENDPOINTS.INFO);
    renderInfo(infoRes.json);
    const usageRes = await fetchWithTimeout(ENDPOINTS.USO_ATUAL);
    updateStatusPill('live', 'ONLINE');
    ingestSample(usageRes.json, usageRes.ms);
    showToast('Conectado à API ao vivo!');
    startStream(); // troca para tempo real via SSE; fallback automático p/ polling
    loadRequiriments();
    loadDiretorios();
  } catch (err) {
    console.warn('[ServerPulse] Falha ao conectar:', err.message);
    renderInfo(INITIAL_INFO);
    activateSimulation(false);
  }
}

/* -------------------------------------------------------------------------
   10. Rotas auxiliares — /api/diretorios e /api/requiriments
   ------------------------------------------------------------------------- */
function formatBytes(bytes) {
  if (bytes == null) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let n = Number(bytes);
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(n < 10 ? 1 : 0)} ${units[i]}`;
}

// Normaliza versões: array [3, 10] → "3.10" ; string → como está.
function fmtVersion(v) {
  if (Array.isArray(v)) return v.join('.');
  if (v == null) return '—';
  return String(v);
}

function esc(str) {
  return String(str ?? '').replace(/[&<>"']/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

// ---------- /api/requiriments — ambiente e requisitos para LLMs ----------
async function loadRequiriments() {
  const box = $id('req-container');
  box.innerHTML = '<div class="req-loading">Carregando /api/requiriments…</div>';
  try {
    const { json } = await fetchWithTimeout(ENDPOINTS.REQUIRIMENTS);
    renderRequiriments(json);
  } catch (err) {
    console.warn('[ServerPulse] Falha em /api/requiriments:', err.message);
    box.innerHTML = '<div class="req-loading req-err">Falha ao carregar requisitos.</div>';
  }
}

function renderRequiriments(d) {
  const box = $id('req-container');
  if (!d) { box.innerHTML = '<div class="req-loading req-err">Sem dados de requisitos.</div>'; return; }

  const py = d.python || {};
  const gpu = d.gpu || {};
  const cuda = d.cuda || {};
  const rec = d.recursos || {};
  const mins = d.minimos || {};
  const chk = d.checagens || {};
  const apto = d.apto || {};

  const statusChip = (ok) =>
    `<span class="pill ${ok ? 'pill-live' : 'pill-err'}" style="font-size:9px; padding:1px 6px;">${ok ? 'OK' : 'FALHOU'}</span>`;

  let html = '';

  // Python
  html += `
    <div class="req-block">
      <div class="req-block-title">Python</div>
      <div class="req-kv">${esc(py.versao ?? '—')}</div>
      <div class="req-sub">${esc(py.executavel ?? '')}</div>
      <div class="req-sub">${esc(py.sistema ?? '')}</div>
    </div>`;

  // GPU / CUDA
  const placas = Array.isArray(gpu.placas) ? gpu.placas : [];
  html += `
    <div class="req-block">
      <div class="req-block-title">GPU · ${gpu.ativa ? 'Ativa' : 'Inativa'}</div>
      ${placas.length === 0
        ? '<div class="req-sub">Nenhuma placa.</div>'
        : placas.map(p => `
            <div class="req-kv">${esc(p.nome ?? 'GPU')}</div>
            <div class="req-sub">${esc(p.driver ?? '')} · ${p.vram_total_mb != null ? `${p.vram_total_mb} MB VRAM` : ''}</div>
          `).join('')}
    </div>`;

  // CUDA / Torch
  html += `
    <div class="req-block">
      <div class="req-block-title">CUDA &amp; Torch</div>
      <div class="req-kv">CUDA ${cuda.instalado ? 'instalado' : 'não instalado'}</div>
      <div class="req-sub">toolkit nvcc: ${esc(cuda.toolkit_nvcc ?? '—')}</div>
      <div class="req-sub">driver máximo: ${esc(String(cuda.maximo_suportado_driver ?? '—'))}</div>
      <div class="req-sub">torch cuda: ${cuda.torch?.cuda_disponivel ? 'disponível' : 'indisponível'} (build ${esc(String(cuda.torch?.cuda_build ?? '—'))})</div>
    </div>`;

  // Recursos
  html += `
    <div class="req-block">
      <div class="req-block-title">Recursos</div>
      <div class="req-kv">
        RAM ${rec.ram_total_gb ?? '—'} GB ·
        Disco ${rec.disco_livre_gb ?? '—'} GB livre ·
        VRAM ${rec.vram_gb ?? '—'} GB
      </div>
    </div>`;

  // Pacotes
  const pacotes = Object.entries(d.pacotes || {});
  if (pacotes.length) {
    html += `
      <div class="req-block">
        <div class="req-block-title">Pacotes LLM</div>
        <div class="req-pkgs">${pacotes.map(([k, v]) => `
          <span class="req-pkg ${v ? '' : 'req-pkg--absent'}" title="${esc(k)}">
            ${esc(k)}: ${v ? esc(v) : 'ausente'}
          </span>`).join('')}
        </div>
      </div>`;
  }

  // Ferramentas
  const tools = Object.entries(d.ferramentas || {});
  if (tools.length) {
    html += `
      <div class="req-block">
        <div class="req-block-title">Ferramentas</div>
        <div class="req-pkgs">${tools.map(([k, v]) => `
          <span class="req-pkg ${v ? 'req-pkg--ok' : 'req-pkg--absent'}" title="${esc(k)}">
            ${esc(k)}: ${v ? 'sim' : 'não'}
          </span>`).join('')}
        </div>
      </div>`;
  }

  // Mínimos e aptidão
  const minRows = [
    ['Python', fmtVersion(mins.python), chk.python],
    ['RAM', mins.ram_gb, chk.ram],
    ['Disco', mins.disco_gb, chk.disco],
    ['VRAM', mins.vram_gb, chk.vram]
  ];
  html += `
    <div class="req-block">
      <div class="req-block-title">Mínimos &amp; Checagens</div>
      <div class="req-checks">
        ${minRows.map(([name, minVal, ok]) => `
          <div class="req-check">
            <span class="req-check-name">${name}</span>
            <span class="req-check-min">${minVal ?? '—'}</span>
            ${statusChip(Boolean(ok))}
          </div>`).join('')}
      </div>
      <div class="req-sub" style="margin-top:6px;">
        Apto: ${apto.llm_cpu ? 'LLM CPU' : ''}${apto.llm_cpu && apto.llm_gpu ? ' + ' : ''}${apto.llm_gpu ? 'LLM GPU' : ''}${!apto.llm_cpu && !apto.llm_gpu ? '—' : ''}
      </div>
    </div>`;

  box.innerHTML = html;
}

// ---------- /api/diretorios — estrutura de pastas e arquivos ----------
async function loadDiretorios() {
  const box = $id('dir-container');
  const caminho = $id('dir-caminho').value.trim();
  const profundidade = $id('dir-profundidade').value;
  box.innerHTML = '<div class="req-loading">Carregando /api/diretorios…</div>';
  try {
    const params = new URLSearchParams({ profundidade });
    if (caminho) params.set('caminho', caminho);
    const { json } = await fetchWithTimeout(`${ENDPOINTS.DIRETORIOS}?${params.toString()}`);
    renderDiretorios(json);
  } catch (err) {
    console.warn('[ServerPulse] Falha em /api/diretorios:', err.message);
    box.innerHTML = '<div class="req-loading req-err">Falha ao carregar diretórios.</div>';
  }
}

function renderDiretorios(d) {
  const box = $id('dir-container');
  if (!d) { box.innerHTML = '<div class="req-loading req-err">Sem dados de diretórios.</div>'; return; }

  const resumo = d.resumo || {};
  const total = [
    `Itens: ${resumo.itens ?? 0}`,
    `Pastas: ${resumo.diretorios ?? 0}`,
    `Arquivos: ${resumo.arquivos ?? 0}`,
    `Bytes: ${formatBytes(resumo.bytes)}`
  ].join(' · ');

  const trunc = resumo.truncado
    ? '<span class="req-sub" style="color:var(--amber);"> (truncado em 2000 itens)</span>'
    : '';

  box.innerHTML = `
    <div class="dir-meta">
      <div class="req-kv">${esc(d.raiz ?? '—')}</div>
      <div class="req-sub">profundidade ${esc(String(d.profundidade ?? '—'))}</div>
      <div class="req-sub">${total}${trunc}</div>
    </div>
    <div class="dir-tree">${renderDirItems(d.conteudo, 0)}</div>`;
}

function renderDirItems(items, depth) {
  if (!Array.isArray(items) || !items.length) {
    return '<div class="dir-empty">(vazio)</div>';
  }
  const pad = '&nbsp;'.repeat(depth * 2);
  return items.map(item => {
    const isDir = item.tipo === 'diretorio';
    const isLink = item.tipo === 'link';
    const cls = isDir ? 'dir-item--dir' : isLink ? 'dir-item--link' : 'dir-item--file';
    const icon = isDir ? '▸' : isLink ? '↗' : '·';
    const size = item.tamanho_bytes != null ? ` <span class="dir-size">${formatBytes(item.tamanho_bytes)}</span>` : '';
    const kids = (isDir && Array.isArray(item.conteudo) && item.conteudo.length)
      ? renderDirItems(item.conteudo, depth + 1)
      : '';
    return `
      <div class="dir-row">
        <span class="dir-pad">${pad}</span>
        <span class="${cls}" title="${esc(item.caminho ?? item.nome)}">${icon} ${esc(item.nome)}${size}</span>
      </div>${kids}`;
  }).join('');
}

/* -------------------------------------------------------------------------
   11. Controles & Inicialização
   ------------------------------------------------------------------------- */
function startTimer() {
  if (appState.timerId) clearInterval(appState.timerId);
  if (appState.pollMs > 0 && !appState.streamActive) {
    appState.timerId = setInterval(pollTick, appState.pollMs);
  }
}

function changePollInterval(val) {
  appState.pollMs = Number(val);
  $id('kpi-poll-lbl').textContent = appState.pollMs > 0 ? `${appState.pollMs / 1000}s` : 'Pausado';
  startTimer();
  if (appState.pollMs > 0) pollTick();
}

function manualTick() {
  pollTick();
  showToast('Telemetria sincronizada');
}

function toggleDrawer() {
  $id('config-drawer').classList.toggle('open');
}

function applyConfig() {
  let u = $id('cfg-url').value.trim().replace(/\/+$/, '');
  const t = $id('cfg-token').value.trim();
  // Garante protocolo http(s) e, se vazio, volta ao default da constante.
  if (!/^https?:\/\//i.test(u)) u = API_URL;
  appState.url = u || API_URL;
  appState.token = t || TOKEN;
  connectLive();
}

// Presets rápidos: URL dentro do Colab (127.0.0.1) ou túnel externo.
function setApiPreset(kind) {
  appState.url = kind === 'local' ? API_LOCAL_COLAB : API_URL;
  $id('cfg-url').value = appState.url;
  showToast(kind === 'local' ? 'API local do Colab selecionada' : 'URL externa do túnel selecionada');
}

// Troca a aba/página ativa (tab view) e sincroniza a URL via hash.
const PAGES = ['overview', 'realtime', 'ambiente', 'arquivos'];

function switchPage(page) {
  if (!PAGES.includes(page)) return;

  // Alterna o botão ativo
  document.querySelectorAll('.page-tab').forEach(b =>
    b.classList.toggle('active', b.dataset.page === page));

  // Alterna a seção visível
  document.querySelectorAll('.tab-panel').forEach(p =>
    p.classList.toggle('active', p.id === `page-${page}`));

  appState.activePage = page;

  // Repinta elementos cuja renderização depende de estarem visíveis no DOM.
  if (page === 'realtime') { renderMainChart(); renderLogViews(); }

  // URL amigável (#overview, #realtime, ...) para compartilhar/recarregar.
  try { history.replaceState(null, '', `#${page}`); } catch { /* noop */ }
}

/* -------------------------------------------------------------------------
   12. Boot
   ------------------------------------------------------------------------- */
window.addEventListener('DOMContentLoaded', () => {
  // Sincroniza o drawer de configuração com as constantes da API.
  $id('cfg-url').value = appState.url;
  $id('cfg-token').value = appState.token;
  console.info(`[ServerPulse] API: ${appState.url} | endpoints: ${JSON.stringify(ENDPOINTS)}`);

  renderInfo(INITIAL_INFO);
  INITIAL_SAMPLES.forEach(s => ingestSample(s, 22));

  // Abre a aba indicada pelo hash, se válido (padrão: overview).
  const hashPage = (location.hash || '').replace('#', '');
  if (PAGES.includes(hashPage)) switchPage(hashPage);

  connectLive();
  startTimer();
});
