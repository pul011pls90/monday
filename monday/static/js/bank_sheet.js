/* Question bank booklet: answers on the sheet (or by clicking an option in the question), checked a page at a time. */
(() => {
  const form = document.querySelector("[data-bank-sheet]");
  if (!form) return;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const csrf = ($("input[name=csrf_token]", form) || {}).value || "";
  const math = (el) => window.MondayRenderMath && window.MondayRenderMath(el);
  const post = (url, data) => {
    const body = new FormData();
    body.set("csrf_token", csrf);
    Object.entries(data).forEach(([k, v]) => body.set(k, v));
    return fetch(url, { method: "POST", body, headers: { "X-CSRFToken": csrf, "X-Requested-With": "fetch" }, credentials: "same-origin" })
      .then((r) => r.json().catch(() => ({})).then((j) => ({ status: r.status, ...j })));
  };

  // the box under a question and the line on the sheet are the same typed answer
  form.addEventListener("input", (e) => {
    const m = /^([cq])(\d+)$/.exec(e.target.name || "");
    if (!m || e.target.type === "radio") return;
    const other = form.querySelector(`input[name="${m[1] === "c" ? "q" : "c"}${m[2]}"]:not([type=radio])`);
    if (other && other.value !== e.target.value) other.value = e.target.value;
  });

  // the option in the question and the bubble on the sheet are the same answer
  form.addEventListener("change", (e) => {
    if (e.target.type !== "radio") return;
    const m = /^([cq])(\d+)$/.exec(e.target.name || "");
    if (!m) return;
    const other = form.querySelector(`input[name="${m[1] === "c" ? "q" : "c"}${m[2]}"][value="${e.target.value}"]`);
    if (other) other.checked = true;
  });

  const card = (i) => form.querySelector(`[data-q="${i}"]`);
  const row = (i) => form.querySelector(`[data-sheet-row="${i}"]`);
  const given = (i) => {
    const r = row(i);
    const on = $("input[type=radio]:checked", r);
    if (on) return on.value;
    const t = $("input:not([type=radio])", r);
    return t ? t.value.trim() : "";
  };
  const showAnswer = (i, res) => {
    const c = card(i);
    const ex = $("[data-explain]", c);
    $("[data-explain-answer]", ex).textContent = `${form.dataset.answerLabel} ${res.correct_text.replace(/<[^>]+>/g, "")}`;
    $("[data-explain-text]", ex).textContent = res.explanation || "";
    ex.hidden = false;
    math(ex);
  };
  const mark = (i, ok) => {
    [card(i), row(i)].forEach((el) => {
      if (!el) return;
      el.classList.toggle("is-ok", ok);
      el.classList.toggle("is-bad", !ok);
    });
    const fb = $("[data-fb]", card(i));
    fb.hidden = false;
    let b = $("b", fb);
    if (!b) { b = document.createElement("b"); fb.prepend(b); }
    b.textContent = ok ? form.dataset.okLabel : form.dataset.badLabel;
    $("[data-reveal-btn]", fb).hidden = false;
  };

  $("[data-check-page]", form).addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const note = $("[data-note]", form);
    const todo = $$("[data-sheet-row]", form).map((r) => r.dataset.sheetRow).filter((i) => given(i));
    note.hidden = todo.length > 0;
    note.textContent = form.dataset.noneLabel;
    if (!todo.length) return;
    btn.disabled = true;
    for (const i of todo) {
      const res = await post(form.dataset.check, { i, given: given(i) });
      if (res.status !== 200) continue;
      mark(i, res.ok);
      if (res.explanation) showAnswer(i, res);
    }
    btn.disabled = false;
  });

  // ← → switch pages (not while typing an answer); the page map closes on outside click
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
    const link = e.key === "ArrowRight" ? $("[data-next]") : e.key === "ArrowLeft" ? $("[data-prev]") : null;
    if (link) location.href = link.href;
  });
  const gridBtn = $("[data-grid-toggle]", form), gridPop = $("[data-grid-pop]", form);
  if (gridBtn && gridPop) {
    gridBtn.addEventListener("click", () => {
      gridPop.hidden = !gridPop.hidden;
      gridBtn.setAttribute("aria-expanded", String(!gridPop.hidden));
      if (!gridPop.hidden) { const cur = $(".is-current", gridPop); if (cur) cur.scrollIntoView({ block: "nearest" }); }
    });
    document.addEventListener("click", (e) => {
      if (!gridPop.hidden && !e.target.closest("[data-grid-pop], [data-grid-toggle]")) {
        gridPop.hidden = true;
        gridBtn.setAttribute("aria-expanded", "false");
      }
    });
    $$("[data-grid-tab]", gridPop).forEach((tab) => tab.addEventListener("click", () => {
      $$("[data-grid-tab]", gridPop).forEach((t) => { const on = t === tab; t.classList.toggle("is-active", on); t.setAttribute("aria-selected", String(on)); });
      $$("[data-grid-panel]", gridPop).forEach((p) => { p.hidden = p.dataset.gridPanel !== tab.dataset.gridTab; });
      const cur = $(`[data-grid-panel="${tab.dataset.gridTab}"] .is-current`, gridPop);
      if (cur) cur.scrollIntoView({ block: "nearest" });
    }));
  }

  form.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-reveal-btn]");
    if (!b) return;
    const i = b.closest("[data-q]").dataset.q;
    const ex = $("[data-explain]", card(i));
    if (!ex.hidden) { ex.hidden = true; return; }
    const res = await post(form.dataset.reveal, { i });
    if (res.status === 200) showAnswer(i, res);
  });

  // time spent: ticks while the tab is visible, saved to the attempt every 30 s and on leaving
  const tEl = $("[data-sheet-timer]");
  if (tEl) {
    let total = Number(tEl.dataset.base) || 0, unsent = 0;
    const pad = (x) => String(x).padStart(2, "0");
    const show = () => {
      const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), sec = total % 60;
      tEl.textContent = h ? `${h}:${pad(m)}:${pad(sec)}` : `${pad(m)}:${pad(sec)}`;
    };
    const flush = () => {
      if (!unsent) return;
      const body = new FormData();
      body.set("seconds", unsent);
      const csrf = $("input[name=csrf_token]", form);
      if (csrf) body.set("csrf_token", csrf.value);
      unsent = 0;
      if (navigator.sendBeacon) navigator.sendBeacon(tEl.dataset.url, body);
      else fetch(tEl.dataset.url, { method: "POST", body, keepalive: true, credentials: "same-origin" }).catch(() => {});
    };
    setInterval(() => {
      if (document.hidden) return;
      total += 1; unsent += 1; show();
      if (unsent >= 30) flush();
    }, 1000);
    document.addEventListener("visibilitychange", () => { if (document.hidden) flush(); });
    window.addEventListener("pagehide", flush);
  }
})();
