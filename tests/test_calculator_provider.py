"""Tests for per-student graphing calculator provider (JSXGraph + KaTeX default vs Desmos)."""
from __future__ import annotations

import threading
from werkzeug.serving import make_server

from config import Config
from monday import create_app
from monday.extensions import db
from monday.models import ContentNode, Question, StudentProfile, User, Work, WorkVersion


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

            # Invalid expression shows friendly error without throwing
            page.fill(".jxg-calc__input", "y = 2x + ((")
            page.locator(".jxg-calc__err").wait_for(state="visible", timeout=2000)

            # Reset restores default expression and hides error
            page.click(".jxg-calc__bar button")
            assert page.locator(".jxg-calc__err").is_hidden()

            # Mobile 390x844 check: zero horizontal overflow
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(100)
            ov = page.evaluate("() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth })")
            assert ov["sw"] <= ov["iw"] + 1, ov
            assert errs == []
            browser.close()
    finally:
        server.shutdown()
