/* JSXGraph + KaTeX graphing provider (open source, zero API key, CSP-safe). */
(function () {
  "use strict";

  let jsxLoading = null;

  function loadJSXGraph(cssUrl, jsUrl) {
    if (window.JXG && window.JXG.JSXGraph) return Promise.resolve(window.JXG);
    if (jsxLoading) return jsxLoading;
    jsxLoading = new Promise((resolve, reject) => {
      if (cssUrl && !document.querySelector('link[data-jxg-css]')) {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = cssUrl;
        link.dataset.jxgCss = "1";
        document.head.appendChild(link);
      }
      const existing = document.querySelector('script[data-jxg-js]');
      if (existing) {
        existing.addEventListener("load", () => resolve(window.JXG));
        existing.addEventListener("error", () => reject(new Error("JSXGraph load failed")));
        return;
      }
      const s = document.createElement("script");
      s.src = jsUrl;
      s.async = true;
      s.dataset.jxgJs = "1";
      s.onload = () => (window.JXG && window.JXG.JSXGraph ? resolve(window.JXG) : reject(new Error("JSXGraph missing")));
      s.onerror = () => reject(new Error("JSXGraph load failed"));
      document.head.appendChild(s);
    });
    return jsxLoading;
  }

  const FUNCS = {
    sin: Math.sin,
    cos: Math.cos,
    tan: Math.tan,
    cot: (x) => 1 / Math.tan(x),
    sec: (x) => 1 / Math.cos(x),
    csc: (x) => 1 / Math.sin(x),
    asin: Math.asin,
    acos: Math.acos,
    atan: Math.atan,
    sqrt: Math.sqrt,
    abs: Math.abs,
    ln: Math.log,
    log: Math.log10,
    exp: Math.exp,
  };
  const KNOWN_NAMES = new Set(Object.keys(FUNCS).concat(["pi", "e"]));

  /* ---- Safe expression pre-processor & recursive-descent parser ---- */
  function preprocess(raw) {
    let text = String(raw || "").trim().replace(/^\s*y\s*=\s*/i, "").trim();
    if (!text) throw new Error("empty");
    if (text.indexOf("=") !== -1) throw new Error("unexpected_equals");
    return text
      .replace(/[×·]/g, "*")
      .replace(/[−–]/g, "-")
      .replace(/π/g, "pi")
      .replace(/(\d),(\d)/g, "$1.$2");
  }

  function tokenize(src) {
    const s = preprocess(src);
    const rawTokens = [];
    let i = 0;
    while (i < s.length) {
      const ch = s[i];
      if (/\s/.test(ch)) { i++; continue; }
      if (/\d|\./.test(ch)) {
        let num = "";
        let dots = 0;
        while (i < s.length && (/\d/.test(s[i]) || (s[i] === "." && dots === 0))) {
          if (s[i] === ".") dots++;
          num += s[i++];
        }
        if (num === ".") throw new Error("bad_number");
        const val = Number(num);
        if (!Number.isFinite(val)) throw new Error("bad_number");
        rawTokens.push({ t: "num", v: val });
        continue;
      }
      if (/[a-zA-Z]/.test(ch)) {
        let id = "";
        while (i < s.length && /[a-zA-Z]/.test(s[i])) id += s[i++];
        const low = id.toLowerCase();
        if (KNOWN_NAMES.has(low)) {
          rawTokens.push({ t: "id", v: low });
        } else {
          // Split runs of letters (e.g. "ax" -> "a", "x"; "3sin" is already num + id)
          let j = 0;
          while (j < low.length) {
            let matched = "";
            for (const name of KNOWN_NAMES) {
              if (name.length > 1 && low.startsWith(name, j) && name.length > matched.length) {
                matched = name;
              }
            }
            if (matched) {
              rawTokens.push({ t: "id", v: matched });
              j += matched.length;
            } else {
              rawTokens.push({ t: "id", v: low[j] });
              j++;
            }
          }
        }
        continue;
      }
      if ("+-*/^()".includes(ch)) {
        rawTokens.push({ t: "op", v: ch });
        i++;
        continue;
      }
      throw new Error("bad_char");
    }

    // Insert implicit multiplication: 2x, ax, a(x+1), (x+1)(x-1), 2pi, 3sin(2x)
    const tokens = [];
    for (let k = 0; k < rawTokens.length; k++) {
      const cur = rawTokens[k];
      if (k > 0) {
        const prev = rawTokens[k - 1];
        const prevIsValue = prev.t === "num" || (prev.t === "id" && !FUNCS[prev.v]) || (prev.t === "op" && prev.v === ")");
        const curStartsValue = cur.t === "num" || cur.t === "id" || (cur.t === "op" && cur.v === "(");
        if (prevIsValue && curStartsValue) {
          tokens.push({ t: "op", v: "*" });
        }
      }
      tokens.push(cur);
    }
    return tokens;
  }

  function compileExpr(raw) {
    const tokens = tokenize(raw);
    let pos = 0;
    const peek = () => tokens[pos];
    const eat = () => tokens[pos++];

    function parseExpr() {
      let left = parseTerm();
      while (peek() && peek().t === "op" && (peek().v === "+" || peek().v === "-")) {
        const op = eat().v;
        const right = parseTerm();
        const l = left, r = right;
        left = op === "+" ? (ctx) => l(ctx) + r(ctx) : (ctx) => l(ctx) - r(ctx);
      }
      return left;
    }

    function parseTerm() {
      let left = parseUnary();
      while (peek() && peek().t === "op" && (peek().v === "*" || peek().v === "/")) {
        const op = eat().v;
        const right = parseUnary();
        const l = left, r = right;
        left = op === "*" ? (ctx) => l(ctx) * r(ctx) : (ctx) => l(ctx) / r(ctx);
      }
      return left;
    }

    function parseUnary() {
      if (peek() && peek().t === "op" && (peek().v === "+" || peek().v === "-")) {
        const op = eat().v;
        const inner = parseUnary();
        return op === "-" ? (ctx) => -inner(ctx) : inner;
      }
      return parsePow();
    }

    function parsePow() {
      const base = parsePrimary();
      if (peek() && peek().t === "op" && peek().v === "^") {
        eat();
        const exp = parseUnary();
        return (ctx) => Math.pow(base(ctx), exp(ctx));
      }
      return base;
    }

    function parsePrimary() {
      const tok = peek();
      if (!tok) throw new Error("unexpected_end");
      if (tok.t === "num") { eat(); return () => tok.v; }
      if (tok.t === "op" && tok.v === "(") {
        eat();
        const inner = parseExpr();
        if (!peek() || peek().t !== "op" || peek().v !== ")") throw new Error("missing_paren");
        eat();
        return inner;
      }
      if (tok.t === "id") {
        eat();
        if (tok.v === "pi") return () => Math.PI;
        if (tok.v === "e") return () => Math.E;
        if (FUNCS[tok.v]) {
          if (!peek() || peek().t !== "op" || peek().v !== "(") throw new Error("fn_paren");
          eat();
          const arg = parseExpr();
          if (!peek() || peek().t !== "op" || peek().v !== ")") throw new Error("missing_paren");
          eat();
          const fn = FUNCS[tok.v];
          return (ctx) => fn(arg(ctx));
        }
        return (ctx) => (Object.prototype.hasOwnProperty.call(ctx, tok.v) ? ctx[tok.v] : NaN);
      }
      throw new Error("unexpected_token");
    }

    const fn = parseExpr();
    if (pos !== tokens.length) throw new Error("trailing_tokens");
    // Probe once to ensure expression only uses known variables or numbers
    return (ctx) => {
      const y = fn(ctx);
      return Number.isFinite(y) ? y : NaN;
    };
  }

  function validateVariables(raw, allowedVars) {
    const tokens = tokenize(raw);
    for (const tok of tokens) {
      if (tok.t === "id" && !KNOWN_NAMES.has(tok.v) && !allowedVars.has(tok.v)) {
        throw new Error("unknown_var:" + tok.v);
      }
    }
  }

  function toLatex(expr) {
    return String(expr || "")
      .replace(/[×·]/g, " \\cdot ")
      .replace(/\*/g, " \\cdot ")
      .replace(/\bsqrt\(([^)]+)\)/gi, "\\sqrt{$1}")
      .replace(/\bpi\b|π/gi, "\\pi ")
      .replace(/\^([a-zA-Z0-9]+)/g, "^{$1}");
  }

  function renderKatexSafe(el, tex) {
    el.textContent = "";
    if (!tex) return;
    if (window.katex && typeof window.katex.render === "function") {
      try {
        window.katex.render(tex, el, { throwOnError: false, displayMode: false });
        return;
      } catch (_) {}
    }
    el.textContent = tex;
  }

  const COLORS = ["#1F4FE0", "#1E8E5A", "#C93A3A", "#7C3AED"];
  const MAX_EXPRS = 4;
  const PARAMS = ["a", "b", "c"];
  const KEYS = [
    { label: "x²", insert: "^2" },
    { label: "√", insert: "sqrt(" },
    { label: "π", insert: "pi" },
    { label: "sin", insert: "sin(" },
    { label: "cos", insert: "cos(" },
    { label: "|x|", insert: "abs(" },
    { label: "/", insert: "/" },
    { label: "^", insert: "^" },
  ];

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function isDark() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  function boardTheme() {
    return isDark()
      ? { axis: "#9AA0AE", grid: "#2A2E37", label: "#C9CDD6" }
      : { axis: "#5B6170", grid: "#E3E6EC", label: "#3A3F4B" };
  }

  // which of a, b, c an expression uses (tokenizer splits "ax" into a·x)
  function usedParams(expr) {
    const out = new Set();
    try {
      tokenize(expr).forEach((t) => { if (t.t === "id" && PARAMS.includes(t.v)) out.add(t.v); });
    } catch (_) {}
    return out;
  }

  function fmt(v) {
    if (!Number.isFinite(v)) return "—";
    const r = Math.round(v * 100) / 100;
    return (Object.is(r, -0) ? 0 : r).toFixed(2).replace(/\.?0+$/, "") || "0";
  }

  function create(container, opts) {
    const options = opts || {};
    const labels = options.labels || {};
    const defaultExpr = options.presetExpr || "y = a*x^2 + b*x + c";
    const defaultSliders = options.sliders || [
      { name: "a", min: -5, max: 5, step: 0.1, value: 1 },
      { name: "b", min: -5, max: 5, step: 0.1, value: 0 },
      { name: "c", min: -5, max: 5, step: 0.1, value: 0 },
    ];

    container.textContent = "";
    const wrap = el("div", "jxg-calc");

    const noticeEl = el("div", "jxg-calc__notice small");
    noticeEl.hidden = true;
    wrap.appendChild(noticeEl);

    // header: title + reset
    const bar = el("div", "jxg-calc__bar");
    bar.appendChild(el("span", "jxg-calc__title", labels.title || "Графики"));
    const resetBtn = el("button", "btn btn--secondary btn--sm", labels.reset || "Сброс");
    resetBtn.type = "button";
    bar.appendChild(resetBtn);
    wrap.appendChild(bar);

    // expression list
    const listEl = el("div", "jxg-calc__list");
    wrap.appendChild(listEl);
    const addBtn = el("button", "btn btn--ghost btn--sm jxg-calc__add", "+ " + (labels.addExpr || "Добавить выражение"));
    addBtn.type = "button";
    wrap.appendChild(addBtn);

    // quick-insert keypad
    const keys = el("div", "jxg-calc__keys");
    keys.setAttribute("role", "group");
    keys.setAttribute("aria-label", labels.keypad || "Быстрый ввод");
    KEYS.forEach((k) => {
      const b = el("button", "jxg-calc__key", k.label);
      b.type = "button";
      b.dataset.insert = k.insert;
      b.tabIndex = -1;
      keys.appendChild(b);
    });
    wrap.appendChild(keys);

    const slidersWrap = el("div", "jxg-calc__sliders");
    wrap.appendChild(slidersWrap);

    // board with readout and zoom/center controls
    const stage = el("div", "jxg-calc__stage");
    const tools = el("div", "jxg-calc__tools");
    const readout = el("span", "jxg-calc__readout num");
    readout.setAttribute("aria-live", "polite");
    readout.hidden = true;
    const zoomIn = el("button", "jxg-calc__tool", "+");
    const zoomOut = el("button", "jxg-calc__tool", "−");
    const centerBtn = el("button", "jxg-calc__tool jxg-calc__tool--wide", labels.center || "Центр");
    [zoomIn, zoomOut, centerBtn].forEach((b) => { b.type = "button"; });
    zoomIn.setAttribute("aria-label", labels.zoomIn || "Приблизить");
    zoomOut.setAttribute("aria-label", labels.zoomOut || "Отдалить");
    tools.appendChild(readout);
    tools.appendChild(zoomIn);
    tools.appendChild(zoomOut);
    tools.appendChild(centerBtn);
    stage.appendChild(tools);
    const boardId = "jxg-board-" + Math.random().toString(36).slice(2, 9);
    const boardEl = el("div", "jxg-calc__board jxgbox");
    boardEl.id = boardId;
    stage.appendChild(boardEl);
    wrap.appendChild(stage);

    container.appendChild(wrap);

    let board = null;
    let plottedCurves = [];
    let gliderPoint = null;
    let paramState = {};
    let sliderRows = {};
    let rows = [];          // [{expr, input, katex, err, swatch, del}]
    let activeInput = null;
    let lastW = 0;
    let lastH = 0;
    let resizeTimer = null;

    /* ---------- expression rows ---------- */
    function addRow(value, focus) {
      if (rows.length >= MAX_EXPRS) return null;
      const row = el("div", "jxg-calc__row");
      const swatch = el("span", "jxg-calc__swatch");
      const input = el("input", "input input--sm input--mono jxg-calc__input");
      input.type = "text";
      input.value = value || "";
      input.placeholder = rows.length ? "y = 2x + 1" : "y = ax^2 + bx + c";
      input.spellcheck = false;
      input.autocomplete = "off";
      const del = el("button", "jxg-calc__del", "×");
      del.type = "button";
      const katex = el("div", "jxg-calc__katex");
      const err = el("div", "jxg-calc__err small");
      err.hidden = true;
      const line = el("div", "jxg-calc__line");
      line.appendChild(swatch);
      line.appendChild(input);
      line.appendChild(del);
      row.appendChild(line);
      row.appendChild(katex);
      row.appendChild(err);
      listEl.appendChild(row);
      const entry = { input, katex, err, swatch, del, row };
      rows.push(entry);
      input.addEventListener("input", redraw);
      input.addEventListener("focus", () => { activeInput = input; });
      del.addEventListener("click", () => removeRow(entry));
      if (focus) input.focus();
      syncRows();
      return entry;
    }

    function removeRow(entry) {
      if (rows.length === 1) {
        entry.input.value = "";
      } else {
        entry.row.remove();
        rows = rows.filter((r) => r !== entry);
        if (activeInput === entry.input) activeInput = null;
      }
      syncRows();
      redraw();
    }

    function syncRows() {
      rows.forEach((r, i) => {
        r.swatch.style.background = COLORS[i % COLORS.length];
        r.input.setAttribute("aria-label", (labels.exprLabel || "Выражение") + " " + (i + 1));
        r.del.setAttribute("aria-label", (labels.removeExpr || "Удалить выражение") + " " + (i + 1));
      });
      addBtn.hidden = rows.length >= MAX_EXPRS;
    }

    function setExprs(list) {
      const vals = (list.length ? list : [""]).slice(0, MAX_EXPRS);
      while (rows.length > vals.length) {
        const r = rows.pop();
        r.row.remove();
      }
      vals.forEach((v, i) => {
        if (rows[i]) rows[i].input.value = v;
        else addRow(v, false);
      });
      syncRows();
      redraw();
    }

    /* ---------- board sizing ---------- */
    function fitSquareBox(preserveView) {
      if (!board) return;
      const w = boardEl.clientWidth;
      const h = boardEl.clientHeight;
      if (w <= 0 || h <= 0) return;
      let cx = 0;
      let cy = 0;
      let halfY = 10;
      if (preserveView) {
        const bb = board.getBoundingBox();
        if (Array.isArray(bb) && bb.length === 4 && bb.every(Number.isFinite)) {
          cx = (bb[0] + bb[2]) / 2;
          cy = (bb[1] + bb[3]) / 2;
          const spanY = (bb[1] - bb[3]) / 2;
          if (spanY > 0) halfY = spanY;
        }
      }
      const halfX = halfY * (w / h);
      board.setBoundingBox([cx - halfX, cy + halfY, cx + halfX, cy - halfY], false);
    }

    function zoomBy(factor) {
      if (!board) return;
      const bb = board.getBoundingBox();
      const cx = (bb[0] + bb[2]) / 2;
      const cy = (bb[1] + bb[3]) / 2;
      const hx = ((bb[2] - bb[0]) / 2) * factor;
      const hy = ((bb[1] - bb[3]) / 2) * factor;
      if (hy < 0.05 || hy > 5000) return;
      board.setBoundingBox([cx - hx, cy + hy, cx + hx, cy - hy], false);
      board.update();
    }

    function applyResize() {
      if (!board) return;
      boardEl.style.width = "100%";
      boardEl.style.height = "";
      const w = boardEl.clientWidth;
      const h = boardEl.clientHeight;
      if (w <= 0 || h <= 0) return;
      if (w === lastW && h === lastH) return;
      lastW = w;
      lastH = h;
      if (board.resizeContainer) {
        board.resizeContainer(w, h, false, false);
        if (board.renderer && board.renderer.resize) board.renderer.resize(w, h);
        const svg = boardEl.querySelector("svg");
        if (svg) {
          svg.setAttribute("width", String(w));
          svg.setAttribute("height", String(h));
        }
        boardEl.style.width = "100%";
        boardEl.style.height = "";
      }
      fitSquareBox(true);
      board.update();
    }

    function applyTheme() {
      if (!board) return;
      const th = boardTheme();
      try {
        const axes = board.defaultAxes || {};
        ["x", "y"].forEach((k) => {
          const ax = axes[k];
          if (!ax) return;
          ax.setAttribute({ strokeColor: th.axis, highlightStrokeColor: th.axis });
          const ticks = ax.defaultTicks || (ax.ticks && ax.ticks[0]);
          if (ticks) {
            ticks.setAttribute({ strokeColor: th.grid, highlightStrokeColor: th.grid });
            (ticks.labels || []).forEach((lb) => lb && lb.setAttribute && lb.setAttribute({ strokeColor: th.label, highlightStrokeColor: th.label }));
          }
        });
        (board.grids || []).forEach((g) => g.setAttribute({ strokeColor: th.grid, strokeOpacity: 1, highlightStrokeColor: th.grid }));
      } catch (_) {}
      board.update();
    }

    /* ---------- sliders ---------- */
    function buildSliders(defs) {
      slidersWrap.textContent = "";
      paramState = {};
      sliderRows = {};
      defs.forEach((s) => {
        paramState[s.name] = Number(s.value);
        const row = el("label", "jxg-calc__slider");
        const nameSpan = el("span", "jxg-calc__sname", s.name + " =");
        const range = el("input");
        range.type = "range";
        range.min = String(s.min);
        range.max = String(s.max);
        range.step = String(s.step);
        range.value = String(s.value);
        const valSpan = el("span", "jxg-calc__sval num", Number(s.value).toFixed(1));
        range.addEventListener("input", () => {
          const v = Number(range.value);
          paramState[s.name] = v;
          valSpan.textContent = v.toFixed(1);
          if (board) board.update();
          updateReadout();
        });
        row.appendChild(nameSpan);
        row.appendChild(range);
        row.appendChild(valSpan);
        slidersWrap.appendChild(row);
        sliderRows[s.name] = row;
      });
    }

    function showUsedSliders(exprs) {
      const used = new Set();
      exprs.forEach((ex) => usedParams(ex).forEach((p) => used.add(p)));
      let any = false;
      Object.keys(sliderRows).forEach((name) => {
        const on = used.has(name);
        sliderRows[name].hidden = !on;
        any = any || on;
      });
      slidersWrap.hidden = !any;
    }

    /* ---------- plotting ---------- */
    function clearCurves() {
      if (!board) return;
      if (gliderPoint) {
        try { board.removeObject(gliderPoint); } catch (_) {}
        gliderPoint = null;
      }
      plottedCurves.forEach((obj) => {
        try { board.removeObject(obj); } catch (_) {}
      });
      plottedCurves = [];
      readout.hidden = true;
    }

    function updateReadout() {
      if (!gliderPoint) { readout.hidden = true; return; }
      readout.textContent = "(" + fmt(gliderPoint.X()) + "; " + fmt(gliderPoint.Y()) + ")";
      readout.hidden = false;
    }

    function redraw() {
      const allowedVars = new Set(["x"].concat(Object.keys(paramState)));
      const compiled = [];   // [{fn, color}]
      const exprs = [];
      rows.forEach((r, i) => {
        const raw = String(r.input.value || "").trim();
        r.err.hidden = true;
        r.row.classList.remove("is-bad");
        if (!raw) { renderKatexSafe(r.katex, ""); r.katex.hidden = true; return; }
        r.katex.hidden = false;
        renderKatexSafe(r.katex, toLatex(raw));
        exprs.push(raw);
        try {
          validateVariables(raw, allowedVars);
          compiled.push({ fn: compileExpr(raw), color: COLORS[i % COLORS.length] });
        } catch (err) {
          r.err.textContent = labels.invalidExpr || "Не получается прочитать выражение";
          r.err.hidden = false;
          r.row.classList.add("is-bad");
        }
      });
      showUsedSliders(exprs);
      if (!board) return;
      clearCurves();
      try {
        compiled.forEach(({ fn, color }, idx) => {
          const curve = board.create(
            "curve",
            [
              (t) => t,
              (t) => fn(Object.assign({ x: t }, paramState)),
              () => board.getBoundingBox()[0],
              () => board.getBoundingBox()[2],
            ],
            { strokeColor: color, highlightStrokeColor: color, strokeWidth: 2.5 }
          );
          plottedCurves.push(curve);
          if (idx === 0) {
            for (const px of [0, 1, 2, -1, 0.5]) {
              const py = fn(Object.assign({ x: px }, paramState));
              if (Number.isFinite(py)) {
                gliderPoint = board.create("glider", [px, py, curve], {
                  name: "P",
                  size: 4,
                  strokeColor: "#153893",
                  fillColor: "#FFFFFF",
                });
                gliderPoint.on("drag", updateReadout);
                break;
              }
            }
          }
        });
        board.update();
        updateReadout();
      } catch (err) {
        if (window.console && console.error) console.error("[JSXGraph calc] plot error:", err);
      }
    }

    /* ---------- keypad: insert at the cursor of the last focused input ---------- */
    keys.addEventListener("mousedown", (e) => { if (e.target.closest(".jxg-calc__key")) e.preventDefault(); });
    keys.addEventListener("click", (e) => {
      const b = e.target.closest(".jxg-calc__key");
      if (!b) return;
      const input = activeInput && activeInput.isConnected ? activeInput : rows[rows.length - 1].input;
      const ins = b.dataset.insert;
      const start = input.selectionStart == null ? input.value.length : input.selectionStart;
      const end = input.selectionEnd == null ? start : input.selectionEnd;
      input.value = input.value.slice(0, start) + ins + input.value.slice(end);
      input.focus();
      const at = start + ins.length;
      try { input.setSelectionRange(at, at); } catch (_) {}
      redraw();
    });

    addBtn.addEventListener("click", () => addRow("", true));
    zoomIn.addEventListener("click", () => zoomBy(0.8));
    zoomOut.addEventListener("click", () => zoomBy(1.25));
    centerBtn.addEventListener("click", () => { fitSquareBox(false); if (board) board.update(); });

    buildSliders(defaultSliders);
    addRow(defaultExpr, false);
    redraw();

    const api = {
      showNotice(msg) {
        if (!msg) return;
        noticeEl.textContent = msg;
        noticeEl.hidden = false;
      },
      renderEquation(expr) {
        setExprs([String(expr || "")]);
      },
      plotFunctions(exprs) {
        const list = Array.isArray(exprs) ? exprs.filter(Boolean) : [exprs];
        setExprs(list.map(String));
      },
      addSliders(defs) {
        if (Array.isArray(defs) && defs.length) buildSliders(defs);
        redraw();
      },
      reset() {
        buildSliders(defaultSliders);
        setExprs([]);
        clearCurves();
        fitSquareBox();
        if (board) board.update();
      },
      resize() {
        applyResize();
      },
    };

    resetBtn.addEventListener("click", () => api.reset());

    function waitForVisibleSize() {
      return new Promise((resolve) => {
        const check = () => {
          if (boardEl.clientWidth > 0 && boardEl.clientHeight > 0) resolve();
          else window.requestAnimationFrame(check);
        };
        window.requestAnimationFrame(check);
      });
    }

    return Promise.all([loadJSXGraph(options.jsxgraphCss, options.jsxgraphJs), waitForVisibleSize()]).then(([JXG]) => {
      const w = boardEl.clientWidth || 320;
      const h = boardEl.clientHeight || 300;
      lastW = w;
      lastH = h;
      const halfY = 10;
      const halfX = halfY * (w / h);
      const th = boardTheme();
      board = JXG.JSXGraph.initBoard(boardId, {
        boundingbox: [-halfX, halfY, halfX, -halfY],
        axis: true,
        grid: true,
        showCopyright: false,
        showNavigation: false,
        pan: { enabled: true, needShift: false },
        zoom: { wheel: true, pinch: true },
        defaultAxes: {
          x: { strokeColor: th.axis, ticks: { strokeColor: th.grid, label: { strokeColor: th.label } } },
          y: { strokeColor: th.axis, ticks: { strokeColor: th.grid, label: { strokeColor: th.label } } },
        },
      });
      boardEl.style.width = "100%";
      boardEl.style.height = "";
      applyTheme();
      if (typeof window.MutationObserver === "function") {
        new window.MutationObserver(applyTheme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      }
      if (typeof window.ResizeObserver === "function") {
        const ro = new window.ResizeObserver(() => {
          if (resizeTimer) window.clearTimeout(resizeTimer);
          resizeTimer = window.setTimeout(applyResize, 50);
        });
        ro.observe(wrap);
        ro.observe(boardEl);  // adding or removing an expression changes the room left for the graph
      }
      redraw();
      return api;
    });
  }

  window.MondayJSXGraphProvider = { create };
})();
