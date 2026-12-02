"""Tests for per-student graphing calculator provider (JSXGraph + KaTeX default vs Desmos)."""
from __future__ import annotations

import threading
from werkzeug.serving import make_server

from config import Config
from monday import create_app
from monday.extensions import db
from monday.models import Attempt, ContentNode, Question, StudentProfile, User, Work, WorkVersion


def _make_app(tmp_path, *, desmos_key: str = ""):
    class CalcCfg(Config):
        TESTING = True
        WTF_CSRF_ENABLED = False
        SEED_DEMO = False
        DATA_FIXES = False
        IMPORT_PACKS = False
        RATELIMIT_ENABLED = False
        PUBLIC_SITE_ENABLED = False
        DESMOS_API_KEY = desmos_key
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'calc.db'}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    return create_app(CalcCfg, seed_if_empty=False)


def _seed_student_and_sat_work(app):
    with app.app_context():
        stu = User(email="calc_stu@monday.kg", name="Calc Student", role="student", is_approved=True)
        stu.set_password("Pass12345!")
        adm = User(email="calc_adm@monday.kg", name="Admin", role="admin", is_approved=True)
        adm.set_password("StrongAdmin123!")
        db.session.add_all([stu, adm])
        db.session.flush()
        db.session.add(StudentProfile(user_id=stu.id, exam="SAT", onboarded=True))

        node = ContentNode(code="calc_alg", name="Algebra", level="node", exams=["SAT"])
        db.session.add(node)
        db.session.flush()
        q = Question(
            skill_id=node.id,
            exams=["SAT"],
            difficulty=1,
            text="Find $x$ if $x + 2 = 5$.",
            options=["1", "2", "3", "4"],
            correct="2",
            status="published",
        )
        db.session.add(q)
        db.session.flush()
        w = Work(author_id=adm.id, kind="collection", category="full", exam="SAT", title="SAT Calc Test", status="published")
        db.session.add(w)
        db.session.flush()
        v = WorkVersion(
            work_id=w.id,
            number=1,
            title="SAT Calc Test",
            items=[q.snapshot()],
            time_limit_min=30,
            layout={"format": "sat", "nav": "grid", "calculator": True, "modules": [{"start": 0, "end": 1, "minutes": 30}]},
        )
        db.session.add(v)
        db.session.flush()
        w.current_version_id = v.id
        db.session.commit()
        return stu.id, w.id


def test_calculator_provider_default_and_desmos_gating(tmp_path):
    # Without DESMOS_API_KEY: default is jsxgraph, Desmos option is disabled, POSTing desmos stays jsxgraph
    app = _make_app(tmp_path, desmos_key="")
    stu_id, work_id = _seed_student_and_sat_work(app)

    c = app.test_client()
    assert c.post("/login", data={"email": "calc_stu@monday.kg", "password": "Pass12345!"}).status_code == 302

    prof_html = c.get("/profile").data.decode("utf-8")
    assert "JSXGraph + KaTeX" in prof_html
    assert "Desmos не включён" in prof_html

    # Attempt to force desmos when key is missing
    r_post = c.post("/profile", data={"action": "practice", "calculator_provider": "desmos"}, follow_redirects=True)
    assert r_post.status_code == 200
    with app.app_context():
        p = StudentProfile.query.filter_by(user_id=stu_id).one()
        assert p.calculator_provider == "jsxgraph"

    # Start SAT test: Desmos key/script URL must not appear in HTML when jsxgraph is active
    r_start = c.post(f"/works/{work_id}/start", follow_redirects=True)
    assert r_start.status_code == 200
    att_html = r_start.data.decode("utf-8")
    assert 'data-provider="jsxgraph"' in att_html
    assert "desmos.com/api" not in att_html


