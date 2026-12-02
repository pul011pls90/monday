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

  /* ---- Safe recursive-descent math expression parser (no eval / Function) ---- */
  function tokenize(src) {
    const tokens = [];
    let i = 0;
    const s = String(src || "").replace(/−/g, "-").replace(/,/g, ".");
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
        const val = Number(num);
        if (!Number.isFinite(val)) throw new Error("bad_number");
        tokens.push({ t: "num", v: val });
        continue;
      }
      if (/[a-zA-Zπ]/.test(ch)) {
        let id = "";
        while (i < s.length && /[a-zA-Z0-9_π]/.test(s[i])) id += s[i++];
        tokens.push({ t: "id", v: id.toLowerCase() });
        continue;
      }
      if ("+-*/^()".includes(ch)) {
        tokens.push({ t: "op", v: ch });
        i++;
        continue;
      }
      throw new Error("bad_char");
    }
    return tokens;
  }

  const FUNCS = {
    sin: Math.sin,
    cos: Math.cos,
    tan: Math.tan,
    sqrt: Math.sqrt,
    abs: Math.abs,
    ln: Math.log,
    log: Math.log10,
    exp: Math.exp,
  };

  function compileExpr(raw) {
    let text = String(raw || "").trim();
    if (!text) throw new Error("empty");
    const eqIdx = text.indexOf("=");
    if (eqIdx !== -1) text = text.slice(eqIdx + 1).trim();
    if (!text) throw new Error("empty");
    const rawTokens = tokenize(text);
    // Insert implicit multiplication: e.g. 2x, 2(x), (x)(x+1), x(a), ax^2
    const tokens = [];
    for (let i = 0; i < rawTokens.length; i++) {
      const cur = rawTokens[i];
      if (i > 0) {
        const prev = rawTokens[i - 1];
        const prevVal = prev.t === "num" || (prev.t === "id" && !FUNCS[prev.v]) || (prev.t === "op" && prev.v === ")");
        const curStart = cur.t === "num" || cur.t === "id" || (cur.t === "op" && cur.v === "(");
        if (prevVal && curStart) tokens.push({ t: "op", v: "*" });
      }
      tokens.push(cur);
    }

    // Split multi-letter unknown identifiers like "ax" into a * x if not a function or pi
    const expanded = [];
    for (let i = 0; i < tokens.length; i++) {
      const tok = tokens[i];
      const next = tokens[i + 1];
      if (tok.t === "id" && !FUNCS[tok.v] && tok.v !== "pi" && tok.v !== "π" && tok.v.length > 1) {
        for (let k = 0; k < tok.v.length; k++) {
          if (k > 0) expanded.push({ t: "op", v: "*" });
          expanded.push({ t: "id", v: tok.v[k] });
        }
      } else if (tok.t === "id" && FUNCS[tok.v] && !(next && next.t === "op" && next.v === "(")) {
        expanded.push(tok);
      } else {
        expanded.push(tok);
      }
    }

    let pos = 0;
    const peek = () => expanded[pos];
    const eat = () => expanded[pos++];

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
        if (tok.v === "pi" || tok.v === "π") return () => Math.PI;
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
    if (pos !== expanded.length) throw new Error("trailing_tokens");
    return fn;
  }

  function toLatex(expr) {
    return String(expr || "")
      .replace(/\*/g, " \\cdot ")
      .replace(/\bsqrt\(([^)]+)\)/gi, "\\sqrt{$1}")
      .replace(/\bpi\b|π/gi, "\\pi ")
      .replace(/\^([a-zA-Z0-9]+)/g, "^{$1}");
  }

  function renderKatexSafe(el, tex) {
    el.textContent = "";
    if (window.katex && typeof window.katex.render === "function") {
      try {
        window.katex.render(tex, el, { throwOnError: false, displayMode: false });
        return;
      } catch (_) {}
    }
    el.textContent = tex;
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
    const wrap = document.createElement("div");
    wrap.className = "jxg-calc";

    // Optional fallback notice
    const noticeEl = document.createElement("div");
    noticeEl.className = "jxg-calc__notice small";
    noticeEl.hidden = true;
    wrap.appendChild(noticeEl);

    // Equation bar
    const eqRow = document.createElement("div");
    eqRow.className = "jxg-calc__bar";
    const eqInput = document.createElement("input");
    eqInput.type = "text";
    eqInput.className = "input input--sm input--mono jxg-calc__input";
    eqInput.value = defaultExpr;
    eqInput.setAttribute("aria-label", labels.exprLabel || "Equation");
    eqInput.spellcheck = false;
    eqInput.autocomplete = "off";

    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.className = "btn btn--secondary btn--sm";
    resetBtn.textContent = labels.reset || "Сброс";
    eqRow.appendChild(eqInput);
    eqRow.appendChild(resetBtn);
    wrap.appendChild(eqRow);

    // KaTeX preview + error line
    const katexBar = document.createElement("div");
    katexBar.className = "jxg-calc__katex";
    wrap.appendChild(katexBar);

    const errEl = document.createElement("div");
    errEl.className = "jxg-calc__err small";
    errEl.hidden = true;
    wrap.appendChild(errEl);

    // Parameter sliders
    const slidersWrap = document.createElement("div");
    slidersWrap.className = "jxg-calc__sliders";
    wrap.appendChild(slidersWrap);

    // JSXGraph board mount
    const boardId = "jxg-board-" + Math.random().toString(36).slice(2, 9);
    const boardEl = document.createElement("div");
    boardEl.id = boardId;
    boardEl.className = "jxg-calc__board jxgbox";
    wrap.appendChild(boardEl);

    container.appendChild(wrap);

    let board = null;
    let plottedCurves = [];
    let gliderPoint = null;
    let compiledFns = [];
    let paramState = {};
    let sliderDefs = defaultSliders.map((s) => Object.assign({}, s));
    let currentExprs = [defaultExpr];

    function buildSliders(defs) {
      sliderDefs = defs.map((s) => Object.assign({}, s));
      slidersWrap.textContent = "";
      paramState = {};
      sliderDefs.forEach((s) => {
        paramState[s.name] = Number(s.value);
        const row = document.createElement("label");
        row.className = "jxg-calc__slider";
        const nameSpan = document.createElement("span");
        nameSpan.className = "jxg-calc__sname";
        nameSpan.textContent = s.name + " =";
        const range = document.createElement("input");
        range.type = "range";
        range.min = String(s.min);
        range.max = String(s.max);
        range.step = String(s.step);
        range.value = String(s.value);
        const valSpan = document.createElement("span");
        valSpan.className = "jxg-calc__sval num";
        valSpan.textContent = Number(s.value).toFixed(1);
        range.addEventListener("input", () => {
          const v = Number(range.value);
          paramState[s.name] = v;
          valSpan.textContent = v.toFixed(1);
          if (board) board.update();
        });
        row.appendChild(nameSpan);
        row.appendChild(range);
        row.appendChild(valSpan);
        slidersWrap.appendChild(row);
      });
    }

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
    }

    function redraw() {
      errEl.hidden = true;
      renderKatexSafe(katexBar, toLatex(currentExprs[0] || ""));
      compiledFns = [];
      try {
        currentExprs.forEach((ex) => compiledFns.push(compileExpr(ex)));
      } catch (_) {
        errEl.textContent = labels.invalidExpr || "Некорректное выражение. Пример: y = a*x^2 + b*x + c";
        errEl.hidden = false;
        return;
      }
      if (!board) return;
      clearCurves();
      const colors = ["#1F4FE0", "#1E8E5A", "#C93A3A", "#7C3AED"];
      compiledFns.forEach((fn, idx) => {
        const curve = board.create(
          "functiongraph",
          [(x) => fn(Object.assign({ x }, paramState))],
          { strokeColor: colors[idx % colors.length], strokeWidth: 2.5 }
        );
        plottedCurves.push(curve);
        if (idx === 0) {
          gliderPoint = board.create("glider", [0, fn(Object.assign({ x: 0 }, paramState)), curve], {
            name: "P",
            size: 4,
            strokeColor: "#153893",
            fillColor: "#FFFFFF",
          });
        }
      });
    }

    buildSliders(sliderDefs);
    renderKatexSafe(katexBar, toLatex(defaultExpr));

    eqInput.addEventListener("input", () => {
      currentExprs = [eqInput.value];
      redraw();
    });

    const api = {
      showNotice(msg) {
        if (!msg) return;
        noticeEl.textContent = msg;
        noticeEl.hidden = false;
      },
      renderEquation(expr) {
        currentExprs = [String(expr || "")];
        eqInput.value = currentExprs[0];
        redraw();
      },
      plotFunctions(exprs) {
        const list = Array.isArray(exprs) ? exprs.filter(Boolean) : [exprs];
        if (!list.length) return;
        currentExprs = list.map(String);
        eqInput.value = currentExprs[0];
        redraw();
      },
      addSliders(defs) {
        if (Array.isArray(defs) && defs.length) buildSliders(defs);
        redraw();
      },
      reset() {
        currentExprs = [defaultExpr];
        eqInput.value = defaultExpr;
        buildSliders(defaultSliders);
        if (board && board.setBoundingBox) board.setBoundingBox([-6, 6, 6, -6]);
        redraw();
      },
      resize() {
        if (board && board.resizeContainer) {
          const w = boardEl.clientWidth || 320;
          const h = boardEl.clientHeight || 280;
          board.resizeContainer(w, h);
        }
      },
    };

    resetBtn.addEventListener("click", () => api.reset());

    return loadJSXGraph(options.jsxgraphCss, options.jsxgraphJs).then((JXG) => {
      board = JXG.JSXGraph.initBoard(boardId, {
        boundingbox: [-6, 6, 6, -6],
        axis: true,
        grid: true,
        showCopyright: false,
        showNavigation: true,
        pan: { enabled: true, needShift: false },
        zoom: { wheel: true, pinch: true },
      });
      redraw();
      return api;
    });
  }

  window.MondayJSXGraphProvider = { create };
})();
