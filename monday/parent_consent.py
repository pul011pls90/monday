"""Minor (<18) parental email 6-digit OTP verification and assurance gate."""
from __future__ import annotations

from datetime import timedelta
from email.message import EmailMessage
import hashlib
import hmac
import logging
import re
import secrets
import smtplib

from flask import current_app
from flask_babel import gettext as _

from .audit import write_audit_log
from .extensions import db
from .legal import get_legal_context
from .models import StudentProfile, User, utcnow

log = logging.getLogger(__name__)

MIN_STUDENT_AGE = 6
MAX_STUDENT_AGE = 99
ADULT_AGE = 18

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_minor_consent_enforced() -> bool:
    """Return True when minor age capture & parent verification are active."""
    cfg = current_app.config
    if not cfg.get("MINOR_CONSENT_ENABLED", True):
        return False
    if cfg.get("TESTING", False) and not cfg.get("MINOR_CONSENT_IN_TESTING", False):
        return False
    return True


def parse_age(raw_val: str | int | None) -> int | None:
    """Parse and validate a student's age in years (`6..99`), or return None if invalid."""
    if raw_val is None:
        return None
    s = str(raw_val).strip()
    if not s.isdigit():
        return None
    val = int(s)
    if MIN_STUDENT_AGE <= val <= MAX_STUDENT_AGE:
        return val
    return None


def is_valid_email(addr: str | None) -> bool:
    s = (addr or "").strip().lower()
    return bool(s and len(s) <= 254 and _EMAIL_RE.match(s))


def needs_age_capture(user: User | None) -> bool:
    """True for un-onboarded student accounts that have not yet recorded their age."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "role", None) != "student":
        return False
    if not is_minor_consent_enforced():
        return False
    prof = user.profile
    if prof and prof.onboarded:
        return False
    return prof is None or prof.age is None


def needs_parent_verification(user: User | None) -> bool:
    """True whenever a student has `age < 18` and has not yet completed parent assurance."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "role", None) != "student":
        return False
    if not current_app.config.get("MINOR_CONSENT_ENABLED", True):
        return False
    prof = user.profile
    if not prof or prof.age is None:
        return False
    return prof.age < ADULT_AGE and prof.parent_verified_at is None


def needs_minor_gate(user: User | None) -> bool:
    """True when a student must visit `/parent-consent` before accessing onboarding or content."""
    return needs_age_capture(user) or needs_parent_verification(user)


def mask_email(addr: str | None) -> str:
    s = (addr or "").strip()
    if "@" not in s:
        return s
    local, dom = s.split("@", 1)
    if len(local) <= 2:
        masked_local = local[:1] + "***"
    else:
        masked_local = local[0] + "***" + local[-1]
    return f"{masked_local}@{dom}"


def _code_hmac(user_id: int, parent_email: str, code: str) -> str:
    secret = str(current_app.config.get("SECRET_KEY") or "").encode("utf-8")
    msg = f"monday:parent-otp:v1:{user_id}:{parent_email.strip().lower()}:{code.strip()}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def _send_parent_otp_email(*, to_email: str, student_name: str, student_email: str, code: str, ttl_min: int) -> tuple[bool, str | None]:
    """Send 6-digit parent confirmation email via SMTP (or return dev preview code when SMTP is unconfigured locally)."""
    cfg = current_app.config
    smtp_host = (cfg.get("SMTP_HOST") or "").strip()
    is_prod = bool(cfg.get("IS_PRODUCTION", False) or cfg.get("PUBLIC_PREFLIGHT_STRICT", False))

    if not smtp_host:
        if is_prod:
            log.error("SMTP_HOST is not configured in production; cannot send parent verification code.")
            return False, None
        # Local dev / test fallback: log & return code so local UI testing works before SMTP setup
        log.info("[DEV parent-consent] Parent OTP for %s (student %s): %s", to_email, student_email, code)
        return True, code

    msg = EmailMessage()
    msg["Subject"] = f"Monday — код подтверждения родителя: {code}"
    msg["From"] = cfg.get("SMTP_FROM_EMAIL") or "noreply@monday.kg"
    msg["To"] = to_email
    msg.set_content(
        f"Здравствуйте!\n\n"
        f"{student_name} ({student_email}) создаёт учебный аккаунт на образовательной платформе Monday.\n"
        f"Поскольку ученику меньше 18 лет, для открытия доступа требуется согласие родителя или законного представителя.\n\n"
        f"6-значный код подтверждения: {code}\n"
        f"(действителен {ttl_min} минут)\n\n"
        f"Передайте этот код ребёнку или введите его на экране подтверждения и отметьте согласие.\n"
        f"Если вы не давали согласия, просто проигнорируйте это письмо.\n\n"
        f"---\n"
        f"Hello!\n"
        f"{student_name} ({student_email}) is registering a student account on Monday.\n"
        f"Parent/guardian confirmation code: {code} (valid for {ttl_min} minutes).\n"
    )

    port = int(cfg.get("SMTP_PORT", 587) or 587)
    user = (cfg.get("SMTP_USER") or "").strip()
    pw = (cfg.get("SMTP_PASSWORD") or "").strip()
    use_tls = bool(cfg.get("SMTP_USE_TLS", True))

    try:
        if port == 465:
            with smtplib.SMTP_SSL(smtp_host, port, timeout=15) as server:
                if user and pw:
                    server.login(user, pw)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, port, timeout=15) as server:
                if use_tls:
                    server.starttls()
                if user and pw:
                    server.login(user, pw)
                server.send_message(msg)
        return True, None
    except Exception as exc:
        log.error("Failed to send parent OTP email via SMTP (%s)", type(exc).__name__)
        return False, None