def test_calculator_provider_switch_when_desmos_enabled(tmp_path):
    app = _make_app(tmp_path, desmos_key="test-desmos-key-123")
    stu_id, work_id = _seed_student_and_sat_work(app)

    c = app.test_client()
    assert c.post("/login", data={"email": "calc_stu@monday.kg", "password": "Pass12345!"}).status_code == 302

    # Switch to desmos
    r_post = c.post("/profile", data={"action": "practice", "calculator_provider": "desmos"}, follow_redirects=True)
    assert r_post.status_code == 200
    with app.app_context():
        p = StudentProfile.query.filter_by(user_id=stu_id).one()
        assert p.calculator_provider == "desmos"

    att_html = c.post(f"/works/{work_id}/start", follow_redirects=True).data.decode("utf-8")
    assert 'data-provider="desmos"' in att_html
    assert "test-desmos-key-123" in att_html

    # Switch back to jsxgraph: desmos key must not be rendered
    c.post("/profile", data={"action": "practice", "calculator_provider": "jsxgraph"}, follow_redirects=True)
    att_html2 = c.post(f"/works/{work_id}/start", follow_redirects=True).data.decode("utf-8")
    assert 'data-provider="jsxgraph"' in att_html2
    assert "test-desmos-key-123" not in att_html2


def test_playwright_jsxgraph_calculator_and_mobile_layout(tmp_path):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return

    app = _make_app(tmp_path, desmos_key="")
    _, work_id = _seed_student_and_sat_work(app)
    app.config["SERVER_NAME"] = None
    server = make_server("127.0.0.1", 0, app)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{server.server_port}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)) if "ViewTransition" not in str(e) else None)
            page.goto(f"{base}/login", wait_until="networkidle")
            page.fill('input[name="email"]', "calc_stu@monday.kg")
            page.fill('input[name="password"]', "Pass12345!")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(f"{base}/works/{work_id}", wait_until="networkidle")
            page.click('form[action$="/start"] button[type="submit"]')
            page.wait_for_load_state("networkidle")

            # Open calculator pane -> JSXGraph board + KaTeX preview + sliders mount
            page.click("[data-calc-open]")
            page.locator(".jxg-calc__board svg").wait_for(state="visible", timeout=5000)
            assert page.locator(".jxg-calc__slider").count() == 3

            get_curve_d = (
                "() => {"
                "  const p = Array.from(document.querySelectorAll('.jxg-calc__board svg path'))"
                "    .find(el => getComputedStyle(el).stroke === 'rgb(31, 79, 224)' && (el.getAttribute('d') || '').length > 20);"
                "  return p ? p.getAttribute('d') : '';"
                "}"
            )

            # Acceptance expressions all plot a curve path without error
            for expr in (
                "ax^2",
                "ax^2+bx+c",
                "2x+1",
                "x^2-4x+3",
                "sin(x)",
                "3sin(2x)",
                "sqrt(x)",
                "(x+1)(x-1)",
                "1/x",
            ):
                page.fill(".jxg-calc__input", expr)
                assert page.locator(".jxg-calc__err").is_hidden(), f"Unexpected error on {expr}"
                assert page.evaluate(get_curve_d), f"No curve drawn for {expr}"

            # Moving slider `a` updates the curve live
            page.fill(".jxg-calc__input", "ax^2")
            d_before = page.evaluate(get_curve_d)
            page.locator(".jxg-calc__slider input[type='range']").first.fill("3")
            page.locator(".jxg-calc__slider input[type='range']").first.dispatch_event("input")
            d_after = page.evaluate(get_curve_d)
            assert d_before and d_after and d_before != d_after

            # Invalid expressions show inline message and never throw
            for bad in ("x+", "((", "abc??"):
                page.fill(".jxg-calc__input", bad)
                page.locator(".jxg-calc__err").wait_for(state="visible", timeout=2000)

            # Reset restores default slider values and clears the plot
            page.click(".jxg-calc__bar button")
            assert page.locator(".jxg-calc__err").is_hidden()
            assert page.input_value(".jxg-calc__input") == ""
            assert page.evaluate(get_curve_d) == ""

            # Resize panel edge from 460px to 620px via resize handle -> board SVG fills container width, origin centered, 1:1 scale
            handle = page.locator("[data-calc-resize]")
            handle.focus()
            for _ in range(4):
                handle.press("ArrowRight")
            page.wait_for_timeout(250)
            dims = page.evaluate("""() => {
                const b = document.querySelector('.jxg-calc__board').getBoundingClientRect();
                const sEl = document.querySelector('.jxg-calc__board svg');
                const s = sEl.getBoundingClientRect();
                const brd = Object.values(JXG.boards)[0];
                const bb = brd.getBoundingBox();
                const ux = (bb[2] - bb[0]) / b.width;
                const uy = (bb[1] - bb[3]) / b.height;
                return {
                    bw: Math.round(b.width),
                    sw: Math.round(s.width),
                    sAttrW: sEl.getAttribute("width"),
                    canvasW: brd.canvasWidth,
                    cx: Math.abs(bb[0] + bb[2]),
                    cy: Math.abs(bb[1] + bb[3]),
                    aspectDiff: Math.abs(ux - uy),
                };
            }""")
            assert dims["bw"] >= 560 and abs(dims["bw"] - dims["sw"]) <= 4, dims
            assert dims["cx"] < 1e-6 and dims["cy"] < 1e-6 and dims["aspectDiff"] < 1e-3, dims

            # Closing and reopening the panel keeps the board sized and centered
            page.click("[data-calc-close]")
            page.click("[data-calc-open]")
            page.wait_for_timeout(250)
            dims_reopen = page.evaluate("""() => {
                const b = document.querySelector('.jxg-calc__board').getBoundingClientRect();
                const s = document.querySelector('.jxg-calc__board svg').getBoundingClientRect();
                return { bw: Math.round(b.width), sw: Math.round(s.width) };
            }""")
            assert dims_reopen["bw"] >= 560 and abs(dims_reopen["bw"] - dims_reopen["sw"]) <= 4, dims_reopen

            # Mobile 390x844 check: zero horizontal overflow
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(150)
            ov = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
            assert ov["sw"] <= ov["iw"] + 1, ov
            assert errs == []
            browser.close()
    finally:
        server.shutdown()


