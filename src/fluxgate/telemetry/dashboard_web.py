import json
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fluxgate.network.server import ProxyServer
    from fluxgate.telemetry.logger import ProxyMetrics


def render_stats_json(proxy: "ProxyServer", metrics: "ProxyMetrics") -> str:
    uptime = max(0, int(time.monotonic() - metrics.start_time))
    payload = {
        "uptime": uptime,
        "rps": round(metrics.get_rps(), 2),
        "total_requests": metrics.total_requests,
        "status_2xx": metrics.status_2xx,
        "status_429": metrics.status_429,
        "status_5xx": metrics.status_5xx,
        "status_counts": dict(sorted(metrics.status_counts.items())),
        "tls_enabled": proxy.config.tls.enabled,
        "listen": f"{proxy.config.host}:{proxy.config.port}",
        "strategy": proxy.config.strategy,
        "backends": [
            {
                "name": node.config.name,
                "pool": node.config.pool,
                "address": f"{node.config.host}:{node.config.port}",
                "healthy": node.healthy,
                "active_connections": node.active_connections,
            }
            for node in proxy.backends
        ],
        "logs": [
            {
                "timestamp": entry.timestamp,
                "level": entry.level,
                "message": entry.message,
                "color": entry.hex_color,
            }
            for entry in list(metrics.recent_logs)
        ],
    }
    return json.dumps(payload)

