/* Desmos graphing provider (loaded lazily only when selected and configured). */
(function () {
  "use strict";

  let desmosLoading = null;

  function loadDesmos(src) {
    if (!src) return Promise.reject(new Error("desmos_disabled"));
    if (window.Desmos && window.Desmos.GraphingCalculator) return Promise.resolve(window.Desmos);
    if (desmosLoading) return desmosLoading;
    desmosLoading = new Promise((resolve, reject) => {
      const existing = document.querySelector('script[data-desmos-sdk]');
      if (existing) {
        existing.addEventListener("load", () => (window.Desmos ? resolve(window.Desmos) : reject(new Error("desmos_missing"))));
        existing.addEventListener("error", () => reject(new Error("desmos_load_failed")));
        return;
      }
      const s = document.createElement("script");
      s.src = src;
      s.async = true;
      s.dataset.desmosSdk = "1";
      s.onload = () => (window.Desmos && window.Desmos.GraphingCalculator ? resolve(window.Desmos) : reject(new Error("desmos_missing")));
      s.onerror = () => reject(new Error("desmos_load_failed"));
      document.head.appendChild(s);
    });
    return desmosLoading;
  }

  function create(container, opts) {
    const options = opts || {};
    return loadDesmos(options.desmosSrc).then((Desmos) => {
      container.textContent = "";
      const calc = Desmos.GraphingCalculator(container, {
        keypad: true,
        expressions: true,
        settingsMenu: false,
        border: false,
      });

      if (options.presetExpr) {
        calc.setExpression({ id: "preset1", latex: String(options.presetExpr) });
      }

      return {
        renderEquation(expr) {
          if (expr) calc.setExpression({ id: "eq1", latex: String(expr) });
        },
        plotFunctions(exprs) {
          const list = Array.isArray(exprs) ? exprs : [exprs];
          list.forEach((ex, i) => {
            if (ex) calc.setExpression({ id: "fn" + i, latex: String(ex) });
          });
        },
        addSliders(defs) {
          (defs || []).forEach((s) => {
            calc.setExpression({ id: "sl_" + s.name, latex: `${s.name}=${s.value}` });
          });
        },
        reset() {
          calc.setBlank();
          if (options.presetExpr) {
            calc.setExpression({ id: "preset1", latex: String(options.presetExpr) });
          }
        },
        resize() {
          if (calc && calc.resize) calc.resize();
        },
      };
    });
  }

  window.MondayDesmosProvider = { create };
})();
