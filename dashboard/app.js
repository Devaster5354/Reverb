let socket = null;

const waveformChart = new Chart(document.getElementById('waveformChart'), {
  type: 'line',
  data: { labels: [], datasets: [
    { label: 'Reference', data: [], borderColor: '#f6ad55', borderWidth: 1.5, pointRadius: 0 },
    { label: 'Error (residual)', data: [], borderColor: '#4fd1c5', borderWidth: 1.5, pointRadius: 0 },
  ] },
  options: { animation: false, scales: { x: { display: false }, y: { min: -1, max: 1 } } },
});

const pctChart = new Chart(document.getElementById('pctChart'), {
  type: 'line',
  data: { labels: [], datasets: [
    { label: 'Measured', data: [], borderColor: '#4fd1c5', borderWidth: 2, pointRadius: 0 },
    { label: 'Expected (model)', data: [], borderColor: '#f6ad55', borderWidth: 2, borderDash: [4, 3], pointRadius: 0 },
  ] },
  options: { animation: false, scales: { y: { min: 0, max: 100 } } },
});

const MAX_POINTS = 120;
const $ = (id) => document.getElementById(id);

function setStatus(connected) {
  const el = $('connStatus');
  el.textContent = connected ? 'connected' : 'disconnected';
  el.className = 'status ' + (connected ? 'connected' : 'disconnected');
}

function setState(msg) {
  const el = $('kpiState');
  let text, color;
  if (msg.fault) { text = 'FAULT (muted)'; color = '#f56565'; }
  else if (msg.mode === 1) { text = 'calibrating'; color = '#f6ad55'; }
  else if (msg.mode === 2) { text = 'calibrating S(z)'; color = '#f6ad55'; }
  else if (msg.anc_active) { text = 'CANCELLING'; color = '#48bb78'; }
  else if (msg.fast_trip) { text = 'PAUSED (voice?)'; color = '#f6ad55'; }
  else { text = 'PAUSED'; color = '#f6ad55'; }
  el.textContent = text;
  el.style.color = color;
}

const fmt = (v, digits, unit) => (typeof v === 'number' && isFinite(v)) ? v.toFixed(digits) + unit : '--';

function handleTelemetry(msg) {
  $('kpiAtt').textContent = fmt(msg.attenuation_db, 1, ' dB');
  $('kpiPct').textContent = msg.calibrated ? fmt(msg.percent_cancelled, 0, ' %') : 'uncalibrated';
  $('kpiExp').textContent = fmt(msg.expected_percent, 0, ' %');
  $('kpiClass').textContent = `${msg.noise_class} (${fmt(msg.confidence * 100, 0, '%')})`;
  setState(msg);
  $('kpiCpu').textContent = (typeof msg.block_us_avg === 'number')
    ? `${msg.block_us_avg.toFixed(0)} / ${msg.block_us_max.toFixed(0)} us` + (msg.blocks_late ? ` (${msg.blocks_late} late)` : '')
    : 'n/a';

  if (Array.isArray(msg.waveform_ref)) {
    waveformChart.data.labels = msg.waveform_ref.map((_, i) => i);
    waveformChart.data.datasets[0].data = msg.waveform_ref;
    waveformChart.data.datasets[1].data = msg.waveform_err;
    waveformChart.update();
  }

  pctChart.data.labels.push(new Date(msg.t_ms).toLocaleTimeString());
  pctChart.data.datasets[0].data.push(msg.calibrated ? msg.percent_cancelled : null);
  pctChart.data.datasets[1].data.push(typeof msg.expected_percent === 'number' ? msg.expected_percent : null);
  if (pctChart.data.labels.length > MAX_POINTS) {
    pctChart.data.labels.shift();
    pctChart.data.datasets.forEach((ds) => ds.data.shift());
  }
  pctChart.update();
}

function connect() {
  if (socket) socket.close();
  socket = new WebSocket($('wsUrl').value.trim());
  socket.onopen = () => setStatus(true);
  socket.onclose = () => setStatus(false);
  socket.onerror = () => setStatus(false);
  socket.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === 'telemetry') handleTelemetry(msg);
    } catch (err) {
      console.error('bad telemetry payload', err);
    }
  };
}

function send(cmd) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(cmd);
  else console.warn('not connected -- click Connect first');
}

$('connectBtn').addEventListener('click', connect);
$('calibrateBtn').addEventListener('click', () => send('calibrate'));
$('clearFaultBtn').addEventListener('click', () => send('clear_fault'));
