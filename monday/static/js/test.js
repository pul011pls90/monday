/* Monday — test player and question-bank player.
 * grid  (SAT, CSCA, ЕНТ, ЕГЭ, ОГЭ): one question per screen, number grid to jump anywhere,
 *       "mark for review", eliminate options, review screen before handing in.
 * pages (ОРТ): several questions per page, Назад / Вперёд, bubble answer sheet below;
 *       ORT math comes in two parts (comparisons 1–30, then 31–60), each with its own sheet.
 * Shared: eliminate options, formula-sheet drawer (right), Desmos pane (left, resizable).
 * Without JavaScript every question is simply shown on one page.
 */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const store = (() => { try { return window.localStorage; } catch (_) { return null; } })();
  const read = (k, d) => { try { const v = store && store.getItem(k); return v === null || v === undefined ? d : JSON.parse(v); } catch (_) { return d; } };
  const write = (k, v) => { try { store && store.setItem(k, JSON.stringify(v)); } catch (_) {} };

  /* ------------------------------------------------------------ eliminate options */
  // Each [data-elim-scope] remembers its crossed options under its own key.
  $$("[data-elim-scope]").forEach((scope) => {
    const key = `monday-elim-${scope.dataset.elimKey}`;
    const crossed = read(key, {});
    const apply = () => $$(".option-row", scope).forEach((row) => row.classList.toggle("is-crossed", !!crossed[row.dataset.optionRowKey]));
    scope.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-strike]");
      if (!btn) return;
      const row = btn.closest(".option-row");
      const k = row.dataset.optionRowKey;
      crossed[k] = !crossed[k];
      if (!crossed[k]) delete crossed[k];
      btn.setAttribute("aria-pressed", String(!!crossed[k]));
      const input = $("input", row);
      if (crossed[k] && input && input.checked) {            // a crossed option can't stay chosen
        input.checked = false;
        input.dispatchEvent(new Event("change", { bubbles: true }));
      }
      write(key, crossed);
      apply();
    });
    // choosing a crossed option un-crosses it
    scope.addEventListener("change", (e) => {
      const row = e.target.closest && e.target.closest(".option-row");
      if (row && e.target.checked && crossed[row.dataset.optionRowKey]) { delete crossed[row.dataset.optionRowKey]; write(key, crossed); apply(); }
    });
    apply();
  });

  /* ------------------------------------------------------------ formulas drawer (right) */
  // the page makes room for the formulas, so the question stays in view beside them
  const refDrawer = $('.drawer[data-drawer="ref"]');
  const syncRef = () => {
    if (!refDrawer) return;
    const on = !refDrawer.hidden;
    if (on === document.body.classList.contains("has-ref")) return;
    document.body.classList.toggle("has-ref", on);
    if (on) document.body.style.setProperty("--ref-w", `${refDrawer.offsetWidth}px`);
    window.dispatchEvent(new Event("resize"));   // the divider re-fits the narrower page
  };
  $$("[data-drawer-open]").forEach((b) => b.addEventListener("click", () => {
    const d = $(`[data-drawer="${b.dataset.drawerOpen}"]`);
    if (!d) return;
    $$(".drawer").forEach((o) => { if (o !== d) o.hidden = true; });   // one drawer at a time
    d.hidden = !d.hidden;
    if (!d.hidden && window.MondayRenderMath) window.MondayRenderMath(d);
    syncRef();
  }));
  $$("[data-drawer-close]").forEach((b) => b.addEventListener("click", () => { b.closest(".drawer").hidden = true; syncRef(); }));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { $$(".drawer").forEach((d) => (d.hidden = true)); syncRef(); } });

  /* ------------------------------------------------------------ SAT answer entry: allowed characters, length, preview */
  const satForm = $("form[data-sat-entry]");
  if (satForm) {
    const clean = (v) => {
      v = v.replace(/[−–]/g, "-").replace(/[^0-9./-]/g, "");
      v = v.replace(/(?!^)-/g, "");                                    // minus only in front
      const sep = v.search(/[./]/);                                     // only one "." or "/"
      if (sep >= 0) v = v.slice(0, sep + 1) + v.slice(sep + 1).replace(/[./]/g, "");
      return v.slice(0, v.startsWith("-") ? 6 : 5);
    };
    const preview = (input) => {
      const box = input.closest(".q-card") && $("[data-entry-preview]", input.closest(".q-card"));
      if (!box) return;
      const v = input.value.trim();
      box.hidden = !v;
      if (!v) return;
      const m = v.match(/^(-?)(\d+)\/(\d+)$/);
      const tex = m ? `${m[1]}\\frac{${m[2]}}{${m[3]}}` : v;
      const out = $("[data-entry-math]", box);
      if (window.katex) { try { window.katex.render(tex, out, { throwOnError: false }); return; } catch (_) {} }
      out.textContent = v;
    };
    $$("input[name^=q]", satForm).forEach((input) => {
      if (input.type === "radio") return;
      input.setAttribute("maxlength", "6");
      input.setAttribute("inputmode", "decimal");
      input.addEventListener("input", () => {
        const v = clean(input.value);
        if (v !== input.value) input.value = v;
        preview(input);
      });
      preview(input);
    });
  }

  /* ------------------------------------------------------------ Desmos pane (left, resizable) */
  const pane = $("[data-calc-pane]");
  if (pane) {
    const root = document.documentElement;
    const box = $("[data-desmos]", pane);
    let calc = null, loading = false;
    const minW = 320;
    const maxW = () => Math.max(minW, Math.round(window.innerWidth * 0.6));
    const setWidth = (w) => {
      w = Math.max(minW, Math.min(maxW(), Math.round(w)));
      root.style.setProperty("--calc-w", `${w}px`);
      return w;
    };
    let width = setWidth(read("monday-calc-w", 460));
    const place = () => {   // pane sits between the sticky tool bar and the footer
      const head = $("[data-calc-top]");
      const foot = $("[data-calc-bottom]");
      const top = head ? head.getBoundingClientRect().bottom : 64;
      const bottom = foot && getComputedStyle(foot).display !== "none" ? window.innerHeight - foot.getBoundingClientRect().top : 0;
      root.style.setProperty("--calc-top", `${Math.max(0, top)}px`);
      root.style.setProperty("--calc-bottom", `${Math.max(0, bottom)}px`);
      if (calc && calc.resize) calc.resize();
    };
    const fail = () => {
      box.textContent = "";
      const p = document.createElement("p");
      p.className = "muted small";
      p.style.padding = "16px";
      p.textContent = box.dataset.fail || "Calculator failed to load.";
      box.appendChild(p);
      loading = false;
    };
    const load = () => {
      if (calc || loading) return;
      if (!window.MondayCalcProvider) { fail(); return; }
      loading = true;
      window.MondayCalcProvider.create(box, {
        provider: box.dataset.provider || "jsxgraph",
        desmosSrc: box.dataset.desmosSrc || "",
        jsxgraphJs: box.dataset.jsxgraphJs || "",
        jsxgraphCss: box.dataset.jsxgraphCss || "",
        fallbackNotice: box.dataset.fallbackNotice || "",
        labels: {
          reset: box.dataset.reset || "Сброс",
          invalidExpr: box.dataset.invalidExpr || "",
        },
      }).then((api) => {
        calc = api;
        loading = false;
      }).catch(fail);
    };
    const open = (on) => {
      pane.hidden = !on;
      document.body.classList.toggle("has-calc", on);
      $$("[data-calc-open]").forEach((b) => b.setAttribute("aria-pressed", String(on)));
      if (on) { place(); load(); }
      write("monday-calc-open", on);
    };
    $$("[data-calc-open]").forEach((b) => b.addEventListener("click", () => open(pane.hidden)));
    $$("[data-calc-close]", pane).forEach((b) => b.addEventListener("click", () => open(false)));
    window.addEventListener("resize", () => { width = setWidth(width); if (!pane.hidden) place(); });
    window.addEventListener("scroll", () => { if (!pane.hidden) place(); }, { passive: true });
    // the bars can change height after load (fonts, wrapping, a reopened pane): measure again, so the pane never runs under them
    const replace = () => { if (!pane.hidden) place(); };
    window.addEventListener("load", replace);
    if (typeof window.ResizeObserver === "function") {
      const ro = new ResizeObserver(replace);
      [$("[data-calc-top]"), $("[data-calc-bottom]")].forEach((n) => n && ro.observe(n));
    }

    // drag the right edge to resize; arrows work too
    const handle = $("[data-calc-resize]", pane);
    handle.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      handle.setPointerCapture(e.pointerId);
      document.body.classList.add("is-resizing");
      const move = (ev) => { width = setWidth(ev.clientX); if (calc && calc.resize) calc.resize(); };
      const up = () => {
        document.body.classList.remove("is-resizing");
        handle.removeEventListener("pointermove", move);
        handle.removeEventListener("pointerup", up);
        handle.removeEventListener("pointercancel", up);
        write("monday-calc-w", width);
      };
      handle.addEventListener("pointermove", move);
      handle.addEventListener("pointerup", up);
      handle.addEventListener("pointercancel", up);
    });
    handle.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      width = setWidth(width + (e.key === "ArrowRight" ? 40 : -40));
      write("monday-calc-w", width);
      if (calc && calc.resize) calc.resize();
    });
    if (document.documentElement.hasAttribute("data-calc-auto") || read("monday-calc-open", false)) open(true);
  }

  /* ------------------------------------------------------------ timed tests */
  const form = $("#test-form");
  if (!form) return;
  const csrf = ($("input[name=csrf_token]", form) || {}).value || "";
  const save = (name, value) => {
    const body = new FormData();
    body.set("csrf_token", csrf); body.set("name", name); body.set("value", value);
    return fetch(form.dataset.autosave, { method: "POST", body, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" }).catch(() => {});
  };
  // collections: tell the server the page is open, so the timer pauses from the moment the student leaves
  if (form.dataset.alive) {
    const alive = () => { const b = new FormData(); b.set("csrf_token", csrf); return b; };
    const ping = () => fetch(form.dataset.alive, { method: "POST", body: alive(), headers: { "X-CSRFToken": csrf }, credentials: "same-origin" }).catch(() => {});
    setInterval(ping, 15000);
    window.addEventListener("pagehide", () => { if (!navigator.sendBeacon || !navigator.sendBeacon(form.dataset.alive, alive())) ping(); });
  }
  const answered = (idx) => $$(`[name="q${idx}"]`, form).some((f) => (f.type === "radio" || f.type === "checkbox" ? f.checked : f.value.trim() !== ""));

  /* written answers: attach a photo of the solution */
  $$("[data-written]", form).forEach((box) => {
    const input = $("[data-photo-input]", box), thumb = $("[data-photo-thumb]", box), state = $("[data-photo-state]", box);
    const done = $(`input[type=checkbox]`, box);
    if (!input || !form.dataset.photoUrl) return;
    input.addEventListener("change", async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      state.textContent = "…";
      const body = new FormData();
      body.set("csrf_token", csrf);
      body.set("idx", box.dataset.written.slice(1));
      body.set("photo", file);
      try {
        const res = await fetch(form.dataset.photoUrl, { method: "POST", body, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" });
        const data = await res.json();
        if (!res.ok || !data.ok) { state.textContent = data.message || "✕"; return; }
        thumb.src = data.url; thumb.hidden = false; state.textContent = "✓";
        if (done && !done.checked) { done.checked = true; done.dispatchEvent(new Event("change", { bubbles: true })); }
      } catch (_) { state.textContent = "✕"; }
    });
  });
  const key = (k) => `monday-${form.dataset.attempt}-m${form.dataset.start}-${k}`;   // per module: module 2 starts at its own first question

  /* homework: can't be handed in with no answers; asks once when some are left empty */
  if (form.hasAttribute("data-require-answer")) {
    const earlier = parseInt(form.dataset.earlierAnswered || "0", 10) || 0;
    const start = parseInt(form.dataset.start, 10), end = parseInt(form.dataset.end, 10);
    const count = () => { let n = 0; for (let i = start; i < end; i += 1) if (answered(i)) n += 1; return n; };
    const finals = $$("button[type=submit]", form);
    const hints = $$("[data-submit-hint]", form);
    const refresh = () => {
      const none = earlier + count() === 0;
      finals.forEach((b) => { b.disabled = none; b.setAttribute("aria-disabled", String(none)); });
      hints.forEach((h) => { h.hidden = !none; h.textContent = form.dataset.emptyMsg; });
    };
    form.addEventListener("change", refresh);
    form.addEventListener("input", refresh);
    let confirmed = false;
    form.addEventListener("submit", async (e) => {
      const n = count(), total = end - start;
      if (earlier + n === 0) { e.preventDefault(); refresh(); return; }
      if (n >= total || confirmed) return;
      e.preventDefault();
      const ok = await window.MondayConfirm({
        title: form.dataset.partialTitle,
        text: form.dataset.partialMsg.replace("{n}", String(total - n)).replace("{total}", String(total)),
        ok: form.dataset.partialOk, cancel: form.dataset.partialCancel });
      if (!ok) return;
      confirmed = true;
      if (form.requestSubmit) form.requestSubmit(e.submitter || undefined); else form.submit();
    });
    refresh();
  }

  /* grid navigation */
  if (form.dataset.nav === "grid") {
    const screens = $$(".q-screen", form);
    const review = $("[data-review]", form);
    const grid = $("[data-grid]", form), gridReview = $("[data-grid-review]", form), pop = $("[data-grid-pop]", form);
    const prev = $("[data-prev]", form), next = $("[data-next]", form), final = $("[data-final]", form);
    const counter = $("[data-counter]", form);
    let cur = 0, reviewing = false;
    try { cur = Math.min(screens.length - 1, parseInt(sessionStorage.getItem(key("cur")) || "0", 10) || 0); } catch (_) {}
    form.classList.add("is-paged");

    const idxOf = (i) => parseInt(screens[i].dataset.q, 10);
    const buildGrid = (target) => {
      target.innerHTML = "";
      screens.forEach((sc, i) => {
        const idx = idxOf(i);
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = String(i + 1);   // numbers restart in every module, like the Digital SAT
        if (answered(idx)) b.classList.add("is-answered");
        if ($("[data-mark]", sc).getAttribute("aria-pressed") === "true") b.classList.add("is-marked");
        if (i === cur && !reviewing) b.classList.add("is-current");
        b.addEventListener("click", () => { reviewing = false; show(i); if (pop) pop.hidden = true; });
        target.appendChild(b);
      });
    };
    function show(i) {
      cur = Math.max(0, Math.min(screens.length - 1, i));
      try { sessionStorage.setItem(key("cur"), String(cur)); } catch (_) {}
      screens.forEach((sc, k) => (sc.hidden = reviewing || k !== cur));
      review.hidden = !reviewing;
      counter.textContent = String(cur + 1);
      prev.disabled = !reviewing && cur === 0;
      next.hidden = reviewing;
      final.hidden = !reviewing;
      const lastQ = cur === screens.length - 1;
      // last question of a module that isn't the last one: "Finish module N" goes straight to the next module
      next.firstChild.textContent = lastQ ? (next.dataset.finishLabel || next.dataset.reviewLabel) : next.dataset.nextLabel;
      buildGrid(grid);
      if (reviewing) buildGrid(gridReview);
      window.scrollTo({ top: 0 });
      if (window.MondayRenderMath && !reviewing) window.MondayRenderMath(screens[cur]);
    }
    prev.addEventListener("click", () => { if (reviewing) { reviewing = false; show(screens.length - 1); } else show(cur - 1); });
    next.addEventListener("click", () => {
      if (cur !== screens.length - 1) { show(cur + 1); return; }
      if (next.dataset.finishLabel) {
        window.MondayConfirm({ title: next.dataset.finishTitle, text: next.dataset.finishText,
                               ok: next.dataset.finishLabel, cancel: next.dataset.finishCancel }).then((ok) => {
          if (!ok) return;
          try { sessionStorage.removeItem(key("cur")); } catch (_) {}
          if (form.requestSubmit) form.requestSubmit(); else form.submit();
        });
        return;
      }
      reviewing = true; show(cur);
    });
    const gridToggle = $("[data-grid-toggle]", form);
    if (gridToggle && pop) {
      gridToggle.addEventListener("click", (e) => {
        pop.hidden = !pop.hidden;
        e.currentTarget.setAttribute("aria-expanded", String(!pop.hidden));
        buildGrid(grid);
      });
      document.addEventListener("click", (e) => { if (pop && !pop.hidden && !e.target.closest("[data-grid-pop], [data-grid-toggle]")) pop.hidden = true; });
    }
    form.addEventListener("change", () => buildGrid(grid));
    document.addEventListener("keydown", (e) => {
      if (e.target.matches("input, textarea") || e.target.closest(".calc-pane")) return;
      if (e.key === "ArrowRight") next.click();
      if (e.key === "ArrowLeft" && !prev.disabled) prev.click();
    });

    // mark for review (saved with the answers as r<i>)
    $$("[data-mark]", form).forEach((b) => b.addEventListener("click", () => {
      const on = b.getAttribute("aria-pressed") !== "true";
      b.setAttribute("aria-pressed", String(on));
      save(`r${b.dataset.mark}`, on ? "1" : "");
      buildGrid(grid);
    }));
    show(cur);
  }

  /* ORT pages + answer sheet. A test may come in parts (ORT math: 1–30 comparisons, 31–60 the rest):
     only the current part's questions and answer sheet are shown, with a way back until hand-in. */
  if (form.dataset.nav === "pages") {
    const parts = $$(".ort-part", form);
    const sheets = $$("[data-sheet-part]", form);
    const tabs = $$("[data-part-go]", form);
    const pageAt = parts.map(() => 0);
    let part = 0;
    try {
      const saved = JSON.parse(sessionStorage.getItem(key("ort")) || "null");
      if (saved) { part = saved.part || 0; (saved.pages || []).forEach((p, k) => { if (k < pageAt.length) pageAt[k] = p || 0; }); }
    } catch (_) {}
    form.classList.add("is-paged");
    const partDone = (pt) => $$("[data-sheet-row]", sheets[pt] || form).every((row) => answered(row.dataset.sheetRow));
    const refreshReady = () => $$("[data-part-ready]", form).forEach((box) => {
      box.hidden = !partDone(sheets.indexOf(box.closest("[data-sheet-part]")));
    });
    const show = (pt, p) => {
      part = Math.max(0, Math.min(parts.length - 1, pt));
      const box = parts[part];
      const pages = $$(".ort-page", box);
      const cur = pageAt[part] = Math.max(0, Math.min(pages.length - 1, p));
      try { sessionStorage.setItem(key("ort"), JSON.stringify({ part, pages: pageAt })); } catch (_) {}
      parts.forEach((el, k) => (el.hidden = k !== part));
      sheets.forEach((el, k) => (el.hidden = k !== part));
      tabs.forEach((t, k) => { t.classList.toggle("is-current", k === part); t.setAttribute("aria-selected", String(k === part)); });
      pages.forEach((pg, k) => (pg.hidden = k !== cur));
      $$("[data-page-go]", box).forEach((d, k) => d.classList.toggle("is-current", k === cur));
      const lastPage = cur === pages.length - 1, onward = $("[data-part-next]", box);
      $("[data-page-prev]", box).disabled = cur === 0;
      $("[data-page-next]", box).disabled = lastPage;
      $("[data-page-next]", box).hidden = lastPage && !!onward;   // last page of part 1: "К части 2" instead
      if (onward) onward.hidden = !lastPage;
      refreshReady();
      if (window.MondayRenderMath) window.MondayRenderMath(pages[cur]);
    };
    const top = () => (tabs[0] ? tabs[0].parentElement : parts[part]).scrollIntoView({ block: "start" });
    parts.forEach((box, k) => {
      $("[data-page-prev]", box).addEventListener("click", () => { show(k, pageAt[k] - 1); top(); });
      $("[data-page-next]", box).addEventListener("click", () => { show(k, pageAt[k] + 1); top(); });
      $$("[data-page-go]", box).forEach((d) => d.addEventListener("click", () => show(k, parseInt(d.dataset.pageGo, 10))));
    });
    tabs.forEach((t, k) => t.addEventListener("click", () => { show(k, pageAt[k]); wasDone = partDone(part); }));
    $$("[data-part-next]", form).forEach((b) => b.addEventListener("click", () => { show(part + 1, pageAt[part + 1]); wasDone = partDone(part); top(); }));
    $$("[data-goto]", form).forEach((a) => a.addEventListener("click", (e) => {
      e.preventDefault();
      const target = document.getElementById(`question-${parseInt(a.dataset.goto, 10) + 1}`);
      const box = target.closest(".ort-part");
      show(parts.indexOf(box), $$(".ort-page", box).indexOf(target.closest(".ort-page")));
      target.scrollIntoView({ block: "center" });
      target.classList.add("is-flash");
      setTimeout(() => target.classList.remove("is-flash"), 900);
    }));
    // ORT answer sheet: one correction per question; the corrected mark becomes a square, then the row is fixed
    $$("[data-sheet-row][data-once]", form).forEach((row) => {
      const radios = $$("input[type=radio]", row);
      let prev = radios.find((r) => r.checked) || null;
      const fix = (picked) => {
        row.dataset.fixed = "1"; row.classList.add("is-fixed");
        radios.forEach((r) => { r.disabled = r !== picked; r.parentElement.classList.toggle("bubble--square", r === picked); });
      };
      radios.forEach((r) => r.addEventListener("change", (e) => {
        if (!r.checked) return;
        if (row.dataset.fixed) { e.stopImmediatePropagation(); if (prev) prev.checked = true; return; }
        if (prev && prev !== r) fix(r);
        prev = r;
      }));
    });
    const markRows = () => $$("[data-sheet-row]", form).forEach((row) => row.classList.toggle("is-answered", answered(row.dataset.sheetRow)));
    // the moment the last answer of a part goes in, offer once to move on
    let wasDone = partDone(part);
    form.addEventListener("change", () => {
      markRows(); refreshReady();
      const done = partDone(part), next = $("[data-part-ready]", sheets[part] || form);
      if (done && !wasDone && next && window.MondayConfirm) {
        window.MondayConfirm({ title: next.dataset.askTitle, text: next.dataset.askText, ok: next.dataset.askOk, cancel: next.dataset.askCancel })
          .then((ok) => { if (ok) { show(part + 1, pageAt[part + 1]); top(); } });
      }
      wasDone = done;
    });
    form.addEventListener("input", () => { markRows(); refreshReady(); });
    markRows();
    show(part, pageAt[part]);
    // refresh: the browser would restore the scroll of the full page (all questions shown) and land near the bottom;
    // keep our own position for the page that is actually shown
    try { history.scrollRestoration = "manual"; } catch (_) {}
    const y = parseInt(sessionStorage.getItem(key("y")) || "0", 10) || 0;
    const restore = () => { if (y) window.scrollTo(0, y); };
    requestAnimationFrame(restore);
    if (document.readyState !== "complete") window.addEventListener("load", restore, { once: true });   // after fonts and math have set the height
    window.addEventListener("pagehide", () => { try { sessionStorage.setItem(key("y"), String(Math.round(window.scrollY))); } catch (_) {} });
  }
})();

/* ------------------------------------------------------------ CSCA Layout Bindings */
(function() {
  const form = document.querySelector("#test-form");
  if (!form) return;
  const isCsca = document.querySelector(".csca-layout");
  if (!isCsca) return;

  const nextReal = form.querySelector("[data-next]");
  const prevReal = form.querySelector("[data-prev]");
  const finalReal = form.querySelector("[data-final]");

  const scrollToQuestion = () => {
    // Pin question block at the top so navigating between questions never sends the user down
    window.scrollTo({ top: 0, behavior: "instant" });
  };

  // Bind all CSCA top Next / Back buttons
  document.querySelectorAll("[data-next-btn]").forEach(b => {
    b.addEventListener("click", () => {
      if (nextReal) {
        nextReal.click();
        scrollToQuestion();
      }
    });
  });
  document.querySelectorAll("[data-prev-btn]").forEach(b => {
    b.addEventListener("click", () => {
      if (prevReal) {
        prevReal.click();
        scrollToQuestion();
      }
    });
  });
  document.querySelectorAll("[data-csca-submit]").forEach(b => {
    b.addEventListener("click", () => {
      if (confirm("Are you sure you want to submit your CSCA exam?")) {
        form.requestSubmit();
      }
    });
  });

  // When clicking any question circle in the bottom palette, keep view pinned to question block
  const grid = isCsca.querySelector("[data-grid]");
  if (grid) {
    grid.addEventListener("click", (e) => {
      if (e.target.closest("button")) {
        requestAnimationFrame(scrollToQuestion);
      }
    });
  }

  // Sync Timer to CSCA timer displays
  const timerPill = document.querySelector("[data-timer]");
  if (timerPill) {
    const updateTimer = () => {
      document.querySelectorAll("[data-csca-timer]").forEach(el => {
        el.textContent = timerPill.textContent;
      });
    };
    setInterval(updateTimer, 500);
  }

  // F4 and F5 keyboard shortcuts (as shown in the CSCA prompt)
  window.addEventListener("keydown", (e) => {
    if (e.target.matches("input, textarea") || e.target.closest(".calc-pane")) return;
    if (e.key === "F4") {
      e.preventDefault();
      if (prevReal) {
        prevReal.click();
        scrollToQuestion();
      }
    } else if (e.key === "F5") {
      e.preventDefault();
      if (nextReal) {
        nextReal.click();
        scrollToQuestion();
      }
    }
  });
})();
