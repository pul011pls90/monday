/* Unified CalculatorProvider abstraction with graceful fallback to JSXGraph + KaTeX. */
(function () {
  "use strict";

  function create(container, opts) {
    const options = opts || {};
    const wanted = (options.provider || "jsxgraph").toLowerCase();
    const jsx = window.MondayJSXGraphProvider;
    const desmos = window.MondayDesmosProvider;

    if (wanted === "desmos" && options.desmosSrc && desmos) {
      return desmos.create(container, options).catch(() => {
        if (!jsx) throw new Error("no_calculator_provider");
        return jsx.create(container, options).then((api) => {
          if (api && api.showNotice) {
            api.showNotice(options.fallbackNotice || "Desmos не загрузился — открыт JSXGraph + KaTeX.");
          }
          return api;
        });
      });
    }

    if (!jsx) return Promise.reject(new Error("jsxgraph_provider_missing"));
    return jsx.create(container, options);
  }

  window.MondayCalcProvider = { create };
})();
