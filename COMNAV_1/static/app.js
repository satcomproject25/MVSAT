/* COMNAV — Marine Dashboard Web Frontend (HiDPI Canvas, Dynamic Real-Time MIN & MAX Peak Badges, Live Streaming, Real-time Logging & Interactive Plotting) */

// HD Marine Color Palette
const COLORS = {
  bg: '#eef4f8',
  card: '#ffffff',
  cardHdr: '#0f172a',
  border: '#cbd5e1',
  accent: '#0284c7',
  accentBright: '#00d4ff',
  green: '#10b981',
  amber: '#f59e0b',
  red: '#ef4444',
  text: '#0f172a',
  textDim: '#475569',
  textLbl: '#64748b',
  compassRing: '#94a3b8',
  compassTick: '#334155',
};

// Global State
let currentDataset = null;
let playbackIndex = 0;
let isPlaying = false;
let playbackSpeed = 1;
let playbackInterval = null;
let hoverHdgX = null;

// Live Stream State
let isLiveStreaming = false;
let liveEventSource = null;
let liveDataset = {
  filename: 'LIVE STREAM',
  total_lines: 0,
  hdt_count: 0,
  hdt_times: [],
  hdt_headings: [],
  unwrapped: [],
  first_hdg: null,
  min_hdg: null,
  max_hdg: null,
  min_idx: -1,
  max_idx: -1,
  variation: 0.0,
  records: [],
};

// Zoom & Pan State
let zoomScale = 1.0;
let panOffsetRatio = 0.0;
let isDraggingChart = false;
let dragStartX = 0;
let dragStartPan = 0.0;

// DOM Elements
const logSelect = document.getElementById('logSelect');
const scrubber = document.getElementById('scrubber');
const btnPlay = document.getElementById('btnPlay');
const btnPause = document.getElementById('btnPause');
const btnStop = document.getElementById('btnStop');
const speedBtns = document.querySelectorAll('.btn-spd');

const btnZoomIn = document.getElementById('btnZoomIn');
const btnZoomOut = document.getElementById('btnZoomOut');
const btnZoomReset = document.getElementById('btnZoomReset');

// Live Controls DOM
const liveStatusPill = document.getElementById('liveStatusPill');
const liveStatusText = document.getElementById('liveStatusText');
const btnOpenLiveModal = document.getElementById('btnOpenLiveModal');
const btnStopLiveStream = document.getElementById('btnStopLiveStream');
const liveModal = document.getElementById('liveModal');
const btnCloseLiveModal = document.getElementById('btnCloseLiveModal');
const btnCancelLive = document.getElementById('btnCancelLive');
const btnStartLiveSubmit = document.getElementById('btnStartLiveSubmit');

const modeSerial = document.getElementById('modeSerial');
const modeUdp = document.getElementById('modeUdp');
const groupSerialPort = document.getElementById('groupSerialPort');
const groupBaudRate = document.getElementById('groupBaudRate');
const groupUdpPort = document.getElementById('groupUdpPort');
const selectSerialPort = document.getElementById('selectSerialPort');
const selectBaudRate = document.getElementById('selectBaudRate');
const inputUdpPort = document.getElementById('inputUdpPort');
const chkRecord = document.getElementById('chkRecord');
const inputLogFilename = document.getElementById('inputLogFilename');

// Value Labels
const valLat = document.getElementById('valLat');
const valLon = document.getElementById('valLon');
const valAlt = document.getElementById('valAlt');
const valCogT = document.getElementById('valCogT');
const valCogM = document.getElementById('valCogM');
const valSogKn = document.getElementById('valSogKn');
const valFix = document.getElementById('valFix');
const valSats = document.getElementById('valSats');
const valHdgT = document.getElementById('valHdgT');
const valPitch = document.getElementById('valPitch');
const valRoll = document.getElementById('valRoll');
const valRot = document.getElementById('valRot');
const valHeave = document.getElementById('valHeave');
const valUtc = document.getElementById('valUtc');
const valDate = document.getElementById('valDate');
const valProgress = document.getElementById('valProgress');

const statMin = document.getElementById('statMin');
const statMax = document.getElementById('statMax');
const statVar = document.getElementById('statVar');
const rawText = document.getElementById('rawText');

// Canvases
const compassCanvas = document.getElementById('compassCanvas');
const chartCanvas = document.getElementById('chartCanvas');

// Initialize Canvas Dimensions
function updateCanvasDimensions() {
  const dpr = window.devicePixelRatio || 1;

  // Compass Canvas (Fixed 220x220)
  compassCanvas.width = Math.floor(220 * dpr);
  compassCanvas.height = Math.floor(220 * dpr);
  compassCanvas.style.width = '220px';
  compassCanvas.style.height = '220px';
  const cCtx = compassCanvas.getContext('2d');
  cCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

  // Chart Canvas (Responsive Parent Width)
  const parentW = chartCanvas.parentElement ? chartCanvas.parentElement.clientWidth : 900;
  const W = Math.max(400, parentW);
  const H = 250;

  chartCanvas.width = Math.floor(W * dpr);
  chartCanvas.height = Math.floor(H * dpr);
  chartCanvas.style.width = W + 'px';
  chartCanvas.style.height = H + 'px';
  const chartCtx = chartCanvas.getContext('2d');
  chartCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

  drawCompass(0.0);
  drawChart();
}

window.addEventListener('resize', updateCanvasDimensions);

