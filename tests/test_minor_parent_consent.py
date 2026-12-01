"""End-to-end security & workflow tests for minor (<18) parental 6-digit OTP consent."""
from __future__ import annotations

from datetime import timedelta

import pytest

from config import Config
from monday import create_app
from monday.extensions import db
from monday.models import AuditLog, User, utcnow
import monday.parent_consent as pc


class MinorTestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    MINOR_CONSENT_ENABLED = True
    MINOR_CONSENT_IN_TESTING = True
    SEED_DEMO = False
    IMPORT_PACKS = False
    DATA_FIXES = False


@pytest.fixture()
def minor_app(tmp_path):
    db_file = tmp_path / "minor_test.db"

    class LocalCfg(MinorTestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    app = create_app(LocalCfg, seed_if_empty=False)
    yield app


def test_adult_signup_skips_parent_consent(minor_app):
    c = minor_app.test_client()
    # Missing age rejected when minor consent is enforced
    r_missing = c.post(
        "/register",
        data={"name": "Adult Missing", "email": "adult0@test.kg", "password": "Password123", "role": "student"},
    )
    assert r_missing.status_code == 400

    # Age 18 proceeds straight to /onboarding without parent gate
    r_ok = c.post(
        "/register",
        data={"name": "Adult Student", "email": "adult18@test.kg", "password": "Password123", "role": "student", "age": "18"},
    )
    assert r_ok.status_code == 302
    assert "/onboarding" in r_ok.headers["Location"]
    assert c.get("/onboarding").status_code == 200


def test_minor_signup_blocks_access_until_parent_otp_and_assurance(minor_app, monkeypatch):
    sent_codes: list[tuple[str, str]] = []

    def fake_send(*, to_email: str, student_name: str, student_email: str, code: str, ttl_min: int):
        sent_codes.append((to_email, code))
        return True, None

    monkeypatch.setattr(pc, "_send_parent_otp_email", fake_send)
    c = minor_app.test_client()

    # 1. Self-email as parent_email must be rejected on /register
    r_self = c.post(
        "/register",
        data={
            "name": "Minor Kid",
            "email": "kid15@test.kg",
            "password": "Password123",
            "role": "student",
            "age": "15",
            "parent_email": "kid15@test.kg",
        },
    )
    assert r_self.status_code == 400
    assert not sent_codes

    # 2. Register minor (age 15) with valid parent email -> sends 6-digit code & redirects to /parent-consent
    r_reg = c.post(
        "/register",
        data={
            "name": "Minor Kid",
            "email": "kid15@test.kg",
            "password": "Password123",
            "role": "student",
            "age": "15",
            "parent_email": "mom@test.kg",
        },
    )
    assert r_reg.status_code == 302
    assert "/parent-consent" in r_reg.headers["Location"]
    assert len(sent_codes) == 1
    parent_to, otp_code = sent_codes[0]
    assert parent_to == "mom@test.kg"
    assert len(otp_code) == 6 and otp_code.isdigit()

    # Plaintext code is never stored in DB
    with minor_app.app_context():
        u = User.query.filter_by(email="kid15@test.kg").first()
        assert u is not None and u.profile.age == 15
        assert u.profile.parent_code_hash and u.profile.parent_code_hash != otp_code
        assert u.profile.parent_verified_at is None

    # 3. Every student/content/API route is blocked while unverified
    for blocked_path in ("/onboarding", "/home", "/sessions", "/skills"):
        resp = c.get(blocked_path)
        assert resp.status_code == 302 and "/parent-consent" in resp.headers["Location"]

    api_resp = c.get("/bank/", headers={"Accept": "application/json"})
    assert api_resp.status_code == 403
    assert api_resp.get_json()["error"] == "parent_consent_required"

    # 4. Valid 6-digit code WITHOUT parent assurance checkbox is rejected
    r_no_check = c.post("/parent-consent", data={"action": "verify_code", "code": otp_code})
    assert r_no_check.status_code == 400

    # 5. Wrong 6-digit code WITH parent assurance checkbox is rejected & increments attempts
    r_wrong = c.post(
        "/parent-consent",
        data={"action": "verify_code", "code": "000000" if otp_code != "000000" else "999999", "parent_assured": "1"},
    )
    assert r_wrong.status_code == 400
    with minor_app.app_context():
        u = User.query.filter_by(email="kid15@test.kg").first()
        assert u.profile.parent_code_attempts == 1
        assert u.profile.parent_verified_at is None

    # 6. Correct 6-digit code + parent_assured="1" unlocks access and writes AuditLog
    r_verify = c.post(
        "/parent-consent",
        data={"action": "verify_code", "code": otp_code, "parent_assured": "1"},
    )
    assert r_verify.status_code == 302
    assert "/onboarding" in r_verify.headers["Location"]

    # Onboarding is now accessible!
    assert c.get("/onboarding").status_code == 200

    with minor_app.app_context():
        u = User.query.filter_by(email="kid15@test.kg").first()
        assert u.profile.parent_verified_at is not None
        assert u.profile.parent_code_hash is None
        log_row = AuditLog.query.filter_by(action="minor.parent_consent.verified", entity_id=u.id).first()
        assert log_row is not None
        assert log_row.new_value["parent_email"] == "mom@test.kg"
        assert log_row.new_value["age"] == 15


def test_expired_and_bruteforced_parent_codes_rejected(minor_app, monkeypatch):
    codes: list[str] = []

    def fake_send(*, to_email: str, student_name: str, student_email: str, code: str, ttl_min: int):
        codes.append(code)
        return True, None

    monkeypatch.setattr(pc, "_send_parent_otp_email", fake_send)
    c = minor_app.test_client()
    c.post(
        "/register",
        data={
            "name": "Brute Kid",
            "email": "brute@test.kg",
            "password": "Password123",
            "role": "student",
            "age": "13",
            "parent_email": "dad@test.kg",
        },
    )
    real_code = codes[-1]
    wrong_code = "111111" if real_code != "111111" else "222222"

    # Exhaust all 5 attempts
    for _ in range(5):
        res = c.post("/parent-consent", data={"action": "verify_code", "code": wrong_code, "parent_assured": "1"})
        assert res.status_code == 400

    # Even the real code is now rejected until a fresh code is requested
    res_locked = c.post("/parent-consent", data={"action": "verify_code", "code": real_code, "parent_assured": "1"})
    assert res_locked.status_code == 400

    # Advance cooldown & issue a fresh code, then expire it
    with minor_app.app_context():
        u = User.query.filter_by(email="brute@test.kg").first()
        u.profile.parent_code_sent_at = utcnow() - timedelta(minutes=2)
        db.session.commit()

    c.post("/parent-consent", data={"action": "send_code", "parent_email": "dad@test.kg"})
    fresh_code = codes[-1]
    with minor_app.app_context():
        u = User.query.filter_by(email="brute@test.kg").first()
        u.profile.parent_code_expires_at = utcnow() - timedelta(seconds=1)
        db.session.commit()

    res_exp = c.post("/parent-consent", data={"action": "verify_code", "code": fresh_code, "parent_assured": "1"})
    assert res_exp.status_code == 400


def test_oauth_user_without_age_is_prompted_for_age_first(minor_app, monkeypatch):
    codes: list[str] = []
    monkeypatch.setattr(pc, "_send_parent_otp_email", lambda **kw: (codes.append(kw["code"]) or True, None))

    with minor_app.app_context():
        u = User(name="OAuth Teen", email="teen@gmail.com", role="student", is_approved=True, auth_provider="google", google_sub="sub-teen-1")
        u.set_password("random-unused-secret-123")
        from monday.models import StudentProfile
        u.profile = StudentProfile()  # age is None
        db.session.add(u)
        db.session.commit()
        uid = u.id
        ver = u.session_version

    c = minor_app.test_client()
    with c.session_transaction() as sess:
        sess["_user_id"] = f"{uid}:{ver}"
        sess["_fresh"] = True

    # Visiting /onboarding redirects to /parent-consent age capture step
    r = c.get("/onboarding")
    assert r.status_code == 302 and "/parent-consent" in r.headers["Location"]
    body = c.get("/parent-consent").data.decode("utf-8")
    assert "Укажи свой возраст" in body

    # Entering age 16 + parent email sends OTP and moves to verify step
    r_set = c.post("/parent-consent", data={"action": "set_age", "age": "16", "parent_email": "guardian@gmail.com"})
    assert r_set.status_code == 302 and "/parent-consent" in r_set.headers["Location"]
    assert len(codes) == 1

    # Verify unlocks /onboarding
    r_ver = c.post("/parent-consent", data={"action": "verify_code", "code": codes[0], "parent_assured": "1"})
    assert r_ver.status_code == 302 and "/onboarding" in r_ver.headers["Location"]
    assert c.get("/onboarding").status_code == 200
