#!/usr/bin/env python3
"""Generate 4 tasteful Jonoob-Yar layered paper-cut SVG sample slides (1080x1920 JPG).

Uses headless Chromium via Chrome DevTools Protocol (CDP) for crisp gradients and shadows,
then encodes to high-quality JPG with FFmpeg. Zero paid APIs or external assets.
"""

import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

W, H = 1080, 1920

COMMON_DEFS = """
  <defs>
    <filter id="paperShadow" x="-15%" y="-15%" width="130%" height="140%">
      <feDropShadow dx="0" dy="14" stdDeviation="16" flood-color="#07131E" flood-opacity="0.38"/>
    </filter>
    <filter id="softGlow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="34" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <linearGradient id="skyDawn" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#13293D"/>
      <stop offset="42%" stop-color="#1B425B"/>
      <stop offset="72%" stop-color="#00A896"/>
      <stop offset="100%" stop-color="#F4A226"/>
    </linearGradient>
    <linearGradient id="skyWind" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0D2234"/>
      <stop offset="48%" stop-color="#13293D"/>
      <stop offset="100%" stop-color="#0F5C4D"/>
    </linearGradient>
    <linearGradient id="skyStorm" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0A1B29"/>
      <stop offset="52%" stop-color="#13293D"/>
      <stop offset="84%" stop-color="#0F5C4D"/>
      <stop offset="100%" stop-color="#00A896"/>
    </linearGradient>
    <linearGradient id="skyNight" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#091826"/>
      <stop offset="45%" stop-color="#13293D"/>
      <stop offset="78%" stop-color="#008378"/>
      <stop offset="100%" stop-color="#1B425B"/>
    </linearGradient>
    <linearGradient id="goldSun" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FFD070"/>
      <stop offset="100%" stop-color="#F4A226"/>
    </linearGradient>
    <linearGradient id="creamCard" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#FAF6EE"/>
      <stop offset="100%" stop-color="#EDE4D2"/>
    </linearGradient>
  </defs>
"""

PALM_SVG = """
  <g transform="translate({tx},{ty}) rotate({rot}) scale({sc})">
    <path d="M-8,0 C-10,-120 12,-240 28,-360 L44,-356 C32,-230 14,-115 16,0 Z" fill="{color}" filter="url(#paperShadow)"/>
    <g transform="translate(36,-358)" fill="{color}">
      <path d="M0,0 C-70,-58 -158,-48 -220,10 C-148,-12 -74,-12 0,14 Z"/>
      <path d="M0,0 C-48,-88 -118,-118 -188,-96 C-120,-80 -58,-48 4,10 Z"/>
      <path d="M0,0 C20,-108 82,-148 164,-126 C100,-96 42,-58 6,8 Z"/>
      <path d="M0,0 C74,-72 164,-66 232,-12 C160,-30 82,-26 8,14 Z"/>
      <path d="M0,0 C90,-10 158,34 198,108 C142,58 78,24 6,16 Z"/>
      <path d="M0,0 C-88,-8 -152,32 -188,96 C-136,52 -74,22 -6,16 Z"/>
    </g>
  </g>
"""