// Compass Render Function
function drawCompass(heading) {
  const ctx = compassCanvas.getContext('2d');
  const cx = 110, cy = 110, r = 90;

  ctx.clearRect(0, 0, 220, 220);

  // Outer Ring
  ctx.beginPath();
  ctx.arc(cx, cy, r + 4, 0, Math.PI * 2);
  ctx.strokeStyle = '#cbd5e1';
  ctx.lineWidth = 1;
  ctx.stroke();

  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.strokeStyle = COLORS.compassTick;
  ctx.lineWidth = 2.5;
  ctx.stroke();

  // Ticks & Labels
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate((-heading * Math.PI) / 180);

  for (let deg = 0; deg < 360; deg += 5) {
    const rad = (deg * Math.PI) / 180;
    const cos = Math.cos(rad - Math.PI / 2);
    const sin = Math.sin(rad - Math.PI / 2);

    if (deg % 30 === 0) {
      ctx.beginPath();
      ctx.moveTo(r * cos, r * sin);
      ctx.lineTo((r - 14) * cos, (r - 14) * sin);
      ctx.strokeStyle = COLORS.compassTick;
      ctx.lineWidth = 2.5;
      ctx.stroke();

      const lr = r - 26;
      const lx = lr * cos;
      const ly = lr * sin;
      ctx.font = 'bold 12px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';

      const cardinals = { 0: 'N', 90: 'E', 180: 'S', 270: 'W' };
      if (cardinals[deg]) {
        ctx.fillStyle = deg === 0 ? COLORS.red : COLORS.text;
        ctx.fillText(cardinals[deg], lx, ly);
      } else {
        ctx.font = '10px Consolas, monospace';
        ctx.fillStyle = COLORS.textLbl;
        ctx.fillText(deg.toString(), lx, ly);
      }
    } else if (deg % 10 === 0) {
      ctx.beginPath();
      ctx.moveTo(r * cos, r * sin);
      ctx.lineTo((r - 10) * cos, (r - 10) * sin);
      ctx.strokeStyle = '#94a3b8';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }
  }

  ctx.restore();

  // Lubber Line (Top Fixed Red Triangle)
  ctx.beginPath();
  ctx.moveTo(cx, cy - r - 2);
  ctx.lineTo(cx - 7, cy - r - 15);
  ctx.lineTo(cx + 7, cy - r - 15);
  ctx.closePath();
  ctx.fillStyle = COLORS.red;
  ctx.fill();

  // Center Dot
  ctx.beginPath();
  ctx.arc(cx, cy, 4, 0, Math.PI * 2);
  ctx.fillStyle = COLORS.accent;
  ctx.fill();
}

// Rounded Rectangle Helper
function drawRoundedRect(ctx, x, y, width, height, radius, fill) {
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + width - radius, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + radius);
  ctx.lineTo(x + width, y + height - radius);
  ctx.quadraticCurveTo(x + width, y + height, x + width - radius, y + height);
  ctx.lineTo(x + radius, y + height);
  ctx.quadraticCurveTo(x, y + height, x, y + height - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
}

// Downsampling Algorithm
function downsampleMinMax(times, values, maxPx) {
  const n = values.length;
  if (n <= maxPx || maxPx < 4) {
    return Array.from({ length: n }, (_, i) => i);
  }
  const bucketSize = n / maxPx;
  const outIndices = [];

  for (let i = 0; i < n; i += bucketSize) {
    const start = Math.floor(i);
    const end = Math.min(Math.floor(i + bucketSize), n);
    if (start >= end) continue;

    let minI = start;
    let maxI = start;
    let minV = values[start];
    let maxV = values[start];

    for (let j = start + 1; j < end; j++) {
      const v = values[j];
      if (v < minV) { minV = v; minI = j; }
      if (v > maxV) { maxV = v; maxI = j; }
    }

    if (minI === maxI) {
      outIndices.push(minI);
    } else {
      if (minI < maxI) {
        outIndices.push(minI, maxI);
      } else {
        outIndices.push(maxI, minI);
      }
    }
  }
  return outIndices;
}