_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fluxgate Telemetry Dashboard</title>
  <style>
    :root {
      --base: #1e1e2e;
      --mantle: #181825;
      --crust: #11111b;
      --surface0: #313244;
      --surface1: #45475a;
      --text: #cdd6f4;
      --subtext: #a6adc8;
      --blue: #89b4fa;
      --green: #a6e3a1;
      --yellow: #f9e2af;
      --red: #f38ba8;
      --mauve: #cba6f7;
      --teal: #94e2d5;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 1.5rem;
      background: var(--base);
      color: var(--text);
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }
    .container { max-width: 1200px; margin: 0 auto; display: grid; gap: 1.25rem; }
    header {
      background: var(--mantle);
      border: 1px solid var(--surface0);
      border-radius: 12px;
      padding: 1rem 1.5rem;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
    }
    .brand { font-size: 1.2rem; font-weight: 700; color: var(--mauve); }
    .meta { display: flex; gap: 1.25rem; font-size: 0.9rem; color: var(--subtext); }
    .badge {
      padding: 0.2rem 0.6rem;
      border-radius: 6px;
      background: var(--surface0);
      color: var(--teal);
      font-weight: 600;
    }
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 1rem;
    }
    .card {
      background: var(--mantle);
      border: 1px solid var(--surface0);
      border-radius: 12px;
      padding: 1.1rem 1.25rem;
    }
    .kpi-label { font-size: 0.8rem; color: var(--subtext); text-transform: uppercase; letter-spacing: 0.05em; }
    .kpi-val { font-size: 1.85rem; font-weight: 700; margin-top: 0.35rem; }
    .grid-2 { display: grid; grid-template-columns: 2fr 1fr; gap: 1.25rem; }
    @media (max-width: 850px) { .grid-2 { grid-template-columns: 1fr; } }
    h2 { margin: 0 0 1rem 0; font-size: 1rem; color: var(--blue); }
    canvas { width: 100%; height: 210px; display: block; }
    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    th, td { text-align: left; padding: 0.65rem 0.5rem; border-bottom: 1px solid var(--surface0); }
    th { color: var(--subtext); font-weight: 600; }
    .status-pill {
      display: inline-block;
      padding: 0.15rem 0.55rem;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 700;
    }
    .online { background: rgba(166, 227, 161, 0.15); color: var(--green); }
    .offline { background: rgba(243, 139, 168, 0.15); color: var(--red); }
    .logs {
      background: var(--crust);
      border-radius: 8px;
      padding: 0.75rem 1rem;
      max-height: 230px;
      overflow-y: auto;
      font-size: 0.85rem;
      line-height: 1.55;
    }
    .log-row { white-space: pre-wrap; word-break: break-all; }
    .bar-row { margin-bottom: 0.75rem; }
    .bar-head { display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 0.25rem; }
    .bar-track { height: 10px; background: var(--surface0); border-radius: 999px; overflow: hidden; }
    .bar-fill { height: 100%; transition: width 0.3s ease; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">⚡ FLUXGATE TELEMETRY</div>
      <div class="meta">
        <span id="listen-info" class="badge">--</span>
        <span>Strategy: <strong id="strategy" style="color:var(--text)">--</strong></span>
        <span>Uptime: <strong id="uptime" style="color:var(--teal)">00:00:00</strong></span>
        <a href="/metrics" style="color:var(--blue);text-decoration:none;">/metrics ↗</a>
      </div>
    </header>

    <section class="kpis">
      <div class="card">
        <div class="kpi-label">Throughput</div>
        <div class="kpi-val" style="color:var(--teal)"><span id="rps">0.00</span> <small style="font-size:0.9rem">req/s</small></div>
      </div>
      <div class="card">
        <div class="kpi-label">Total Requests</div>
        <div class="kpi-val" id="total" style="color:var(--text)">0</div>
      </div>
      <div class="card">
        <div class="kpi-label">2xx / 3xx OK</div>
        <div class="kpi-val" id="s2xx" style="color:var(--green)">0</div>
      </div>
      <div class="card">
        <div class="kpi-label">429 Rate Limited</div>
        <div class="kpi-val" id="s429" style="color:var(--yellow)">0</div>
      </div>
      <div class="card">
        <div class="kpi-label">5xx Upstream Errors</div>
        <div class="kpi-val" id="s5xx" style="color:var(--red)">0</div>
      </div>
    </section>

    <section class="grid-2">
      <div class="card">
        <h2>Real-Time Throughput (RPS — last 60s)</h2>
        <canvas id="rpsChart"></canvas>
      </div>
      <div class="card">
        <h2>HTTP Status Distribution</h2>
        <div id="status-bars"></div>
      </div>
    </section>

    <section class="card">
      <h2>Backend Pools & Health</h2>
      <table>
        <thead>
          <tr>
            <th>Node</th>
            <th>Pool</th>
            <th>Address</th>
            <th>Status</th>
            <th>Active Connections</th>
          </tr>
        </thead>
        <tbody id="backends-body"></tbody>
      </table>
    </section>

    <section class="card">
      <h2>Live Proxy Event Log</h2>
      <div class="logs" id="logs-box"></div>
    </section>
  </div>

  <script>
    const historyLen = 60;
    const rpsHistory = Array(historyLen).fill(0);
    const canvas = document.getElementById('rpsChart');
    const ctx = canvas.getContext('2d');

    function formatUptime(sec) {
      const h = String(Math.floor(sec / 3600)).padStart(2, '0');
      const m = String(Math.floor((sec % 3600) / 60)).padStart(2, '0');
      const s = String(sec % 60).padStart(2, '0');
      return `${h}:${m}:${s}`;
    }

    function drawChart() {
      const dpr = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      canvas.width = rect.width * dpr;
      canvas.height = rect.height * dpr;
      ctx.scale(dpr, dpr);

      const w = rect.width;
      const h = rect.height;
      const pad = 24;
      const maxVal = Math.max(5, ...rpsHistory) * 1.15;

      ctx.clearRect(0, 0, w, h);

      // Grid lines
      ctx.strokeStyle = '#313244';
      ctx.lineWidth = 1;
      for (let i = 0; i <= 4; i++) {
        const y = pad + ((h - pad * 2) / 4) * i;
        ctx.beginPath();
        ctx.moveTo(pad, y);
        ctx.lineTo(w - 10, y);
        ctx.stroke();

        const label = (maxVal * (1 - i / 4)).toFixed(1);
        ctx.fillStyle = '#6c7086';
        ctx.font = '11px monospace';
        ctx.fillText(label, 2, y + 3);
      }

      // Area + Line
      const stepX = (w - pad - 10) / (historyLen - 1);
      ctx.beginPath();
      rpsHistory.forEach((val, idx) => {
        const x = pad + idx * stepX;
        const y = h - pad - (val / maxVal) * (h - pad * 2);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });

      ctx.strokeStyle = '#94e2d5';
      ctx.lineWidth = 2.5;
      ctx.stroke();

      ctx.lineTo(pad + (historyLen - 1) * stepX, h - pad);
      ctx.lineTo(pad, h - pad);
      ctx.closePath();
      ctx.fillStyle = 'rgba(148, 226, 213, 0.14)';
      ctx.fill();
    }

    function renderBars(counts, total) {
      const box = document.getElementById('status-bars');
      const entries = Object.entries(counts);
      if (!entries.length) {
        box.innerHTML = '<div style="color:var(--subtext);font-size:0.85rem;">No traffic recorded yet.</div>';
        return;
      }
      box.innerHTML = entries.map(([code, count]) => {
        const pct = total > 0 ? Math.round((count / total) * 100) : 0;
        let color = 'var(--blue)';
        if (code.startsWith('2')) color = 'var(--green)';
        else if (code === '429') color = 'var(--yellow)';
        else if (code.startsWith('4') || code.startsWith('5')) color = 'var(--red)';
        return `
          <div class="bar-row">
            <div class="bar-head"><span>HTTP ${code}</span><span>${count} (${pct}%)</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${pct}%;background:${color}"></div></div>
          </div>`;
      }).join('');
    }

    async function refresh() {
      try {
        const res = await fetch('/api/stats');
        const data = await res.json();

        const scheme = data.tls_enabled ? 'https 🔒' : 'http';
        document.getElementById('listen-info').textContent = `${scheme}://${data.listen}`;
        document.getElementById('strategy').textContent = data.strategy;
        document.getElementById('uptime').textContent = formatUptime(data.uptime);
        document.getElementById('rps').textContent = data.rps.toFixed(2);
        document.getElementById('total').textContent = data.total_requests;
        document.getElementById('s2xx').textContent = data.status_2xx;
        document.getElementById('s429').textContent = data.status_429;
        document.getElementById('s5xx').textContent = data.status_5xx;

        rpsHistory.push(data.rps);
        rpsHistory.shift();
        drawChart();
        renderBars(data.status_counts, data.total_requests);

        document.getElementById('backends-body').innerHTML = data.backends.map(b => `
          <tr>
            <td><strong>${b.name}</strong></td>
            <td>${b.pool}</td>
            <td>${b.address}</td>
            <td><span class="status-pill ${b.healthy ? 'online' : 'offline'}">${b.healthy ? '● ONLINE' : '● OFFLINE'}</span></td>
            <td>${b.active_connections}</td>
          </tr>
        `).join('');

        const logsBox = document.getElementById('logs-box');
        logsBox.innerHTML = data.logs.map(l => `
          <div class="log-row">
            <span style="color:#6c7086">${l.timestamp}</span>
            <span style="color:${l.color};font-weight:700">[${l.level}]</span>
            <span>${l.message}</span>
          </div>
        `).join('');
        logsBox.scrollTop = logsBox.scrollHeight;
      } catch (e) {
        console.error('Stats fetch failed:', e);
      }
    }

    refresh();
    setInterval(refresh, 1000);
    window.addEventListener('resize', drawChart);
  </script>
</body>
</html>"""

def render_dashboard_html() -> str:
    return _DASHBOARD_HTML