/* Monday Coordinate Vertices to M — Brand Loader (Variant I)
 * Lightweight, non-blocking bottom-right SVG animation (1.7 s + brief hold & fade).
 * Public API: window.MondayLoader.play(), window.MondayLoader.hide()
 */
(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var MONOGRAM_PATH =
    "M651.759 708.707L774.845 501H858.44L859.466 860H766.126L765.101 669.729" +
    "L672.786 824.612H627.654L535.854 674.858V860H442V501H525.596L651.759 708.707Z";

  var VERTICES = [
    [651.759, 708.707],
    [774.845, 501],
    [858.44, 501],
    [859.466, 860],
    [766.126, 860],
    [765.101, 669.729],
    [672.786, 824.612],
    [627.654, 824.612],
    [535.854, 674.858],
    [535.854, 860],
    [442, 860],
    [442, 501],
    [525.596, 501]
  ];

  var GRADIENT_STOPS = [
    ["0.2", "#83A5F7"],
    ["0.4", "#4374E8"],
    ["0.6", "#265AE0"],
    ["0.7", "#1F4FD8"],
    ["0.85", "#143282"],
    ["1", "#08122B"]
  ];

  var DOT_STAGGER = 0.032; // 32 ms stagger across 13 vertices (0.20s -> 0.70s)
  var DOT_DURATION = 0.116; // last dot starts at 0.20 + 12*0.032 = 0.584s, ends at 0.700s
  var DOT_MAX_R = 9.5;

  var host = null;
  var veil = null;
  var gridGroup = null;
  var dotsGroup = null;
  var dotEls = [];
  var outlineEl = null;
  var fillEl = null;
  var pathLength = 0;

  var rafId = 0;
  var fadeTimerId = 0;

  function clamp01(v) {
    return v <= 0 ? 0 : v >= 1 ? 1 : v;
  }

  function easeOutCubic(t) {
    var x = clamp01(t);
    return 1 - Math.pow(1 - x, 3);
  }

  function easeInOutCubic(t) {
    var x = clamp01(t);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  function prefersReducedMotion() {
    var root = document.documentElement;
    if (root && root.getAttribute("data-motion") === "reduce") return true;
    try {
      return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (_) {
      return false;
    }
  }

  function svgEl(tag, attrs) {
    var el = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      var keys = Object.keys(attrs);
      for (var i = 0; i < keys.length; i++) {
        el.setAttribute(keys[i], String(attrs[keys[i]]));
      }
    }
    return el;
  }

  function ensureMounted() {
    if (host && host.parentNode) return true;
    if (!document.body) return false;

    host = document.createElement("div");
    host.className = "monday-vertex-loader";
    host.setAttribute("aria-hidden", "true");
    host.setAttribute("data-monday-vertex-loader", "");

    var svg = svgEl("svg", {
      class: "monday-vertex-loader__svg",
      viewBox: "370 430 560 500",
      fill: "none",
      focusable: "false"
    });

    // Exact 6-stop linear gradient (used in light mode via CSS var(--mvl-stroke / --mvl-fill))
    var defs = svgEl("defs");
    var grad = svgEl("linearGradient", {
      id: "monday-vertex-grad",
      x1: "442",
      y1: "501",
      x2: "849",
      y2: "849",
      gradientUnits: "userSpaceOnUse"
    });
    for (var g = 0; g < GRADIENT_STOPS.length; g++) {
      grad.appendChild(svgEl("stop", {
        offset: GRADIENT_STOPS[g][0],
        "stop-color": GRADIENT_STOPS[g][1]
      }));
    }
    defs.appendChild(grad);
    svg.appendChild(defs);

    // Coordinate grid lines: x 442..862 step 70, y 501..861 step 72
    gridGroup = svgEl("g", { class: "monday-vertex-loader__grid", opacity: "0" });
    for (var gx = 442; gx <= 862; gx += 70) {
      gridGroup.appendChild(svgEl("line", { x1: gx, y1: 501, x2: gx, y2: 861 }));
    }
    for (var gy = 501; gy <= 861; gy += 72) {
      gridGroup.appendChild(svgEl("line", { x1: 442, y1: gy, x2: 862, y2: gy }));
    }
    svg.appendChild(gridGroup);

    // Monogram stroke outline (draws vertex-to-vertex)
    outlineEl = svgEl("path", {
      class: "monday-vertex-loader__outline",
      d: MONOGRAM_PATH,
      opacity: "0"
    });
    svg.appendChild(outlineEl);

    // Final solid filled monogram
    fillEl = svgEl("path", {
      class: "monday-vertex-loader__fill",
      d: MONOGRAM_PATH,
      opacity: "0"
    });
    svg.appendChild(fillEl);

    // Exact 13 vertex dots
    dotsGroup = svgEl("g", { class: "monday-vertex-loader__dots", opacity: "1" });
    dotEls = [];
    for (var i = 0; i < VERTICES.length; i++) {
      var dot = svgEl("circle", {
        cx: VERTICES[i][0],
        cy: VERTICES[i][1],
        r: "0"
      });
      dotsGroup.appendChild(dot);
      dotEls.push(dot);
    }
    svg.appendChild(dotsGroup);

    host.appendChild(svg);
    document.body.appendChild(host);

    try {
      pathLength = outlineEl.getTotalLength();
    } catch (_) {
      pathLength = 2400;
    }
    outlineEl.setAttribute("stroke-dasharray", String(pathLength));
    outlineEl.setAttribute("stroke-dashoffset", String(pathLength));
    return true;
  }

  function cancelPending() {
    if (rafId) {
      window.cancelAnimationFrame(rafId);
      rafId = 0;
    }
    if (fadeTimerId) {
      window.clearTimeout(fadeTimerId);
      fadeTimerId = 0;
    }
  }

  function dismissVeil() {
    if (!veil) return;
    veil.style.transition = "";
    veil.style.opacity = "0";
    veil.classList.add("is-done");
    veil = null;
  }

  function hide() {
    cancelPending();
    dismissVeil();
    if (!host) return;
    host.style.transition = "";
    host.style.opacity = "0";
    host.classList.remove("is-active");
  }

  function resetVisuals() {
    host.style.transition = "";
    host.style.opacity = "1";
    host.classList.add("is-active");
    if (veil) {
      veil.classList.remove("is-done");
      veil.style.transition = "";
      veil.style.opacity = "1";
    }

    gridGroup.setAttribute("opacity", "0");
    dotsGroup.setAttribute("opacity", "1");
    for (var i = 0; i < dotEls.length; i++) {
      dotEls[i].setAttribute("r", "0");
    }
    outlineEl.setAttribute("opacity", "0");
    outlineEl.setAttribute("stroke-dashoffset", String(pathLength));
    fillEl.setAttribute("opacity", "0");
  }

  function playReducedMotion() {
    host.style.transition = "";
    host.style.opacity = "1";
    host.classList.add("is-active");
    if (veil) {
      veil.classList.remove("is-done");
      veil.style.transition = "";
      veil.style.opacity = "1";
    }

    gridGroup.setAttribute("opacity", "0");
    dotsGroup.setAttribute("opacity", "0");
    outlineEl.setAttribute("opacity", "0");
    fillEl.setAttribute("opacity", "1");

    // Hold static mark for 0.6 s, then fade veil + mark out cleanly to reveal login
    fadeTimerId = window.setTimeout(function () {
      host.style.transition = "opacity 240ms ease";
      host.style.opacity = "0";
      if (veil) {
        veil.style.transition = "opacity 240ms ease";
        veil.style.opacity = "0";
      }
      fadeTimerId = window.setTimeout(function () {
        hide();
      }, 260);
    }, 600);
  }

  function play(opts) {
    cancelPending();
    if (!ensureMounted()) return;

    if (opts && opts.veil) {
      veil = opts.veil;
    }

    if (prefersReducedMotion()) {
      playReducedMotion();
      return;
    }

    resetVisuals();
    var startTs = 0;

    function tick(now) {
      if (!startTs) startTs = now;
      var t = (now - startTs) / 1000;

      // 0.00 - 0.30s: Coordinate grid fades in (easeOutCubic)
      var gridAlpha = t < 0.30 ? easeOutCubic(t / 0.30) : 1;

      // 0.20 - 0.70s: 13 vertex dots pop in sequentially (32 ms stagger, r: 0 -> 9.5)
      if (t >= 0.20 && t <= 1.70) {
        for (var i = 0; i < dotEls.length; i++) {
          var ds = 0.20 + i * DOT_STAGGER;
          var dp = t <= ds ? 0 : easeOutCubic((t - ds) / DOT_DURATION);
          dotEls[i].setAttribute("r", (dp * DOT_MAX_R).toFixed(2));
        }
      }

      // 0.55 - 1.30s: Monogram outline draws vertex-to-vertex via stroke-dashoffset
      var strokeAlpha = 0;
      if (t >= 0.55) {
        strokeAlpha = 1;
        var drawP = easeInOutCubic((t - 0.55) / 0.75);
        outlineEl.setAttribute("stroke-dashoffset", (pathLength * (1 - drawP)).toFixed(2));
      }

      // 1.30 - 1.70s: Grid, dots, and stroke fade out while solid monogram fills cleanly
      var fillAlpha = 0;
      var dotsAlpha = 1;
      if (t >= 1.30) {
        var morphP = easeInOutCubic((t - 1.30) / 0.40);
        gridAlpha = 1 - morphP;
        dotsAlpha = 1 - morphP;
        strokeAlpha = 1 - morphP;
        fillAlpha = morphP;
      }

      gridGroup.setAttribute("opacity", gridAlpha.toFixed(3));
      dotsGroup.setAttribute("opacity", dotsAlpha.toFixed(3));
      outlineEl.setAttribute("opacity", strokeAlpha.toFixed(3));
      fillEl.setAttribute("opacity", fillAlpha.toFixed(3));

      // 1.70 - 2.20s: Hold briefly (1.70 - 1.88s), then fade blank veil + monogram out to reveal login
      if (t >= 1.88) {
        var fadeP = easeInOutCubic((t - 1.88) / 0.32);
        var inv = (1 - fadeP).toFixed(3);
        host.style.opacity = inv;
        if (veil) veil.style.opacity = inv;
      } else {
        host.style.opacity = "1";
        if (veil) veil.style.opacity = "1";
      }

      if (t < 2.20) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        hide();
      }
    }

    rafId = window.requestAnimationFrame(tick);
  }

  window.MondayLoader = {
    play: play,
    hide: hide
  };

  function boot() {
    var introVeil = document.querySelector("[data-monday-vertex-veil]");
    if (introVeil) {
      play({ veil: introVeil });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();