SLIDE_1 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  {COMMON_DEFS}
  <rect width="{W}" height="{H}" fill="url(#skyDawn)"/>
  <circle cx="540" cy="640" r="290" fill="#F4A226" opacity="0.18" filter="url(#softGlow)"/>
  <circle cx="540" cy="640" r="195" fill="url(#goldSun)" filter="url(#paperShadow)"/>
  <circle cx="540" cy="640" r="142" fill="#FFE09C" opacity="0.38"/>
  <g filter="url(#paperShadow)" fill="#FAF6EE">
    <path d="M-40,430 Q120,350 280,420 Q380,360 470,430 L470,470 L-40,470 Z" opacity="0.92"/>
    <path d="M620,340 Q760,270 910,330 Q1010,280 1120,340 L1120,390 L620,390 Z" opacity="0.86"/>
  </g>
  <g transform="translate(540,640)" opacity="0.24" stroke="#13293D" stroke-width="3" fill="none">
    <circle r="245" stroke-dasharray="10 14"/>
    <path d="M0,-280 L0,-230 M0,230 L0,280 M-280,0 L-230,0 M230,0 L280,0"/>
  </g>
  <path d="M0,980 Q210,830 430,930 Q680,790 890,910 Q1000,850 1080,880 L1080,1920 L0,1920 Z" fill="#0F5C4D" filter="url(#paperShadow)"/>
  <path d="M0,1080 Q180,1010 360,1075 T720,1075 T1080,1060 L1080,1920 L0,1920 Z" fill="#00A896" filter="url(#paperShadow)"/>
  <path d="M0,1220 Q200,1140 420,1215 T840,1210 T1080,1190 L1080,1920 L0,1920 Z" fill="#008378" filter="url(#paperShadow)"/>
  <path d="M0,1360 Q180,1290 390,1360 T790,1350 T1080,1340 L1080,1920 L0,1920 Z" fill="#13293D" filter="url(#paperShadow)"/>
  <path d="M0,1510 Q240,1455 540,1520 T1080,1490 L1080,1920 L0,1920 Z" fill="#0B1B29" filter="url(#paperShadow)"/>
  {PALM_SVG.format(tx=130, ty=1260, rot=6, sc=0.95, color="#13293D")}
  {PALM_SVG.format(tx=950, ty=1290, rot=-8, sc=1.08, color="#0B1B29")}
  <g fill="#F4A226" opacity="0.58">
    <rect x="400" y="1115" width="280" height="8" rx="4"/>
    <rect x="455" y="1142" width="170" height="6" rx="3"/>
    <rect x="495" y="1166" width="90" height="5" rx="2.5"/>
  </g>
</svg>"""

SLIDE_2 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  {COMMON_DEFS}
  <rect width="{W}" height="{H}" fill="url(#skyWind)"/>
  <g fill="none" stroke-linecap="round" filter="url(#paperShadow)">
    <path d="M-80,320 C180,260 360,460 660,360 C840,300 960,210 1160,240" stroke="#00A896" stroke-width="26" opacity="0.82"/>
    <path d="M-80,470 C240,420 420,620 740,510 C910,450 1000,360 1180,390" stroke="#FAF6EE" stroke-width="18" opacity="0.88"/>
    <path d="M-80,650 C200,590 460,790 790,660 C950,595 1040,520 1180,550" stroke="#F4A226" stroke-width="22" opacity="0.92"/>
    <path d="M-80,820 C190,770 430,960 720,860 C900,800 990,720 1180,740" stroke="#00A896" stroke-width="14" opacity="0.65"/>
  </g>
  <g transform="translate(540,740)" filter="url(#paperShadow)">
    <circle r="215" fill="#FAF6EE" opacity="0.1"/>
    <circle r="170" fill="none" stroke="#FAF6EE" stroke-width="4" opacity="0.45" stroke-dasharray="12 10"/>
    <g transform="rotate(-42)">
      <path d="M0,-150 L44,24 L0,-8 L-44,24 Z" fill="#F4A226"/>
      <path d="M0,150 L36,-20 L0,8 L-36,-20 Z" fill="#00A896" opacity="0.85"/>
    </g>
    <circle r="18" fill="#FAF6EE"/>
    <circle r="8" fill="#13293D"/>
  </g>
  <path d="M0,1080 Q280,990 560,1095 T1080,1040 L1080,1920 L0,1920 Z" fill="#0F5C4D" filter="url(#paperShadow)"/>
  <path d="M0,1240 Q260,1150 530,1255 T1080,1200 L1080,1920 L0,1920 Z" fill="#00A896" filter="url(#paperShadow)"/>
  <path d="M0,1390 Q240,1315 510,1405 T1080,1350 L1080,1920 L0,1920 Z" fill="#13293D" filter="url(#paperShadow)"/>
  <path d="M0,1540 Q300,1480 600,1555 T1080,1510 L1080,1920 L0,1920 Z" fill="#091826" filter="url(#paperShadow)"/>
  {PALM_SVG.format(tx=200, ty=1290, rot=24, sc=1.05, color="#091826")}
  {PALM_SVG.format(tx=390, ty=1310, rot=28, sc=0.78, color="#13293D")}
  {PALM_SVG.format(tx=870, ty=1285, rot=19, sc=0.88, color="#0F5C4D")}
</svg>"""

