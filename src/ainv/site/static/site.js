// Charts for the static site. Reads only our own JSON (forecasts, schedules, aggregate scores).
const PALETTE = ['#1f6f5c', '#c2571a', '#3b5bdb', '#a61e4d', '#7048e8', '#2f9e44', '#f59f00',
                 '#0c8599', '#862e9c', '#868e96', '#d6336c', '#74b816', '#1971c2'];
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

async function loadJSON(url) {
  try { const r = await fetch(url); return r.ok ? r.json() : null; } catch (e) { return null; }
}

function baseOptions(yTitle) {
  return {
    responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: 'index', intersect: false },
    plugins: { legend: { labels: { color: css('--fg'), boxWidth: 12 } } },
    scales: {
      x: { ticks: { color: css('--muted'), maxTicksLimit: 12 }, grid: { color: css('--line') } },
      y: { title: { display: true, text: yTitle, color: css('--muted') },
           ticks: { color: css('--muted') }, grid: { color: css('--line') } }
    }
  };
}

function forecastChart(id, d) {
  const datasets = Object.entries(d.forecast).map(([m, v], i) => ({
    label: m, data: v, borderColor: PALETTE[i % PALETTE.length], pointRadius: 0, borderWidth: 1.6,
    stepped: true }));
  new Chart(document.getElementById(id), { type: 'line', data: { labels: d.labels, datasets },
    options: baseOptions('Forecast €/MWh (local time)') });
}

function rankFlip(id, board) {
  const n = board.length;
  const datasets = board.map((r, i) => ({
    label: r.model, data: [{ x: 0, y: r.rank_accuracy }, { x: 1, y: r.rank_value }],
    borderColor: PALETTE[i % PALETTE.length], backgroundColor: PALETTE[i % PALETTE.length],
    showLine: true, pointRadius: 5 }));
  const opt = baseOptions('Rank (1 = best)');
  opt.interaction = { mode: 'nearest', intersect: true };
  opt.scales.x = { type: 'linear', min: -0.1, max: 1.1, grid: { display: false },
    ticks: { color: css('--muted'), stepSize: 1, callback: v => v === 0 ? 'Accuracy (MAE)' : v === 1 ? 'Value (regret)' : '' } };
  opt.scales.y.reverse = true; opt.scales.y.min = 0.5; opt.scales.y.max = n + 0.5;
  opt.scales.y.ticks.stepSize = 0.5;
  opt.scales.y.ticks.callback = v => Number.isInteger(v) ? v : '';
  new Chart(document.getElementById(id), { type: 'scatter', data: { datasets }, options: opt });
}

function tauChart(id, series) {
  const opt = baseOptions("Kendall's τ");
  opt.scales.y.min = -1; opt.scales.y.max = 1;
  new Chart(document.getElementById(id), { type: 'line', data: {
    labels: series.map(s => s.day),
    datasets: [{ label: "τ (expanding window)", data: series.map(s => s.tau),
      borderColor: css('--accent'), pointRadius: 0, borderWidth: 2 },
      { label: 'H1 threshold 0.6', data: series.map(() => 0.6), borderColor: css('--muted'),
        borderDash: [4, 4], pointRadius: 0, borderWidth: 1 }] }, options: opt });
}

async function initReplay() {
  const [sched, live, pilot, retro] = await Promise.all(
    ['schedules', 'live', 'pilot', 'retrospective'].map(k => loadJSON('data/' + k + '.json')));
  const sel = document.getElementById('day');
  const days = Object.keys(sched || {}).sort().reverse();
  if (!days.length) { sel.outerHTML = '<p>No sealed schedules yet.</p>'; return; }
  days.forEach(d => sel.add(new Option(d, d)));
  let chart;
  const draw = () => {
    const day = sel.value, models = sched[day];
    const datasets = Object.entries(models).map(([m, v], i) => ({ label: m, data: v.net_mw,
      borderColor: PALETTE[i % PALETTE.length], pointRadius: 0, borderWidth: 1.4, stepped: true }));
    const labels = datasets[0].data.map((_, i) => i);
    if (chart) chart.destroy();
    chart = new Chart(document.getElementById('sched'), { type: 'line', data: { labels, datasets },
      options: baseOptions('Net discharge MW (quarter-hour index)') });
    const cap = [live, pilot, retro].map(s => s && s.daily_capture && s.daily_capture[day]).find(Boolean);
    document.getElementById('capture').innerHTML = cap
      ? '<h3>Capture that day</h3><ul>' + Object.entries(cap).map(([m, c]) =>
          `<li>${m}: ${c === null ? 'n/a' : (100 * c).toFixed(1) + '%'}</li>`).join('') + '</ul>'
      : '<p class="meta">Not scored yet.</p>';
  };
  sel.onchange = draw; draw();
}
