(function () {
  'use strict';

  const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const easeOutCubic = (t) => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
  const easeInOutCubic = (t) => {
    t = clamp(t, 0, 1);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  };
  const easeOutBack = (t) => {
    t = clamp(t, 0, 1);
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
  };

  // Persian digits helper
  const toFaDigits = (n) =>
    String(n).replace(/\d/g, (d) => '۰۱۲۳۴۵۶۷۸۹'[Number(d)]);

  const state = {
    manifest: null,
    slideEls: [],
    transitionEdgeEl: null,
    activeWordEls: [],
    lastSlideIdx: -1,
    lastCaptionKey: '',
    ready: false,
  };

  function getRefs() {
    return {
      slidesLayer: document.getElementById('slides-layer'),
      progressFill: document.getElementById('progress-fill'),
      topicBadgeText: document.getElementById('topic-badge-text'),
      slideCounter: document.getElementById('slide-counter'),
      kicker: document.getElementById('slide-kicker'),
      title: document.getElementById('slide-title'),
      subtitle: document.getElementById('slide-subtitle'),
      titleAccent: document.getElementById('title-accent'),
      captionLine: document.getElementById('caption-line'),
      brandDomain: document.getElementById('brand-domain'),
      brandCta: document.getElementById('brand-cta'),
      stage: document.getElementById('stage'),
    };
  }

  function applyPalette(palette) {
    if (!palette) return;
    const root = document.documentElement.style;
    if (palette.navy) root.setProperty('--navy', palette.navy);
    if (palette.gold) root.setProperty('--gold', palette.gold);
    if (palette.turquoise) root.setProperty('--turquoise', palette.turquoise);
    if (palette.palm) root.setProperty('--palm', palette.palm);
    if (palette.cream) root.setProperty('--cream', palette.cream);
  }

  function buildSlides(manifest) {
    const refs = getRefs();
    refs.slidesLayer.innerHTML = '';
    state.slideEls = [];

    manifest.slides.forEach((s, i) => {
      const wrap = document.createElement('div');
      wrap.className = 'slide';
      wrap.dataset.index = String(i);
      wrap.style.zIndex = String(1 + i);

      const img = document.createElement('img');
      img.className = 'slide-img';
      img.src = s.image_src;
      img.alt = s.title || '';
      img.decoding = 'sync';
      wrap.appendChild(img);

      refs.slidesLayer.appendChild(wrap);
      state.slideEls.push({ wrap, img, data: s });
    });

    const edge = document.createElement('div');
    edge.className = 'transition-edge';
    refs.slidesLayer.appendChild(edge);
    state.transitionEdgeEl = edge;
  }

  function setConfig(manifest) {
    state.manifest = manifest;
    state.lastSlideIdx = -1;
    state.lastCaptionKey = '';

    applyPalette(manifest.palette);

    const refs = getRefs();
    refs.stage.dataset.compositionId = manifest.id || 'jonoobyar-reel';
    refs.stage.dataset.duration = String(manifest.total_duration);
    refs.stage.dataset.fps = String(manifest.fps || 30);

    refs.topicBadgeText.textContent = manifest.badge || 'جنوب‌یار';
    refs.brandDomain.textContent = manifest.brand_domain || 'jonoobyar.ir';
    refs.brandCta.textContent = manifest.cta || '';

    buildSlides(manifest);

    window.__hf.duration = manifest.total_duration;
    window.__hf.fps = manifest.fps || 30;
    window.__hf.ready = true;
    state.ready = true;

    seek(0);
  }

  function quantizeTime(rawT, manifest) {
    if (manifest.motion_style === 'stop_motion') {
      const stopFps = manifest.stop_motion_fps || 9;
      return Math.floor(rawT * stopFps) / stopFps;
    }
    return rawT;
  }

  function computeKenBurns(img, localProgress, idx, isStopMotion) {
    // Alternate gentle zoom-in / zoom-out & subtle directional pan
    const dir = idx % 2 === 0 ? 1 : -1;
    const eased = isStopMotion ? localProgress : easeInOutCubic(localProgress);
    const scale = dir === 1 ? lerp(1.01, 1.095, eased) : lerp(1.095, 1.015, eased);
    const panX = lerp(-1.2 * dir, 1.2 * dir, eased);
    const panY = lerp(0.8 * dir, -0.8 * dir, eased);
    const jitter = isStopMotion ? Math.sin(idx * 7.1 + localProgress * 19.0) * 0.22 : 0;
    img.style.transform = `translate(${panX + jitter}%, ${panY}%) scale(${scale.toFixed(4)})`;
  }

  function applyTransition(currObj, prevObj, transitionType, tp, edgeEl) {
    const p = easeInOutCubic(tp);
    edgeEl.style.opacity = '0';

    if (!prevObj || tp >= 1) {
      currObj.wrap.style.opacity = '1';
      currObj.wrap.style.transform = 'translateX(0px)';
      currObj.wrap.style.clipPath = 'none';
      return;
    }

    if (transitionType === 'crossfade') {
      prevObj.wrap.style.opacity = String(1 - p);
      prevObj.wrap.style.clipPath = 'none';
      prevObj.wrap.style.transform = 'translateX(0px)';
      currObj.wrap.style.opacity = String(p);
      currObj.wrap.style.clipPath = 'none';
      currObj.wrap.style.transform = 'translateX(0px)';
    } else if (transitionType === 'slide') {
      // RTL layered slide push with subtle shadow
      prevObj.wrap.style.opacity = '1';
      prevObj.wrap.style.clipPath = 'none';
      prevObj.wrap.style.transform = `translateX(${lerp(0, 260, p)}px)`;
      currObj.wrap.style.opacity = '1';
      currObj.wrap.style.clipPath = 'none';
      currObj.wrap.style.transform = `translateX(${lerp(-1080, 0, p)}px)`;
      edgeEl.style.opacity = String(Math.sin(p * Math.PI) * 0.9);
      edgeEl.style.left = `${lerp(0, 1080, p) - 64}px`;
    } else {
      // Crisp layered paper-cut wipe reveal (right-to-left for RTL feel)
      const pct = lerp(100, 0, p);
      prevObj.wrap.style.opacity = '1';
      prevObj.wrap.style.clipPath = 'none';
      prevObj.wrap.style.transform = 'translateX(0px)';
      currObj.wrap.style.opacity = '1';
      currObj.wrap.style.transform = 'translateX(0px)';
      currObj.wrap.style.clipPath = `inset(0 0 0 ${pct}%)`;
      edgeEl.style.opacity = String(Math.sin(p * Math.PI) * 0.95);
      edgeEl.style.left = `${(pct / 100) * 1080 - 24}px`;
    }
  }

  function renderHeadline(refs, slide, localT, totalSlides, idx) {
    if (state.lastSlideIdx !== idx) {
      state.lastSlideIdx = idx;
      refs.slideCounter.textContent = `${toFaDigits(idx + 1)} از ${toFaDigits(totalSlides)}`;
      refs.kicker.textContent = slide.kicker || '';
      refs.kicker.style.display = slide.kicker ? 'inline-block' : 'none';
      refs.title.textContent = slide.title || '';
      refs.subtitle.textContent = slide.subtitle || '';
      refs.subtitle.style.display = slide.subtitle ? 'block' : 'none';
    }

    const enterP = easeOutCubic(clamp(localT / 0.55, 0, 1));
    const exitStart = Math.max(0, slide.duration - 0.35);
    const exitP = localT > exitStart ? easeInOutCubic((localT - exitStart) / 0.35) : 0;
    const opacity = enterP * (1 - exitP * 0.85);

    const kP = easeOutBack(clamp(localT / 0.42, 0, 1));
    refs.kicker.style.opacity = String(opacity);
    refs.kicker.style.transform = `translateY(${lerp(18, 0, kP)}px)`;

    const tP = easeOutCubic(clamp((localT - 0.08) / 0.5, 0, 1));
    refs.title.style.opacity = String(tP * (1 - exitP * 0.85));
    refs.title.style.transform = `translateY(${lerp(30, 0, tP)}px)`;

    const sP = easeOutCubic(clamp((localT - 0.18) / 0.52, 0, 1));
    refs.subtitle.style.opacity = String(sP * (1 - exitP * 0.85));
    refs.subtitle.style.transform = `translateY(${lerp(24, 0, sP)}px)`;

    const aP = easeOutCubic(clamp((localT - 0.22) / 0.48, 0, 1));
    refs.titleAccent.style.transform = `scaleX(${aP})`;
    refs.titleAccent.style.opacity = String(opacity);
  }

  function renderCaptions(refs, slide, absT) {
    const words = slide.words || [];
    if (!words.length) {
      refs.captionLine.innerHTML = '';
      state.lastCaptionKey = '';
      return;
    }

    // Group words into readable chunks of ~6 words for clean kinetic rhythm
    const chunkSize = 7;
    let activeWordIdx = -1;
    for (let i = 0; i < words.length; i++) {
      if (absT >= words[i].start) activeWordIdx = i;
    }
    const displayIdx = Math.max(0, activeWordIdx);
    const chunkIdx = Math.floor(displayIdx / chunkSize);
    const startIdx = chunkIdx * chunkSize;
    const chunk = words.slice(startIdx, startIdx + chunkSize);
    const key = `${slide.index}:${chunkIdx}`;

    if (state.lastCaptionKey !== key) {
      state.lastCaptionKey = key;
      refs.captionLine.innerHTML = '';
      state.activeWordEls = chunk.map((w) => {
        const span = document.createElement('span');
        span.className = 'word';
        span.textContent = w.text;
        refs.captionLine.appendChild(span);
        return { el: span, word: w };
      });
    }

    // Animate each word cleanly (word-level keeps Persian ligatures intact)
    state.activeWordEls.forEach(({ el, word }) => {
      if (absT >= word.start && absT < word.end) {
        const wp = easeOutBack(clamp((absT - word.start) / 0.18, 0, 1));
        el.className = 'word active';
        el.style.opacity = '1';
        el.style.transform = `translateY(${lerp(8, -5, wp)}px) scale(${lerp(0.96, 1.07, wp)})`;
      } else if (absT >= word.end) {
        el.className = 'word past';
        el.style.opacity = '0.96';
        el.style.transform = 'translateY(0px) scale(1)';
      } else {
        const nearP = clamp((absT - (word.start - 0.35)) / 0.35, 0, 1);
        el.className = 'word future';
        el.style.opacity = String(lerp(0.45, 0.72, nearP));
        el.style.transform = `translateY(${lerp(12, 6, nearP)}px) scale(0.98)`;
      }
    });
  }

  function seek(rawTimeSec) {
    const manifest = state.manifest;
    if (!manifest || !manifest.slides.length) return;

    const total = manifest.total_duration;
    const absT = clamp(rawTimeSec, 0, total);
    const t = quantizeTime(absT, manifest);
    const refs = getRefs();

    // Update top progress bar
    const progress = total > 0 ? clamp(absT / total, 0, 1) : 0;
    refs.progressFill.style.width = `${(progress * 100).toFixed(3)}%`;

    // Find current slide index
    let idx = manifest.slides.length - 1;
    for (let i = 0; i < manifest.slides.length; i++) {
      const s = manifest.slides[i];
      if (t >= s.start && t < s.end) {
        idx = i;
        break;
      }
    }

    const slide = manifest.slides[idx];
    const localT = clamp(t - slide.start, 0, slide.duration);
    const localProgress = slide.duration > 0 ? localT / slide.duration : 0;
    const transDur = slide.transition_duration || manifest.transition_duration || 0.55;
    const transType = slide.transition || manifest.transition || 'wipe';
    const isStop = manifest.motion_style === 'stop_motion';

    // Update slide visibility & Ken Burns
    state.slideEls.forEach((obj, i) => {
      if (i === idx) {
        obj.wrap.style.visibility = 'visible';
        obj.wrap.style.zIndex = '10';
        computeKenBurns(obj.img, localProgress, i, isStop);
      } else if (i === idx - 1 && localT < transDur) {
        obj.wrap.style.visibility = 'visible';
        obj.wrap.style.zIndex = '9';
        computeKenBurns(obj.img, 1.0, i, isStop);
      } else {
        obj.wrap.style.visibility = 'hidden';
        obj.wrap.style.opacity = '0';
      }
    });

    const currObj = state.slideEls[idx];
    const prevObj = idx > 0 ? state.slideEls[idx - 1] : null;
    const tp = idx > 0 && transDur > 0 ? clamp(localT / transDur, 0, 1) : 1;
    applyTransition(currObj, prevObj, transType, tp, state.transitionEdgeEl);

    // Optional GSAP hook if user loads custom GSAP tweaks
    if (window.__hfCustomTick) {
      window.__hfCustomTick(t, absT, idx, localT);
    }

    renderHeadline(refs, slide, localT, manifest.slides.length, idx);
    renderCaptions(refs, slide, t);
  }

  window.__hf = {
    version: '1.0.0',
    engine: 'hyperframes-jonoobyar-rtl',
    ready: false,
    duration: 0,
    fps: 30,
    setConfig,
    seek,
  };

  // Auto-init if manifest embedded in HTML
  if (window.__REEL_MANIFEST__) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', () => setConfig(window.__REEL_MANIFEST__));
    } else {
      setConfig(window.__REEL_MANIFEST__);
    }
  }
})();
