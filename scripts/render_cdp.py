#!/usr/bin/env python3
"""Zero-npm-dependency deterministic Chromium (CDP) -> FFmpeg Reel renderer.

Connects to headless Chromium over Chrome DevTools Protocol using Python `websockets`,
steps window.__hf.seek(t) frame by frame, pipes PNG frames straight into FFmpeg stdin,
and cleanly mixes optional audio.wav / audio.mp3 from jobs/<slug>/.
"""

import argparse
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_chromium() -> str | None:
    env_p = os.environ.get("CHROMIUM_PATH")
    if env_p and os.path.exists(env_p):
        return env_p
    for c in ["chromium", "chromium-browser", "google-chrome", "/usr/bin/chromium", "/usr/bin/google-chrome"]:
        p = shutil.which(c) if not c.startswith("/") else (c if os.path.exists(c) else None)
        if p:
            return p
    return None


def build_ffmpeg_cmd(out_mp4: Path, fps: int, audio_file: str | None, total_duration: float) -> list[str]:
    cmd = [
        "ffmpeg", "-y",
        "-f", "image2pipe",
        "-vcodec", "png",
        "-framerate", str(fps),
        "-i", "-",
    ]
    if audio_file and os.path.exists(audio_file):
        fade_out_start = max(0.0, total_duration - 0.5)
        cmd += [
            "-i", audio_file,
            "-af", f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.3f}:d=0.45",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
        ]
    else:
        cmd += ["-an"]

    cmd += [
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    return cmd


async def render(args):
    build_dir = ROOT / "build" / args.job
    manifest_file = build_dir / "manifest.json"
    html_file = build_dir / "index.html"
    if not manifest_file.exists() or not html_file.exists():
        print(f"ERROR: Run scripts/build_job.py --job {args.job} first.", file=sys.stderr)
        sys.exit(1)

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    fps = args.fps if args.fps > 0 else int(manifest.get("fps", 30))
    total_dur = float(manifest["total_duration"])
    if args.max_duration > 0:
        total_dur = min(total_dur, args.max_duration)

    total_frames = max(1, int(round(total_dur * fps)))

    out_dir = Path(args.out_dir) if args.out_dir else (ROOT / "out")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = out_dir / f"{args.job}-reel.mp4"
    cover_png = out_dir / f"{args.job}-cover.png"

    chrome = find_chromium()
    if not chrome:
        raise RuntimeError("Chromium binary not found. Set CHROMIUM_PATH or install chromium.")

    port = free_port()
    proc = subprocess.Popen(
        [
            chrome,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--disable-software-rasterizer",
            "--hide-scrollbars",
            f"--remote-debugging-port={port}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    ff = None
    try:
        ws_url = None
        for _ in range(50):
            try:
                data = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1).read())
                if data:
                    ws_url = data[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Could not connect to Chromium DevTools port.")

        async with websockets.connect(ws_url, max_size=50 * 1024 * 1024) as ws:
            msg_id = 0

            async def send(method, params=None):
                nonlocal msg_id
                msg_id += 1
                await ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
                while True:
                    resp = json.loads(await ws.recv())
                    if resp.get("id") == msg_id:
                        if "error" in resp:
                            raise RuntimeError(resp["error"])
                        return resp.get("result", {})

            await send("Page.enable")
            await send("Emulation.setDeviceMetricsOverride", {
                "width": 1080, "height": 1920, "deviceScaleFactor": 1, "mobile": False
            })
            await send("Page.navigate", {"url": f"file://{html_file.resolve()}"})

            # Wait for fonts, images, and window.__hf.ready
            for _ in range(60):
                res = await send("Runtime.evaluate", {
                    "expression": "(async () => { await document.fonts.ready; return !!(window.__hf && window.__hf.ready); })()",
                    "awaitPromise": True,
                    "returnByValue": True,
                })
                if res.get("result", {}).get("value") is True:
                    break
                await asyncio.sleep(0.15)

            # Give decoded images a moment to paint
            await asyncio.sleep(0.3)

            if args.sample_frames:
                frames_dir = out_dir / f"{args.job}-frames"
                frames_dir.mkdir(parents=True, exist_ok=True)
                sample_times = [float(x) for x in args.sample_frames.split(",") if x.strip()]
                for i, t in enumerate(sample_times):
                    await send("Runtime.evaluate", {"expression": f"window.__hf.seek({t:.4f});"})
                    await asyncio.sleep(0.08)
                    shot = await send("Page.captureScreenshot", {"format": "png"})
                    fp = frames_dir / f"frame_{i + 1:02d}_{t:.2f}s.png"
                    fp.write_bytes(base64.b64decode(shot["data"]))
                    print(f"Saved sample frame: {fp}")
                return

            audio_file = manifest.get("audio_file")
            ff_cmd = build_ffmpeg_cmd(out_mp4, fps, audio_file, total_dur)
            ff = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

            cover_t = min(1.2, total_dur * 0.15)
            cover_frame = int(round(cover_t * fps))

            t0 = time.time()
            for frame_idx in range(total_frames):
                t = frame_idx / fps
                await send("Runtime.evaluate", {"expression": f"window.__hf.seek({t:.5f});"})
                shot = await send("Page.captureScreenshot", {"format": "png"})
                raw_png = base64.b64decode(shot["data"])
                if frame_idx == cover_frame:
                    cover_png.write_bytes(raw_png)
                ff.stdin.write(raw_png)
                if frame_idx == 0 or (frame_idx + 1) % max(1, fps) == 0 or frame_idx == total_frames - 1:
                    elapsed = time.time() - t0
                    pct = ((frame_idx + 1) / total_frames) * 100
                    print(f"[{pct:5.1f}%] Frame {frame_idx + 1}/{total_frames} (t={t:.2f}s) | {elapsed:.1f}s elapsed")

            ff.stdin.close()
            stderr_out = ff.stderr.read().decode("utf-8", errors="ignore")
            ret = ff.wait()
            if ret != 0:
                print(stderr_out[-1500:], file=sys.stderr)
                raise RuntimeError(f"FFmpeg exited with code {ret}")

            # Copy SRT alongside final MP4
            shutil.copy2(build_dir / "captions.srt", out_dir / f"{args.job}-captions.srt")
            print(f"DONE: {out_mp4} ({out_mp4.stat().st_size // 1024} KB)")
            print(f"COVER: {cover_png}")
            print(f"SRT: {out_dir / f'{args.job}-captions.srt'}")
    finally:
        if ff and ff.poll() is None:
            ff.kill()
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()


def main():
    parser = argparse.ArgumentParser(description="Render HyperFrames Reel using Chromium CDP + FFmpeg")
    parser.add_argument("--job", required=True)
    parser.add_argument("--fps", type=int, default=0)
    parser.add_argument("--max-duration", type=float, default=0.0, help="Optional cap in seconds for quick tests")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--sample-frames", default="", help="Comma-separated timestamps to save PNGs only")
    args = parser.parse_args()
    asyncio.run(render(args))


if __name__ == "__main__":
    main()
