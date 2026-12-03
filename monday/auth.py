"""Login, registration, invite codes, theme and language switches."""
import base64
import hashlib
import hmac
from datetime import datetime
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, flash, make_response, redirect, render_template, request, session, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required, login_user, logout_user

from config import Config

from .access import min_password_length
from .extensions import db, limiter
from .models import utcnow
from .models import StudentProfile, User
from .parent_consent import (
    ADULT_AGE,
    is_minor_consent_enforced,
    is_valid_email,
    issue_parent_code,
    mask_email,
    needs_age_capture,
    needs_minor_gate,
    needs_parent_verification,
    parse_age,
    verify_parent_code,
)
from .student_links import (
    claim_code,
    inspect_code_for_student,
    masked_student_name,
    normalize_invite_code,
)


def _account_rate_key():
    from flask_limiter.util import get_remote_address
    if current_user and current_user.is_authenticated:
        return f"user:{current_user.id}"
    return f"ip:{get_remote_address()}"

bp = Blueprint("auth", __name__)


def _no_store_render(template: str, status: int = 200, **ctx):
    resp = make_response(render_template(template, **ctx), status)
    resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp


def _home_for(user):
    if getattr(user, "must_change_password", False):
        return url_for("auth.force_password_change")
    if user.role in ("sales_manager", "supervisor"):
        return url_for("manager.dashboard")
    if user.is_assistant:
        return url_for("assistant.home")
    if user.is_teacher:
        return url_for("teacher.dashboard") if user.is_approved else url_for("auth.pending")
    if needs_minor_gate(user):
        return url_for("auth.parent_consent")
    if not (user.profile and user.profile.onboarded):
        return url_for("student.onboarding")
    return url_for("student.home")


def _safe_next(target):
    if not target or "\\" in target or not target.startswith("/") or target.startswith("//"):
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return None
    return target


def _normalize_invite_code(code):
    return normalize_invite_code(code)


def link_invite_code(user, code):
    """Attach a student account to a StudentRecord via a one-time invite code."""
    return claim_code(user, code)


@bp.route("/")
def index():
    from .public_site import is_admin_public_preview, is_public_site_enabled, render_landing_page

    if is_admin_public_preview():
        return render_landing_page()
    if current_user.is_authenticated:
        return redirect(_home_for(current_user))
    if is_public_site_enabled():
        return render_landing_page()
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute; 40 per hour", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_home_for(current_user))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(request.form.get("password", "")):
            flash(_("Неверный email или пароль."), "error")
            return render_template("auth/welcome.html", tab="login", form=request.form), 401
        if user.is_blocked:
            flash(_("Аккаунт заблокирован. Напиши администратору."), "error")
            return render_template("auth/welcome.html", tab="login", form=request.form), 403
        from .deploy_safety import ALLOWED_DURING_LOCK_ROLES, get_maintenance_state, render_site_locked_response
        maint_row = get_maintenance_state()
        if maint_row.state == "locked" and user.role not in ALLOWED_DURING_LOCK_ROLES:
            return render_site_locked_response(maint_row)
        if user.auth_provider != "password":
            user.auth_provider = "password"
            db.session.commit()
        pending_code = session.pop("invite_code", None)
        session.clear()
        login_user(user, remember=bool(request.form.get("remember")))
        if pending_code and user.role == "student":
            session["invite_code"] = pending_code
            return redirect(url_for("auth.join", code=pending_code))
        return redirect(_safe_next(request.args.get("next")) or _home_for(user))
    return _no_store_render(
        "auth/welcome.html",
        tab="login",
        form={},
        show_intro=not bool(session.get("_flashes")),
    )


GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USER = "https://openidconnect.googleapis.com/v1/userinfo"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")


