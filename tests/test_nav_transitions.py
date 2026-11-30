"""Smooth navigation: View Transitions CSS, fade-in fallback, and the sidebar/session memory script (js/nav.js)."""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess

import pytest

from config import Config
from monday import create_app
from monday.extensions import db
from monday.models import StudentProfile, User

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATIC = ROOT / "monday" / "static"


def _make_app(tmp_path):
    class Cfg(Config):
        TESTING = True
        WTF_CSRF_ENABLED = False
        SEED_DEMO = False
        DATA_FIXES = False
        IMPORT_PACKS = False
        RATELIMIT_ENABLED = False
        PUBLIC_SITE_ENABLED = False
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp_path / 'nav.db'}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        PUBLIC_SAMPLE_MEDIA_FOLDER = str(tmp_path / "public_sample_media")

    return create_app(Cfg, seed_if_empty=False)


def _login(client, email, password):
    assert client.post("/login", data={"email": email, "password": password}).status_code == 302


def test_transition_css_covers_both_paths_and_reduced_motion():
    css = (STATIC / "css" / "transitions.css").read_text(encoding="utf-8")
    assert "@view-transition { navigation: auto; }" in css
    # the side menu and the sky are pinned instead of blinking between pages
    assert re.search(r"\.rail\s*\{\s*view-transition-name:\s*app-rail", css)
    assert re.search(r"\.page-sky\s*\{\s*view-transition-name:\s*app-sky", css)
    # fallback fades only the content, never the chrome
    assert "html.nav-fallback" in css and "nav-fade-in" in css
    # reduced motion switches everything off (OS setting and the in-app preference)
    assert "prefers-reduced-motion: reduce" in css and "navigation: none" in css
    assert 'html[data-motion="reduce"]' in css


def test_nav_script_remembers_sidebar_and_session_per_user():
    js = (STATIC / "js" / "nav.js").read_text(encoding="utf-8")
    assert "sessionStorage" in js
    assert 'monday_nav:' in js and 'dataset.userId' in js          # keyed by user, never shared between accounts
    assert '"rail"' in js and '"pages"' in js                        # side menu scroll + per-page scroll
    assert "/logout" in js and "clearAll" in js                      # wiped on sign-out
    assert "back_forward" in js                                      # Back/Forward restore


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_nav_script_is_valid_javascript():
    res = subprocess.run(["node", "--check", str(STATIC / "js" / "nav.js")], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_every_layout_ships_the_transition_assets(tmp_path):
    app = _make_app(tmp_path)
    with app.app_context():
        stu = User(email="nav_s@test.local", name="Nav Student", role="student", is_approved=True)
        stu.set_password("Pass123456!")
        adm = User(email="nav_a@test.local", name="Nav Admin", role="admin", is_approved=True)
        adm.set_password("StrongAdmin123!")
        db.session.add_all([stu, adm])
        db.session.flush()
        db.session.add(StudentProfile(user_id=stu.id, exam="SAT", onboarded=True))
        db.session.commit()

    def assert_assets(html):
        assert "css/transitions.css" in html
        assert "js/nav.js" in html
        assert "nav-fallback" in html and "CSSViewTransitionRule" in html   # early class, set before first paint

    anon = app.test_client()
    assert_assets(anon.get("/login").get_data(as_text=True))               # base.html only (no side menu)

    for email, password, url in (
        ("nav_s@test.local", "Pass123456!", "/home"),
        ("nav_a@test.local", "StrongAdmin123!", "/admin/"),
    ):
        client = app.test_client()
        _login(client, email, password)
        resp = client.get(url)
        assert resp.status_code == 200, url
        html = resp.get_data(as_text=True)
        assert_assets(html)
        # layout pages restore the side menu scroll before the first paint, right after the menu itself
        assert 'class="rail"' in html
        nav_end = html.index("</nav>", html.index('class="rail"'))
        snippet = html.index('monday_nav:"+', nav_end)
        assert snippet - nav_end < 600
        assert html.count('class="rail"') == 1                              # view-transition-name must stay unique

    # served as real static files
    assert anon.get("/static/css/transitions.css").status_code == 200
    assert anon.get("/static/js/nav.js").status_code == 200