SLIDE_3 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  {COMMON_DEFS}
  <rect width="{W}" height="{H}" fill="url(#skyStorm)"/>
  <g filter="url(#paperShadow)">
    <path d="M-40,280 Q140,190 320,275 Q500,180 690,265 Q870,195 1120,270 L1120,410 L-40,410 Z" fill="#1C3A52"/>
    <path d="M-40,380 Q210,300 440,375 Q700,295 920,365 Q1020,330 1120,360 L1120,490 L-40,490 Z" fill="#13293D" opacity="0.92"/>
  </g>
  <circle cx="805" cy="545" r="88" fill="#FAF6EE" opacity="0.2" filter="url(#softGlow)"/>
  <circle cx="805" cy="545" r="64" fill="url(#creamCard)"/>
  <path d="M0,980 Q160,840 310,960 Q480,1040 670,920 Q880,790 1080,940 L1080,1920 L0,1920 Z" fill="#0F5C4D" filter="url(#paperShadow)"/>
  <path d="M0,1110 Q190,940 380,1100 Q540,1210 740,1050 Q920,910 1080,1070 L1080,1920 L0,1920 Z" fill="#00A896" filter="url(#paperShadow)"/>
  <path d="M90,1020 Q180,975 260,1030" fill="none" stroke="#FAF6EE" stroke-width="10" stroke-linecap="round" opacity="0.88"/>
  <path d="M680,1035 Q790,965 890,1025" fill="none" stroke="#FAF6EE" stroke-width="10" stroke-linecap="round" opacity="0.85"/>
  <g transform="translate(470,930) rotate(-10)" filter="url(#paperShadow)">
    <path d="M-125,0 L135,0 L95,54 L-90,54 Z" fill="#13293D"/>
    <path d="M-108,14 L118,14 L108,26 L-98,26 Z" fill="#F4A226"/>
    <rect x="-8" y="-210" width="12" height="215" fill="#13293D"/>
    <path d="M4,-195 Q110,-120 120,-24 L6,-36 Z" fill="#FAF6EE"/>
    <path d="M-12,-160 Q-84,-105 -88,-32 L-10,-42 Z" fill="#EDE4D2"/>
  </g>
  <path d="M0,1260 Q220,1120 460,1255 Q720,1360 940,1215 Q1020,1170 1080,1220 L1080,1920 L0,1920 Z" fill="#007A70" filter="url(#paperShadow)"/>
  <path d="M0,1410 Q240,1300 490,1410 T1080,1390 L1080,1920 L0,1920 Z" fill="#13293D" filter="url(#paperShadow)"/>
  <path d="M0,1550 Q260,1485 540,1555 T1080,1525 L1080,1920 L0,1920 Z" fill="#07131E" filter="url(#paperShadow)"/>