def test_playwright_bank_sheet_calculator_layout_and_plotting(tmp_path):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return

    app = _make_app(tmp_path, desmos_key="")
    with app.app_context():
        stu = User(email="sheet_stu@monday.kg", name="Sheet Student", role="student", is_approved=True)
        stu.set_password("Pass12345!")
        db.session.add(stu)
        db.session.flush()
        db.session.add(StudentProfile(user_id=stu.id, exam="SAT", onboarded=True))
        topic = ContentNode(code="sheet_t", name="Math", level="topic", exams=["SAT"])
        db.session.add(topic)
        db.session.flush()
        sub = ContentNode(code="sheet_s", name="Quadratics", level="subtopic", parent_id=topic.id, exams=["SAT"])
        db.session.add(sub)
        db.session.flush()
        node = ContentNode(code="sheet_alg", name="Algebra", level="node", parent_id=sub.id, exams=["SAT"])
        db.session.add(node)
        db.session.flush()
        qids = []
        for idx in range(2):
            q = Question(
                skill_id=node.id,
                exams=["SAT"],
                difficulty=1,
                text=f"Question {idx + 1}: Solve $y = ax^2 + bx + c$ for a real value of $x$ in the coordinate plane.",
                options=[f"Option A for Q{idx + 1}", f"Option B for Q{idx + 1}", f"Option C for Q{idx + 1}", f"Option D for Q{idx + 1}"],
                correct="1",
                status="published",
            )
            db.session.add(q)
            db.session.flush()
            qids.append(q.id)
        att = Attempt(user=stu, mode="bank", plan=qids, position=0, total=len(qids), draft={"exam": "SAT"})
        db.session.add(att)
        db.session.commit()
        att_id = att.id

    app.config["SERVER_NAME"] = None
    server = make_server("127.0.0.1", 0, app)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{server.server_port}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)) if "ViewTransition" not in str(e) else None)
            page.goto(f"{base}/login", wait_until="networkidle")
            page.fill('input[name="email"]', "sheet_stu@monday.kg")
            page.fill('input[name="password"]', "Pass12345!")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            page.goto(f"{base}/bank/s/{att_id}/sheet", wait_until="networkidle")
            assert "/bank/s/" in page.url and "/sheet" in page.url

            # Calculator closed -> 2 columns on 1440px
            cols_closed = page.evaluate("() => getComputedStyle(document.querySelector('.bb-grid')).gridTemplateColumns.trim().split(/\\s+/).length")
            assert cols_closed == 2, cols_closed

            # Open calculator -> 1 column in question grid, options (A)-(D) not clipped, default -10..10 view
            page.click("[data-calc-open]")
            page.locator(".jxg-calc__board svg").wait_for(state="visible", timeout=5000)
            page.wait_for_timeout(150)

            layout_open = page.evaluate("""() => {
                const cols = getComputedStyle(document.querySelector('.bb-grid')).gridTemplateColumns.trim().split(/\\s+/).length;
                const q = document.querySelector('.ort-q');
                const qr = q.getBoundingClientRect();
                const opts = Array.from(q.querySelectorAll('.ort-q__options li'));
                const clipped = opts.some(li => li.getBoundingClientRect().right > qr.right + 2);
                const brd = Object.values(JXG.boards)[0];
                const bb = brd.getBoundingBox();
                const b = document.querySelector('.jxg-calc__board').getBoundingClientRect();
                const s = document.querySelector('.jxg-calc__board svg').getBoundingClientRect();
                return { cols, clipped, optCount: opts.length, bb, bw: Math.round(b.width), sw: Math.round(s.width) };
            }""")
            assert layout_open["cols"] == 1, layout_open
            assert not layout_open["clipped"] and layout_open["optCount"] == 4, layout_open
            assert abs(layout_open["bb"][1] - 10) < 1e-6 and abs(layout_open["bb"][3] + 10) < 1e-6, layout_open
            assert layout_open["bw"] >= 400 and abs(layout_open["bw"] - layout_open["sw"]) <= 4, layout_open

            # Resize panel from min (320px) to max (60vw = 864px) -> board fills panel & stays centered
            handle = page.locator("[data-calc-resize]")
            handle.focus()
            for _ in range(4):
                handle.press("ArrowLeft")
            page.wait_for_timeout(200)
            min_dims = page.evaluate("""() => {
                const p = document.querySelector('[data-calc-pane]').getBoundingClientRect();
                const b = document.querySelector('.jxg-calc__board').getBoundingClientRect();
                const s = document.querySelector('.jxg-calc__board svg').getBoundingClientRect();
                return { pw: Math.round(p.width), bw: Math.round(b.width), sw: Math.round(s.width) };
            }""")
            assert min_dims["pw"] == 320 and abs(min_dims["bw"] - min_dims["sw"]) <= 4, min_dims

            for _ in range(15):
                handle.press("ArrowRight")
            page.wait_for_timeout(250)
            max_dims = page.evaluate("""() => {
                const p = document.querySelector('[data-calc-pane]').getBoundingClientRect();
                const b = document.querySelector('.jxg-calc__board').getBoundingClientRect();
                const s = document.querySelector('.jxg-calc__board svg').getBoundingClientRect();
                const brd = Object.values(JXG.boards)[0];
                const bb = brd.getBoundingBox();
                return { pw: Math.round(p.width), bw: Math.round(b.width), sw: Math.round(s.width), cx: Math.abs(bb[0] + bb[2]), cy: Math.abs(bb[1] + bb[3]) };
            }""")
            assert max_dims["pw"] == 864 and max_dims["bw"] >= 800 and abs(max_dims["bw"] - max_dims["sw"]) <= 4, max_dims
            assert max_dims["cx"] < 1e-6 and max_dims["cy"] < 1e-6, max_dims

            # Reset width to 460px for plotting & submission checks
            for _ in range(10):
                handle.press("ArrowLeft")
            page.wait_for_timeout(150)

            get_curve_d = (
                "() => {"
                "  const p = Array.from(document.querySelectorAll('.jxg-calc__board svg path'))"
                "    .find(el => getComputedStyle(el).stroke === 'rgb(31, 79, 224)' && (el.getAttribute('d') || '').length > 20);"
                "  return p ? p.getAttribute('d') : '';"
                "}"
            )
            page.fill(".jxg-calc__input", "y = a*x^2 + b*x + c")
            assert page.locator(".jxg-calc__err").is_hidden()
            d_parab = page.evaluate(get_curve_d)
            assert d_parab, "y = a*x^2 + b*x + c did not draw"
            assert page.evaluate("() => Object.values(JXG.boards)[0].objectsList.find(o => o.elType === 'curve' && o.visProp.strokecolor === '#1F4FE0').Y(0)") == 0

            page.locator(".jxg-calc__slider input[type='range']").first.fill("2")
            page.locator(".jxg-calc__slider input[type='range']").first.dispatch_event("input")
            assert page.evaluate(get_curve_d) != d_parab

            for expr in ("2x+1", "sin(x)", "sqrt(x)", "1/x", "(x+1)(x-1)"):
                page.fill(".jxg-calc__input", expr)
                assert page.locator(".jxg-calc__err").is_hidden(), expr
                assert page.evaluate(get_curve_d), expr

            # Answer submission works with calculator open
            page.locator('.ort-q input[type="radio"]').first.check()
            page.click("[data-check-page]")
            page.locator(".ort-q.is-bad, .ort-q.is-ok").first.wait_for(state="visible", timeout=3000)

            # Close calculator -> grid returns to 2 columns
            page.click("[data-calc-close]")
            page.wait_for_timeout(100)
            cols_reclosed = page.evaluate("() => getComputedStyle(document.querySelector('.bb-grid')).gridTemplateColumns.trim().split(/\\s+/).length")
            assert cols_reclosed == 2, cols_reclosed

            # Phone 390px -> calculator opens as bottom overlay, zero horizontal overflow
            page.set_viewport_size({"width": 390, "height": 844})
            page.click("[data-calc-open]")
            page.wait_for_timeout(200)
            mob = page.evaluate("""() => {
                const p = document.querySelector('[data-calc-pane]').getBoundingClientRect();
                return { top: Math.round(p.top), width: Math.round(p.width), sw: document.documentElement.scrollWidth, iw: window.innerWidth };
            }""")
            assert mob["top"] > 100 and mob["width"] >= 385 and mob["sw"] <= mob["iw"] + 1, mob

            assert errs == []
            browser.close()
    finally:
        server.shutdown()


