#!/usr/bin/env node
/**
 * Primary GitHub Actions / Node.js renderer for Jonoob-Yar HyperFrames Reels.
 * Uses Playwright Chromium (with system Chromium fallback) -> pipes PNG frames to FFmpeg stdin.
 * Zero paid APIs, zero HeyGen cloud credits, deterministic frame-by-frame capture.
 */

import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { chromium } from 'playwright';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');

function parseArgs(argv) {
  const args = { job: 'daryayar-shamal', fps: 0, preview: false, outDir: path.join(ROOT, 'out') };
  for (let i = 2; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--job' && argv[i + 1]) args.job = argv[++i];
    else if (a === '--fps' && argv[i + 1]) args.fps = Number(argv[++i]);
    else if (a === '--out-dir' && argv[i + 1]) args.outDir = path.resolve(argv[++i]);
    else if (a === '--preview') args.preview = true;
  }
  return args;
}

function findSystemChrome() {
  const candidates = [
    process.env.CHROMIUM_PATH,
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/usr/bin/google-chrome',
  ].filter(Boolean);
  return candidates.find((p) => fs.existsSync(p)) || undefined;
}

function buildFfmpegArgs(outMp4, fps, audioFile, totalDuration) {
  const args = [
    '-y',
    '-f', 'image2pipe',
    '-vcodec', 'png',
    '-framerate', String(fps),
    '-i', '-',
  ];

  if (audioFile && fs.existsSync(audioFile)) {
    const fadeOutStart = Math.max(0, totalDuration - 0.5).toFixed(3);
    args.push(
      '-i', audioFile,
      '-af', `afade=t=in:st=0:d=0.15,afade=t=out:st=${fadeOutStart}:d=0.45`,
      '-c:a', 'aac',
      '-b:a', '192k',
      '-shortest'
    );
  } else {
    args.push('-an');
  }

  args.push(
    '-c:v', 'libx264',
    '-preset', 'medium',
    '-crf', '20',
    '-pix_fmt', 'yuv420p',
    '-movflags', '+faststart',
    outMp4
  );
  return args;
}

async function main() {
  const args = parseArgs(process.argv);
  const buildDir = path.join(ROOT, 'build', args.job);
  const manifestPath = path.join(buildDir, 'manifest.json');
  const htmlPath = path.join(buildDir, 'index.html');

  if (!fs.existsSync(manifestPath) || !fs.existsSync(htmlPath)) {
    console.error(`ERROR: Missing build bundle. Run: python3 scripts/build_job.py --job ${args.job}`);
    process.exit(1);
  }

  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  const fps = args.fps > 0 ? args.fps : (args.preview ? 15 : (manifest.fps || 30));
  const totalDur = args.preview ? Math.min(manifest.total_duration, 6.0) : manifest.total_duration;
  const totalFrames = Math.max(1, Math.round(totalDur * fps));

  fs.mkdirSync(args.outDir, { recursive: true });
  const outMp4 = path.join(args.outDir, `${args.job}-reel.mp4`);
  const coverPng = path.join(args.outDir, `${args.job}-cover.png`);
  const srtOut = path.join(args.outDir, `${args.job}-captions.srt`);

  const executablePath = findSystemChrome();
  const browser = await chromium.launch({
    executablePath,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu', '--hide-scrollbars'],
  });

  try {
    const context = await browser.newContext({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
    const page = await context.newPage();

    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'load' });
    await page.evaluate(async () => {
      await document.fonts.ready;
      const imgs = Array.from(document.querySelectorAll('img'));
      await Promise.all(imgs.map((img) => img.complete ? Promise.resolve() : new Promise((r) => {
        img.addEventListener('load', r, { once: true });
        img.addEventListener('error', r, { once: true });
      })));
    });
    await page.waitForFunction(() => Boolean(window.__hf && window.__hf.ready), { timeout: 15000 });

    const ff = spawn('ffmpeg', buildFfmpegArgs(outMp4, fps, manifest.audio_file, totalDur), {
      stdio: ['pipe', 'ignore', 'pipe'],
    });
    let ffErr = '';
    ff.stderr.on('data', (chunk) => { ffErr += chunk.toString(); });

    const coverFrame = Math.round(Math.min(1.2, totalDur * 0.15) * fps);
    const t0 = Date.now();

    for (let i = 0; i < totalFrames; i++) {
      const t = i / fps;
      await page.evaluate((sec) => window.__hf.seek(sec), t);
      const buf = await page.screenshot({ type: 'png' });
      if (i === coverFrame) fs.writeFileSync(coverPng, buf);
      if (!ff.stdin.write(buf)) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
      if (i === 0 || (i + 1) % fps === 0 || i === totalFrames - 1) {
        const pct = (((i + 1) / totalFrames) * 100).toFixed(1);
        const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
        console.log(`[${pct}%] Frame ${i + 1}/${totalFrames} (t=${t.toFixed(2)}s) | ${elapsed}s elapsed`);
      }
    }

    ff.stdin.end();
    const exitCode = await new Promise((resolve) => ff.on('close', resolve));
    if (exitCode !== 0) {
      console.error(ffErr.slice(-1500));
      process.exit(exitCode || 1);
    }

    fs.copyFileSync(path.join(buildDir, 'captions.srt'), srtOut);
    console.log(`DONE: ${outMp4}`);
    console.log(`COVER: ${coverPng}`);
    console.log(`SRT: ${srtOut}`);
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
