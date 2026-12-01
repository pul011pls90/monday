/* MONDAY (@monday_edc) — Demo Brand Book 2026 · zero-dependency interactions */
(function () {
  'use strict';

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var html = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var XMLNS = 'xmlns="http://www.w3.org/2000/svg"';

  /* ======================================================================
     LOGO BUILDERS — the mark is plain vector shapes + one text node
     ====================================================================== */
  var MODES = {
    light: { bg: '#141518', ink: '#F7F8FA', ring: false },
    dark:  { bg: '#141518', ink: '#F7F8FA', ring: true },
    rev:   { bg: '#F7F8FA', ink: '#141518', ring: false }
  };
  var WM = 'font-size="27.8" text-anchor="middle" textLength="140" lengthAdjust="spacing"';

  function markInner(mode) {
    if (mode === 'auto') {
      return '<circle cx="100" cy="100" r="100" style="fill:var(--badge)"/>' +
        '<circle cx="100" cy="100" r="99" fill="none" stroke-width="2" style="stroke:var(--badge-ring)"/>' +
        '<text x="100" y="110" class="disp" ' + WM + ' style="fill:var(--badge-ink)">MONDAY</text>';
    }
    var m = MODES[mode] || MODES.light;
    return '<circle cx="100" cy="100" r="100" fill="' + m.bg + '"/>' +
      (m.ring ? '<circle cx="100" cy="100" r="99" fill="none" stroke="#F7F8FA" stroke-opacity=".3" stroke-width="2"/>' : '') +
      '<text x="100" y="110" class="disp" ' + WM + ' fill="' + m.ink + '">MONDAY</text>';
  }
  function svgWrap(vb, inner, label) {
    return '<svg viewBox="' + vb + '" ' + XMLNS + ' role="img" aria-label="' + label + '">' + inner + '</svg>';
  }
  function lockH(mode) {
    var ink = mode === 'dark' ? '#F7F8FA' : '#141518';
    return svgWrap('0 0 620 200', markInner(mode) +
      '<text x="240" y="108" class="disp" font-size="78" fill="' + ink + '" textLength="380" lengthAdjust="spacing">MONDAY</text>' +
      '<text x="242" y="152" class="ui" font-size="19" font-weight="600" letter-spacing="5" fill="' + ink + '" fill-opacity=".55">MATH &amp; EXAM PREP</text>',
      'MONDAY horizontal lockup');
  }
  function lockS(mode) {
    var ink = mode === 'dark' ? '#F7F8FA' : '#141518';
    return svgWrap('0 0 380 344', '<g transform="translate(90 0)">' + markInner(mode) + '</g>' +
      '<text x="0" y="296" class="disp" font-size="78" fill="' + ink + '" textLength="380" lengthAdjust="spacing">MONDAY</text>' +
      '<text x="190" y="334" class="ui" font-size="19" font-weight="600" letter-spacing="5" fill="' + ink + '" fill-opacity=".55" text-anchor="middle">MATH &amp; EXAM PREP</text>',
      'MONDAY stacked lockup');
  }
  function buildLogos() {
    $$('[data-mark]').forEach(function (g) { g.innerHTML = markInner(g.getAttribute('data-mark')); });
    $$('[data-lg]').forEach(function (el) {
      var p = el.getAttribute('data-lg').split(':'), t = p[0], m = p[1];
      el.innerHTML = t === 'h' ? lockH(m) : t === 's' ? lockS(m) : svgWrap('0 0 200 200', markInner(m), 'MONDAY logo');
    });
  }

  /* ======================================================================
     TOAST + CLIPBOARD
     ====================================================================== */
  var toastEl = $('#toast'), toastTxt = $('#toastTxt'), toastT;
  function toast(msg) {
    toastTxt.textContent = msg; toastEl.classList.add('on');
    clearTimeout(toastT); toastT = setTimeout(function () { toastEl.classList.remove('on'); }, 1800);
  }
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext !== false) {
      return navigator.clipboard.writeText(text).catch(function () { return fallbackCopy(text); });
    }
    return Promise.resolve(fallbackCopy(text));
  }
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;opacity:0;top:0;left:0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
  }

  /* ======================================================================
     THEME — Night (default) / Day
     ====================================================================== */
  var themeBtn = $('#themeToggle'), ttLabel = $('#ttLabel'), themeT;
  function currentTheme() { return html.getAttribute('data-theme') === 'day' ? 'day' : 'night'; }
  function syncThemeUI() {
    var t = currentTheme();
    themeBtn.setAttribute('aria-checked', String(t === 'night'));
    themeBtn.setAttribute('aria-label', (t === 'night' ? 'Night' : 'Day') + ' mode. Switch to ' + (t === 'night' ? 'Day' : 'Night') + ' mode');
    ttLabel.textContent = t === 'night' ? 'Night' : 'Day';
    $$('[data-apply]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-apply') === t)); });
  }
  function setTheme(t) {
    if (t === currentTheme()) return;
    html.classList.add('theming');
    html.setAttribute('data-theme', t);
    try { localStorage.setItem('monday-theme', t); } catch (e) {}
    syncThemeUI();
    clearTimeout(themeT); themeT = setTimeout(function () { html.classList.remove('theming'); }, 750);
  }
  themeBtn.addEventListener('click', function () { setTheme(currentTheme() === 'night' ? 'day' : 'night'); });

  /* ======================================================================
     CHAPTER NAV · scroll-spy · keyboard
     ====================================================================== */
  var secs = $$('.chapter'), navLinks = $$('#navCh a'), progress = $('#progress'), lock = null, lockT;
  function curIndex() {
    var y = window.scrollY + window.innerHeight * 0.38, idx = 0;
    secs.forEach(function (s, k) { if (s.offsetTop <= y) idx = k; });
    return idx;
  }
  function go(i) {
    i = Math.max(0, Math.min(secs.length - 1, i));
    lock = i; clearTimeout(lockT); lockT = setTimeout(function () { lock = null; }, 1100);
    window.scrollTo({ top: secs[i].offsetTop, behavior: reduce ? 'auto' : 'smooth' });
    paint(i);
  }
  function paint(i) {
    navLinks.forEach(function (a, k) { if (k === i) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
  }
  var ticking = false;
  function onScroll() {
    if (ticking) return; ticking = true;
    requestAnimationFrame(function () {
      ticking = false;
      var max = document.documentElement.scrollHeight - window.innerHeight;
      progress.style.transform = 'scaleX(' + (max > 0 ? Math.min(1, window.scrollY / max) : 0) + ')';
      paint(lock !== null ? lock : curIndex());
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

  // Intercept in-page chapter links so the scroll target is exact and smooth
  $$('a[href^="#ch"]').forEach(function (a) {
    a.addEventListener('click', function (e) {
      var n = parseInt(a.getAttribute('href').replace('#ch', ''), 10);
      if (!isNaN(n)) { e.preventDefault(); go(n - 1); history.replaceState(null, '', '#ch' + n); }
    });
  });

  window.addEventListener('keydown', function (e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    var t = e.target && e.target.tagName;
    if (t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT') return;
    var base = lock !== null ? lock : curIndex();
    if (e.key === 'ArrowRight') { e.preventDefault(); go(base + 1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); go(base - 1); }
    else if (/^[1-8]$/.test(e.key)) { go(parseInt(e.key, 10) - 1); }
    else if (e.key === 't' || e.key === 'T') { setTheme(currentTheme() === 'night' ? 'day' : 'night'); }
  });

  /* Reveal on scroll */
  function initReveal() {
    var els = $$('.rv');
    if (!('IntersectionObserver' in window)) { els.forEach(function (el) { el.classList.add('in'); }); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
    }, { rootMargin: '0px 0px -6% 0px', threshold: 0.06 });
    els.forEach(function (el) { io.observe(el); });
  }

  /* ======================================================================
     04 · COLOR — ratio bars + swatches
     ====================================================================== */
  var RATIOS = [
    { id: 'night', title: 'Night Mode', label: '60 · 30 · 10', segs: [
      { pct: 60, name: 'Surface', hex: '#121316 · #1A1C21', copy: '#121316', fg: '#F7F8FA', subs: [['#121316', 44], ['#1A1C21', 16]],
        desc: 'Soft low-contrast black for page surface (#121316) and elevated cards (#1A1C21). Never harsh #000000.' },
      { pct: 30, name: 'Ink', hex: '#F7F8FA · #FFFFFF', copy: '#F7F8FA', fg: '#141518', subs: [['#F7F8FA', 24], ['#FFFFFF', 6]],
        desc: 'Crisp white for primary text (#F7F8FA). Pure #FFFFFF is reserved for highlights and key figures.' },
      { pct: 10, name: 'Accent', hex: '#FF4D9D · #4CC9F0', copy: '#FF4D9D', fg: '#141518', subs: [['#FF4D9D', 5], ['#4CC9F0', 5]],
        desc: 'Soft Neon Pink and Cyan. Focus states, data points and reference lines only.' }
    ] },
    { id: 'day', title: 'Day Mode', label: '70 · 20 · 10', segs: [
      { pct: 70, name: 'Surface', hex: '#FFFFFF · #F6F7F9', copy: '#FFFFFF', fg: '#141518', subs: [['#FFFFFF', 50], ['#F6F7F9', 20]],
        desc: 'Main white (#FFFFFF) with a quiet mist (#F6F7F9) for cards and panels. High whitespace.' },
      { pct: 20, name: 'Ink', hex: '#141518', copy: '#141518', fg: '#F7F8FA', subs: [['#141518', 20]],
        desc: 'Deep low-glare black for text, the logo badge and strong graphic anchors.' },
      { pct: 10, name: 'Accent', hex: '#FF4D9D · #4CC9F0', copy: '#FF4D9D', fg: '#141518', subs: [['#FF4D9D', 5], ['#4CC9F0', 5]],
        desc: 'The same pink and cyan mix as Night. Identical accents keep the brand recognizable in both modes.' }
    ] }
  ];

  function buildRatios() {
    var root = $('#ratios'); if (!root) return;
    root.innerHTML = RATIOS.map(function (r) {
      return '<div class="ratio rv" data-ratio="' + r.id + '">' +
        '<div class="ratio-head"><h3>' + r.title + '</h3><div class="rr"><span class="cap">' + r.label + '</span>' +
        '<button class="link-btn" data-apply="' + r.id + '" aria-pressed="false">Preview ' + (r.id === 'night' ? 'night' : 'day') + '</button></div></div>' +
        '<div class="ratio-bar">' + r.segs.map(function (s, i) {
          return '<button class="seg" data-i="' + i + '" style="--w:' + s.pct + ';color:' + s.fg + '" aria-label="' + s.name + ' ' + s.pct + ' percent, ' + s.hex + '">' +
            '<span class="subs">' + s.subs.map(function (u) { return '<i style="--sw:' + u[1] + ';background:' + u[0] + '"></i>'; }).join('') + '</span>' +
            '<span class="pct">' + s.pct + '%</span><span class="nm">' + s.name + '</span></button>';
        }).join('') + '</div>' +
        '<div class="ratio-read" aria-live="polite"><b>Hover or focus a segment</b><span>Click a segment to copy its primary hex.</span></div></div>';
    }).join('');

    $$('.ratio', root).forEach(function (box, bi) {
      var r = RATIOS[bi], read = $('.ratio-read', box);
      var def = read.innerHTML;
      function show(i) {
        var s = r.segs[i];
        read.innerHTML = '<b>' + s.name + ' · ' + s.pct + '%</b><span>' + s.desc + ' <span class="hx">' + s.hex + '</span></span>';
      }
      $$('.seg', box).forEach(function (b) {
        var i = +b.getAttribute('data-i');
        b.addEventListener('mouseenter', function () { show(i); });
        b.addEventListener('focus', function () { show(i); });
        b.addEventListener('click', function () { copyText(r.segs[i].copy); toast('Copied ' + r.segs[i].copy); });
      });
      $('.ratio-bar', box).addEventListener('mouseleave', function () { read.innerHTML = def; });
    });
    $$('[data-apply]').forEach(function (b) { b.addEventListener('click', function () { setTheme(b.getAttribute('data-apply')); }); });
  }

  var SW = [
    { g: 'Primary Surfaces', d: 'Soft, low-contrast planes. Night uses #121316 and #1A1C21; Day uses #FFFFFF and #F6F7F9.', items: [
      ['Night Surface', 'Page background, Night', '#121316', '≈ Black 6 C', 'Night'],
      ['Night Elevated', 'Cards and sheets, Night', '#1A1C21', '≈ 433 C', 'Night'],
      ['Day White', 'Page background, Day', '#FFFFFF', '≈ White', 'Day'],
      ['Day Mist', 'Cards and panels, Day', '#F6F7F9', '≈ 663 C', 'Day'] ] },
    { g: 'Text / Ink', d: 'Primary text and the logo badge. Never #000000.', items: [
      ['Night Ink', 'Primary text on dark', '#F7F8FA', '≈ Cool Gray 1 C', 'Night'],
      ['Highlight White', 'Highlights and key figures', '#FFFFFF', '≈ White', 'Night'],
      ['Day Ink', 'Primary text on light, logo badge', '#141518', '≈ Black 6 C', 'Day'] ] },
    { g: 'Brand Focus Accents', d: 'The 10%. Identical in Night and Day. They point; they never decorate.', items: [
      ['Soft Neon Pink', 'Key data points, spark, focus', '#FF4D9D', '≈ 806 C', 'Accent'],
      ['Light Blue / Cyan', 'Reference lines, progress, guides', '#4CC9F0', '≈ 2985 C', 'Accent'] ] },
    { g: 'Strict UI State Colors', d: 'Functional states only. Green for success and the active primary button; red for critical errors and alerts, used sparingly.', items: [
      ['Success Green', 'Active buttons, success', '#22C55E', '≈ 354 C', 'State'],
      ['Critical Red', 'Errors and alerts only', '#EF4444', '≈ 485 C', 'State'] ] }
  ];
  function rgbOf(h) { return [1, 3, 5].map(function (i) { return parseInt(h.substr(i, 2), 16); }); }
  function cmykOf(rgb) {
    var r = rgb[0] / 255, g = rgb[1] / 255, b = rgb[2] / 255, k = 1 - Math.max(r, g, b);
    if (k >= 1) return [0, 0, 0, 100];
    return [(1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k].map(function (v) { return Math.round(v * 100); });
  }
  function lum(rgb) { return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255; }

  function buildSwatches() {
    var root = $('#swatches'); if (!root) return;
    root.innerHTML = SW.map(function (grp) {
      return '<div class="sw-group"><div class="sw-group-h"><h3>' + grp.g + '</h3><p>' + grp.d + '</p></div><div class="sw-grid">' +
        grp.items.map(function (it, n) {
          var rgb = rgbOf(it[2]), c = cmykOf(rgb), tc = lum(rgb) > 0.55 ? '#141518' : '#F7F8FA';
          return '<article class="sw rv" style="--d:' + (n * 0.06).toFixed(2) + 's">' +
            '<div class="sw-chip" style="background:' + it[2] + ';--tc:' + tc + '"><span class="sw-tag">' + it[4] + '</span></div>' +
            '<div class="sw-body"><h4>' + it[0] + '</h4><p class="sw-role">' + it[1] + '</p>' +
            '<button class="sw-hex" data-copy="' + it[2] + '" aria-label="Copy ' + it[2] + '"><span>' + it[2] + '</span>' +
            '<svg viewBox="0 0 14 14" aria-hidden="true"><rect x="4.5" y="4.5" width="7" height="7" rx="1.5"/><path d="M9.5 4.5V3A1.5 1.5 0 0 0 8 1.5H3A1.5 1.5 0 0 0 1.5 3v5A1.5 1.5 0 0 0 3 9.5h1.5"/></svg></button>' +
            '<dl><div><dt>RGB</dt><dd>' + rgb.join(' · ') + '</dd></div><div><dt>CMYK</dt><dd>' + c.join(' · ') + '</dd></div><div><dt>Pantone</dt><dd>' + it[3] + '</dd></div></dl></div></article>';
        }).join('') + '</div></div>';
    }).join('') + '<p class="cap" style="margin-top:28px;text-transform:none;letter-spacing:.02em;font-size:12px">CMYK and Pantone values are nearest-match starting points for print briefs. Always proof against a physical swatch.</p>';

    $$('.sw-hex', root).forEach(function (b) {
      b.addEventListener('click', function () {
        var v = b.getAttribute('data-copy'); copyText(v); toast('Copied ' + v);
        b.classList.add('ok'); setTimeout(function () { b.classList.remove('ok'); }, 1100);
      });
    });
  }

  /* ======================================================================
     05 · TYPOGRAPHY — font status + study-UI quiz
     ====================================================================== */
  function fontStatus() {
    var el = $('#fontStatus'); if (!el) return;
    var label = $('span', el);
    function fallback() { el.classList.remove('ok'); label.textContent = 'Fallback active · mount fonts/RaptorV3-ExtraBold.woff2'; el.title = 'Raptor V3 Extra Bold is not mounted. Plus Jakarta Sans 800 / Syne 800 are standing in.'; }
    if (!document.fonts || !document.fonts.load) { fallback(); return; }
    document.fonts.load('800 24px "Raptor V3"').then(function (r) {
      if (r && r.length) { el.classList.add('ok'); label.textContent = 'Raptor V3 Extra Bold · loaded'; } else fallback();
    }).catch(fallback);
  }
  function quiz() {
    var box = $('#quiz'), fb = $('#quizFb'); if (!box) return;
    $$('.opt', box).forEach(function (b) {
      b.addEventListener('click', function () {
        $$('.opt', box).forEach(function (o) { o.classList.remove('right', 'wrong'); });
        if (b.getAttribute('data-a') === 'a') { b.classList.add('right'); fb.textContent = 'Correct. 3x − 2x = −5 − 7, so x = −12.'; }
        else { b.classList.add('wrong'); fb.textContent = 'Not quite. Subtract 2x from both sides, then subtract 7.'; }
      });
    });
  }

  /* ======================================================================
     07 · INSTAGRAM POSTERS — alternating dark / light, 400×400 vector
     ====================================================================== */
  var PAL = {
    d: { bg: '#121316', ink: '#F7F8FA', ln: 'rgba(247,248,250,.16)', mode: 'dark' },
    l: { bg: '#F6F7F9', ink: '#141518', ln: 'rgba(20,21,24,.16)', mode: 'light' }
  };
  function P(c, body, label) {
    return '<svg viewBox="0 0 400 400" ' + XMLNS + ' role="img" aria-label="' + label + '"><rect width="400" height="400" fill="' + c.bg + '"/>' + body + '</svg>';
  }
  function DT(c, x, y, s, t, o) {
    o = o || {};
    return '<text x="' + x + '" y="' + y + '" class="disp" font-size="' + s + '" fill="' + (o.fill || c.ink) + '"' +
      (o.fo ? ' fill-opacity="' + o.fo + '"' : '') + (o.a ? ' text-anchor="' + o.a + '"' : '') +
      ' letter-spacing="' + (o.ls !== undefined ? o.ls : (-s * 0.03).toFixed(2)) + '">' + t + '</text>';
  }
  function UT(c, x, y, s, t, o) {
    o = o || {};
    return '<text x="' + x + '" y="' + y + '" class="ui" font-size="' + s + '" font-weight="' + (o.w || 500) + '" fill="' + c.ink + '" fill-opacity="' + (o.fo !== undefined ? o.fo : 0.6) + '"' +
      (o.a ? ' text-anchor="' + o.a + '"' : '') + (o.ls ? ' letter-spacing="' + o.ls + '"' : '') + '>' + t + '</text>';
  }
  function spark(cx, cy, R, attrs) {
    return '<path d="M' + cx + ' ' + (cy - R) + 'Q' + cx + ' ' + cy + ' ' + (cx + R) + ' ' + cy + 'Q' + cx + ' ' + cy + ' ' + cx + ' ' + (cy + R) +
      'Q' + cx + ' ' + cy + ' ' + (cx - R) + ' ' + cy + 'Q' + cx + ' ' + cy + ' ' + cx + ' ' + (cy - R) + 'Z" ' + attrs + '/>';
  }
  function cap(c, t) { return UT(c, 36, 48, 10.5, t, { w: 600, ls: 3.2, fo: 0.6 }); }
  function foot(c, n) { return '<line x1="36" y1="344" x2="364" y2="344" stroke="' + c.ln + '"/>' + UT(c, 36, 372, 10.5, '@monday_edc', { w: 600, ls: 1.6, fo: 0.5 }) + UT(c, 364, 372, 10.5, n, { w: 600, ls: 1.6, fo: 0.5, a: 'end' }); }

  var POSTS = [
    ['d', 'Typographic poster: Precision is a habit', function (c) {
      return cap(c, 'MONDAY') + spark(358, 44, 12, 'fill="#FF4D9D"') +
        DT(c, 36, 196, 58, 'Precision') + DT(c, 36, 256, 58, 'is a') +
        '<text x="36" y="316" class="disp" font-size="58" fill="' + c.ink + '" letter-spacing="-1.74">habit<tspan fill="#FF4D9D">.</tspan></text>' + foot(c, '01');
    }],
    ['l', 'Exam tip carousel cover: SAT Tip 07', function (c) {
      return cap(c, 'SAT TIP 07') + DT(c, 36, 168, 70, 'Skip.') + DT(c, 36, 238, 70, 'Flag.') + DT(c, 36, 308, 70, 'Return.') +
        '<rect x="36" y="322" width="44" height="4" fill="#FF4D9D"/>' +
        '<line x1="36" y1="344" x2="364" y2="344" stroke="' + c.ln + '"/>' + UT(c, 36, 372, 10.5, '01 / 05', { w: 600, ls: 1.6, fo: 0.5 }) +
        '<path d="M310 372H362M351 363L362 372L351 381" fill="none" stroke="' + c.ink + '" stroke-opacity=".6" stroke-width="1.5"/>';
    }],
    ['d', 'Student milestone card: plus 210 points on SAT Math', function (c) {
      return cap(c, 'STUDENT MILESTONE') +
        '<circle cx="342" cy="60" r="18" fill="none" stroke="' + c.ln + '" stroke-width="3"/><circle cx="342" cy="60" r="18" fill="none" stroke="#4CC9F0" stroke-width="3" stroke-dasharray="80 113" transform="rotate(-90 342 60)"/>' +
        DT(c, 32, 226, 120, '+210', { ls: -5 }) + UT(c, 36, 266, 16, 'SAT Math, 8 weeks', { fo: 0.65 }) +
        DT(c, 36, 322, 26, '1280', { fo: 0.45 }) + '<path d="M112 313H138M130 306L138 313L130 320" fill="none" stroke="' + c.ink + '" stroke-opacity=".5" stroke-width="1.5"/>' +
        DT(c, 150, 322, 26, '1490') + '<rect x="150" y="330" width="70" height="3" fill="#FF4D9D"/>' +
        '<line x1="36" y1="344" x2="364" y2="344" stroke="' + c.ln + '"/>' + UT(c, 36, 372, 10.5, 'Aigerim K. · Group 04', { w: 600, ls: 1.2, fo: 0.5 }) + UT(c, 364, 372, 10.5, '03', { w: 600, ls: 1.6, fo: 0.5, a: 'end' });
    }],
    ['l', 'Formula poster: quadratics in 3 moves', function (c) {
      var steps = [['01', 'Compute D = b² − 4ac'], ['02', 'Take the square root of D'], ['03', 'Divide by 2a']], y = 208, out = '';
      steps.forEach(function (s, i) {
        var yy = y + i * 46;
        out += '<line x1="36" y1="' + (yy - 26) + '" x2="364" y2="' + (yy - 26) + '" stroke="' + c.ln + '"/>' + UT(c, 36, yy, 11, s[0], { w: 600, ls: 1.5, fo: 0.45 }) + UT(c, 80, yy, 17, s[1], { fo: 0.92 });
      });
      return cap(c, 'QUADRATICS IN 3 MOVES') + DT(c, 36, 150, 36, 'ax² + bx + c = 0') + out + spark(350, 204, 9, 'fill="#FF4D9D"') + foot(c, '04').replace('<line x1="36" y1="344" x2="364" y2="344" stroke="' + c.ln + '"/>', '');
    }],
    ['d', 'Brand mark poster', function (c) {
      return '<circle cx="200" cy="196" r="170" fill="none" stroke="' + c.ln + '"/><circle cx="200" cy="196" r="132" fill="none" stroke="' + c.ln + '"/>' +
        '<g transform="translate(110 106) scale(.9)">' + markInner('dark') + '</g>' +
        spark(332, 92, 16, 'fill="#4CC9F0"') + spark(74, 314, 11, 'fill="#FF4D9D"') +
        UT(c, 200, 378, 10.5, '@monday_edc', { w: 600, ls: 1.8, fo: 0.5, a: 'middle' });
    }],
    ['l', 'Typographic poster: ОРТ mock exam on Saturday at 10:00', function (c) {
      return cap(c, 'ОРТ · ПРОБНЫЙ ТЕСТ') + DT(c, 36, 176, 64, 'Суббота,') + DT(c, 36, 244, 64, '10:00.') +
        UT(c, 36, 288, 15, 'Математика. Разбор в тот же день.', { fo: 0.65 }) +
        '<rect x="36.5" y="312.5" width="172" height="30" rx="15" fill="none" stroke="' + c.ln + '"/><circle cx="54" cy="327.5" r="3.5" fill="#FF4D9D"/>' +
        UT(c, 68, 332, 12, 'Офлайн · Бишкек', { w: 600, fo: 0.8 }) +
        '<line x1="36" y1="356" x2="364" y2="356" stroke="' + c.ln + '"/>' + UT(c, 36, 380, 10, '@monday_edc', { w: 600, ls: 1.6, fo: 0.5 }) + UT(c, 364, 380, 10, '06', { w: 600, ls: 1.6, fo: 0.5, a: 'end' });
    }],
    ['d', 'Typographic poster: ЕГЭ problem 13 breakdown', function (c) {
      return cap(c, 'ЕГЭ · ПРОФИЛЬ') + UT(c, 364, 48, 10.5, '@monday_edc', { w: 600, ls: 1.6, fo: 0.5, a: 'end' }) +
        DT(c, 32, 196, 150, '№13', { ls: -6 }) + DT(c, 36, 252, 29, 'Разбор за 5 минут') +
        '<line x1="36" y1="338" x2="364" y2="338" stroke="' + c.ln + '"/>' +
        '<path d="M36 338Q86 278 136 338T236 338T336 338" fill="none" stroke="#4CC9F0" stroke-width="1.5"/><circle cx="136" cy="338" r="4.5" fill="#FF4D9D"/>' +
        UT(c, 364, 372, 10.5, '07', { w: 600, ls: 1.6, fo: 0.5, a: 'end' });
    }],
    ['l', 'Student milestone card: 15,000 plus students', function (c) {
      var ex = 312 - 43.5, ey = 316 + 6.9;
      return cap(c, 'STUDENTS · 2026') +
        '<text x="36" y="212" class="disp" font-size="74" fill="' + c.ink + '" letter-spacing="-2.2">15,000<tspan fill="#FF4D9D">+</tspan></text>' +
        UT(c, 36, 250, 15, 'SAT · ОРТ · ЕГЭ', { fo: 0.65 }) +
        '<circle cx="312" cy="316" r="44" fill="none" stroke="' + c.ln + '" stroke-width="1"/><circle cx="312" cy="316" r="44" fill="none" stroke="#4CC9F0" stroke-width="3" stroke-dasharray="200 276" transform="rotate(-90 312 316)"/>' +
        '<circle cx="' + ex.toFixed(1) + '" cy="' + ey.toFixed(1) + '" r="5" fill="#FF4D9D"/>' +
        UT(c, 36, 372, 10.5, '@monday_edc', { w: 600, ls: 1.6, fo: 0.5 }) + UT(c, 364, 48, 10.5, '08', { w: 600, ls: 1.6, fo: 0.5, a: 'end' });
    }],
    ['d', 'Exam tip carousel: SAT Tip 08', function (c) {
      var dots = '';
      for (var i = 0; i < 5; i++) dots += '<circle cx="' + (40 + i * 18) + '" cy="356" r="3" fill="' + (i === 1 ? c.ink : 'none') + '"' + (i === 1 ? '' : ' stroke="' + c.ink + '" stroke-opacity=".35"') + '/>';
      return cap(c, 'SAT TIP 08') + DT(c, 36, 172, 46, 'Check units.') + DT(c, 36, 228, 46, 'Then check') +
        '<text x="36" y="284" class="disp" font-size="46" fill="' + c.ink + '" letter-spacing="-1.38">again<tspan fill="#4CC9F0">.</tspan></text>' +
        '<line x1="36" y1="332" x2="364" y2="332" stroke="' + c.ln + '"/>' + dots + UT(c, 364, 360, 10.5, '02 / 05', { w: 600, ls: 1.6, fo: 0.5, a: 'end' });
    }]
  ];
  function buildPosts() {
    var g = $('#igGrid'); if (!g) return;
    g.innerHTML = POSTS.map(function (p, i) {
      return '<div class="exp" data-name="instagram-post-0' + (i + 1) + '">' + P(PAL[p[0]], p[2](PAL[p[0]]), p[1]) + '</div>';
    }).join('');
  }

  /* ======================================================================
     SVG EXPORT — Copy / Download clean, self-contained vectors for Figma
     ====================================================================== */
  function hx(n) { return ('0' + Math.round(n).toString(16)).slice(-2); }
  function parseCol(v) {
    var m = v && v.match(/rgba?\(([^)]+)\)/);
    if (!m) return { c: v, a: 1 };
    var p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
    return { c: '#' + hx(p[0]) + hx(p[1]) + hx(p[2]), a: p.length > 3 ? p[3] : 1 };
  }
  function px(v) { return (v || '').replace(/px/g, '').replace(/,\s*/g, ' '); }
  var SKIP = { defs: 1, lineargradient: 1, radialgradient: 1, clippath: 1, pattern: 1, filter: 1, fegaussianblur: 1, title: 1, desc: 1 };

  function cleanSvg(svg) {
    var clone = svg.cloneNode(true);
    var S = [svg].concat($$('*', svg)), D = [clone].concat($$('*', clone));
    S.forEach(function (s, i) {
      var d = D[i], tag = s.localName, cs = getComputedStyle(s);
      if (tag === 'stop') {
        var sc = parseCol(cs.stopColor), so = parseFloat(cs.stopOpacity) * sc.a;
        d.setAttribute('stop-color', sc.c);
        if (so < 0.999) d.setAttribute('stop-opacity', so.toFixed(3)); else d.removeAttribute('stop-opacity');
      } else if (!SKIP[tag] && tag !== 'svg') {
        ['fill', 'stroke'].forEach(function (p) {
          var v = cs.getPropertyValue(p); if (!v) return;
          if (v.indexOf('url(') === 0) { d.setAttribute(p, v.replace(/url\(["']?[^#"')]*#([^"')]+)["']?\)/, 'url(#$1)')); return; }
          var pc = parseCol(v), base = parseFloat(cs.getPropertyValue(p + '-opacity')), o = (isNaN(base) ? 1 : base) * pc.a;
          d.setAttribute(p, pc.c);
          if (o < 0.999 && v !== 'none') d.setAttribute(p + '-opacity', o.toFixed(3)); else d.removeAttribute(p + '-opacity');
        });
        if (cs.stroke !== 'none') {
          d.setAttribute('stroke-width', px(cs.strokeWidth));
          if (cs.strokeDasharray && cs.strokeDasharray !== 'none') d.setAttribute('stroke-dasharray', px(cs.strokeDasharray));
        }
        if (cs.opacity !== '1') d.setAttribute('opacity', cs.opacity);
        if (tag === 'text' || tag === 'tspan') {
          d.setAttribute('font-family', cs.fontFamily);
          d.setAttribute('font-size', px(cs.fontSize));
          d.setAttribute('font-weight', cs.fontWeight);
          if (cs.letterSpacing && cs.letterSpacing !== 'normal') d.setAttribute('letter-spacing', px(cs.letterSpacing));
        }
      }
      d.removeAttribute('class'); d.removeAttribute('style'); d.removeAttribute('data-mark'); d.removeAttribute('data-lg');
    });
    var vb = (svg.getAttribute('viewBox') || '0 0 100 100').split(/\s+/);
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    clone.setAttribute('width', vb[2]); clone.setAttribute('height', vb[3]);
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(clone);
  }
  function initExport() {
    $$('.exp').forEach(function (box) {
      var svg = $('svg', box); if (!svg) return;
      var name = box.getAttribute('data-name') || 'monday-graphic';
      var tools = document.createElement('div'); tools.className = 'exp-tools';
      tools.innerHTML = '<button type="button" data-act="copy" aria-label="Copy ' + name + ' as SVG">Copy SVG</button><button type="button" data-act="dl" aria-label="Download ' + name + ' as SVG">Download</button>';
      box.appendChild(tools);
      tools.addEventListener('click', function (e) {
        var b = e.target.closest('button'); if (!b) return;
        e.preventDefault(); e.stopPropagation();
        var out = cleanSvg($('svg', box));
        if (b.getAttribute('data-act') === 'copy') { copyText(out); toast('SVG copied — paste into Figma'); }
        else {
          var a = document.createElement('a');
          a.href = URL.createObjectURL(new Blob([out], { type: 'image/svg+xml' })); a.download = name + '.svg';
          document.body.appendChild(a); a.click(); document.body.removeChild(a);
          setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
          toast('Saved ' + name + '.svg');
        }
      });
    });
  }

  /* ======================================================================
     BOOT
     ====================================================================== */
  buildRatios();
  buildSwatches();
  buildPosts();
  buildLogos();
  initExport();
  quiz();
  fontStatus();
  syncThemeUI();
  initReveal();
  paint(curIndex());
  onScroll();
  if (location.hash && /^#ch[1-8]$/.test(location.hash)) {
    setTimeout(function () { var s = $(location.hash); if (s) window.scrollTo({ top: s.offsetTop }); }, 60);
  }
})();