def issue_parent_code(user: User, raw_parent_email: str) -> tuple[bool, str, str | None]:
    """Validate parent email, generate & hash a 6-digit code, send it, and return (ok, message, dev_code)."""
    parent_email = (raw_parent_email or "").strip().lower()
    if not is_valid_email(parent_email):
        return False, _("Проверьте email родителя: в нём ошибка."), None
    if parent_email == (user.email or "").strip().lower():
        return False, _("Укажите email родителя или законного представителя, отличный от вашего."), None

    prof = user.profile
    if prof is None:
        prof = StudentProfile(user=user)
        db.session.add(prof)
        db.session.flush()

    now = utcnow()
    cooldown_sec = int(current_app.config.get("PARENT_CODE_COOLDOWN_SECONDS", 60) or 60)
    if (
        prof.parent_code_sent_at
        and prof.parent_email == parent_email
        and (now - prof.parent_code_sent_at).total_seconds() < cooldown_sec
    ):
        wait_s = max(1, int(cooldown_sec - (now - prof.parent_code_sent_at).total_seconds()))
        return False, _("Повторно отправить код можно через %(s)s сек.", s=wait_s), None

    ttl_min = int(current_app.config.get("PARENT_CODE_TTL_MINUTES", 15) or 15)
    code = f"{secrets.randbelow(1_000_000):06d}"

    sent_ok, dev_code = _send_parent_otp_email(
        to_email=parent_email,
        student_name=user.name or user.email,
        student_email=user.email,
        code=code,
        ttl_min=ttl_min,
    )
    if not sent_ok:
        return False, _("Не удалось отправить письмо на почту родителя. Попробуйте позже."), None

    prof.parent_email = parent_email
    prof.parent_code_hash = _code_hmac(user.id, parent_email, code)
    prof.parent_code_sent_at = now
    prof.parent_code_expires_at = now + timedelta(minutes=ttl_min)
    prof.parent_code_attempts = 0
    write_audit_log(
        actor_id=user.id,
        action="minor.parent_code.sent",
        entity_type="user",
        entity_id=user.id,
        new_value={"age": prof.age, "parent_email_masked": mask_email(parent_email)},
    )
    db.session.commit()
    return True, _("6-значный код отправлен на почту родителя."), dev_code


def verify_parent_code(user: User, raw_code: str, parent_assured: bool) -> tuple[bool, str]:
    """Verify the 6-digit code and mandatory parent assurance checkbox, unlocking platform access."""
    prof = user.profile
    if not prof or not prof.parent_email or not prof.parent_code_hash:
        return False, _("Сначала запросите 6-значный код на почту родителя.")

    if not parent_assured:
        return False, _("Родитель или законный представитель должен отметить галочку подтверждения согласия.")

    now = utcnow()
    if not prof.parent_code_expires_at or now > prof.parent_code_expires_at:
        return False, _("Срок действия кода истёк. Отправьте новый 6-значный код.")

    max_attempts = int(current_app.config.get("PARENT_CODE_MAX_ATTEMPTS", 5) or 5)
    if (prof.parent_code_attempts or 0) >= max_attempts:
        return False, _("Слишком много неверных попыток. Запросите новый 6-значный код.")

    clean_code = "".join(ch for ch in (raw_code or "") if ch.isdigit())
    if len(clean_code) != 6:
        return False, _("Введите 6-значный код из письма.")

    expected_hash = _code_hmac(user.id, prof.parent_email, clean_code)
    if not hmac.compare_digest(prof.parent_code_hash, expected_hash):
        prof.parent_code_attempts = (prof.parent_code_attempts or 0) + 1
        db.session.commit()
        left = max(0, max_attempts - prof.parent_code_attempts)
        if left == 0:
            return False, _("Код неверный. Лимит попыток исчерпан — запросите новый код.")
        return False, _("Код неверный. Осталось попыток: %(n)s.", n=left)

    legal = get_legal_context()
    policy_ver = str(legal.get("effective_date") or "2026-12-01")[:32]
    prof.parent_verified_at = now
    prof.parent_consent_version = policy_ver
    prof.parent_code_hash = None
    prof.parent_code_expires_at = None
    prof.parent_code_attempts = 0

    write_audit_log(
        actor_id=user.id,
        action="minor.parent_consent.verified",
        entity_type="user",
        entity_id=user.id,
        new_value={
            "age": prof.age,
            "parent_email": prof.parent_email,
            "policy_version": policy_ver,
            "verified_at": now.isoformat(),
        },
        reason="Parent/guardian verified 6-digit email OTP and confirmed consent",
    )
    db.session.commit()
    return True, _("Согласие родителя подтверждено! Доступ к платформе открыт.")