def test_playwright_sheet_layout_nav_results_and_alignment(tmp_path):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return

    app = _make_app(tmp_path, desmos_key="")
    with app.app_context():
        stu = User(email="design_stu@monday.kg", name="Design Student", role="student", is_approved=True)
        stu.set_password("Pass12345!")
        adm = User(email="design_adm@monday.kg", name="Admin", role="admin", is_approved=True)
        adm.set_password("StrongAdmin123!")
        db.session.add_all([stu, adm])
        db.session.flush()
        db.session.add(StudentProfile(user_id=stu.id, exam="SAT", onboarded=True))
        topic = ContentNode(code="des_t", name="Math", level="topic", exams=["SAT", "ORT"])
        db.session.add(topic)
        db.session.flush()
        sub = ContentNode(code="des_s", name="Quadratics", level="subtopic", parent_id=topic.id, exams=["SAT", "ORT"])
        db.session.add(sub)
        db.session.flush()
        node = ContentNode(code="des_alg", name="Algebra", level="node", parent_id=sub.id, exams=["SAT", "ORT"])
        db.session.add(node)
        db.session.flush()

        qids = []
        for idx in range(5):
            q = Question(
                skill_id=node.id,
                exams=["SAT"],
                difficulty=(idx % 3) + 1,
                text=f"Question {idx + 1}: Solve $x^2 - {idx + 1} = 0$.",
                options=["A", "B", "C", "D"],
                correct="0",
                status="published",
            )
            db.session.add(q)
            db.session.flush()
            qids.append(q.id)

        cmp_q = Question(
            skill_id=node.id,
            exams=["ORT"],
            difficulty=2,
            text="Compare columns A and B.",
            material=[{"type": "columns", "a": "$a+b-c$", "b": "$a-b+c$"}],
            options=["A > B", "B > A", "A = B", "Cannot determine"],
            correct="0",
            status="published",
        )
        db.session.add(cmp_q)
        db.session.flush()

        bank_att = Attempt(user=stu, mode="bank", plan=qids, position=0, total=len(qids), draft={"exam": "SAT"})
        db.session.add(bank_att)

        # Finished session for session_done.html and finished work for result.html
        sess_att = Attempt(
            user=stu,
            mode="free",
            plan=[cmp_q.id],
            position=1,
            total=1,
            score=0,
            duration_sec=45,
            finished_at=db.func.now(),
            draft={"mode": "custom", "minutes": 10},
        )
        db.session.add(sess_att)

        w = Work(author_id=adm.id, kind="collection", category="full", exam="ORT", title="ОРТ математика · вариант 1", status="published")
        db.session.add(w)
        db.session.flush()
        v = WorkVersion(work_id=w.id, number=1, title="ОРТ математика · вариант 1", items=[cmp_q.snapshot()], time_limit_min=30)
        db.session.add(v)
        db.session.flush()
        w.current_version_id = v.id
        res_att = Attempt(
            user=stu,
            work_version_id=v.id,
            mode="collection",
            plan=[cmp_q.id],
            position=1,
            total=1,
            score=0,
            duration_sec=32,
            finished_at=db.func.now(),
        )
        db.session.add(res_att)
        db.session.commit()
        bank_att_id, sess_att_id, res_att_id = bank_att.id, sess_att.id, res_att.id

    app.config["SERVER_NAME"] = None
    server = make_server("127.0.0.1", 0, app)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{server.server_port}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)) if "ViewTransition" not in str(e) else None)
            page.goto(f"{base}/login", wait_until="networkidle")
            page.fill('input[name="email"]', "design_stu@monday.kg")
            page.fill('input[name="password"]', "Pass12345!")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            # 1. Sheet page at 1440px: equal gaps closed & open, 340px sheet resizable 300..480px & persisted
            page.goto(f"{base}/bank/s/{bank_att_id}/sheet", wait_until="networkidle")
            gaps_closed = page.evaluate("""() => {
                const m = document.querySelector('.ort-main').getBoundingClientRect();
                const s = document.querySelector('.bb-sheet').getBoundingClientRect();
                return {
                    leftGap: Math.round(m.left),
                    midGap: Math.round(s.left - m.right),
                    rightGap: Math.round(window.innerWidth - s.right),
                    sheetW: Math.round(s.width),
                    hasDupProg: !!document.querySelector('.bb-sheet .bb-progress'),
                };
            }""")
            assert abs(gaps_closed["leftGap"] - 24) <= 2, gaps_closed
            assert abs(gaps_closed["midGap"] - 24) <= 2, gaps_closed
            assert abs(gaps_closed["rightGap"] - 24) <= 2, gaps_closed
            assert abs(gaps_closed["sheetW"] - 340) <= 2, gaps_closed
            assert not gaps_closed["hasDupProg"]

            # Resize answer sheet via .split-handle to 412px (3 * 24px), verify bounds 300..480 and persistence
            sh = page.locator(".split-handle")
            sh.focus()
            for _ in range(3):
                sh.press("ArrowLeft")
            page.wait_for_timeout(100)
            w_after = page.evaluate("() => Math.round(document.querySelector('.bb-sheet').getBoundingClientRect().width)")
            assert 400 <= w_after <= 430, w_after
            page.reload(wait_until="networkidle")
            w_reload = page.evaluate("() => Math.round(document.querySelector('.bb-sheet').getBoundingClientRect().width)")
            assert abs(w_reload - w_after) <= 2, (w_after, w_reload)

            # Clamp max 480 and min 300
            for _ in range(5):
                sh.press("ArrowLeft")
            assert page.evaluate("() => Math.round(document.querySelector('.bb-sheet').getBoundingClientRect().width)") == 480
            for _ in range(10):
                sh.press("ArrowRight")
            assert page.evaluate("() => Math.round(document.querySelector('.bb-sheet').getBoundingClientRect().width)") == 300

            # Reset to 340px via dblclick and open calculator -> equal 24px gaps across all 3 columns
            sh.dblclick()
            page.click("[data-calc-open]")
            page.locator(".jxg-calc__board svg").wait_for(state="visible", timeout=5000)
            page.wait_for_timeout(150)
            gaps_open = page.evaluate("""() => {
                const c = document.querySelector('[data-calc-pane]').getBoundingClientRect();
                const m = document.querySelector('.ort-main').getBoundingClientRect();
                const s = document.querySelector('.bb-sheet').getBoundingClientRect();
                return {
                    calcToQ: Math.round(m.left - c.right),
                    qToSheet: Math.round(s.left - m.right),
                    sheetToRight: Math.round(window.innerWidth - s.right),
                };
            }""")
            assert abs(gaps_open["calcToQ"] - 24) <= 2, gaps_open
            assert abs(gaps_open["qToSheet"] - 24) <= 2, gaps_open
            assert abs(gaps_open["sheetToRight"] - 24) <= 2, gaps_open
            page.click("[data-calc-close]")

            # 2. Bottom navigation card: popover tabs, segmented scale, Статус/Сложность toggle, thick progress bar
            page.click("[data-grid-toggle]")
            page.locator("[data-grid-pop]").wait_for(state="visible", timeout=2000)
            page.click("[data-grid-tab='levels']")
            assert page.locator("[data-grid-panel='levels']").is_visible()
            page.click("[data-grid-toggle]")

            assert page.locator(".bank-scale, [data-checked]").count() == 0

            # Single-question view: plain nav row, no scale and no checked bar
            page.goto(f"{base}/bank/s/{bank_att_id}", wait_until="networkidle")
            assert page.locator(".bank-nav .bank-scale__seg").count() == 0
            nav_box = page.locator(".bank-nav").bounding_box()
            assert abs(nav_box["y"] + nav_box["height"] - 900) < 2  # pinned to the bottom of the screen
            assert page.locator(".bank-nav .bank-nav__bar").count() == 0
            page.click("[data-grid-toggle]")
            page.locator("[data-grid-pop]").wait_for(state="visible", timeout=2000)

            # 3. Results pages: shared plain header (no canvas, no ring, no Что дальше, small button)
            for url, expect_btn in ((f"/attempts/{res_att_id}/result", True), (f"/sessions/{sess_att_id}/done", False)):
                page.goto(f"{base}{url}", wait_until="networkidle")
                res_info = page.evaluate("""() => ({
                    hasHeader: !!document.querySelector('.result-header'),
                    hasCanvas: !!document.querySelector('.result-header canvas'),
                    hasRing: !!document.querySelector('.score-ring, .dot-ring'),
                    hasNext: !!document.querySelector('.sd-next-actions'),
                    btnH: document.querySelector('.result-header__btn') ? Math.round(document.querySelector('.result-header__btn').getBoundingClientRect().height) : 0,
                })""")
                assert res_info["hasHeader"] and not res_info["hasCanvas"] and not res_info["hasRing"] and not res_info["hasNext"], res_info
                if expect_btn:
                    assert res_info["btnH"] == 36, res_info

            # 4. Mobile 390px: results header stacks score above text; sheet stacks cleanly
            page.set_viewport_size({"width": 390, "height": 844})
            res_mob = page.evaluate("""() => {
                const s = document.querySelector('.result-header__score').getBoundingClientRect();
                const b = document.querySelector('.result-header__body').getBoundingClientRect();
                return { sBottom: Math.round(s.bottom), bTop: Math.round(b.top), sw: document.documentElement.scrollWidth, iw: window.innerWidth };
            }""")
            assert res_mob["bTop"] >= res_mob["sBottom"] and res_mob["sw"] <= res_mob["iw"] + 1, res_mob

            page.goto(f"{base}/bank/s/{bank_att_id}/sheet", wait_until="networkidle")
            sheet_mob = page.evaluate("""() => {
                const m = document.querySelector('.ort-main').getBoundingClientRect();
                const s = document.querySelector('.bb-sheet').getBoundingClientRect();
                return { mBottom: Math.round(m.bottom), sTop: Math.round(s.top), sw: document.documentElement.scrollWidth, iw: window.innerWidth };
            }""")
            assert sheet_mob["sTop"] >= sheet_mob["mBottom"] and sheet_mob["sw"] <= sheet_mob["iw"] + 1, sheet_mob

            assert errs == []
            browser.close()
    finally:
        server.shutdown()