// True Heading Canvas Chart Rendering with Dynamic MIN/MAX Peak Badges
function drawChart() {
  const ds = isLiveStreaming ? liveDataset : currentDataset;
  if (!ds) return;

  const ctx = chartCanvas.getContext('2d');
  const W = chartCanvas.parentElement ? chartCanvas.parentElement.clientWidth : 900;
  const H = 250;
  const margin = { top: 25, bottom: 35, left: 65, right: 35 };
  const pw = W - margin.left - margin.right;
  const ph = H - margin.top - margin.bottom;

  ctx.clearRect(0, 0, W, H);

  // Background Grid Card
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, W, H);

  const times = ds.hdt_times || [];
  const headings = ds.hdt_headings || [];
  const unwrapped = ds.unwrapped || headings;

  if (times.length < 2) {
    ctx.fillStyle = '#0284c7';
    ctx.font = 'bold 13px Inter, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(isLiveStreaming ? '📡 Receiving live NMEA heading data…' : 'Waiting for heading data…', W / 2, H / 2);
    return;
  }

  const rawMinT = times[0];
  const rawMaxT = times[times.length - 1];
  const fullSpan = Math.max(1.0, rawMaxT - rawMinT);

  const visibleSpan = fullSpan / zoomScale;
  const viewMinT = rawMinT + panOffsetRatio * (fullSpan - visibleSpan);
  const viewMaxT = viewMinT + visibleSpan;

  function tToPx(t) {
    return margin.left + ((t - viewMinT) / visibleSpan) * pw;
  }

  // Find min/max in view
  let yMin = Infinity;
  let yMax = -Infinity;
  for (let i = 0; i < unwrapped.length; i++) {
    if (times[i] >= viewMinT && times[i] <= viewMaxT) {
      const v = unwrapped[i];
      if (v < yMin) yMin = v;
      if (v > yMax) yMax = v;
    }
  }
  if (yMin === Infinity) {
    yMin = ds.min_hdg !== null ? ds.min_hdg : 0;
    yMax = ds.max_hdg !== null ? ds.max_hdg : 360;
  }
  yMin -= 1.5;
  yMax += 1.5;

  let ySpan = yMax - yMin;
  if (ySpan < 5) {
    const mid = (yMax + yMin) / 2;
    yMin = mid - 2.5; yMax = mid + 2.5; ySpan = 5;
  }

  function yToPy(v) {
    return margin.top + ph - ((v - yMin) / ySpan) * ph;
  }

  // Horizontal Grid Lines & Y Labels
  let yStep = ySpan <= 5 ? 1 : ySpan <= 15 ? 2 : ySpan <= 50 ? 5 : 30;
  let g = Math.floor(yMin / yStep) * yStep;
  ctx.font = 'bold 11px Consolas, monospace';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';

  while (g <= yMax + yStep) {
    if (g >= yMin && g <= yMax) {
      const py = yToPy(g);
      ctx.beginPath();
      ctx.setLineDash([3, 3]);
      ctx.moveTo(margin.left, py);
      ctx.lineTo(W - margin.right, py);
      ctx.strokeStyle = '#e2e8f0';
      ctx.lineWidth = 1;
      ctx.stroke();

      const normDeg = ((g % 360) + 360) % 360;
      ctx.fillStyle = '#64748b';
      ctx.fillText(`${normDeg.toFixed(0)}°`, margin.left - 10, py);
    }
    g += yStep;
  }

  // Vertical Grid & Dynamic UTC Time Labels
  let xStep = visibleSpan <= 60 ? 10 : visibleSpan <= 300 ? 30 : visibleSpan <= 1800 ? 120 : visibleSpan <= 7200 ? 600 : 3600;
  let gt = Math.floor(viewMinT / xStep + 1) * xStep;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';

  while (gt <= viewMaxT) {
    const px = tToPx(gt);
    ctx.beginPath();
    ctx.setLineDash([2, 4]);
    ctx.moveTo(px, margin.top);
    ctx.lineTo(px, H - margin.bottom);
    ctx.strokeStyle = '#e2e8f0';
    ctx.lineWidth = 1;
    ctx.stroke();

    const sec = gt % 86400;
    const hh = String(Math.floor(sec / 3600)).padStart(2, '0');
    const mm = String(Math.floor((sec % 3600) / 60)).padStart(2, '0');
    const ss = String(Math.floor(sec % 60)).padStart(2, '0');
    const labelStr = visibleSpan <= 300 ? `${hh}:${mm}:${ss}` : `${hh}:${mm}`;

    ctx.fillStyle = '#0284c7';
    ctx.font = 'bold 11px Inter, sans-serif';
    ctx.fillText(labelStr, px, H - margin.bottom + 10);

    gt += xStep;
  }

  ctx.setLineDash([]);

  // Resolve Exact MIN and MAX Indices
  let minIdx = (ds.min_idx !== undefined && ds.min_idx >= 0) ? ds.min_idx : -1;
  let maxIdx = (ds.max_idx !== undefined && ds.max_idx >= 0) ? ds.max_idx : -1;

  if (minIdx < 0 || minIdx >= headings.length) {
    minIdx = headings.findIndex(h => ds.min_hdg !== null && Math.abs(Math.round(h * 10) / 10 - Math.round(ds.min_hdg * 10) / 10) < 0.05);
    if (minIdx < 0 && headings.length > 0) minIdx = 0;
  }
  if (maxIdx < 0 || maxIdx >= headings.length) {
    maxIdx = headings.findIndex(h => ds.max_hdg !== null && Math.abs(Math.round(h * 10) / 10 - Math.round(ds.max_hdg * 10) / 10) < 0.05);
    if (maxIdx < 0 && headings.length > 0) maxIdx = 0;
  }

  // Draw Horizontal MIN & MAX Guidelines
  if (ds.min_hdg !== null && ds.max_hdg !== null && minIdx >= 0 && maxIdx >= 0 && minIdx < unwrapped.length && maxIdx < unwrapped.length) {
    const minPy = yToPy(unwrapped[minIdx]);
    const maxPy = yToPy(unwrapped[maxIdx]);

    // MIN Guideline (Green)
    if (minPy >= margin.top && minPy <= H - margin.bottom) {
      ctx.beginPath();
      ctx.setLineDash([4, 4]);
      ctx.moveTo(margin.left, minPy);
      ctx.lineTo(W - margin.right, minPy);
      ctx.strokeStyle = 'rgba(16, 185, 129, 0.7)';
      ctx.lineWidth = 1.5;
      ctx.stroke();

      ctx.fillStyle = '#10b981';
      ctx.font = 'bold 11px Consolas, monospace';
      ctx.textAlign = 'right';
      ctx.fillText(`MIN ${ds.min_hdg.toFixed(1)}°`, W - margin.right - 6, minPy - 4);
    }

    // MAX Guideline (Amber)
    if (maxPy >= margin.top && maxPy <= H - margin.bottom) {
      ctx.beginPath();
      ctx.setLineDash([4, 4]);
      ctx.moveTo(margin.left, maxPy);
      ctx.lineTo(W - margin.right, maxPy);
      ctx.strokeStyle = 'rgba(245, 158, 11, 0.7)';
      ctx.lineWidth = 1.5;
      ctx.stroke();

      ctx.fillStyle = '#f59e0b';
      ctx.font = 'bold 11px Consolas, monospace';
      ctx.textAlign = 'right';
      ctx.fillText(`MAX ${ds.max_hdg.toFixed(1)}°`, W - margin.right - 6, maxPy - 4);
    }

    ctx.setLineDash([]);
  }

  // Plot Axes
  ctx.beginPath();
  ctx.moveTo(margin.left, margin.top);
  ctx.lineTo(margin.left, H - margin.bottom);
  ctx.lineTo(W - margin.right, H - margin.bottom);
  ctx.strokeStyle = '#94a3b8';
  ctx.lineWidth = 2;
  ctx.stroke();

  // Clip to inner graph area
  ctx.save();
  ctx.beginPath();
  ctx.rect(margin.left, margin.top, pw, ph);
  ctx.clip();

  // Downsample & Guarantee MIN/MAX Peaks Are Included
  const baseIndices = downsampleMinMax(times, unwrapped, pw * 2);
  const drawIndices = [...baseIndices];
  if (minIdx >= 0 && !drawIndices.includes(minIdx)) drawIndices.push(minIdx);
  if (maxIdx >= 0 && !drawIndices.includes(maxIdx)) drawIndices.push(maxIdx);
  drawIndices.sort((a, b) => a - b);

  // Soft Area Under Curve
  const grad = ctx.createLinearGradient(0, margin.top, 0, H - margin.bottom);
  grad.addColorStop(0, 'rgba(2, 132, 199, 0.20)');
  grad.addColorStop(1, 'rgba(2, 132, 199, 0.00)');

  let firstPx = margin.left;
  let lastPx = W - margin.right;

  ctx.beginPath();
  let started = false;
  for (let k = 0; k < drawIndices.length; k++) {
    const i = drawIndices[k];
    if (times[i] >= viewMinT - 100 && times[i] <= viewMaxT + 100) {
      const px = tToPx(times[i]);
      const py = yToPy(unwrapped[i]);
      if (!started) {
        firstPx = px;
        ctx.moveTo(px, py);
        started = true;
      } else {
        ctx.lineTo(px, py);
      }
      lastPx = px;
    }
  }
  if (started) {
    ctx.lineTo(lastPx, H - margin.bottom);
    ctx.lineTo(firstPx, H - margin.bottom);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();
  }

  // Trajectory Line
  ctx.beginPath();
  started = false;
  for (let k = 0; k < drawIndices.length; k++) {
    const i = drawIndices[k];
    if (times[i] >= viewMinT - 100 && times[i] <= viewMaxT + 100) {
      const px = tToPx(times[i]);
      const py = yToPy(unwrapped[i]);
      if (!started) {
        ctx.moveTo(px, py);
        started = true;
      } else {
        ctx.lineTo(px, py);
      }
    }
  }
  ctx.strokeStyle = '#0284c7';
  ctx.lineWidth = 2.5;
  ctx.stroke();

  // Draw Clamped Callout Pin Badges on MIN & MAX Peaks (Dynamic & Clamped!)
  if (ds.min_hdg !== null && ds.max_hdg !== null && minIdx >= 0 && maxIdx >= 0 && minIdx < times.length && maxIdx < times.length) {
    // MIN Pin (Green)
    if (times[minIdx] >= viewMinT && times[minIdx] <= viewMaxT) {
      const minPx = tToPx(times[minIdx]);
      const minPy = yToPy(unwrapped[minIdx]);

      ctx.beginPath();
      ctx.arc(minPx, minPy, 6, 0, Math.PI * 2);
      ctx.fillStyle = '#10b981';
      ctx.fill();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 2;
      ctx.stroke();

      const boxW = 84;
      const boxH = 22;
      let boxX = minPx - boxW / 2;
      boxX = Math.max(margin.left + 2, Math.min(W - margin.right - boxW - 2, boxX));
      const boxY = minPy - 28;

      drawRoundedRect(ctx, boxX, boxY, boxW, boxH, 4, '#10b981');

      ctx.beginPath();
      ctx.moveTo(minPx - 5, boxY + boxH);
      ctx.lineTo(minPx + 5, boxY + boxH);
      ctx.lineTo(minPx, minPy - 5);
      ctx.closePath();
      ctx.fillStyle = '#10b981';
      ctx.fill();

      ctx.fillStyle = '#ffffff';
      ctx.font = 'bold 11px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(`MIN ${ds.min_hdg.toFixed(1)}°`, boxX + boxW / 2, boxY + boxH / 2 + 1);
    }

    // MAX Pin (Amber)
    if (times[maxIdx] >= viewMinT && times[maxIdx] <= viewMaxT) {
      const maxPx = tToPx(times[maxIdx]);
      const maxPy = yToPy(unwrapped[maxIdx]);

      ctx.beginPath();
      ctx.arc(maxPx, maxPy, 6, 0, Math.PI * 2);
      ctx.fillStyle = '#f59e0b';
      ctx.fill();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 2;
      ctx.stroke();

      const boxW = 84;
      const boxH = 22;
      let boxX = maxPx - boxW / 2;
      boxX = Math.max(margin.left + 2, Math.min(W - margin.right - boxW - 2, boxX));
      const boxY = maxPy + 8;

      drawRoundedRect(ctx, boxX, boxY, boxW, boxH, 4, '#f59e0b');

      ctx.beginPath();
      ctx.moveTo(maxPx - 5, boxY);
      ctx.lineTo(maxPx + 5, boxY);
      ctx.lineTo(maxPx, maxPy + 5);
      ctx.closePath();
      ctx.fillStyle = '#f59e0b';
      ctx.fill();

      ctx.fillStyle = '#0f172a';
      ctx.font = 'bold 11px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(`MAX ${ds.max_hdg.toFixed(1)}°`, boxX + boxW / 2, boxY + boxH / 2 + 1);
    }
  }

  // Active Position Indicator (Vertical Green Dotted Line from Top to Bottom)
  if (times.length > 0) {
    let curTime = times[times.length - 1];
    if (!isLiveStreaming && currentDataset && currentDataset.records && currentDataset.records[playbackIndex]) {
      curTime = currentDataset.records[playbackIndex].data._utc_sec || curTime;
    }

    const curPx = tToPx(curTime);
    if (curPx >= margin.left && curPx <= W - margin.right) {
      ctx.beginPath();
      ctx.setLineDash([3, 3]);
      ctx.moveTo(curPx, margin.top);
      ctx.lineTo(curPx, H - margin.bottom);
      ctx.strokeStyle = isLiveStreaming ? '#ef4444' : '#10b981';
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  ctx.restore(); // Restore clipping

  // Hover crosshairs
  if (hoverHdgX !== null && hoverHdgX >= margin.left && hoverHdgX <= W - margin.right) {
    const targetT = viewMinT + ((hoverHdgX - margin.left) / pw) * visibleSpan;
    let bestIdx = 0;
    let minDiff = Infinity;
    for (let i = 0; i < times.length; i++) {
      const diff = Math.abs(times[i] - targetT);
      if (diff < minDiff) {
        minDiff = diff;
        bestIdx = i;
      }
    }

    const hovT = times[bestIdx];
    const hovHdg = headings[bestIdx];
    const hovPx = tToPx(hovT);
    const hovPy = yToPy(unwrapped[bestIdx]);

    if (hovPx >= margin.left && hovPx <= W - margin.right) {
      ctx.beginPath();
      ctx.setLineDash([4, 3]);
      ctx.moveTo(hovPx, margin.top);
      ctx.lineTo(hovPx, H - margin.bottom);
      ctx.strokeStyle = '#f59e0b';
      ctx.lineWidth = 1.5;
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(margin.left, hovPy);
      ctx.lineTo(W - margin.right, hovPy);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.beginPath();
      ctx.arc(hovPx, hovPy, 5, 0, Math.PI * 2);
      ctx.fillStyle = '#f59e0b';
      ctx.fill();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 2;
      ctx.stroke();

      const sec = hovT % 86400;
      const hh = String(Math.floor(sec / 3600)).padStart(2, '0');
      const mm = String(Math.floor((sec % 3600) / 60)).padStart(2, '0');
      const ss = String(Math.floor(sec % 60)).padStart(2, '0');

      let bx = hovPx + 12;
      let by = hovPy - 35;
      if (bx + 130 > W - margin.right) bx = hovPx - 140;
      if (by < margin.top) by = hovPy + 12;

      ctx.fillStyle = '#0f172a';
      ctx.strokeStyle = '#f59e0b';
      ctx.lineWidth = 1.5;
      ctx.fillRect(bx, by, 125, 38);
      ctx.strokeRect(bx, by, 125, 38);

      ctx.font = 'bold 10px Consolas, monospace';
      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'left';
      ctx.fillText(`UTC: ${hh}:${mm}:${ss}`, bx + 8, by + 14);
      ctx.fillStyle = '#fbbf24';
      ctx.fillText(`HDG: ${hovHdg.toFixed(1)}°`, bx + 8, by + 28);
    }
  }
}

// Chart Mouse Listeners
chartCanvas.addEventListener('mousemove', (e) => {
  const rect = chartCanvas.getBoundingClientRect();
  hoverHdgX = e.clientX - rect.left;

  if (isDraggingChart) {
    const deltaX = e.clientX - dragStartX;
    const margin = { left: 65, right: 35 };
    const pw = rect.width - margin.left - margin.right;
    const deltaRatio = -(deltaX / pw) / zoomScale;
    panOffsetRatio = Math.max(0, Math.min(1.0 - 1.0 / zoomScale, dragStartPan + deltaRatio));
  }
  drawChart();
});

chartCanvas.addEventListener('mouseleave', () => {
  hoverHdgX = null;
  isDraggingChart = false;
  drawChart();
});

chartCanvas.addEventListener('wheel', (e) => {
  e.preventDefault();
  if (e.deltaY < 0) {
    zoomScale = Math.min(50.0, zoomScale * 1.3);
  } else {
    zoomScale = Math.max(1.0, zoomScale / 1.3);
  }
  if (zoomScale === 1.0) panOffsetRatio = 0.0;
  drawChart();
});

chartCanvas.addEventListener('mousedown', (e) => {
  if (zoomScale > 1.0) {
    isDraggingChart = true;
    dragStartX = e.clientX;
    dragStartPan = panOffsetRatio;
  }
});

window.addEventListener('mouseup', () => {
  isDraggingChart = false;
});

btnZoomIn.addEventListener('click', () => {
  zoomScale = Math.min(50.0, zoomScale * 1.5);
  drawChart();
});

btnZoomOut.addEventListener('click', () => {
  zoomScale = Math.max(1.0, zoomScale / 1.5);
  if (zoomScale === 1.0) panOffsetRatio = 0.0;
  drawChart();
});

btnZoomReset.addEventListener('click', () => {
  zoomScale = 1.0;
  panOffsetRatio = 0.0;
  drawChart();
});

// Load Dataset from Log File
async function loadLogFile(filename) {
  stopPlaybackLoop();

  const res = await fetch(`/api/dataset?file=${filename}&t=${Date.now()}`);
  currentDataset = await res.json();

  if (currentDataset && currentDataset.hdt_headings && currentDataset.hdt_headings.length > 0) {
    const headings = currentDataset.hdt_headings;
    let startHdg = headings[0];
    for (let i = 0; i < headings.length; i++) {
      if (headings[i] > 0.0) {
        startHdg = headings[i];
        break;
      }
    }

    const unw = [];
    for (let i = 0; i < headings.length; i++) {
      if (i === 0) {
        unw.push(headings[0] > 0.0 ? headings[0] : startHdg);
      } else {
        const prev = unw[i - 1];
        let diff = headings[i] - (prev % 360);
        if (diff > 180) diff -= 360;
        else if (diff < -180) diff += 360;
        unw.push(prev + diff);
      }
    }
    currentDataset.unwrapped = unw;
  }

  playbackIndex = 0;
  zoomScale = 1.0;
  panOffsetRatio = 0.0;

  scrubber.min = 1;
  scrubber.max = currentDataset.total_lines || 100;
  scrubber.value = 1;

  if (currentDataset.min_hdg !== null) {
    statMin.textContent = `MIN: ${currentDataset.min_hdg.toFixed(1)}°`;
    statMax.textContent = `MAX: ${currentDataset.max_hdg.toFixed(1)}°`;
    statVar.textContent = `VARIATION: ${currentDataset.variation.toFixed(1)}°`;
  }

  valProgress.textContent = `Lines: ${currentDataset.total_lines.toLocaleString()} / ${currentDataset.total_lines.toLocaleString()}`;
  updateCanvasDimensions();
  if (currentDataset.records && currentDataset.records.length > 0) {
    renderRecord(currentDataset.records[0]);
  }
}

function renderRecord(rec) {
  if (!rec) return;
  const data = rec.data || {};
  rawText.textContent = rec.raw || '';

  if (rec.type === 'GGA') {
    if (data.lat_formatted) valLat.textContent = data.lat_formatted;
    if (data.lon_formatted) valLon.textContent = data.lon_formatted;
    if (data.altitude !== undefined) valAlt.textContent = `${Number(data.altitude).toFixed(1)} m`;
    if (data.fix_quality !== undefined) {
      const fixMap = { 0: 'No Fix', 1: 'GPS', 2: 'DGPS', 4: 'RTK Fixed', 5: 'RTK Float' };
      valFix.textContent = fixMap[data.fix_quality] || `Type ${data.fix_quality}`;
    }
    if (data.num_satellites !== undefined) valSats.textContent = data.num_satellites;
  } else if (rec.type === 'HDT' || rec.type === 'THS') {
    const h = (data.heading !== null && data.heading !== undefined && !isNaN(data.heading)) ? Number(data.heading) : 0.0;
    valHdgT.textContent = `${h.toFixed(1)}°`;
    drawCompass(h);
  } else if (rec.type === 'VTG') {
    if (data.cog_true !== undefined) valCogT.textContent = `${Number(data.cog_true).toFixed(1)}°`;
    if (data.cog_mag !== undefined) valCogM.textContent = `${Number(data.cog_mag).toFixed(1)}°`;
    if (data.sog_knots !== undefined) valSogKn.textContent = `${Number(data.sog_knots).toFixed(1)} kn`;
  } else if (rec.type === 'HPR') {
    if (data.pitch !== undefined) valPitch.textContent = `${data.pitch >= 0 ? '+' : ''}${Number(data.pitch).toFixed(1)}°`;
    if (data.roll !== undefined) valRoll.textContent = `${data.roll >= 0 ? '+' : ''}${Number(data.roll).toFixed(1)}°`;
    if (data.heading !== undefined && data.heading !== null) {
      const h = Number(data.heading);
      valHdgT.textContent = `${h.toFixed(1)}°`;
      drawCompass(h);
    }
  } else if (rec.type === 'ROT') {
    if (data.rate !== undefined) valRot.textContent = `${data.rate > 0 ? '+' : ''}${Number(data.rate).toFixed(1)}°/m`;
  } else if (rec.type === 'HEV') {
    if (data.heave !== undefined) valHeave.textContent = `${Number(data.heave).toFixed(2)} m`;
  } else if (rec.type === 'ZDA') {
    if (data.utc_time) valUtc.textContent = `${String(data.utc_time).slice(0, 2)}:${String(data.utc_time).slice(2, 4)}:${parseFloat(String(data.utc_time).slice(4)).toFixed(2)}`;
    if (data.year) valDate.textContent = `${String(data.day).padStart(2, '0')}-${String(data.month).padStart(2, '0')}-${data.year}`;
  }
}

// Playback Engine
function stopPlaybackLoop() {
  isPlaying = false;
  if (playbackInterval) {
    clearInterval(playbackInterval);
    playbackInterval = null;
  }
  btnPlay.classList.remove('active');
  btnPause.classList.remove('active');
}

function startPlaybackLoop() {
  if (isLiveStreaming) return;
  if (!currentDataset || !currentDataset.records || currentDataset.records.length === 0) return;
  stopPlaybackLoop();

  if (playbackIndex >= currentDataset.records.length - 1) {
    playbackIndex = 0;
  }
  
  isPlaying = true;
  btnPlay.classList.add('active');
  btnPause.classList.remove('active');

  playbackInterval = setInterval(() => {
    if (!isPlaying) return;
    const step = Math.max(1, Math.round(playbackSpeed));
    playbackIndex += step;

    if (playbackIndex >= currentDataset.records.length - 1) {
      playbackIndex = currentDataset.records.length - 1;
      const rec = currentDataset.records[playbackIndex];
      scrubber.value = currentDataset.total_lines;
      renderRecord(rec);
      drawChart();
      stopPlaybackLoop();
      valProgress.textContent = `Lines: ${currentDataset.total_lines.toLocaleString()} / ${currentDataset.total_lines.toLocaleString()} (100% Complete)`;
      return;
    }

    const rec = currentDataset.records[playbackIndex];
    scrubber.value = rec.line;
    renderRecord(rec);
    drawChart();
    valProgress.textContent = `Lines: ${rec.line.toLocaleString()} / ${currentDataset.total_lines.toLocaleString()}`;
  }, 25);
}

btnPlay.addEventListener('click', startPlaybackLoop);
btnPause.addEventListener('click', () => {
  stopPlaybackLoop();
  btnPause.classList.add('active');
});
btnStop.addEventListener('click', () => {
  stopPlaybackLoop();
  playbackIndex = 0;
  scrubber.value = 1;
  if (currentDataset && currentDataset.records && currentDataset.records[0]) {
    renderRecord(currentDataset.records[0]);
    drawChart();
    valProgress.textContent = `Lines: 1 / ${currentDataset.total_lines.toLocaleString()}`;
  }
});

speedBtns.forEach((btn) => {
  btn.addEventListener('click', () => {
    speedBtns.forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    playbackSpeed = parseFloat(btn.dataset.spd);
  });
});

scrubber.addEventListener('input', () => {
  if (!currentDataset || !currentDataset.records) return;
  const targetLine = parseInt(scrubber.value);
  let bestIdx = 0;
  let minDiff = Infinity;
  for (let i = 0; i < currentDataset.records.length; i++) {
    const diff = Math.abs(currentDataset.records[i].line - targetLine);
    if (diff < minDiff) {
      minDiff = diff;
      bestIdx = i;
    }
  }
  playbackIndex = bestIdx;
  const rec = currentDataset.records[playbackIndex];
  renderRecord(rec);
  drawChart();
  valProgress.textContent = `Lines: ${targetLine.toLocaleString()} / ${currentDataset.total_lines.toLocaleString()}`;
});

logSelect.addEventListener('change', () => {
  if (isLiveStreaming) {
    stopLiveStream();
  }
  loadLogFile(logSelect.value);
});


// ===================================================================== #
//  LIVE STREAMING & LOGGING CLIENT ENGINE                              #
// ===================================================================== #

// Modal open / close handlers
btnOpenLiveModal.addEventListener('click', async () => {
  try {
    const res = await fetch('/api/ports');
    const ports = await res.json();
    if (ports && ports.length > 0) {
      selectSerialPort.innerHTML = ports.map(p => `<option value="${p.port}">${p.port} (${p.desc})</option>`).join('');
    } else {
      selectSerialPort.innerHTML = '<option value="COM1">COM1</option><option value="COM2">COM2</option><option value="COM3">COM3</option><option value="COM4">COM4</option>';
    }
  } catch (e) {
    selectSerialPort.innerHTML = '<option value="COM1">COM1</option><option value="COM3">COM3</option>';
  }
  liveModal.classList.add('open');
});

btnCloseLiveModal.addEventListener('click', () => liveModal.classList.remove('open'));
btnCancelLive.addEventListener('click', () => liveModal.classList.remove('open'));

modeSerial.addEventListener('change', () => {
  groupSerialPort.style.display = 'block';
  groupBaudRate.style.display = 'block';
  groupUdpPort.style.display = 'none';
});

modeUdp.addEventListener('change', () => {
  groupSerialPort.style.display = 'none';
  groupBaudRate.style.display = 'none';
  groupUdpPort.style.display = 'block';
});

btnStartLiveSubmit.addEventListener('click', async () => {
  const mode = modeSerial.checked ? 'serial' : 'udp';
  const port = selectSerialPort.value;
  const baud = parseInt(selectBaudRate.value);
  const udp_port = parseInt(inputUdpPort.value);
  const record = chkRecord.checked;
  const log_filename = inputLogFilename.value.trim();

  liveModal.classList.remove('open');
  await startLiveStream({ mode, port, baud, udp_port, record, log_filename });
});

btnStopLiveStream.addEventListener('click', stopLiveStream);

async function startLiveStream(config) {
  stopPlaybackLoop();

  // Reset Live Dataset
  liveDataset = {
    filename: 'LIVE STREAM',
    total_lines: 0,
    hdt_count: 0,
    hdt_times: [],
    hdt_headings: [],
    unwrapped: [],
    first_hdg: null,
    min_hdg: null,
    max_hdg: null,
    min_idx: -1,
    max_idx: -1,
    variation: 0.0,
    records: [],
  };

  statMin.textContent = 'MIN: --.-°';
  statMax.textContent = 'MAX: --.-°';
  statVar.textContent = 'VARIATION: --.-°';

  const res = await fetch('/api/live/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config)
  });
  const status = await res.json();

  isLiveStreaming = true;
  liveStatusPill.classList.add('active');
  const targetLabel = config.mode === 'serial' ? `${config.port} @ ${config.baud}` : `UDP:${config.udp_port}`;
  liveStatusText.textContent = `🔴 LIVE STREAMING (${targetLabel})`;
  btnStopLiveStream.style.display = 'flex';
  btnOpenLiveModal.style.display = 'none';

  // Start Server-Sent Events listener
  if (liveEventSource) {
    liveEventSource.close();
  }
  liveEventSource = new EventSource('/api/live/stream');

  liveEventSource.onmessage = (event) => {
    try {
      const packet = JSON.parse(event.data);
      if (packet.event === 'connected') return;

      liveDataset.total_lines = packet.total_lines;
      valProgress.textContent = `🔴 Live Lines: ${packet.total_lines.toLocaleString()} ${status.log_filename ? ' | Log: ' + status.log_filename : ''}`;

      renderRecord({ type: packet.type, data: packet.data, raw: packet.raw });

      // Append point to chart if heading sentence
      if (packet.type === 'HDT' || packet.type === 'THS' || (packet.type === 'HPR' && packet.data && packet.data.heading !== undefined)) {
        const h = Number(packet.data.heading);
        if (h !== null && !isNaN(h)) {
          const t = packet.utc_sec;
          liveDataset.hdt_times.push(t);
          liveDataset.hdt_headings.push(h);

          if (liveDataset.unwrapped.length === 0) {
            liveDataset.unwrapped.push(h);
          } else {
            const prev = liveDataset.unwrapped[liveDataset.unwrapped.length - 1];
            let diff = h - (prev % 360);
            if (diff > 180) diff -= 360;
            else if (diff < -180) diff += 360;
            liveDataset.unwrapped.push(prev + diff);
          }

          // Dynamically compute active MIN, MAX, and VARIATION across all live samples
          const validIndices = [];
          for (let i = 0; i < liveDataset.hdt_headings.length; i++) {
            if (liveDataset.hdt_headings[i] > 0.0) validIndices.push(i);
          }
          const targetIndices = validIndices.length > 0 ? validIndices : Array.from({length: liveDataset.hdt_headings.length}, (_, i) => i);

          if (targetIndices.length > 0) {
            let uMin = Infinity;
            let uMax = -Infinity;
            let minI = targetIndices[0];
            let maxI = targetIndices[0];

            for (let idx of targetIndices) {
              const u = liveDataset.unwrapped[idx];
              if (u < uMin) { uMin = u; minI = idx; }
              if (u > uMax) { uMax = u; maxI = idx; }
            }

            liveDataset.min_idx = minI;
            liveDataset.max_idx = maxI;
            liveDataset.min_hdg = liveDataset.hdt_headings[minI];
            liveDataset.max_hdg = liveDataset.hdt_headings[maxI];
            liveDataset.variation = uMax - uMin;

            statMin.textContent = `MIN: ${liveDataset.min_hdg.toFixed(1)}°`;
            statMax.textContent = `MAX: ${liveDataset.max_hdg.toFixed(1)}°`;
            statVar.textContent = `VARIATION: ${liveDataset.variation.toFixed(1)}°`;
          }

          drawChart();
        }
      }
    } catch (err) {
      console.error("SSE parse error:", err);
    }
  };

  liveEventSource.onerror = (err) => {
    console.warn("SSE stream disconnected.");
  };
}

