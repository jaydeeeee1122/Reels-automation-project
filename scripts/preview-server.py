#!/usr/bin/env python3
"""
Fone Tech Edinburgh — Secure Localhost Reels & Posting Queue Preview Server

Serves an interactive review dashboard on `http://localhost:8080` with:
  - Playable `<video controls preload="metadata">` cards (with HTTP 206 Range streaming)
  - Full `data/posting_queue.json` metadata (`id`, `status`, `audioMode`, `hookAngle`,
    `scheduledSlot`, full caption + hashtags, and Cloudflare R2 public URL link)
  - Instant filtering by `status` (`all` / `pending` / `posted`) and `audioMode`
    (`all` / `male_vo` / `female_vo` / `music_only`) + keyword search.

Security: Uses a strict route allowlist (`/`, `/api/queue`, `/videos/reel_XX.mp4`)
and NEVER exposes `.env` or arbitrary filesystem paths.
"""

from __future__ import annotations

import argparse
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT_DIR / "data" / "posting_queue.json"
MANIFEST_PATH = ROOT_DIR / "output" / "render_manifest.json"
OUTPUT_DIR = ROOT_DIR / "output"
VIDEO_ROUTE_RE = re.compile(r"^/videos/(reel_\d{2}\.mp4)$")

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Fone Tech Edinburgh — 50 Reels Pre-Flight Review</title>
  <style>
    :root {
      --bg: #0f131d;
      --surface: #171d2b;
      --surface-2: #1f2738;
      --border: rgba(255, 255, 255, 0.11);
      --red: #e61e2a;
      --text: #f8fafc;
      --muted: #94a3b8;
      --green: #10b981;
      --amber: #f59e0b;
      --blue: #38bdf8;
      --purple: #c084fc;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
      line-height: 1.45;
    }
    header {
      position: sticky;
      top: 0;
      z-index: 30;
      background: rgba(15, 19, 29, 0.92);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      padding: 18px 28px;
    }
    .header-top {
      max-width: 1480px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 14px;
    }
    .logo-badge {
      width: 44px;
      height: 44px;
      border-radius: 12px;
      background: var(--red);
      color: #fff;
      font-weight: 900;
      font-size: 20px;
      display: flex;
      align-items: center;
      justify-content: center;
      letter-spacing: -0.04em;
    }
    .brand h1 {
      margin: 0;
      font-size: 20px;
      font-weight: 800;
      letter-spacing: 0.03em;
    }
    .brand p {
      margin: 2px 0 0;
      font-size: 13px;
      color: var(--muted);
    }
    .stats-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }
    .stat-pill {
      background: var(--surface);
      border: 1px solid var(--border);
      padding: 7px 14px;
      border-radius: 999px;
      font-size: 13px;
      font-weight: 600;
    }
    .stat-pill strong { color: #fff; }
    .controls {
      max-width: 1480px;
      margin: 14px auto 0;
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      justify-content: space-between;
    }
    .filter-group {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
    }
    .filter-label {
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--muted);
      margin-right: 4px;
      font-weight: 700;
    }
    button.filter-btn {
      background: var(--surface);
      color: var(--muted);
      border: 1px solid var(--border);
      padding: 7px 13px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }
    button.filter-btn:hover {
      color: var(--text);
      border-color: rgba(255, 255, 255, 0.25);
    }
    button.filter-btn.active {
      background: var(--red);
      color: #fff;
      border-color: var(--red);
    }
    input.search-input {
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 8px 14px;
      border-radius: 8px;
      font-size: 13px;
      min-width: 240px;
    }
    main {
      max-width: 1480px;
      margin: 24px auto 64px;
      padding: 0 28px;
    }
    .result-count {
      font-size: 13px;
      color: var(--muted);
      margin-bottom: 16px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(330px, 1fr));
      gap: 22px;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }
    .video-wrap {
      background: #07090e;
      aspect-ratio: 9 / 16;
      width: 100%;
      max-height: 490px;
      display: flex;
      align-items: center;
      justify-content: center;
      border-bottom: 1px solid var(--border);
    }
    video {
      width: 100%;
      height: 100%;
      object-fit: contain;
      background: #07090e;
    }
    .card-body {
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      flex: 1;
    }
    .row-between {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .reel-id {
      font-size: 16px;
      font-weight: 800;
      letter-spacing: 0.01em;
    }
    .badge {
      font-size: 11px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      padding: 4px 9px;
      border-radius: 999px;
    }
    .badge-posted { background: rgba(16, 185, 129, 0.18); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); }
    .badge-pending { background: rgba(245, 158, 11, 0.16); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); }
    .badge-failed { background: rgba(230, 30, 42, 0.2); color: #f87171; border: 1px solid rgba(230, 30, 42, 0.4); }
    .badge-male { background: rgba(56, 189, 248, 0.15); color: var(--blue); }
    .badge-female { background: rgba(192, 132, 252, 0.15); color: var(--purple); }
    .badge-music { background: rgba(230, 30, 42, 0.18); color: #fda4af; }
    .badge-meta { background: var(--surface-2); color: var(--muted); }
    .slot-box {
      background: var(--surface-2);
      border-radius: 8px;
      padding: 8px 10px;
      font-size: 12.5px;
      color: #e2e8f0;
      font-weight: 600;
    }
    .caption-box {
      background: rgba(0, 0, 0, 0.24);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 12.5px;
      color: #cbd5e1;
      white-space: pre-wrap;
      max-height: 155px;
      overflow-y: auto;
    }
    .links-row {
      margin-top: auto;
      padding-top: 6px;
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      font-size: 12px;
    }
    .links-row a {
      color: #60a5fa;
      text-decoration: none;
      font-weight: 600;
    }
    .links-row a:hover { text-decoration: underline; }
  </style>
</head>
<body>
  <header>
    <div class="header-top">
      <div class="brand">
        <div class="logo-badge">FT</div>
        <div>
          <h1>FONE TECH EDINBURGH — PRE-FLIGHT REVIEW</h1>
          <p>138 Rose Street, EH2 3JD • 10-Day Sprint Queue (5 Reels/Day • Europe/London)</p>
        </div>
      </div>
      <div class="stats-bar" id="statsBar"></div>
    </div>
    <div class="controls">
      <div style="display:flex; flex-wrap:wrap; gap:18px;">
        <div class="filter-group" id="statusFilters">
          <span class="filter-label">Status:</span>
          <button class="filter-btn active" data-status="all">All</button>
          <button class="filter-btn" data-status="pending">Pending</button>
          <button class="filter-btn" data-status="posted">Posted</button>
          <button class="filter-btn" data-status="failed">Failed</button>
        </div>
        <div class="filter-group" id="modeFilters">
          <span class="filter-label">Audio Mode:</span>
          <button class="filter-btn active" data-mode="all">All</button>
          <button class="filter-btn" data-mode="male_vo">male_vo</button>
          <button class="filter-btn" data-mode="female_vo">female_vo</button>
          <button class="filter-btn" data-mode="music_only">music_only</button>
        </div>
      </div>
      <input type="search" id="searchInput" class="search-input" placeholder="Search ID, service, hook, hashtag..." />
    </div>
  </header>

  <main>
    <div class="result-count" id="resultCount">Loading posting queue...</div>
    <div class="grid" id="reelsGrid"></div>
  </main>

  <script>
    let allItems = [];
    let activeStatus = 'all';
    let activeMode = 'all';
    let searchQuery = '';

    function escapeHtml(str) {
      return String(str ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    function modeBadgeClass(mode) {
      if (mode === 'male_vo') return 'badge badge-male';
      if (mode === 'female_vo') return 'badge badge-female';
      return 'badge badge-music';
    }

    function statusBadgeClass(st) {
      if (st === 'posted') return 'badge badge-posted';
      if (st === 'failed') return 'badge badge-failed';
      return 'badge badge-pending';
    }

    function renderStats() {
      const total = allItems.length;
      const posted = allItems.filter(x => x.status === 'posted').length;
      const pending = allItems.filter(x => x.status === 'pending').length;
      const male = allItems.filter(x => x.audioMode === 'male_vo').length;
      const female = allItems.filter(x => x.audioMode === 'female_vo').length;
      const music = allItems.filter(x => x.audioMode === 'music_only').length;
      document.getElementById('statsBar').innerHTML = `
        <span class="stat-pill">Total: <strong>${total}</strong></span>
        <span class="stat-pill">Posted: <strong style="color:#34d399">${posted}</strong></span>
        <span class="stat-pill">Pending: <strong style="color:#fbbf24">${pending}</strong></span>
        <span class="stat-pill">male_vo: <strong>${male}</strong> | female_vo: <strong>${female}</strong> | music_only: <strong>${music}</strong></span>
      `;
    }

    function renderGrid() {
      const q = searchQuery.trim().toLowerCase();
      const filtered = allItems.filter(item => {
        if (activeStatus !== 'all' && item.status !== activeStatus) return false;
        if (activeMode !== 'all' && item.audioMode !== activeMode) return false;
        if (q) {
          const hay = `${item.id} ${item.service} ${item.hookAngle} ${item.audioMode} ${item.scheduledSlot} ${item.caption}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      document.getElementById('resultCount').textContent =
        `Showing ${filtered.length} of ${allItems.length} Reels (local MP4 stream + Cloudflare R2 link)`;

      const grid = document.getElementById('reelsGrid');
      grid.innerHTML = filtered.map(item => {
        const durLabel = item.durationSec ? `${item.durationSec}s` : '';
        const sizeLabel = item.sizeMb ? `${item.sizeMb} MB` : '';
        const igLink = item.permalink
          ? `<a href="${escapeHtml(item.permalink)}" target="_blank" rel="noopener">Live IG Post ↗</a>`
          : '';
        const r2Link = item.publicUrl
          ? `<a href="${escapeHtml(item.publicUrl)}" target="_blank" rel="noopener">Cloudflare R2 MP4 ↗</a>`
          : '<span style="color:#f87171">Missing R2 URL</span>';

        return `
          <article class="card">
            <div class="video-wrap">
              <video controls preload="metadata" playsinline src="/videos/${escapeHtml(item.fileName)}"></video>
            </div>
            <div class="card-body">
              <div class="row-between">
                <span class="reel-id">${escapeHtml(item.id)} • ${escapeHtml(item.service)}</span>
                <span class="${statusBadgeClass(item.status)}">${escapeHtml(item.status)}</span>
              </div>
              <div style="display:flex; gap:6px; flex-wrap:wrap;">
                <span class="${modeBadgeClass(item.audioMode)}">${escapeHtml(item.audioMode)}</span>
                <span class="badge badge-meta">${escapeHtml(item.hookAngle)}</span>
                <span class="badge badge-meta">${escapeHtml(item.theme)}</span>
                ${durLabel ? `<span class="badge badge-meta">${escapeHtml(durLabel)} • ${escapeHtml(sizeLabel)}</span>` : ''}
              </div>
              <div class="slot-box">🗓 ${escapeHtml(item.scheduledSlot || 'Unscheduled')}</div>
              <div class="caption-box">${escapeHtml(item.caption)}</div>
              <div class="links-row">
                ${r2Link}
                ${igLink}
              </div>
            </div>
          </article>
        `;
      }).join('');
    }

    document.getElementById('statusFilters').addEventListener('click', e => {
      const btn = e.target.closest('button[data-status]');
      if (!btn) return;
      activeStatus = btn.dataset.status;
      document.querySelectorAll('#statusFilters button').forEach(b => b.classList.toggle('active', b === btn));
      renderGrid();
    });

    document.getElementById('modeFilters').addEventListener('click', e => {
      const btn = e.target.closest('button[data-mode]');
      if (!btn) return;
      activeMode = btn.dataset.mode;
      document.querySelectorAll('#modeFilters button').forEach(b => b.classList.toggle('active', b === btn));
      renderGrid();
    });

    document.getElementById('searchInput').addEventListener('input', e => {
      searchQuery = e.target.value;
      renderGrid();
    });

    fetch('/api/queue')
      .then(r => r.json())
      .then(data => {
        allItems = data.items || [];
        renderStats();
        renderGrid();
      });
  </script>
</body>
</html>
"""


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        # Keep console logs concise
        pass

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path

        if route in ("/", "/index.html"):
            body = INDEX_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if route == "/api/queue":
            queue = (
                json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
                if QUEUE_PATH.exists()
                else []
            )
            manifest = (
                json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
                if MANIFEST_PATH.exists()
                else {}
            )
            sanitized = []
            for entry in queue:
                rid = entry["id"]
                m_info = manifest.get(rid, {})
                frames = m_info.get("durationInFrames")
                size_bytes = m_info.get("sizeBytes")
                sanitized.append(
                    {
                        "id": rid,
                        "fileName": entry.get("fileName", f"{rid}.mp4"),
                        "service": entry.get("service"),
                        "theme": entry.get("theme"),
                        "hookAngle": entry.get("hookAngle"),
                        "audioMode": entry.get("audioMode"),
                        "scheduledSlot": entry.get("scheduledSlot"),
                        "caption": entry.get("caption"),
                        "hashtags": entry.get("hashtags", []),
                        "publicUrl": entry.get("publicUrl"),
                        "status": entry.get("status"),
                        "igMediaId": entry.get("igMediaId"),
                        "postedAt": entry.get("postedAt"),
                        "permalink": entry.get("permalink"),
                        "durationSec": round(frames / 30.0, 1) if frames else None,
                        "sizeMb": round(size_bytes / (1024 * 1024), 2)
                        if size_bytes
                        else None,
                    }
                )
            payload = json.dumps({"items": sanitized}, ensure_ascii=False).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        match = VIDEO_ROUTE_RE.match(route)
        if match:
            video_name = match.group(1)
            video_path = (OUTPUT_DIR / video_name).resolve()
            if (
                not video_path.exists()
                or video_path.parent != OUTPUT_DIR.resolve()
            ):
                self.send_error(HTTPStatus.NOT_FOUND, "Video not found")
                return

            file_size = video_path.stat().st_size
            range_header = self.headers.get("Range")
            if range_header and range_header.startswith("bytes="):
                start_s, _, end_s = range_header[6:].partition("-")
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else file_size - 1
                end = min(end, file_size - 1)
                if start > end or start >= file_size:
                    self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    return
                length = end - start + 1
                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                with video_path.open("rb") as fh:
                    fh.seek(start)
                    self.wfile.write(fh.read(length))
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(file_size))
            self.end_headers()
            with video_path.open("rb") as fh:
                self.wfile.write(fh.read())
            return

        # Strict allowlist: reject all other routes (never expose .env or workspace files)
        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Start secure localhost preview server for Fone Tech Edinburgh Reels"
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), PreviewHandler)
    print(f"Fone Tech Edinburgh Preview Server listening on http://localhost:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