def test_playwright_jsxgraph_multi_expressions_sliders_readout_zoom_keypad_dark(tmp_path):
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return

    app = _make_app(tmp_path, desmos_key="")
    _, work_id = _seed_student_and_sat_work(app)
    app.config["SERVER_NAME"] = None
    server = make_server("127.0.0.1", 0, app)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{server.server_port}"
    paths = "() => Array.from(document.querySelectorAll('.jxg-calc__board svg path')).map(p => p.getAttribute('stroke')).filter(c => ['#1F4FE0', '#1E8E5A', '#C93A3A', '#7C3AED'].includes(c))"
    bbox = "() => { const s = document.querySelector('.jxg-calc__board'); return s && window.JXG ? Object.values(JXG.boards)[0].getBoundingBox().map(v => Math.round(v * 100) / 100) : null }"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)) if "ViewTransition" not in str(e) else None)
            page.goto(f"{base}/login", wait_until="networkidle")
            page.fill('input[name="email"]', "calc_stu@monday.kg")
            page.fill('input[name="password"]', "Pass12345!")
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")
            page.goto(f"{base}/works/{work_id}", wait_until="networkidle")
            page.click('form[action$="/start"] button[type="submit"]')
            page.wait_for_load_state("networkidle")
            page.click("[data-calc-open]")
            page.locator(".jxg-calc__board svg").wait_for(state="visible", timeout=5000)

            # sliders show for a, b, c and hide for 2x + 1
            assert page.locator(".jxg-calc__sliders").is_visible()
            page.fill(".jxg-calc__input", "2x + 1")
            assert page.locator(".jxg-calc__sliders").is_hidden()
            page.fill(".jxg-calc__input", "ax^2")
            assert page.locator(".jxg-calc__sliders").is_visible()
            assert page.locator(".jxg-calc__slider:visible").count() == 1

            # two expressions -> two distinctly coloured curves; removing one leaves the other
            page.click(".jxg-calc__add")
            page.locator(".jxg-calc__input").nth(1).fill("2x+1")
            strokes = page.evaluate(paths)
            assert len(set(strokes)) == 2, strokes
            page.locator(".jxg-calc__del").first.click()
            assert page.locator(".jxg-calc__input").count() == 1
            assert page.input_value(".jxg-calc__input") == "2x+1"
            assert len(page.evaluate(paths)) == 1
            for _ in range(3):
                page.click(".jxg-calc__add")
            assert page.locator(".jxg-calc__input").count() == 4 and page.locator(".jxg-calc__add").is_hidden()

            # (x, y) readout follows the point P
            readout = page.locator(".jxg-calc__readout")
            assert readout.is_visible()
            first = readout.inner_text()
            px, py = page.evaluate("""() => {
                const b = Object.values(JXG.boards)[0];
                const g = b.objectsList.find(o => o.elType === 'glider');
                const r = document.querySelector('.jxg-calc__board').getBoundingClientRect();
                return [r.left + g.coords.scrCoords[1], r.top + g.coords.scrCoords[2]];
            }""")
            page.mouse.move(px, py)
            page.mouse.down()
            page.mouse.move(px + 60, py - 40, steps=6)
            page.mouse.up()
            assert readout.inner_text() != first

            # zoom and center
            b0 = page.evaluate(bbox)
            page.click(".jxg-calc__tool >> text=+")
            b1 = page.evaluate(bbox)
            assert (b1[2] - b1[0]) < (b0[2] - b0[0])
            page.click(".jxg-calc__tool >> text=−")
            page.click(".jxg-calc__tool--wide")
            b2 = page.evaluate(bbox)
            assert b2[1] == 10 and b2[3] == -10 and abs(b2[0] + b2[2]) < 0.01

            # keypad inserts at the cursor
            inp = page.locator(".jxg-calc__input").first
            inp.fill("2x+1")
            inp.evaluate("el => { el.focus(); el.setSelectionRange(2, 2); }")
            page.click(".jxg-calc__key >> text=x²")
            assert inp.input_value() == "2x^2+1"

            # dark board
            page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
            bg = page.evaluate("() => getComputedStyle(document.querySelector('.jxg-calc__board')).backgroundColor")
            assert bg != "rgb(255, 255, 255)", bg
            assert not errs, errs
            browser.close()
    finally:
        server.shutdown()
