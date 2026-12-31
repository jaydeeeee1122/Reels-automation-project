#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { openBrowser, renderMedia, selectComposition } from '@remotion/renderer';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

function parseArgs(argv) {
  const opts = {
    limit: null,
    offset: 0,
    id: null,
    skipExisting: false,
    batchPath: path.join(ROOT_DIR, 'data', 'reels_batch_1.json'),
    outDir: path.join(ROOT_DIR, 'output'),
  };

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg.startsWith('--limit=')) {
      opts.limit = Number.parseInt(arg.split('=')[1], 10);
    } else if (arg === '--limit' && argv[i + 1]) {
      opts.limit = Number.parseInt(argv[++i], 10);
    } else if (arg.startsWith('--offset=')) {
      opts.offset = Number.parseInt(arg.split('=')[1], 10);
    } else if (arg === '--offset' && argv[i + 1]) {
      opts.offset = Number.parseInt(argv[++i], 10);
    } else if (arg.startsWith('--id=')) {
      opts.id = arg.split('=')[1];
    } else if (arg === '--id' && argv[i + 1]) {
      opts.id = argv[++i];
    } else if (arg.startsWith('--batch=')) {
      opts.batchPath = path.resolve(ROOT_DIR, arg.split('=')[1]);
    } else if (arg === '--batch' && argv[i + 1]) {
      opts.batchPath = path.resolve(ROOT_DIR, argv[++i]);
    } else if (arg === '--skip-existing') {
      opts.skipExisting = true;
    } else if (arg.startsWith('--out=')) {
      opts.outDir = path.resolve(ROOT_DIR, arg.split('=')[1]);
    } else if (arg === '--out' && argv[i + 1]) {
      opts.outDir = path.resolve(ROOT_DIR, argv[++i]);
    } else if (arg === '--help' || arg === '-h') {
      console.log(`
Fone Tech Edinburgh — Batch Remotion Renderer

Usage:
  node scripts/batch-render.mjs [options]

Options:
  --limit=<N>       Render at most N Reels from the batch
  --offset=<N>      Start rendering from index N (default: 0)
  --id=<reel_id>    Render a single specific Reel ID (e.g. reel_001)
  --batch=<path>    JSON dataset path (default: data/reels_batch_1.json)
  --out=<dir>       Output directory (default: output/)
`);
      process.exit(0);
    }
  }

  if (opts.limit !== null && (Number.isNaN(opts.limit) || opts.limit <= 0)) {
    throw new Error(`Invalid --limit value. Expected a positive integer.`);
  }
  return opts;
}

function slugify(value) {
  return String(value)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));

  if (!fs.existsSync(opts.batchPath)) {
    throw new Error(`Batch file not found: ${opts.batchPath}`);
  }

  const allReels = JSON.parse(fs.readFileSync(opts.batchPath, 'utf-8'));
  let selected = allReels;

  if (opts.id) {
    selected = allReels.filter((item) => item.id === opts.id);
    if (selected.length === 0) {
      throw new Error(`No Reel found with id "${opts.id}" in ${opts.batchPath}`);
    }
  } else {
    selected = allReels.slice(
      opts.offset,
      opts.limit !== null ? opts.offset + opts.limit : undefined
    );
  }

  fs.mkdirSync(opts.outDir, { recursive: true });

  console.log(`============================================================`);
  console.log(`Fone Tech Edinburgh — Programmatic Reels Renderer`);
  console.log(`Selected: ${selected.length} / ${allReels.length} Reels`);
  console.log(`Output:   ${opts.outDir}`);
  console.log(`============================================================`);

  const entryPoint = path.join(ROOT_DIR, 'src', 'index.ts');
  console.log(`[1/2] Bundling Remotion project (${entryPoint})...`);
  const bundleStart = Date.now();
  const serveUrl = await bundle({
    entryPoint,
    publicDir: path.join(ROOT_DIR, 'public'),
    webpackOverride: (config) => config,
  });
  console.log(
    `      Bundle ready in ${((Date.now() - bundleStart) / 1000).toFixed(1)}s`
  );

  const manifestPath = path.join(opts.outDir, 'render_manifest.json');
  const existingManifest = fs.existsSync(manifestPath)
    ? JSON.parse(fs.readFileSync(manifestPath, 'utf-8'))
    : {};

  console.log(`[2/2] Rendering ${selected.length} MP4 video(s)...`);
  const browser = await openBrowser('chrome');

  try {
    for (let i = 0; i < selected.length; i++) {
      const item = selected[i];
      const fileName = `${item.id}.mp4`;
      const outputLocation = path.join(opts.outDir, fileName);

      if (
        opts.skipExisting &&
        fs.existsSync(outputLocation) &&
        fs.statSync(outputLocation).size > 0
      ) {
        const stats = fs.statSync(outputLocation);
        const sizeMb = (stats.size / (1024 * 1024)).toFixed(2);
        console.log(
          `  -> [${i + 1}/${selected.length}] ${fileName} (cached ${sizeMb} MB, skipped)`
        );
        continue;
      }

      const startTime = Date.now();
      process.stdout.write(
        `  -> [${i + 1}/${selected.length}] ${fileName} (${item.theme}, ${
          item.audioMode || 'vo'
        })... `
      );

      const composition = await selectComposition({
        serveUrl,
        id: 'ReelTemplate',
        inputProps: item,
        puppeteerInstance: browser,
      });

      let lastPrintedPct = -1;
      await renderMedia({
        composition,
        serveUrl,
        codec: 'h264',
        outputLocation,
        inputProps: item,
        puppeteerInstance: browser,
        overwrite: true,
        onProgress: ({ progress }) => {
          const pct = Math.floor(progress * 100);
          if (pct % 25 === 0 && pct !== lastPrintedPct && pct < 100) {
            lastPrintedPct = pct;
            process.stdout.write(`${pct}% `);
          }
        },
      });

      const elapsedSec = ((Date.now() - startTime) / 1000).toFixed(1);
      const stats = fs.statSync(outputLocation);
      const sizeMb = (stats.size / (1024 * 1024)).toFixed(2);
      console.log(`done in ${elapsedSec}s (${sizeMb} MB)`);

      existingManifest[item.id] = {
        id: item.id,
        fileName,
        filePath: path.relative(ROOT_DIR, outputLocation).replace(/\\/g, '/'),
        audioMode: item.audioMode || null,
        service: item.service,
        hookAngle: item.hookAngle,
        theme: item.theme,
        durationInFrames: composition.durationInFrames,
        renderedAt: new Date().toISOString(),
        sizeBytes: stats.size,
      };

      // Save manifest incrementally so progress is always persisted
      fs.writeFileSync(
        manifestPath,
        JSON.stringify(existingManifest, null, 2) + '\n',
        'utf-8'
      );
    }
  } finally {
    await browser.close({ silent: true });
  }

  console.log(`\nManifest updated: ${manifestPath}`);
  console.log(`All ${selected.length} Reel(s) rendered successfully!`);
  process.exit(0);
}

main().catch((err) => {
  console.error('\nBatch render failed:', err);
  process.exit(1);
});
