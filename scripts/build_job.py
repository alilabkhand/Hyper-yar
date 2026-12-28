#!/usr/bin/env python3
"""Prepare a HyperFrames Reel build bundle from jobs/<slug>/job.json.

- Detects optional jobs/<slug>/audio.wav or audio.mp3 and measures duration via ffprobe.
- Syncs slide durations proportionally to audio (when sync_to_audio is enabled).
- Generates word-level kinetic caption timestamps (keeps Persian letters connected).
- Writes build/<slug>/manifest.json, build/<slug>/captions.srt, and self-contained build/<slug>/index.html.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def probe_audio_duration(audio_path: Path) -> float | None:
    if not audio_path or not audio_path.exists():
        return None
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        dur = float(out)
        return dur if dur > 0 else None
    except Exception:
        return None


def find_audio(job_dir: Path) -> Path | None:
    for candidate in ("audio.wav", "audio.mp3", "audio.m4a", "voiceover.wav", "voiceover.mp3"):
        p = job_dir / candidate
        if p.exists() and p.stat().st_size > 0:
            return p
    return None


def fmt_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_word_timings(text: str, start: float, end: float, lead_in: float = 0.25, tail_pad: float = 0.28):
    tokens = [t.strip() for t in text.split() if t.strip()]
    if not tokens:
        return []
    win_start = start + lead_in
    win_end = max(win_start + 0.4, end - tail_pad)
    span = win_end - win_start
    # Weight slightly by character length so longer Persian words hold naturally
    weights = [max(2.0, len(t) * 0.85 + 1.5) for t in tokens]
    total_w = sum(weights)
    cursor = win_start
    words = []
    for tok, w in zip(tokens, weights):
        dur = span * (w / total_w)
        words.append({
            "text": tok,
            "start": round(cursor, 3),
            "end": round(cursor + dur, 3),
        })
        cursor += dur
    return words


def main():
    parser = argparse.ArgumentParser(description="Build HyperFrames Reel job bundle")
    parser.add_argument("--job", required=True, help="Job slug under jobs/<slug>/")
    parser.add_argument("--motion-style", choices=["auto", "smooth", "stop_motion"], default="auto")
    parser.add_argument("--fps", type=int, default=0, help="Override FPS (default from job.json)")
    args = parser.parse_args()

    job_dir = ROOT / "jobs" / args.job
    job_file = job_dir / "job.json"
    if not job_file.exists():
        print(f"ERROR: Missing {job_file}", file=sys.stderr)
        sys.exit(1)

    cfg = json.loads(job_file.read_text(encoding="utf-8"))
    slides_cfg = cfg.get("slides", [])
    if not slides_cfg:
        print("ERROR: job.json must contain at least one slide", file=sys.stderr)
        sys.exit(1)

    build_dir = ROOT / "build" / args.job
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)
    (build_dir / "slides").mkdir(exist_ok=True)

    # Copy engine files into build/<slug>/ for a 100% standalone previewable bundle
    engine_dir = ROOT / "engine"
    shutil.copy2(engine_dir / "styles.css", build_dir / "styles.css")
    shutil.copy2(engine_dir / "timeline.js", build_dir / "timeline.js")
    vendor_src = engine_dir / "vendor"
    if vendor_src.exists():
        shutil.copytree(vendor_src, build_dir / "vendor", dirs_exist_ok=True)

    # Detect external audio
    audio_path = find_audio(job_dir)
    audio_dur = probe_audio_duration(audio_path) if audio_path else None
    sync_to_audio = cfg.get("sync_to_audio", True)

    raw_durs = [float(s.get("duration", 4.5)) for s in slides_cfg]
    raw_total = sum(raw_durs)

    if audio_dur and sync_to_audio and raw_total > 0:
        scale = audio_dur / raw_total
        durs = [max(1.2, d * scale) for d in raw_durs]
        # Re-normalize last slide so total matches audio exactly
        diff = audio_dur - sum(durs)
        durs[-1] = max(1.2, durs[-1] + diff)
        print(f"Audio detected: {audio_path.name} ({audio_dur:.2f}s) -> synced slide timings.")
    else:
        durs = raw_durs
        if audio_path and audio_dur:
            print(f"Audio detected: {audio_path.name} ({audio_dur:.2f}s) [explicit slide durations kept].")
        else:
            print(f"No external audio found -> silent video ({sum(durs):.2f}s).")

    motion_style = cfg.get("motion_style", "smooth")
    if args.motion_style != "auto":
        motion_style = args.motion_style

    fps = args.fps if args.fps > 0 else int(cfg.get("fps", 30))

    cursor = 0.0
    manifest_slides = []
    srt_lines = []

    for i, (sc, dur) in enumerate(zip(slides_cfg, durs)):
        img_rel = sc["image"]
        src_img = job_dir / img_rel
        if not src_img.exists():
            print(f"ERROR: Slide image not found: {src_img}", file=sys.stderr)
            sys.exit(1)
        dst_name = f"{i + 1:02d}{src_img.suffix.lower()}"
        shutil.copy2(src_img, build_dir / "slides" / dst_name)

        start = round(cursor, 3)
        end = round(cursor + dur, 3)
        cursor += dur

        caption_text = (sc.get("caption") or "").strip()
        words = build_word_timings(caption_text, start, end) if caption_text else []

        if caption_text:
            srt_lines.append(
                f"{i + 1}\n{fmt_srt_time(start + 0.15)} --> {fmt_srt_time(max(start + 0.8, end - 0.15))}\n{caption_text}\n"
            )

        manifest_slides.append({
            "index": i,
            "image_src": f"slides/{dst_name}",
            "kicker": sc.get("kicker", ""),
            "title": sc.get("title", ""),
            "subtitle": sc.get("subtitle", ""),
            "caption": caption_text,
            "transition": sc.get("transition", cfg.get("transition", "wipe")),
            "transition_duration": float(sc.get("transition_duration", cfg.get("transition_duration", 0.55))),
            "start": start,
            "end": end,
            "duration": round(dur, 3),
            "words": words,
        })

    total_duration = round(audio_dur if (audio_dur and sync_to_audio) else cursor, 3)

    manifest = {
        "id": cfg.get("id", args.job),
        "badge": cfg.get("badge", "جنوب‌یار"),
        "brand_domain": cfg.get("brand_domain", "jonoobyar.ir"),
        "cta": cfg.get("cta", ""),
        "fps": fps,
        "width": 1080,
        "height": 1920,
        "motion_style": motion_style,
        "stop_motion_fps": int(cfg.get("stop_motion_fps", 9)),
        "transition": cfg.get("transition", "wipe"),
        "transition_duration": float(cfg.get("transition_duration", 0.55)),
        "palette": cfg.get("palette", {}),
        "audio_file": str(audio_path.resolve()) if audio_path else None,
        "audio_duration": round(audio_dur, 3) if audio_dur else None,
        "total_duration": total_duration,
        "slides": manifest_slides,
    }

    (build_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (build_dir / "captions.srt").write_text("\n".join(srt_lines), encoding="utf-8")

    # Embed manifest directly into composition HTML so file:// opens cleanly without fetch/CORS errors
    template_html = (engine_dir / "composition.html").read_text(encoding="utf-8")
    embedded_script = f"<script>window.__REEL_MANIFEST__ = {json.dumps(manifest, ensure_ascii=False)};</script>"
    final_html = template_html.replace("<!--__MANIFEST_SCRIPT__-->", embedded_script)
    (build_dir / "index.html").write_text(final_html, encoding="utf-8")

    print(f"Built bundle: {build_dir}")
    print(f"Slides: {len(manifest_slides)} | Duration: {total_duration:.2f}s | FPS: {fps} | Motion: {motion_style}")
    print(f"SRT: {build_dir / 'captions.srt'}")


if __name__ == "__main__":
    main()