async function stopLiveStream() {
  if (liveEventSource) {
    liveEventSource.close();
    liveEventSource = null;
  }

  const res = await fetch('/api/live/stop', { method: 'POST' });
  const status = await res.json();

  isLiveStreaming = false;
  liveStatusPill.classList.remove('active');
  liveStatusText.textContent = 'File Playback Mode';
  btnStopLiveStream.style.display = 'none';
  btnOpenLiveModal.style.display = 'flex';

  // Refresh logs list and select the freshly logged file
  const logsRes = await fetch(`/api/logs?t=${Date.now()}`);
  const files = await logsRes.json();
  logSelect.innerHTML = files.map((f) => `<option value="${f}">${f}</option>`).join('');

  if (status.log_filename && files.includes(status.log_filename)) {
    logSelect.value = status.log_filename;
    loadLogFile(status.log_filename);
  } else if (logSelect.value) {
    loadLogFile(logSelect.value);
  }
}

// Check if live stream was already active on backend
async function checkLiveStatus() {
  try {
    const res = await fetch('/api/live/status');
    const status = await res.json();
    if (status.is_running) {
      isLiveStreaming = true;
      liveStatusPill.classList.add('active');
      liveStatusText.textContent = `🔴 LIVE STREAMING (${status.mode.toUpperCase()})`;
      btnStopLiveStream.style.display = 'flex';
      btnOpenLiveModal.style.display = 'none';
    }
  } catch (e) {}
}

// App Initialization
async function initApp() {
  updateCanvasDimensions();

  const res = await fetch(`/api/logs?t=${Date.now()}`);
  const files = await res.json();
  logSelect.innerHTML = files.map((f) => `<option value="${f}">${f}</option>`).join('');

  if (files.includes('MVSAT-06.log')) {
    logSelect.value = 'MVSAT-06.log';
  } else if (files.length > 0) {
    logSelect.value = files[0];
  }

  await checkLiveStatus();
  if (!isLiveStreaming && logSelect.value) {
    loadLogFile(logSelect.value);
  }
}

window.addEventListener('load', initApp);