def _pkce_challenge(verifier):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _parse_and_verify_id_token(id_token, expected_aud, expected_nonce):
    """Validate OIDC claims on an id_token returned directly by Google's HTTPS token endpoint."""
    import json
    import time
    parts = (id_token or "").split(".")
    if len(parts) != 3:
        raise ValueError("Malformed id_token")
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    claims = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8"))
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise ValueError("Invalid id_token issuer")
    aud = claims.get("aud")
    if isinstance(aud, list):
        if expected_aud not in aud:
            raise ValueError("Invalid id_token audience")
    elif aud != expected_aud:
        raise ValueError("Invalid id_token audience")
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or exp < time.time() - 60:
        raise ValueError("Expired id_token")
    tok_nonce = claims.get("nonce") or ""
    if not expected_nonce or not hmac.compare_digest(str(tok_nonce), str(expected_nonce)):
        raise ValueError("Invalid id_token nonce")
    if not (claims.get("sub") or "").strip():
        raise ValueError("Missing id_token sub")
    return claims


def _google_post(url, fields):
    """Google's token endpoint (a function of its own so tests can stand in for Google)."""
    import json
    import urllib.parse
    import urllib.request
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())


def _google_get(url, token):
    import json
    import urllib.request
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())


@bp.route("/login/google")
@limiter.limit("15 per minute")
def google_login():
    """Sign in with Google (OAuth 2 / OpenID Connect with PKCE + nonce). Needs GOOGLE_CLIENT_ID and _SECRET."""
    import secrets
    import urllib.parse
    from flask import current_app
    if current_user.is_authenticated:
        return redirect(_home_for(current_user))
    if not current_app.config.get("GOOGLE_CLIENT_ID") or not current_app.config.get("GOOGLE_CLIENT_SECRET"):
        flash(_("Вход через Google заработает после подключения ключей Google. Пока войдите по email."), "info")
        return redirect(url_for("auth.login"))
    session["google_state"] = state = secrets.token_urlsafe(24)
    session["google_verifier"] = verifier = secrets.token_urlsafe(48)
    session["google_nonce"] = nonce = secrets.token_urlsafe(24)
    session["google_next"] = _safe_next(request.args.get("next"))
    return redirect(GOOGLE_AUTH + "?" + urllib.parse.urlencode({
        "client_id": current_app.config["GOOGLE_CLIENT_ID"],
        "redirect_uri": url_for("auth.google_callback", _external=True),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": _pkce_challenge(verifier),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }))


@bp.route("/login/google/callback")
def google_callback():
    """Google sends the student back here. Identity is bound to immutable google_sub (OIDC sub).
    Staff/admin password accounts cannot be silently linked by email; new emails create student accounts only."""
    import secrets
    from flask import current_app
    state = session.pop("google_state", None)
    verifier = session.pop("google_verifier", None)
    nonce = session.pop("google_nonce", None)
    got_state = request.args.get("state") or ""
    if not state or not verifier or not hmac.compare_digest(str(got_state), str(state)) or not request.args.get("code"):
        if request.args.get("error") != "access_denied":   # «Отмена» on Google's page needs no message
            flash(_("Не получилось войти через Google. Попробуй ещё раз."), "error")
        return redirect(url_for("auth.login"))
    try:
        token = _google_post(GOOGLE_TOKEN, {
            "code": request.args["code"],
            "client_id": current_app.config["GOOGLE_CLIENT_ID"],
            "client_secret": current_app.config.get("GOOGLE_CLIENT_SECRET") or "",
            "redirect_uri": url_for("auth.google_callback", _external=True),
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        })
        id_claims = {}
        if token.get("id_token"):
            id_claims = _parse_and_verify_id_token(token["id_token"], current_app.config["GOOGLE_CLIENT_ID"], nonce)
        info = _google_get(GOOGLE_USER, token["access_token"])
        if id_claims and info.get("sub") and str(info["sub"]) != str(id_claims["sub"]):
            raise ValueError("Mismatched OIDC sub between id_token and userinfo")
    except Exception as e:   # Google unreachable, invalid OIDC claims, or code refused
        current_app.logger.warning("Google sign-in failed: %s", e)
        flash(_("Не получилось войти через Google. Попробуй ещё раз."), "error")
        return redirect(url_for("auth.login"))
    sub = str(id_claims.get("sub") or info.get("sub") or "").strip()[:64]
    email = (info.get("email") or id_claims.get("email") or "").strip().lower()
    email_verified = info.get("email_verified") if "email_verified" in info else id_claims.get("email_verified")
    if not sub or not email or not email_verified:
        flash(_("Google не подтвердил почту этого аккаунта. Войди по почте и паролю."), "error")
        return redirect(url_for("auth.login"))
    user = User.query.filter_by(google_sub=sub).first()
    if user is None:
        existing = User.query.filter_by(email=email).first()
        if existing is not None:
            if existing.is_blocked:
                flash(_("Аккаунт заблокирован. Напиши администратору."), "error")
                return redirect(url_for("auth.login"))
            if existing.role != "student":
                flash(_("Вход через Google для аккаунтов преподавателей и администраторов недоступен. Войдите по email и паролю."), "error")
                return redirect(url_for("auth.login"))
            if existing.google_sub and existing.google_sub != sub:
                flash(_("Этот email уже привязан к другому аккаунту Google. Войди по почте и паролю."), "error")
                return redirect(url_for("auth.login"))
            existing.google_sub = sub
            existing.auth_provider = "google"
            db.session.commit()
            user = existing
        else:
            lang = request.cookies.get("lang")
            user = User(name=(info.get("name") or email.split("@")[0]).strip()[:120], email=email, role="student",
                        is_approved=True, auth_provider="google", google_sub=sub,
                        language=lang if lang in Config.LANGUAGES else "ru",
                        theme=request.cookies.get("theme") if request.cookies.get("theme") in ("light", "dark") else "light")
            user.set_password(secrets.token_urlsafe(32))   # nobody knows it; a teacher or admin can give a temporary one
            user.profile = StudentProfile()
            db.session.add(user)
            db.session.commit()
    elif user.is_blocked:
        flash(_("Аккаунт заблокирован. Напиши администратору."), "error")
        return redirect(url_for("auth.login"))
    from .deploy_safety import ALLOWED_DURING_LOCK_ROLES, get_maintenance_state, render_site_locked_response
    maint_row = get_maintenance_state()
    if maint_row.state == "locked" and user.role not in ALLOWED_DURING_LOCK_ROLES:
        return render_site_locked_response(maint_row)
    code = session.pop("invite_code", None)
    next_url = _safe_next(session.pop("google_next", None))
    session.clear()
    login_user(user, remember=False)
    if code and user.role == "student":
        session["invite_code"] = code
        return redirect(url_for("auth.join", code=code))
    return redirect(next_url or _home_for(user))


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute; 20 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(_home_for(current_user))
    form = request.form if request.method == "POST" else {"invite_code": session.get("invite_code", "")}
    if request.method == "POST":
        name = form.get("name", "").strip()
        email = form.get("email", "").strip().lower()
        password = form.get("password", "")
        role = "teacher" if form.get("role") == "teacher" else "student"
        raw_age = (form.get("age") or "").strip()
        age = parse_age(raw_age) if role == "student" and raw_age != "" else None
        parent_email_in = (form.get("parent_email") or "").strip().lower()
        errors = []
        if len(name) < 2:
            errors.append(_("Напиши имя."))
        if "@" not in email or "." not in email.split("@")[-1]:
            errors.append(_("Проверь email: в нём ошибка."))
        if role == "student":
            if raw_age != "" and age is None:
                errors.append(_("Укажи корректный возраст (от 6 до 99 лет)."))
            elif raw_age == "" and is_minor_consent_enforced():
                errors.append(_("Укажи свой возраст."))
            if age is not None and age < ADULT_AGE and parent_email_in:
                if not is_valid_email(parent_email_in):
                    errors.append(_("Проверьте email родителя: в нём ошибка."))
                elif parent_email_in == email:
                    errors.append(_("Укажите email родителя или законного представителя, отличный от вашего."))
        min_len = min_password_length(role)
        if len(password) < min_len:
            errors.append(_("Пароль должен быть не короче %(n)s символов.", n=min_len))
        if User.query.filter_by(email=email).first():
            errors.append(_("Этот email уже зарегистрирован."))
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("auth/welcome.html", tab="register", form=form), 400
        user = User(name=name, email=email, role=role, is_approved=(role == "student"),
                    language=request.cookies.get("lang", "ru") if request.cookies.get("lang") in Config.LANGUAGES else "ru",
                    theme=request.cookies.get("theme", "light") if request.cookies.get("theme") in ("light", "dark") else "light")
        user.set_password(password)
        if role == "student":
            user.profile = StudentProfile(age=age)
        db.session.add(user)
        db.session.commit()
        code = form.get("invite_code", "").strip() or session.pop("invite_code", None)
        session.clear()
        login_user(user)
        if role == "student" and age is not None and age < ADULT_AGE:
            if code:
                session["pending_invite_code"] = code
            if parent_email_in:
                ok_otp, otp_msg, dev_code = issue_parent_code(user, parent_email_in)
                if dev_code:
                    session["dev_parent_otp"] = dev_code
                flash(otp_msg, "info" if ok_otp else "error")
            return redirect(url_for("auth.parent_consent"))
        if code and role == "student":
            ok, msg = link_invite_code(user, code)
            flash(msg, "success" if ok else "error")
        return redirect(_home_for(user))
    return _no_store_render("auth/welcome.html", tab="register", form=form)


@bp.route("/join/<code>", methods=["GET", "POST"])
@limiter.limit("15 per minute")
@limiter.limit("15 per minute", key_func=_account_rate_key)
def join(code):
    """Student connection-code claim link (/join/MND-XXXXXXXXXXXX).

    Logged-out visitors receive identical responses regardless of code validity (no oracle).
    Authenticated students see a confirmation step ('Вы — Айдана А.?') and claim atomically on POST.
    """
    norm = _normalize_invite_code(code)
    if not current_user.is_authenticated:
        if request.method == "POST":
            abort(403)
        if norm:
            session["invite_code"] = norm
        flash(_("Зарегистрируйся или войди, и код подключения сработает автоматически."), "info")
        return redirect(url_for("auth.register"))

    if current_user.role != "student":
        if request.method == "POST":
            abort(403)
        flash(_("Код приглашения предназначен для ученика."), "error")
        return redirect(_home_for(current_user))

    if request.method == "POST":
        if request.form.get("action") == "cancel":
            session.pop("invite_code", None)
            flash(_("Привязка отменена."), "info")
            return redirect(_home_for(current_user))
        session.pop("invite_code", None)
        ok, msg = claim_code(current_user._get_current_object(), norm)
        flash(msg, "success" if ok else "error")
        return redirect(_home_for(current_user))

    ok, rec, err = inspect_code_for_student(current_user._get_current_object(), norm)
    masked_name = masked_student_name(rec.name) if ok and rec else None
    return _no_store_render(
        "auth/join_confirm.html",
        code=norm,
        can_claim=ok,
        masked_name=masked_name,
        error_msg=err,
    )


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    resp = redirect(url_for("auth.login"))
    resp.set_cookie(
        "monday_sw_clear",
        "1",
        max_age=60,
        httponly=False,
        samesite="Lax",
        secure=bool(current_app.config.get("SESSION_COOKIE_SECURE")),
    )
    return resp


@bp.route("/pending")
@login_required
def pending():
    if current_user.is_approved:
        return redirect(_home_for(current_user))
    return render_template("auth/pending.html")


@bp.route("/parent-consent", methods=["GET", "POST"])
@login_required
@limiter.limit("10 per minute; 40 per hour", methods=["POST"], key_func=_account_rate_key)
def parent_consent():
    """Age check (for OAuth sign-ups) and 6-digit parent email OTP + assurance gate for minors (<18)."""
    user_obj = current_user._get_current_object()
    if user_obj.role != "student" or not needs_minor_gate(user_obj):
        return redirect(_home_for(user_obj))

    prof = user_obj.profile
    if prof is None:
        prof = StudentProfile(user=user_obj)
        db.session.add(prof)
        db.session.commit()

    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        if action == "set_age":
            age_val = parse_age(request.form.get("age"))
            if age_val is None:
                flash(_("Укажи корректный возраст (от 6 до 99 лет)."), "error")
                return _no_store_render("auth/parent_consent.html", status=400, step="age", profile=prof, dev_code=None)
            prof.age = age_val
            db.session.commit()
            if age_val >= ADULT_AGE:
                pending_inv = session.pop("pending_invite_code", None)
                if pending_inv:
                    ok, msg = link_invite_code(user_obj, pending_inv)
                    flash(msg, "success" if ok else "error")
                return redirect(_home_for(user_obj))
            parent_email_in = (request.form.get("parent_email") or "").strip()
            if parent_email_in:
                ok_otp, msg_otp, dev_code = issue_parent_code(user_obj, parent_email_in)
                if dev_code:
                    session["dev_parent_otp"] = dev_code
                flash(msg_otp, "info" if ok_otp else "error")
                return redirect(url_for("auth.parent_consent"))
            return redirect(url_for("auth.parent_consent"))

        elif action == "send_code":
            ok_otp, msg_otp, dev_code = issue_parent_code(user_obj, request.form.get("parent_email", ""))
            if dev_code:
                session["dev_parent_otp"] = dev_code
            flash(msg_otp, "info" if ok_otp else "error")
            if not ok_otp:
                return _no_store_render(
                    "auth/parent_consent.html",
                    status=400,
                    step="verify" if prof.parent_code_hash else "email",
                    profile=prof,
                    masked_parent=mask_email(prof.parent_email),
                    dev_code=session.get("dev_parent_otp"),
                )
            return redirect(url_for("auth.parent_consent"))

        elif action == "change_email":
            prof.parent_code_hash = None
            prof.parent_code_expires_at = None
            prof.parent_code_attempts = 0
            session.pop("dev_parent_otp", None)
            db.session.commit()
            return redirect(url_for("auth.parent_consent"))

        elif action == "verify_code":
            assured = request.form.get("parent_assured") == "1"
            ok_ver, msg_ver = verify_parent_code(user_obj, request.form.get("code", ""), assured)
            if not ok_ver:
                flash(msg_ver, "error")
                return _no_store_render(
                    "auth/parent_consent.html",
                    status=400,
                    step="verify" if prof.parent_code_hash else "email",
                    profile=prof,
                    masked_parent=mask_email(prof.parent_email),
                    dev_code=session.get("dev_parent_otp"),
                )
            session.pop("dev_parent_otp", None)
            pending_inv = session.pop("pending_invite_code", None)
            if pending_inv:
                ok_inv, msg_inv = link_invite_code(user_obj, pending_inv)
                flash(msg_inv, "success" if ok_inv else "error")
            flash(msg_ver, "success")
            return redirect(_home_for(user_obj))

    step = "age" if needs_age_capture(user_obj) else ("verify" if prof.parent_code_hash else "email")
    return _no_store_render(
        "auth/parent_consent.html",
        step=step,
        profile=prof,
        masked_parent=mask_email(prof.parent_email),
        dev_code=session.get("dev_parent_otp") if step == "verify" else None,
    )


@bp.route("/change-password", methods=["GET", "POST"])
@login_required
@limiter.limit("5 per minute; 20 per hour", methods=["POST"])
def force_password_change():
    """Mandatory password change screen when `must_change_password` is True (CSRF + rate-limited)."""
    min_len = min_password_length(current_user.role)
    if request.method == "POST":
        cur_pw = request.form.get("current", "")
        new_pw = request.form.get("new", "")
        confirm_pw = request.form.get("confirm", "")
        errors = []
        if not current_user.check_password(cur_pw):
            errors.append(_("Текущий пароль неверный."))
        if len(new_pw) < min_len:
            errors.append(_("Новый пароль должен быть не короче %(n)s символов.", n=min_len))
        if new_pw and new_pw == cur_pw:
            errors.append(_("Новый пароль должен отличаться от временного."))
        if confirm_pw and confirm_pw != new_pw:
            errors.append(_("Пароли не совпадают."))
        if errors:
            for e in errors:
                flash(e, "error")
            return _no_store_render("auth/change_password.html", status=400, min_pw_len=min_len)

        user_obj = current_user._get_current_object()
        user_obj.set_password(new_pw)  # increments session_version -> revokes other sessions
        user_obj.must_change_password = False
        db.session.commit()
        session.clear()
        login_user(user_obj, remember=False)
        flash(_("Пароль успешно обновлён."), "success")
        return redirect(_home_for(user_obj))
    return _no_store_render("auth/change_password.html", min_pw_len=min_len)


@bp.route("/prefs/theme", methods=["POST"])
def toggle_theme():
    current = current_user.theme if current_user.is_authenticated else request.cookies.get("theme", "light")
    if current == "system":  # the toggle button flips what is on screen right now
        current = request.form.get("shown") or "light"
    new = request.form.get("theme") or ("dark" if current == "light" else "light")
    if new not in ("light", "dark", "system"):
        new = "light"
    if current_user.is_authenticated:
        current_user.theme = new
        db.session.commit()
    if request.headers.get("X-Requested-With") == "fetch":
        resp = make_response({"theme": new})
    else:
        resp = make_response(redirect(_safe_next(request.form.get("next")) or url_for("auth.index")))
    resp.set_cookie("theme", new, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


@bp.route("/about")
def about():
    from .public_site import is_admin_public_preview, is_public_site_enabled, render_about_page

    if (is_public_site_enabled() and not current_user.is_authenticated) or is_admin_public_preview():
        return render_about_page()
    return render_template("info/about.html")


@bp.route("/terms")
def terms():
    from .legal import get_legal_context
    from .public_site import _public_pricing_meta, is_admin_public_preview, is_public_site_enabled

    preview = is_admin_public_preview()
    return render_template(
        "info/terms.html",
        legal=get_legal_context(),
        pricing=_public_pricing_meta(),
        public_site_active=(is_public_site_enabled() or preview),
        admin_preview_active=preview,
    )


@bp.route("/privacy")
def privacy():
    from .legal import get_legal_context
    from .public_site import _public_pricing_meta, is_admin_public_preview, is_public_site_enabled

    preview = is_admin_public_preview()
    return render_template(
        "info/privacy.html",
        legal=get_legal_context(),
        pricing=_public_pricing_meta(),
        public_site_active=(is_public_site_enabled() or preview),
        admin_preview_active=preview,
    )


@bp.route("/refund")
def refund():
    from .legal import get_legal_context
    from .public_site import _public_pricing_meta, is_admin_public_preview, is_public_site_enabled

    preview = is_admin_public_preview()
    return render_template(
        "info/refund.html",
        legal=get_legal_context(),
        pricing=_public_pricing_meta(),
        public_site_active=(is_public_site_enabled() or preview),
        admin_preview_active=preview,
    )


@bp.route("/prefs/lang", methods=["POST"])
def set_language():
    lang = request.form.get("lang", "ru")
    if lang not in Config.LANGUAGES:
        lang = "ru"
    if current_user.is_authenticated:
        current_user.language = lang
        db.session.commit()
    resp = make_response(redirect(_safe_next(request.form.get("next")) or url_for("auth.index")))
    resp.set_cookie("lang", lang, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


@bp.route("/prefs/avatar", methods=["POST"])
@login_required
def set_avatar():
    """Upload or remove the profile picture (students and teachers)."""
    import os
    import uuid
    from flask import current_app
    from werkzeug.utils import secure_filename
    nxt = _safe_next(request.form.get("next")) or url_for("auth.index")
    if request.form.get("remove") == "1":
        current_user.avatar_path = None
        db.session.commit()
        flash(_("Фото удалено."), "success")
        return redirect(nxt)
    upload = request.files.get("avatar")
    if not upload or not upload.filename:
        flash(_("Выбери фото."), "error")
        return redirect(nxt)
    ext = secure_filename(upload.filename).rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
    if ext not in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]:
        flash(_("Фото: только PNG, JPG или WEBP."), "error")
        return redirect(nxt)
    from .images import store_image
    current_user.avatar_path = store_image(upload, f"avatar-{current_user.id}-{uuid.uuid4().hex[:8]}", kind="avatar")
    db.session.commit()
    flash(_("Фото обновлено."), "success")
    return redirect(nxt)
