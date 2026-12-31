# Fone Tech Edinburgh — Programmatic Instagram Reels Pipeline

Code-to-video growth pipeline for **Fone Tech Edinburgh** (`138 Rose Street, EH2 3JD` • `+44 131 531 7293`) built with **Remotion (React + TypeScript)** and **Python (Instagram Graph API v21.0)**.

## Specifications
- **Format:** 9:16 Vertical Reels (`1080x1920`, `30fps`, `15s` / `450 frames`)
- **Timeline Architecture (`src/ReelTemplate.tsx`):**
  - **Frames 0–450:** Persistent `"FONE TECH EDINBURGH"` header bar, bottom segmented progress bar, and Instagram UI safe-zone margins (`top: 180px`, `bottom: 280px`, `right: 120px`).
  - **Frames 0–60:** Fast kinetic word-by-word animated hook + highlight banner.
  - **Frames 60–330:** Staggered spring reveal of 3 numbered body points (`01`, `02`, `03`).
  - **Frames 330–450:** High-converting local CTA card (`138 Rose Street, EH2 3JD` & `WhatsApp / Call: +44 131 531 7293`).
- **3 Rotating High-Contrast Themes:**
  1. `clean-light` — bg `#FFFFFF`, accent `#E61E2A`, text `#141926`
  2. `bold-dark` — bg `#141926`, accent `#E61E2A`, text `#FFFFFF`
  3. `high-alert-red` — bg `#E61E2A`, accent `#FFFFFF`, text `#FFFFFF`

## Quick Start

### 1. Generate Voiceovers & 3-Mode Audio Schedule
Each of the 50 Reels is assigned an organic `audioMode` (`17` `male_vo`, `17` `female_vo`, `16` `music_only`, never >2 of the same mode in a row). Uses **ElevenLabs** (`ELEVENLABS_API_KEY` in `.env`) when configured, or falls back automatically to free **`edge-tts`** UK neural voices (`-12%` rate):
```powershell
# Generate voiceovers for first 3 Reels (1 male_vo, 1 female_vo, 1 music_only)
python scripts/generate-voiceovers.py --limit=3

# Generate voiceovers for all VO Reels across the 50-Reel batch
python scripts/generate-voiceovers.py
```
Audio folders under `public/audio/`:
- `public/audio/voiceovers/` — per-Reel `<id>.mp3` narration (`male_vo` / `female_vo` at volume `1.0` + `0.12` music)
- `public/audio/music/` — background track (`0.55` volume + 20-frame fade on 10s/300f `music_only` Reels; `0.12` underneath VO)
- `public/audio/sfx/` — `whoosh.mp3` & `pop.mp3` kinetic text & card triggers

### 2. Preview in Remotion Studio
```powershell
npm run dev
```

### 3. Batch Render MP4 Reels
```powershell
# Test render first 2 Reels into output/
node scripts/batch-render.mjs --limit=2

# Render full 50-Reel batch
node scripts/batch-render.mjs
```

### 4. Upload MP4s to Cloudflare R2 & Publish From Queue
Copy `.env.example` to `.env` and fill in your Cloudflare R2 (`R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME`, `R2_PUBLIC_BASE_URL`) and Instagram Graph API (`IG_USER_ID`, `IG_ACCESS_TOKEN`) credentials.
```powershell
# Upload all 50 MP4s (output/reel_01.mp4 .. reel_50.mp4) to R2 & save publicUrl in data/posting_queue.json
python scripts/upload-to-r2.py

# Dry-run validation: confirm queue picks next pending Reel (reel_01.mp4)
python scripts/publish-reels.py --dry-run

# Live publish the next 1 pending Reel (marks status="posted" with igMediaId & postedAt)
python scripts/publish-reels.py --count=1
```

### 5. 24/7 Cloud Scheduler (GitHub Actions — 5 Reels/Day Edinburgh `Europe/London`)
Runs automatically in the cloud via GitHub Actions (even when your PC is turned off) at **08:00, 12:30, 16:00, 18:30, and 21:00 GMT**:
- **Workflows:**
  - `.github/workflows/publish-reels.yml` — publishes `--count=1` next pending Reel from Cloudflare R2 and commits updated `data/posting_queue.json` back to `main`.
  - `.github/workflows/analyze-winners.yml` — refreshes `data/insights_latest.csv` on Day 5, Day 11, and Sunday evenings.
- **Required GitHub Repository Secrets (`Settings → Secrets and variables → Actions`):**
  - `IG_USER_ID`
  - `IG_ACCESS_TOKEN`
- *(Optional local alternatives: `scripts/register-scheduler.ps1` for Windows Task Scheduler or `scripts/crontab.example` for Linux/macOS cron.)*