</svg>"""

SLIDE_4 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  {COMMON_DEFS}
  <rect width="{W}" height="{H}" fill="url(#skyNight)"/>
  <g fill="#FAF6EE">
    <circle cx="160" cy="240" r="4" opacity="0.9"/>
    <circle cx="290" cy="180" r="3" opacity="0.7"/>
    <circle cx="440" cy="290" r="5" opacity="0.95"/>
    <circle cx="660" cy="210" r="3.5" opacity="0.8"/>
    <circle cx="880" cy="260" r="4.5" opacity="0.9"/>
    <circle cx="940" cy="400" r="3" opacity="0.75"/>
    <circle cx="220" cy="440" r="3.5" opacity="0.7"/>
    <circle cx="760" cy="390" r="4" opacity="0.85"/>
    <circle cx="520" cy="420" r="2.8" opacity="0.65"/>
  </g>
  <circle cx="540" cy="560" r="185" fill="#F4A226" opacity="0.14" filter="url(#softGlow)"/>
  <g transform="translate(540,560)" filter="url(#paperShadow)">
    <path d="M-20,-120 A120,120 0 1,0 105,70 A96,96 0 1,1 -20,-120 Z" fill="url(#goldSun)"/>
  </g>
  <path d="M0,1040 Q270,985 540,1040 T1080,1025 L1080,1920 L0,1920 Z" fill="#0F5C4D" filter="url(#paperShadow)"/>
  <path d="M0,1170 Q270,1125 540,1170 T1080,1155 L1080,1920 L0,1920 Z" fill="#00A896" filter="url(#paperShadow)"/>
  <path d="M0,1310 Q270,1275 540,1310 T1080,1295 L1080,1920 L0,1920 Z" fill="#13293D" filter="url(#paperShadow)"/>
  <path d="M0,1470 Q270,1440 540,1475 T1080,1460 L1080,1920 L0,1920 Z" fill="#091826" filter="url(#paperShadow)"/>
  <g fill="#F4A226" opacity="0.52">
    <rect x="425" y="1090" width="230" height="7" rx="3.5"/>
    <rect x="460" y="1116" width="160" height="6" rx="3"/>
    <rect x="488" y="1140" width="104" height="5" rx="2.5"/>
    <rect x="510" y="1162" width="60" height="4" rx="2"/>
  </g>
  {PALM_SVG.format(tx=110, ty=1230, rot=5, sc=0.92, color="#091826")}
  {PALM_SVG.format(tx=970, ty=1240, rot=-6, sc=0.98, color="#091826")}
  <circle cx="540" cy="1005" r="9" fill="#FAF6EE" opacity="0.9"/>
  <circle cx="540" cy="1005" r="24" fill="none" stroke="#F4A226" stroke-width="3" opacity="0.6"/>
</svg>"""

SLIDES = [
    ("01.jpg", SLIDE_1),
    ("02.jpg", SLIDE_2),
    ("03.jpg", SLIDE_3),
    ("04.jpg", SLIDE_4),
]

def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def find_chromium():
    for c in ["chromium", "chromium-browser", "google-chrome", "/usr/bin/chromium", "/usr/bin/google-chrome"]:
        p = shutil.which(c) if not c.startswith("/") else (c if os.path.exists(c) else None)
        if p:
            return p
    return None

async def render_all(out_dir: Path):
    chrome = find_chromium()
    if not chrome:
        raise RuntimeError("Chromium not found")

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
    try:
        # Wait for DevTools target endpoint
        ws_url = None
        for _ in range(40):
            try:
                data = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1).read())
                if data:
                    ws_url = data[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Failed to connect to Chromium DevTools")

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
                "width": W, "height": H, "deviceScaleFactor": 1, "mobile": False
            })

            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                for name, svg in SLIDES:
                    html_file = tmp_path / f"{name}.html"
                    png_file = tmp_path / f"{name}.png"
                    jpg_file = out_dir / name
                    html_file.write_text(
                        f"<!doctype html><html><head><meta charset='utf-8'>"
                        f"<style>html,body{{margin:0;padding:0;width:{W}px;height:{H}px;overflow:hidden;background:#13293D;}}</style>"
                        f"</head><body>{svg}</body></html>",
                        encoding="utf-8",
                    )
                    await send("Page.navigate", {"url": f"file://{html_file.resolve()}"})
                    await asyncio.sleep(0.35)
                    shot = await send("Page.captureScreenshot", {"format": "png"})
                    png_file.write_bytes(base64.b64decode(shot["data"]))
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", str(png_file), "-q:v", "3", str(jpg_file)],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    print(f"Generated {jpg_file} ({jpg_file.stat().st_size // 1024} KB)")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()

def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("jobs/daryayar-shamal/slides")
    out_dir.mkdir(parents=True, exist_ok=True)
    asyncio.run(render_all(out_dir))

if __name__ == "__main__":
    main()
