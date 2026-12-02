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

    const noticeEl = document.createElement("div");
    noticeEl.className = "jxg-calc__notice small";
    noticeEl.hidden = true;
    wrap.appendChild(noticeEl);

    const eqRow = document.createElement("div");
    eqRow.className = "jxg-calc__bar";
    const eqInput = document.createElement("input");
    eqInput.type = "text";
    eqInput.className = "input input--sm input--mono jxg-calc__input";
    eqInput.value = defaultExpr;
    eqInput.setAttribute("aria-label", labels.exprLabel || "Equation");
    eqInput.placeholder = "y = ax^2 + bx + c";
    eqInput.spellcheck = false;
    eqInput.autocomplete = "off";

    const resetBtn = document.createElement("button");
    resetBtn.type = "button";
    resetBtn.className = "btn btn--secondary btn--sm";
    resetBtn.textContent = labels.reset || "Сброс";
    eqRow.appendChild(eqInput);
    eqRow.appendChild(resetBtn);
    wrap.appendChild(eqRow);

    const katexBar = document.createElement("div");
    katexBar.className = "jxg-calc__katex";
    wrap.appendChild(katexBar);

    const errEl = document.createElement("div");
    errEl.className = "jxg-calc__err small";
    errEl.hidden = true;
    wrap.appendChild(errEl);

    const slidersWrap = document.createElement("div");
    slidersWrap.className = "jxg-calc__sliders";
    wrap.appendChild(slidersWrap);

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
    let lastW = 0;
    let lastH = 0;
    let resizeTimer = null;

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
        if (board.renderer && board.renderer.resize) {
          board.renderer.resize(w, h);
        }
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
      const nonEmpty = currentExprs.map((s) => String(s || "").trim()).filter(Boolean);
      renderKatexSafe(katexBar, nonEmpty.length ? toLatex(nonEmpty[0]) : "");
      if (!nonEmpty.length) {
        clearCurves();
        return;
      }
      compiledFns = [];
      const allowedVars = new Set(["x"].concat(Object.keys(paramState)));
      try {
        nonEmpty.forEach((ex) => {
          validateVariables(ex, allowedVars);
          compiledFns.push(compileExpr(ex));
        });
      } catch (err) {
        if (window.console && console.error) console.error("[JSXGraph calc] parse error:", err);
        errEl.textContent = labels.invalidExpr || "Can't read this expression";
        errEl.hidden = false;
        return;
      }
      if (!board) return;
      clearCurves();
      const colors = ["#1F4FE0", "#1E8E5A", "#C93A3A", "#7C3AED"];
      try {
        compiledFns.forEach((fn, idx) => {
          const curve = board.create(
            "curve",
            [
              (t) => t,
              (t) => fn(Object.assign({ x: t }, paramState)),
              () => board.getBoundingBox()[0],
              () => board.getBoundingBox()[2],
            ],
            { strokeColor: colors[idx % colors.length], strokeWidth: 2.5 }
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
                break;
              }
            }
          }
        });
        board.update();
      } catch (err) {
        if (window.console && console.error) console.error("[JSXGraph calc] plot error:", err);
        errEl.textContent = labels.invalidExpr || "Can't read this expression";
        errEl.hidden = false;
      }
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
        currentExprs = list.map(String);
        eqInput.value = currentExprs[0] || "";
        redraw();
      },
      addSliders(defs) {
        if (Array.isArray(defs) && defs.length) buildSliders(defs);
        redraw();
      },
      reset() {
        currentExprs = [];
        eqInput.value = "";
        errEl.hidden = true;
        buildSliders(defaultSliders);
        clearCurves();
        renderKatexSafe(katexBar, "");
        fitSquareBox();
      },
      resize() {
        applyResize();
      },
    };

    resetBtn.addEventListener("click", () => api.reset());

    function waitForVisibleSize() {
      return new Promise((resolve) => {
        const check = () => {
          if (boardEl.clientWidth > 0 && boardEl.clientHeight > 0) {
            resolve();
          } else {
            window.requestAnimationFrame(check);
          }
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
      board = JXG.JSXGraph.initBoard(boardId, {
        boundingbox: [-halfX, halfY, halfX, -halfY],
        axis: true,
        grid: true,
        showCopyright: false,
        showNavigation: true,
        pan: { enabled: true, needShift: false },
        zoom: { wheel: true, pinch: true },
      });
      boardEl.style.width = "100%";
      boardEl.style.height = "";
      if (typeof window.ResizeObserver === "function") {
        const ro = new window.ResizeObserver(() => {
          if (resizeTimer) window.clearTimeout(resizeTimer);
          resizeTimer = window.setTimeout(applyResize, 50);
        });
        ro.observe(wrap);
      }
      redraw();
      return api;
    });
  }

  window.MondayJSXGraphProvider = { create };
})();
