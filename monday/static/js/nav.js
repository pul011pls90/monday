/* Monday — smooth navigation helpers (pairs with css/transitions.css).
 *
 * Remembers, per signed-in user and per browser tab session (sessionStorage — gone when the tab closes or on sign-out):
 *  - the side menu's scroll position, and keeps the active section in view (matters for the phone bottom bar);
 *  - each page's scroll position, so Back / Forward / reload put you where you were;
 * and gives instant feedback: the clicked menu item lights up immediately instead of after the next page has loaded.
 * Pure progressive enhancement: with no JS every link and form works as before. */
(function () {
  "use strict";

  const root = document.documentElement;
  const body = document.body;
  const uid = (body && body.dataset.userId) || "anon";
  const NS = "monday_nav:" + uid + ":";
  const MAX_PAGES = 40;

  const store = (() => { try { return window.sessionStorage; } catch (_) { return null; } })();
  let wiped = false;   // after sign-out nothing more may be written by this page
  const get = (k) => { try { return store ? store.getItem(NS + k) : null; } catch (_) { return null; } };
  const set = (k, v) => { try { if (store && !wiped) store.setItem(NS + k, v); } catch (_) { /* private mode / quota */ } };
  const clearAll = () => {
    wiped = true;
    try {
      if (!store) return;
      Object.keys(store).filter((k) => k.indexOf("monday_nav:") === 0).forEach((k) => store.removeItem(k));
    } catch (_) { /* ignore */ }
  };

  const reduced = () =>
    root.getAttribute("data-motion") === "reduce" ||
    Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  /* ---------- side menu: remember scroll, keep the active item visible ---------- */
  const rail = document.querySelector(".rail");

  function ensureVisible(scroller, item) {
    if (!scroller || !item) return;
    const s = scroller.getBoundingClientRect();
    const r = item.getBoundingClientRect();
    if (r.top < s.top) scroller.scrollTop -= s.top - r.top + 8;
    else if (r.bottom > s.bottom) scroller.scrollTop += r.bottom - s.bottom + 8;
    if (r.left < s.left) scroller.scrollLeft -= s.left - r.left + 8;
    else if (r.right > s.right) scroller.scrollLeft += r.right - s.right + 8;
  }

  function saveRail() {
    if (rail) set("rail", Math.round(rail.scrollTop) + "," + Math.round(rail.scrollLeft));
  }

  if (rail) {
    // (the first paint already used the saved position — see the inline snippet right after the menu in layout.html)
    ensureVisible(rail, rail.querySelector(".rail__item.is-active"));
    let ticking = false;
    rail.addEventListener("scroll", () => {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(() => { ticking = false; saveRail(); });
    }, { passive: true });
  }

  /* ---------- instant feedback on the menu ---------- */
  const NAV_ITEMS = ".rail__item, .nav-drawer__item";
  let restoreTimer = 0;
  let before = null;   // [{el, active}] — what to put back if the page does not actually change

  function snapshotActive() {
    return Array.from(document.querySelectorAll(NAV_ITEMS)).map((el) => ({ el, active: el.classList.contains("is-active") }));
  }
  function restoreActive() {
    window.clearTimeout(restoreTimer);
    if (!before) return;
    before.forEach(({ el, active }) => {
      el.classList.toggle("is-active", active);
      if (active) el.setAttribute("aria-current", "page"); else el.removeAttribute("aria-current");
    });
    before = null;
  }

  function isPlainInternalNavigation(e, link) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return false;
    if (link.target && link.target !== "_self") return false;
    if (link.hasAttribute("download")) return false;
    let url;
    try { url = new URL(link.href, window.location.href); } catch (_) { return false; }
    if (url.origin !== window.location.origin) return false;
    if (url.pathname === window.location.pathname && url.search === window.location.search) return false;
    return true;
  }

  document.addEventListener("click", (e) => {
    const link = e.target.closest && e.target.closest("a.rail__item, a.nav-drawer__item");
    if (!link || !isPlainInternalNavigation(e, link)) return;
    if (!before) before = snapshotActive();
    const key = link.getAttribute("href");
    document.querySelectorAll(NAV_ITEMS).forEach((el) => {
      const on = el.getAttribute("href") === key;
      el.classList.toggle("is-active", on);
      if (on) el.setAttribute("aria-current", "page"); else el.removeAttribute("aria-current");
    });
    saveRail();
    // if the page never changes (blocked, slow, cancelled), put the old highlight back
    window.clearTimeout(restoreTimer);
    restoreTimer = window.setTimeout(restoreActive, 8000);
  });

  window.addEventListener("pageshow", (e) => {
    if (e.persisted) restoreActive();   // came back from the back/forward cache with our highlight still applied
  });

  /* ---------- per-page scroll position (session) ---------- */
  const pageKey = () => window.location.pathname + window.location.search;

  function readPages() {
    try { return JSON.parse(get("pages") || "{}") || {}; } catch (_) { return {}; }
  }
  function savePage() {
    const pages = readPages();
    const key = pageKey();
    delete pages[key];                       // re-insert → newest last
    pages[key] = Math.round(window.scrollY);
    const keys = Object.keys(pages);
    while (keys.length > MAX_PAGES) delete pages[keys.shift()];
    set("pages", JSON.stringify(pages));
    set("last", JSON.stringify({ url: key, t: Date.now() }));
  }

  let scrollTimer = 0;
  window.addEventListener("scroll", () => {
    window.clearTimeout(scrollTimer);
    scrollTimer = window.setTimeout(savePage, 200);
  }, { passive: true });
  window.addEventListener("pagehide", () => { saveRail(); savePage(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") { saveRail(); savePage(); } });

  function navigationType() {
    try {
      const nav = performance.getEntriesByType("navigation")[0];
      return nav ? nav.type : "";
    } catch (_) { return ""; }
  }

  // Back / Forward / reload: browsers usually restore the scroll themselves; this is the backup for pages whose
  // content (formulas, images) arrives late and leaves the page too short at first.
  function restoreScroll() {
    const type = navigationType();
    if ((type !== "back_forward" && type !== "reload") || window.location.hash) return;
    const y = readPages()[pageKey()];
    if (!y || y < 8) return;
    let stopped = false;
    const stop = () => { stopped = true; };
    ["wheel", "touchstart", "keydown", "mousedown"].forEach((ev) => window.addEventListener(ev, stop, { once: true, passive: true }));
    let tries = 0;
    const attempt = () => {
      if (stopped) return;
      if (Math.abs(window.scrollY - y) > 4 && document.documentElement.scrollHeight - window.innerHeight >= y - 4) {
        window.scrollTo(0, y);
      }
      if (++tries < 12 && Math.abs(window.scrollY - y) > 4) window.setTimeout(attempt, 120);
    };
    attempt();
    window.addEventListener("load", () => window.setTimeout(attempt, 60), { once: true });
  }
  restoreScroll();

  /* ---------- sign-out wipes what we remembered ---------- */
  // (no defaultPrevented check: other scripts take over form submits; forgetting scroll positions early is harmless)
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!form || !form.action) return;
    try {
      if (new URL(form.action, window.location.href).pathname.replace(/\/+$/, "").endsWith("/logout")) clearAll();
    } catch (_) { /* ignore */ }
  });

  // small public hook (tests, other scripts): where was this tab last, and is motion allowed
  window.MondayNav = {
    last: () => { try { return JSON.parse(get("last") || "null"); } catch (_) { return null; } },
    motionAllowed: () => !reduced(),
  };
})();
