"""Student side: home, skills, sessions, collections, tests, homework, journal, Monday test, profile."""
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, abort, current_app, flash, jsonify, make_response, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from .models import local_date, local_midnight_utc, local_now, today as local_today  # noqa: F401
from . import formulas as monday_formulas
from .access import question_bank_access_required, student_required
from .abuse import (
    abuse_rate_key,
    check_404_probe_guard,
    enforce_question_scrape_guard,
    rate_limit_value,
    record_404_probe,
)
from .subscriptions import (
    claim_free_question_access,
    has_course_access,
    has_question_bank_access,
    has_teacher_link,
    subscription_status_summary,
)
from .auth import link_invite_code
from .constants import EXAMS, FORMAT_FOR_EXAM, LATIN_FORMATS, TEST_FORMATS, UNIVERSITY_EXAM, MISTAKE_REASONS, MODES, PACE, SESSION_LEVELS, SESSION_MINUTES, WORK_CATEGORIES
from .extensions import db, limiter
from .models import utcnow
from .models import Assignment, Attempt, AttemptAnswer, BankState, ContentNode, Question, Skill, StudentProfile, StudentRecord, User, Work, WorkVersion
from .search import search
from .services import (answer_item, build_custom_plan, ladder_next, countdown_label, current_module, current_monday_work, grade_version_attempt,
                       homework_state, is_correct, seconds_left, version_layout, latest_attempt, mistake_breakdown, monday_ranking, mondays_left,
                       next_monday_test_start, open_mistakes, pick_practice_questions, progress_summary,
                       recommended_mode, skill_map, skill_stats, student_assignments, student_pool, pool_index, user_rank, week_start)

bp = Blueprint("student", __name__)

FIX_MAX = 30  # «Работа над ошибками» started from the journal: at most this many questions

LETTERS = "АБВГДЕЖЗ"


@bp.app_context_processor
def letters():
    return {"LETTERS": LETTERS}


def _exam():
    return current_user.profile.exam if current_user.profile else None


# --------------------------------------------------------------------------- onboarding


@bp.route("/onboarding", methods=["GET", "POST"])
@login_required
def onboarding():
    if current_user.role != "student":
        return redirect(url_for("auth.index"))
    from .parent_consent import needs_minor_gate
    if needs_minor_gate(current_user):
        return redirect(url_for("auth.parent_consent"))
    profile = current_user.profile or StudentProfile(user=current_user)
    if request.method == "POST":
        exam = request.form.get("exam")
        name = request.form.get("name", "").strip()
        grade = request.form.get("grade", "")
        problems = [m for bad, m in ((exam not in EXAMS, _("Выбери экзамен.")), (len(name) < 2, _("Напиши имя.")),
                                     (grade not in ONBOARD_GRADES, _("Выбери класс."))) if bad]
        if problems:
            for m in problems:
                flash(m, "error")
            return render_template("student/onboarding.html", profile=profile, GRADES=ONBOARD_GRADES), 400
        current_user.name = name[:120]
        profile.grade = grade
        try:
            profile.daily_goal = max(5, min(int(request.form.get("daily_goal", "")), 240))
        except ValueError:
            pass
        days = sorted({int(d) for d in request.form.getlist("study_days") if d.isdigit() and 0 <= int(d) <= 6})
        level = request.form.get("start_level")
        current_user.set_prefs(study_days=days or list(range(7)),
                               start_level=level if level in ("zero", "mid", "strong") else "mid")
        profile.exam = exam
        profile.exam_date = _parse_date(request.form.get("exam_date"))
        profile.goal_score = _goal_for(exam, request.form.get("goal_score"), profile.goal_score)
        profile.region = request.form.get("region", "").strip() or None
        profile.school = request.form.get("school", "").strip() or None
        profile.country = EXAMS[exam]["country"] and str(EXAMS[exam]["country"])
        lang = request.form.get("language")
        if lang in current_app.config["LANGUAGES"]:
            current_user.language = lang
        profile.onboarded = True
        db.session.add(profile)
        db.session.commit()
        code = request.form.get("invite_code", "").strip()
        if code:
            ok, msg = link_invite_code(current_user, code)
            flash(msg, "success" if ok else "error")
        return redirect(url_for("student.home"))
    return render_template("student/onboarding.html", profile=profile, GRADES=ONBOARD_GRADES)


ONBOARD_GRADES = ("8", "9", "10", "11", "Выпускник", "Студент")   # stored as the profile's «класс»


def _parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date() if value else None
    except ValueError:
        return None


def _parse_int(value):
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def _goal_for(exam, raw, old=None):
    """Goal score checked against the exam's scale; an impossible goal is refused with a message."""
    goal = _parse_int(raw)
    e = EXAMS.get(exam)
    if goal is None or not e or e["min"] <= goal <= e["max"]:
        return goal
    flash(_("Целевой балл для %(exam)s: от %(a)s до %(b)s.", exam=e["label"], a=e["min"], b=e["max"]), "error")
    return old if old is not None and e["min"] <= old <= e["max"] else None


# --------------------------------------------------------------------------- home


@bp.route("/home")
@question_bank_access_required(tier="free_quota")
@student_required
def home():
    p = current_user.profile
    summary = progress_summary(current_user.id, p.exam)
    minutes = request.args.get("t", type=int) or 5
    start = next_monday_test_start()
    since = utcnow() - timedelta(days=7)
    breakdown = mistake_breakdown(current_user.id, since)
    week_mistakes = sum(breakdown.values())
    teacher_linked = has_teacher_link(current_user)
    assignments = (
        [a for a in student_assignments(current_user.id)
         if homework_state(a, current_user.id) in ("new", "in_progress", "overdue")]
        if teacher_linked
        else []
    )
    last_monday = _previous_monday_work(p.exam)
    rows = monday_ranking(last_monday, limit=None, viewer_id=current_user.id)
    my_place, _a = user_rank(rows, current_user.id)
    left = mondays_left(p.exam_date)
    week_solved = (AttemptAnswer.query.join(Attempt)
                   .filter(Attempt.user_id == current_user.id, AttemptAnswer.answered_at >= since).count())
    from .student_links import student_current_teachers
    return render_template(
        "student/home.html", p=p, summary=summary, mondays=left, minutes=minutes, week_solved=week_solved,
        recommended=recommended_mode(minutes), monday_countdown=None if monday_window_open() else countdown_label(start - local_now()),
        monday_start=start, breakdown=breakdown, week_mistakes=week_mistakes, assignments=assignments[:3], hw_n=len(assignments),
        my_place=my_place, strip=_monday_strip(left), task=_todays_task(p.exam, summary),
        portrait=skill_map(current_user.id, p.exam), daily=_daily_block(),
        replies=_report_replies(), practice=_practice_goal(),
        current_teachers=student_current_teachers(current_user.id),
    )


def _report_replies():
    """Answers to the student's error reports that they have not dismissed yet."""
    from .models import Report
    return (Report.query.filter(Report.author_id == current_user.id, Report.status != "open", Report.seen.is_(False))
            .order_by(Report.handled_at.desc()).limit(3).all())


def _daily_block():
    from .daily import student_daily
    return student_daily(current_user)


def _monday_strip(left, past_weeks=6):
    """Dots for the hero: the last few Mondays (with your Monday-test %) and every Monday left."""
    this_week = week_start()
    scores = {}
    for a in (Attempt.query.filter(Attempt.user_id == current_user.id, Attempt.mode == "monday",
                                   Attempt.finished_at.isnot(None)).all()):
        scores[week_start(a.finished_at.date())] = a.percent
    dots = []
    for k in range(past_weeks, 0, -1):
        d = this_week - timedelta(days=7 * k)
        dots.append({"date": d, "state": "past", "score": scores.get(d)})
    dots.append({"date": this_week, "state": "now", "score": scores.get(this_week)})
    for k in range(1, (left or 0)):
        dots.append({"date": this_week + timedelta(days=7 * k), "state": "next", "score": None})
    return dots


def _todays_task(exam, summary):
    """One clear thing to do now: the weakest started skill, else the first new skill on the route."""
    if summary["weak"]:
        w = summary["weak"][0]
        return {"skill": w["skill"], "accuracy": round(w["accuracy"] * 100), "why": "weak"}
    stats_ids = {i["skill"].id for t in skill_map(current_user.id, exam) for i in t["items"] if i["state"] != "new"}
    for t in skill_map(current_user.id, exam):
        for i in t["items"]:
            if i["state"] == "new" and i["skill"].id not in stats_ids:
                return {"skill": i["skill"], "accuracy": None, "why": "new"}
    return None


# --------------------------------------------------------------------------- skills


@bp.route("/skills")
@question_bank_access_required(tier="free_quota")
@student_required
def skills():
    own = _exam()
    view = request.args.get("exam") or ("all" if request.args.get("scope") == "all" else own)
    if view not in EXAMS and view != "all":
        view = own
    exam = None if view == "all" else view
    scope = "all" if view == "all" else "exam"
    q = request.args.get("q", "").strip().lower()
    topics = skill_map(current_user.id, exam)

    def keep(topic, sub, item):
        if scope == "exam" and item["state"] == "outside":
            return False
        if q:
            return q in item["skill"].name.lower() or q in sub["node"].name.lower() or q in topic["name"].lower()
        return True

    filtered = []
    for t in topics:
        subs = []
        for s in t["subtopics"]:
            items = [i for i in s["items"] if keep(t, s, i)]
            if items:
                subs.append({"node": s["node"], "items": items})
        if subs:
            filtered.append({**t, "subtopics": subs, "items": [i for s in subs for i in s["items"]]})
    topics = filtered
    have = Counter(sid for _i, sid, _d in pool_index(exam))
    for t in topics:
        for i in t["items"]:
            i["n"] = have.get(i["skill"].id, 0)
        t["n"] = sum(i["n"] for i in t["items"] if i["state"] != "outside")
        counted = [i for i in t["items"] if i["state"] != "outside"]
        t["mastered"] = sum(1 for i in counted if i["state"] == "mastered")
        t["counted"] = len(counted)
        target = ([i for i in counted if i["state"] == "progress" and i["n"]] or [i for i in counted if i["state"] == "new" and i["n"]]
                  or [i for i in counted if i["n"]])
        t["target"] = target[0]["skill"].id if target else None
    summary = {"total": sum(t["counted"] for t in topics), "mastered": sum(t["mastered"] for t in topics)}
    weak = progress_summary(current_user.id, own)["weak"] if exam == own else []
    highlight = weak[0]["skill"].topic_node.id if weak and weak[0]["skill"].topic_node else None

    from .course import build_course
    course = build_course(current_user.id, exam=view, q=q) if (view in ("SAT", "CSCA") and has_course_access(current_user)) else None
    return render_template("student/skills.html", topics=topics, summary=summary, scope=scope, q=q, exam=exam,
                           view=view, own=own, highlight=highlight, course=course)


# --------------------------------------------------------------------------- practice sessions


@bp.route("/sessions")
@question_bank_access_required(tier="free_quota")
@student_required
def sessions():
    recent = Attempt.query.filter(Attempt.user_id == current_user.id, Attempt.mode.in_(list(MODES.keys())))
    if current_user.profile.sessions_cleared_at:
        recent = recent.filter(Attempt.started_at > current_user.profile.sessions_cleared_at)
    recent = recent.order_by(Attempt.started_at.desc()).limit(8).all()
    exam = _exam()
    tmap = skill_map(current_user.id, exam)
    topic_of = {i["skill"].id: t["node"].id for t in tmap for i in t["items"]}
    have, pool_ids, q_meta = Counter(), set(), {}
    for qid, sid, d in pool_index(exam):
        if sid in topic_of:
            tid = topic_of[sid]
            have[(tid, d)] += 1
            pool_ids.add(qid)
            q_meta[qid] = (tid, sid, d)
    topics = []
    for t in tmap:
        n = {d: have[(t["node"].id, d)] for d in (1, 2, 3)}
        if sum(n.values()):
            topics.append({"id": t["node"].id, "name": t["name"], "n": n})
    totals = {d: sum(t["n"][d] for t in topics) for d in (1, 2, 3)}
    bank_n = sum(totals.values())

    answered_qids = pool_ids & {
        qid for (qid,) in db.session.query(AttemptAnswer.question_id).join(Attempt)
        .filter(Attempt.user_id == current_user.id, AttemptAnswer.question_id.isnot(None)).distinct()
    }
    answered_n = len(answered_qids)

    # Attribute each attempt's duration_sec evenly across its answers, plus BankState seconds.
    att_rows = (
        db.session.query(Attempt.id, Attempt.duration_sec, AttemptAnswer.question_id)
        .join(AttemptAnswer, AttemptAnswer.attempt_id == Attempt.id)
        .filter(Attempt.user_id == current_user.id, Attempt.duration_sec > 0)
        .all()
    )
    by_att, att_dur = defaultdict(list), {}
    for aid, dur, qid in att_rows:
        att_dur[aid] = dur
        by_att[aid].append(qid)
    q_sec = defaultdict(float)
    for aid, qids in by_att.items():
        if qids:
            per_q = att_dur[aid] / len(qids)
            for qid in qids:
                if qid in q_meta:
                    q_sec[qid] += per_q
    for s in BankState.query.filter_by(user_id=current_user.id).all():
        if s.question_id in q_meta and s.seconds:
            q_sec[s.question_id] += s.seconds

    weak_sids = {sid for sid, st in skill_stats(current_user.id).items() if st["state"] != "mastered"}
    mistake_sids = {a.skill_id for a in open_mistakes(current_user.id) if a.skill_id}
    buckets = defaultdict(lambda: [0, 0, 0.0])
    for qid, (tid, sid, d) in q_meta.items():
        b = buckets[(tid, d, 1 if sid in weak_sids else 0, 1 if sid in mistake_sids else 0)]
        b[0] += 1
        if qid in answered_qids:
            b[1] += 1
        b[2] += q_sec.get(qid, 0.0)
    filter_buckets = [
        {"t": tid, "d": d, "w": w, "m": m, "n": n, "s": s, "sec": round(sec)}
        for (tid, d, w, m), (n, s, sec) in buckets.items()
    ]

    init_n = sum(b["n"] for b in filter_buckets if b["w"])
    init_s = sum(b["s"] for b in filter_buckets if b["w"])
    init_sec = sum(b["sec"] for b in filter_buckets if b["w"])
    if not init_n:
        init_n, init_s, init_sec = bank_n, answered_n, round(sum(q_sec.values()))
    spent_label = f"{init_sec // 60}:{init_sec % 60:02d}"
    return render_template("student/sessions.html", bank_n=init_n, answered_n=init_s,
                           bank_pct=min(100, round(100 * init_s / init_n)) if init_n else 0,
                           spent_label=spent_label, filter_buckets=filter_buckets, recent=recent, topics=topics,
                           totals=totals, presets=current_user.profile.session_presets or [], practice=_practice_goal(),
                           PACE=PACE, SESSION_MINUTES=SESSION_MINUTES)


def _practice_goal(days=14):
    """Minutes practised per day (finished sessions, tests, homework) and the streak of days that met the goal."""
    p = current_user.profile
    goal = p.daily_goal or 15
    since = utcnow() - timedelta(days=days + 1)
    per_day = Counter()
    for a in Attempt.query.filter(Attempt.user_id == current_user.id, Attempt.finished_at.isnot(None),
                                  Attempt.finished_at >= since).all():
        per_day[local_date(a.finished_at)] += (a.time_used or 0) / 60
    today = local_today()
    # days off (not among the study days chosen in the profile) neither count nor break the streak
    off = set(range(7)) - set(current_user.pref("study_days") or range(7))
    streak, day = 0, today if per_day[today] >= goal else today - timedelta(days=1)
    for _step in range(days + 7):
        if per_day[day] >= goal:
            streak += 1
        elif day.weekday() not in off:
            break
        day -= timedelta(days=1)
    week = [{"day": today - timedelta(days=k), "min": round(per_day[today - timedelta(days=k)])} for k in range(6, -1, -1)]
    return {"goal": goal, "today": round(per_day[today]), "streak": streak, "week": week}


@bp.route("/sessions/start/<mode>", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def start_session(mode):
    if mode not in MODES or not MODES[mode]["ready"]:
        flash(_("Этот режим скоро появится."), "info")
        return redirect(url_for("student.sessions"))
    skill_id = request.form.get("skill_id", type=int)
    exam = request.form.get("exam")
    count = request.form.get("count", type=int) if mode == "darwin" else None  # the journal asks for one per open record
    questions = pick_practice_questions(current_user, mode, skill_id=skill_id,
                                        exam=exam if exam in EXAMS or exam == "all" else None,
                                        count=max(1, min(FIX_MAX, count)) if count else None)
    if not questions:
        flash(_("Пока нет вопросов для этого режима."), "error")
        return redirect(url_for("student.sessions"))
    plan = [q.id for q in questions]
    if not has_question_bank_access(current_user):
        ok_q, _u, _r, allowed_plan = claim_free_question_access(current_user.id, plan, partial=True)
        if not ok_q or not allowed_plan:
            abort(403)
        plan = allowed_plan
    att = Attempt(user=current_user, mode=mode, plan=plan, position=0, total=len(plan))
    db.session.add(att)
    db.session.commit()
    return redirect(url_for("student.session_play", attempt_id=att.id))


def _own_attempt(attempt_id):
    check_404_probe_guard()
    att = db.session.get(Attempt, attempt_id)
    if not att or att.user_id != current_user.id:
        record_404_probe("student._own_attempt")
        abort(404)
    return att


def _session_cfg(att):
    import copy
    # a deep copy: the ladder pops ids from nested lists, and an in-place change would not be saved
    return copy.deepcopy((att.draft or {}).get("cfg") or {}) if att.mode == "custom" else {}


def _finish_session(att):
    att.finished_at = utcnow()
    att.duration_sec = int((att.finished_at - att.started_at).total_seconds())
    cfg = _session_cfg(att)
    if cfg.get("minutes"):
        att.duration_sec = min(att.duration_sec, cfg["minutes"] * 60 + 59)
    att.total = len(att.answers)
    db.session.commit()
    return redirect(url_for("student.session_done", attempt_id=att.id))


def _advance(att, idx, cfg):
    """Go to the next question; ladder sessions choose it now. Returns a response when the session ends."""
    if cfg.get("level") == "ladder":
        nxt = ladder_next(att, cfg)
        att.draft = {"cfg": cfg}
        if nxt is None:
            return _finish_session(att)
        att.plan = list(att.plan) + [nxt]
    elif idx + 1 >= len(att.plan):
        return _finish_session(att)
    att.position = idx + 1
    db.session.commit()
    return None


def _hint_text(question):
    """A first step from the explanation that does not give the answer away.

    Takes the first sentence, cut into clauses (", ", "; ", ": " outside $…$), and keeps clauses until one
    would reveal the answer. If even the first clause reveals it, the hint names the skill instead.
    """
    text = question.explanation or ""
    answer = str(question.correct or "")
    if question.answer_type == "choice" and (question.options or []):
        try:
            answer = question.options[int(question.correct)]
        except (ValueError, IndexError):
            pass
    answer = answer.strip("$ ").replace(".", ",") if answer else ""
    clauses, cur, depth = [], "", 0
    for k, ch in enumerate(text):
        cur += ch
        if ch == "$":
            depth ^= 1
        elif depth == 0 and ch in ".!?" and (k + 1 == len(text) or text[k + 1] == " ") and len(cur) > 20:
            clauses.append(cur)
            break
        elif depth == 0 and ch in ",;:" and k + 1 < len(text) and text[k + 1] == " ":
            clauses.append(cur)
            cur = ""
    else:
        if cur:
            clauses.append(cur)

    def reveals(t):
        plain = t.replace(".", ",")
        return bool(answer) and (answer in plain or answer.replace(",", ".") in t)

    kept = []
    for c in clauses:
        if reveals("".join(kept) + c):
            break
        kept.append(c)
    hint = "".join(kept).strip().rstrip(",;:.")
    if len(hint) < 12:
        name = question.skill.name if question.skill else ""
        return _("Вспомни тему «%(n)s»: какое свойство или формула здесь работает?", n=name) if name else None
    return hint + "…"


@bp.route("/sessions/<int:attempt_id>", methods=["GET", "POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def session_play(attempt_id):
    att = _own_attempt(attempt_id)
    if att.mode not in MODES:
        return redirect(url_for("student.attempt_run", attempt_id=att.id))
    if att.finished_at:
        return redirect(url_for("student.session_done", attempt_id=att.id))
    cfg = _session_cfg(att)
    idx = att.position
    question = db.session.get(Question, att.plan[idx])
    if question:
        enforce_question_scrape_guard(current_user, [question.id], source="student.session_play")
    if question and not has_question_bank_access(current_user):
        ok_q, _u, _r, _a = claim_free_question_access(current_user.id, [question.id])
        if not ok_q:
            abort(403)
    answer = next((a for a in att.answers if a.index == idx), None)
    hints = set(cfg.get("hints") or [])

    if request.method == "POST":
        action = request.form.get("action")
        if action == "finish":
            return _finish_session(att)
        if action == "hint" and answer is None and cfg:
            hints.add(idx)
            cfg["hints"] = sorted(hints)
            att.draft = {"cfg": cfg}
            db.session.commit()
        elif action == "answer" and answer is None:
            given = request.form.get("given", "").strip()
            if not given:
                flash(_("Выбери или введи ответ."), "error")
                return redirect(url_for("student.session_play", attempt_id=att.id))
            ok = is_correct(question, given)
            answer = AttemptAnswer(attempt=att, index=idx, question=question, skill_id=question.skill_id, given=given,
                                   is_correct=ok, explanation_text=request.form.get("explanation_text") or None,
                                   hint_used=idx in hints)
            att.score += ok
            db.session.add(answer)
            db.session.commit()
            if cfg.get("explain") == "end":  # explanations wait for the results page
                done = _advance(att, idx, cfg)
                if done:
                    return done
        elif action == "next" and answer is not None:
            done = _advance(att, idx, cfg)
            if done:
                return done
        elif action == "reason" and answer is not None and not answer.is_correct:
            reason = request.form.get("reason")
            answer.mistake_reason = reason if reason in MISTAKE_REASONS else None
            db.session.commit()
        return redirect(url_for("student.session_play", attempt_id=att.id))

    exam = cfg.get("exam") or _exam()
    deadline = None
    if cfg.get("minutes"):
        deadline = int((att.started_at.replace(tzinfo=timezone.utc).timestamp() + cfg["minutes"] * 60) * 1000)
    return render_template("student/session.html", att=att, idx=idx, question=question, answer=answer,
                           mode=MODES[att.mode], mode_key=att.mode, cfg=cfg, deadline=deadline,
                           hint=_hint_text(question) if idx in hints else None,
                           total=max(cfg.get("count") or 0, len(att.plan)), exam=exam,
                           calculator=TEST_FORMATS.get(FORMAT_FOR_EXAM.get(exam, ""), TEST_FORMATS["plain"])["calculator"] or exam is None,
                           sheets=monday_formulas.sheets_for(current_user, exam), sheet_place="sessions")


@bp.route("/sessions/<int:attempt_id>/done")
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def session_done(attempt_id):
    att = _own_attempt(attempt_id)
    cfg = _session_cfg(att)
    answers = sorted(att.answers, key=lambda a: a.index)
    if not has_question_bank_access(current_user):
        qids = [a.question_id for a in answers if a.question_id]
        if qids:
            ok_q, _u, _r, _a = claim_free_question_access(current_user.id, qids, partial=False)
            if not ok_q:
                abort(403)
    levels = {}
    for a in answers:
        d = (a.question.difficulty if a.question else 2) or 2
        lv = levels.setdefault(d, {"ok": 0, "n": 0})
        lv["n"] += 1
        lv["ok"] += (0.5 if a.hint_used else 1) if a.is_correct else 0  # same scoring as the total: a hint costs half
    hinted = sum(1 for a in answers if a.hint_used and a.is_correct)
    score = sum(1 for a in answers if a.is_correct) - hinted * 0.5
    wrong = [a for a in answers if not a.is_correct]
    weak = Counter(a.skill_id for a in wrong if a.skill_id)
    next_skill = db.session.get(ContentNode, weak.most_common(1)[0][0]) if weak else None
    # the same review as after a test: explanation on the left, the question on the right
    rows = [{"item": a.question.snapshot(), "answer": a,
             "note": _("С подсказкой · ½") if a.is_correct and a.hint_used else MISTAKE_REASONS.get(a.mistake_reason)}
            for a in answers if a.question]
    layout = {"format": FORMAT_FOR_EXAM.get(cfg.get("exam") or _exam()), "modules": [{"start": 0, "end": len(rows)}]}
    return render_template("student/session_done.html", att=att, mode=MODES.get(att.mode), mode_key=att.mode, cfg=cfg, rows=rows, layout=layout,
                           answers=answers, levels=levels, hinted=hinted, score=score, wrong=wrong, next_skill=next_skill)


def _read_session_cfg(form):
    count = max(1, min(30, form.get("count", type=int) or 10))
    minutes = form.get("minutes", type=int)
    minutes = 0 if minutes in (None, 0) else max(1, min(120, minutes))
    level = form.get("level") if form.get("level") in SESSION_LEVELS else "ladder"
    raw = form.get("topics", "weak")
    if raw == "pick":
        topics = [int(x) for x in form.getlist("topic") if x.isdigit()] or "weak"
    else:
        topics = raw if raw in ("weak", "all", "mistakes") else "weak"
    exam = form.get("exam") if form.get("exam") in EXAMS else _exam()
    return {"count": count, "minutes": minutes, "level": level, "topics": topics,
            "explain": "end" if form.get("explain") == "end" else "now", "exam": exam}


def _start_custom(cfg):
    questions, cfg = build_custom_plan(current_user, cfg)
    if not questions:
        flash(_("По этим настройкам вопросов нет. Выбери другие темы или сложность."), "error")
        return redirect(url_for("student.sessions"))
    plan = [q.id for q in questions]
    if not has_question_bank_access(current_user):
        ok_q, _u, _r, allowed_plan = claim_free_question_access(current_user.id, plan, partial=True)
        if not ok_q or not allowed_plan:
            abort(403)
        plan = allowed_plan
    att = Attempt(user=current_user, mode="custom", plan=plan, position=0,
                  total=min(cfg.get("count") or len(plan), len(plan)), draft={"cfg": cfg})
    db.session.add(att)
    db.session.commit()
    return redirect(url_for("student.session_play", attempt_id=att.id))


@bp.route("/sessions/custom", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def session_custom():
    return _start_custom(_read_session_cfg(request.form))


@bp.route("/sessions/<int:attempt_id>/again", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def session_again(attempt_id):
    """Same settings once more (custom), or the same mode."""
    att = _own_attempt(attempt_id)
    if att.mode != "custom":
        return start_session(att.mode)
    cfg = {k: v for k, v in _session_cfg(att).items() if k in ("count", "minutes", "level", "topics", "explain", "exam")}
    return _start_custom(cfg)


@bp.route("/sessions/<int:attempt_id>/retry", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def session_retry(attempt_id):
    """Only the questions answered wrong, in a new session."""
    att = _own_attempt(attempt_id)
    ids = [a.question_id for a in sorted(att.answers, key=lambda a: a.index) if not a.is_correct and a.question_id]
    if not ids:
        return redirect(url_for("student.session_done", attempt_id=att.id))
    return _start_custom({"ids": ids, "count": len(ids), "minutes": 0, "level": "mix", "topics": "all", "explain": "now",
                          "exam": _exam()})


@bp.route("/sessions/presets", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def session_presets():
    p = current_user.profile
    presets = list(p.session_presets or [])
    if request.form.get("action") == "delete":
        k = request.form.get("index", type=int)
        if k is not None and 0 <= k < len(presets):
            presets.pop(k)
    else:
        name = (request.form.get("name") or "").strip()[:40] or _("Мой режим")
        cfg = _read_session_cfg(request.form)
        presets = [x for x in presets if x.get("name") != name][-5:] + [{"name": name, "cfg": cfg}]
        flash(_("Режим «%(n)s» сохранён.", n=name), "success")
    p.session_presets = presets[-6:]
    db.session.commit()
    return redirect(url_for("student.sessions"))


@bp.route("/sessions/clear", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def sessions_clear():
    """Empty the «Недавние сессии» list. Only the list: answers, progress and practice time stay."""
    current_user.profile.sessions_cleared_at = utcnow()
    db.session.commit()
    flash(_("Список недавних сессий очищен. Прогресс и статистика сохранены."), "success")
    return redirect(url_for("student.sessions"))


@bp.route("/goal", methods=["POST"])
@student_required
def set_goal():
    minutes = request.form.get("minutes", type=int)
    if minutes in (5, 10, 15, 20, 30, 45, 60):
        current_user.profile.daily_goal = minutes
        db.session.commit()
    return redirect(request.form.get("next") or url_for("student.home"))


# --------------------------------------------------------------------------- collections & tests


def _visible_collections():
    return Work.query.filter_by(kind="collection", status="published")


def _natural_key(text):
    """'Test 2' sorts before 'Test 10'."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower()) for part in re.split(r"(\d+)", text or "")]


def _published(w):
    return (w.current_version.published_at if w.current_version and w.current_version.published_at else w.created_at)


def _olympiad_grade(work):
    """'AMO 2025 · 10 класс' → '10'."""
    found = re.search(r"(\d{1,2})\s*класс", work.title)
    return found.group(1) if found else ""


def _olympiad_order(work):
    """Newest year first, then by grade."""
    year = re.search(r"\b(20\d\d)\b", work.title)
    return (-int(year.group(1)) if year else 0, int(_olympiad_grade(work) or 0), work.title)


def _search_works(q, works):
    """Forgiving search: the title counts most, then exam, type, author, description and the topics inside."""
    names = {n.id: f"{n.name} {n.parent.name if n.parent else ''}" for n in ContentNode.query.filter(ContentNode.level == "node").all()}
    documents = []
    for w in works:
        topics = {names.get(i.get("skill_id"), "") for i in (w.current_version.items if w.current_version else [])}
        other = [w.exam or "", EXAMS.get(w.exam, {}).get("label", ""), str(WORK_CATEGORIES.get(w.category, "")), w.author.public_name,
                 w.description or "", w.node.name if w.node else "", " ".join(topics)]
        documents.append((w, w.title, " ".join(other)))
    return search(q, documents)


def _sort_works(items, sort):
    if sort == "short":
        items.sort(key=lambda w: w.time_limit_min or 0)
    elif sort in ("easy", "hard"):
        # same difficulty keeps natural title order; tests without a level go last either way
        items.sort(key=lambda w: _natural_key(w.title))
        step = 1 if sort == "easy" else -1
        items.sort(key=lambda w: (w.current_version.level is None, step * (w.current_version.level or 0)))
    elif sort == "popular":
        counts = defaultdict(int)
        for a in Attempt.query.filter(Attempt.mode == "collection").all():
            if a.work_version:
                counts[a.work_version.work_id] += 1
        items.sort(key=lambda w: -counts[w.id])
    elif sort == "new":
        # Newest day first; within a day natural title order, so a series reads Test 1, Test 2, …
        items.sort(key=lambda w: _natural_key(w.title))
        items.sort(key=lambda w: _published(w).date(), reverse=True)
    else:  # "exam": grouped by exam, full tests before topic sets, then natural title order
        order = {code: i for i, code in enumerate(EXAMS)}
        items.sort(key=lambda w: (order.get(w.exam, len(order)), w.category != "full", _natural_key(w.title)))


@bp.route("/collections")
@question_bank_access_required(tier="free_quota")
@student_required
def collections():
    exam_filter = request.args.get("exam", "")
    cat = request.args.get("cat", "")
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "exam")
    grade = request.args.get("grade", "")
    query = _visible_collections()
    if exam_filter in EXAMS:
        query = query.filter(Work.exam == exam_filter)
    if cat in WORK_CATEGORIES:
        query = query.filter(Work.category == cat)
    works = query.all()
    olympiads, grades = [], []
    if cat == "olympiad":
        grades = sorted({g for g in map(_olympiad_grade, works) if g}, key=int)
        if grade:
            works = [w for w in works if _olympiad_grade(w) == grade]
    elif not q:  # olympiads have their own section; a search looks through everything
        olympiads = sorted((w for w in works if w.category == "olympiad"), key=_olympiad_order)
        works = [w for w in works if w.category != "olympiad"]
    if q:
        works = _search_works(q, works)
    if q and sort == "exam":
        pass  # the search already put the best matches first
    elif cat == "olympiad" and sort == "exam":
        works.sort(key=_olympiad_order)
    else:
        _sort_works(works, sort)

    if olympiads and sort != "exam":
        _sort_works(olympiads, sort)

    # Recommendations: same exam; thematic sets that cover weak skills first.
    exam = _exam()
    weak_ids = {w["skill"].id for w in progress_summary(current_user.id, exam)["weak"][:5]}
    recommended = []
    if not (q or exam_filter or cat):
        candidates = [w for w in _visible_collections().all() if w.exam == exam]
        def covers_weak(w):
            return len({i.get("skill_id") for i in w.current_version.items} & weak_ids)
        candidates.sort(key=lambda w: (-(w.category == "thematic" and covers_weak(w) > 0), -covers_weak(w)))
        recommended = candidates[:4]
        for w in recommended:
            w.weak_match = w.category == "thematic" and covers_weak(w) > 0
        if sort != "exam":
            _sort_works(recommended, sort)
    return render_template("student/collections.html", works=works, recommended=recommended, exam_filter=exam_filter,
                           cat=cat, q=q, sort=sort, olympiads=olympiads[:5], olympiad_total=len(olympiads), grades=grades, grade=grade)


@bp.route("/works/<int:work_id>")
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def work_detail(work_id):
    check_404_probe_guard()
    work = db.session.get(Work, work_id)
    if not work or work.status != "published" or work.kind not in ("collection",):
        record_404_probe("student.work_detail")
        abort(404)
    attempts = (Attempt.query.filter(Attempt.user_id == current_user.id,
                                     Attempt.work_version_id.in_([v.id for v in work.versions]))
                .order_by(Attempt.started_at.desc()).all())
    return render_template("student/work_detail.html", work=work, attempts=attempts)


@bp.route("/works/<int:work_id>/start", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def start_work(work_id):
    check_404_probe_guard()
    work = db.session.get(Work, work_id)
    if not work or work.status != "published" or work.kind != "collection":
        record_404_probe("student.start_work")
        abort(404)
    if not has_question_bank_access(current_user):
        qids = [it.get("question_id") for it in (work.current_version.items if work.current_version else []) if it.get("question_id")]
        ok_q, _u, _r, _a = claim_free_question_access(current_user.id, qids, partial=False)
        if not ok_q:
            abort(403)
    open_ones = _open_collection_attempts(work)
    if open_ones and request.form.get("restart") != "1":   # one unfinished attempt at a time: carry on with it
        return redirect(url_for("student.attempt_run", attempt_id=open_ones[0].id))
    for old in open_ones:   # «Начать заново»: the unfinished attempt and its answers go, a new one starts with a full timer
        db.session.delete(old)
    att = Attempt(user=current_user, mode="collection", work_version=work.current_version,
                  total=work.current_version.question_count)
    db.session.add(att)
    db.session.commit()
    return redirect(url_for("student.attempt_run", attempt_id=att.id))


def _open_collection_attempts(work):
    return (Attempt.query.filter(Attempt.user_id == current_user.id, Attempt.mode == "collection",
                                 Attempt.finished_at.is_(None),
                                 Attempt.work_version_id.in_([v.id for v in work.versions]))
            .order_by(Attempt.started_at.desc()).all())


@bp.route("/attempts/<int:attempt_id>", methods=["GET", "POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def attempt_run(attempt_id):
    """A timed test in its format: grid navigation (SAT, CSCA, …) or pages + answer sheet (ORT).

    SAT-style tests run in modules: when a module ends (button or timer), its answers are
    locked and the next module starts with its own timer. If the time runs out while the page
    is closed, the server moves on by itself the next time the test is opened.
    """
    att = _own_attempt(attempt_id)
    if att.mode == "homework" and not has_teacher_link(current_user):
        abort(403)
    if att.mode in MODES:
        return redirect(url_for("student.session_play", attempt_id=att.id))
    if att.finished_at:
        return redirect(url_for("student.attempt_result", attempt_id=att.id))
    version = att.work_version
    layout = version_layout(version)
    if request.method == "GET":
        _resume_clock(att)
    k, mod = current_module(att, layout)
    mod_qids = [
        version.items[idx].get("question_id")
        for idx in range(mod["start"], min(mod["end"], len(version.items or [])))
        if version and version.items and version.items[idx].get("question_id")
    ]
    if att.mode != "homework" and mod_qids:
        enforce_question_scrape_guard(current_user, mod_qids, source="student.attempt_run")
    if att.mode != "homework" and not has_question_bank_access(current_user):
        if mod_qids:
            ok_q, _u, _r, _a = claim_free_question_access(current_user.id, mod_qids, partial=False)
            if not ok_q:
                abort(403)
    if request.method == "POST":
        _merge_module_answers(att, mod, request.form)
        blocked = _empty_homework(att, request.form)
        if blocked:
            return blocked
        return _finish_attempt(att, version)
    # time ran out while away: move to the next module, or hand the test in
    left = seconds_left(att, layout)
    while left == 0 and k < len(layout["modules"]):
        att.module = k + 1
        att.module_started_at = (att.module_started_at or att.started_at) + timedelta(minutes=mod["minutes"])
        db.session.commit()
        k, mod = current_module(att, layout)
        left = seconds_left(att, layout)
    if left == 0:
        return _finish_attempt(att, version)
    earlier = sum(1 for key, v in (att.draft or {}).items()
                  if key.startswith("q") and str(v).strip() and int(key[1:]) < mod["start"])
    return render_template("student/attempt.html", att=att, version=version, layout=layout, module=k, mod=mod,
                           seconds_left=left, draft=att.draft or {}, earlier_answered=earlier, sheet_place="tests", sheets_locked=att.mode == "monday",
                           sheets=[] if att.mode == "monday" else monday_formulas.sheets_for(current_user, version.work.exam))  # the ranking stays fair


def ort_once(layout, version, draft, idx, value):
    """ORT answer sheet: the first mark is a circle; it may be corrected once (the new mark becomes a square),
    after that the answer is final. Returns False if this change isn't allowed. Updates draft["c<i>"]."""
    if layout.get("format") != "ort" or (version.items[idx] or {}).get("answer_type") != "choice":
        return True
    old = draft.get(f"q{idx}")
    if not old or old == value:
        return True
    if draft.get(f"c{idx}"):
        return False
    draft[f"c{idx}"] = "1"
    return True


def _merge_module_answers(att, mod, form):
    """Answers of the current module from a submitted form go into the draft (earlier modules stay locked)."""
    draft = dict(att.draft or {})
    layout = version_layout(att.work_version)
    for idx in range(mod["start"], mod["end"]):
        value = (form.get(f"q{idx}") or "").strip()[:64]
        if (value or f"q{idx}" in form) and not ort_once(layout, att.work_version, draft, idx, value):
            continue
        if value:
            draft[f"q{idx}"] = value
        elif f"q{idx}" in form:
            draft.pop(f"q{idx}", None)
        if draft.get(f"p{idx}"):  # a photo of a written solution counts as an answer
            draft[f"q{idx}"] = "photo"
    att.draft = draft


def answered_count(att):
    return sum(1 for k, v in (att.draft or {}).items() if k.startswith("q") and str(v).strip())


def _empty_homework(att, form):
    """Homework can't be handed in by hand with no answers. When the timer runs out it is handed in as it is
    (the teacher then sees "time ran out, no answers")."""
    if att.mode != "homework" or form.get("timeout") == "1" or answered_count(att):
        return None
    db.session.commit()
    flash(_("Ответьте хотя бы на один вопрос, чтобы сдать работу."), "error")
    return redirect(url_for("student.attempt_run", attempt_id=att.id))


def _finish_attempt(att, version):
    answers = {k: v for k, v in (att.draft or {}).items() if k[:1] in ("q", "p")}
    grade_version_attempt(att, version, answers)
    db.session.commit()
    if att.mode == "homework":
        flash(_("Домашнее задание сдано. Учитель увидит результат."), "success")
    return redirect(url_for("student.attempt_result", attempt_id=att.id))


@bp.route("/attempts/<int:attempt_id>/next-module", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def attempt_next_module(attempt_id):
    att = _own_attempt(attempt_id)
    if att.finished_at:
        return redirect(url_for("student.attempt_result", attempt_id=att.id))
    layout = version_layout(att.work_version)
    k, mod = current_module(att, layout)
    _merge_module_answers(att, mod, request.form)
    if k < len(layout["modules"]):
        att.module = k + 1
        att.module_started_at = utcnow()
        db.session.commit()
        flash(_("Модуль %(n)s завершён. Ответы в нём больше не меняются.", n=k), "info")
        return redirect(url_for("student.attempt_run", attempt_id=att.id))
    blocked = _empty_homework(att, request.form)
    if blocked:
        return blocked
    return _finish_attempt(att, att.work_version)


PAUSES = ("collection",)   # tests whose timer stops while the student is away (homework and the Monday test keep running)


def _resume_clock(att):
    """A collection test continues with the time it had when the student left: the time away moves the start forward.
    The page reports every 15 s and once more when it is closed (/alive), so at most a few seconds are lost or gained."""
    if att.mode not in PAUSES:
        return
    now = utcnow()
    if att.active_at:
        away = now - att.active_at
        if away > timedelta(seconds=2):
            att.started_at = (att.started_at or now) + away
            if att.module_started_at:
                att.module_started_at += away
    att.active_at = now
    db.session.commit()


@bp.route("/attempts/<int:attempt_id>/alive", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def attempt_alive(attempt_id):
    """The test page is still open (sent every 15 s, and when the page is left)."""
    att = _own_attempt(attempt_id)
    if att.finished_at or att.mode not in PAUSES:
        return "", 204
    att.active_at = utcnow()
    db.session.commit()
    return "", 204


@bp.route("/attempts/<int:attempt_id>/save", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def attempt_save(attempt_id):
    """Autosave one answer (q<i>) or review mark (r<i>) while the student works.

    Answers live in Attempt.draft until the test is handed in, so a reload or a lost
    connection brings the student back to the same answers with the same time left.
    """
    att = _own_attempt(attempt_id)
    if att.finished_at or att.mode in MODES:
        return jsonify(ok=False, reason="closed"), 409
    version = att.work_version
    layout = version_layout(version)
    _k, mod = current_module(att, layout)
    left = seconds_left(att, layout)
    started = att.module_started_at or att.started_at
    if left == 0 and utcnow() > started + timedelta(minutes=mod["minutes"], seconds=30):
        return jsonify(ok=False, reason="time"), 409
    name = request.form.get("name", "")
    if not re.fullmatch(r"[qr]\d{1,3}", name) or int(name[1:]) >= len(version.items):
        return jsonify(ok=False, reason="field"), 400
    if not (mod["start"] <= int(name[1:]) < mod["end"]):
        return jsonify(ok=False, reason="locked"), 409
    draft = dict(att.draft or {})
    value = request.form.get("value", "").strip()[:64]
    if name.startswith("q") and not ort_once(layout, version, draft, int(name[1:]), value):
        return jsonify(ok=False, reason="once", value=draft.get(name)), 409
    if value:
        draft[name] = value
    else:
        draft.pop(name, None)
    att.draft = draft
    db.session.commit()
    return jsonify(ok=True, answered=sum(1 for k in draft if k.startswith("q")))


ALLOWED_PHOTO = {"png", "jpg", "jpeg", "webp", "heic"}


@bp.route("/attempts/<int:attempt_id>/photo", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def attempt_photo(attempt_id):
    """Photo of a written solution (part 2 of ЕГЭ etc.), attached while the test is running."""
    import secrets as _secrets
    att = _own_attempt(attempt_id)
    if att.finished_at or att.mode in MODES:
        return jsonify(ok=False, reason="closed"), 409
    version = att.work_version
    _k, mod = current_module(att, version_layout(version))
    idx = request.form.get("idx", type=int)
    if idx is None or not (mod["start"] <= idx < mod["end"]) or version.items[idx].get("answer_type") != "written":
        return jsonify(ok=False, reason="field"), 400
    f = request.files.get("photo")
    ext = (f.filename.rsplit(".", 1)[-1].lower() if f and "." in f.filename else "")
    if not f or ext not in ALLOWED_PHOTO:
        return jsonify(ok=False, reason="type", message=_("Нужна фотография: JPG, PNG, WEBP или HEIC.")), 400
    from .images import store_image
    name = store_image(f, f"solutions/a{att.id}_{idx}_{_secrets.token_hex(6)}", kind="photo")
    draft = dict(att.draft or {})
    draft[f"p{idx}"] = name
    draft[f"q{idx}"] = "photo"
    att.draft = draft
    db.session.commit()
    return jsonify(ok=True, url=url_for("uploaded_file", filename=name))


@bp.route("/attempts/<int:attempt_id>/assess/<int:idx>", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
def attempt_assess(attempt_id, idx):
    """Self-assessment of a written answer by the criteria (a teacher's mark is final)."""
    from .services import rescore
    att = _own_attempt(attempt_id)
    if not att.finished_at:
        abort(404)
    ans = next((a for a in att.answers if a.index == idx), None)
    items = att.work_version.items
    if not ans or idx >= len(items) or items[idx].get("answer_type") != "written":
        abort(404)
    if ans.points_by == "teacher":
        flash(_("Это задание уже оценил учитель."), "info")
    else:
        pts = request.form.get("points", type=int)
        if pts is not None and 0 <= pts <= int(items[idx].get("weight") or 1):
            ans.points, ans.points_by = pts, "self"
            rescore(att)
            db.session.commit()
    return redirect(url_for("student.attempt_result", attempt_id=att.id) + f"#q{idx + 1}")


@bp.route("/attempts/<int:attempt_id>/result")
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def attempt_result(attempt_id):
    att = _own_attempt(attempt_id)
    if att.mode == "homework" and not has_teacher_link(current_user):
        abort(403)
    if not att.finished_at:
        return redirect(url_for("student.attempt_run", attempt_id=att.id))
    items = att.work_version.items if att.work_version else []
    if att.mode != "homework" and not has_question_bank_access(current_user):
        qids = [items[a.index].get("question_id") for a in att.answers if a.index < len(items) and items[a.index].get("question_id")]
        if qids:
            ok_q, _u, _r, _a = claim_free_question_access(current_user.id, qids, partial=False)
            if not ok_q:
                abort(403)
    rows = [{"item": items[a.index] if a.index < len(items) else None, "answer": a}
            for a in sorted(att.answers, key=lambda a: a.index)]
    layout = version_layout(att.work_version) if att.work_version else None
    return render_template("student/result.html", att=att, rows=rows, layout=layout)


# --------------------------------------------------------------------------- homework


@bp.route("/homework")
@question_bank_access_required(tier="teacher_linked")
@student_required
def homework():
    groups = defaultdict(list)
    for a in student_assignments(current_user.id):
        if a.work.status == "archived" and not a.attempts:
            continue
        state = homework_state(a, current_user.id)
        groups["todo" if state in ("new", "in_progress", "overdue") else "done"].append((a, state))
    groups["todo"].sort(key=lambda x: (x[0].due_at or datetime.max))
    groups["done"].sort(key=lambda x: x[0].due_at or datetime.min, reverse=True)
    teachers = StudentRecord.query.filter_by(student_user_id=current_user.id).all()
    now = utcnow()
    mission = {}
    for a, state in groups["todo"]:
        open_att = next((x for x in a.attempts if x.user_id == current_user.id and not x.finished_at), None)
        answered = sum(1 for x in open_att.answers if x.given) if open_att else 0
        left = int((a.due_at - now).total_seconds()) if a.due_at else None
        mission[a.id] = {"answered": answered, "left": left}
    # calendar: every homework on its due day; months from the earliest due date to three months ahead
    today_d = local_today()
    kinds, due_day = defaultdict(list), {}
    for a, state in groups["todo"] + groups["done"]:
        if not a.due_at:
            continue
        d = local_date(a.due_at)
        due_day[a.id] = d.isoformat()
        late = a.id in mission and mission[a.id]["left"] is not None and mission[a.id]["left"] < 0
        kinds[d].append("done" if state in ("submitted", "checked") else "late" if late else "going" if state == "in_progress" else "new")
    this_month = today_d.replace(day=1)
    first = min([this_month] + [d.replace(day=1) for d in kinds])
    last = max([_add_months(this_month, 3)] + [d.replace(day=1) for d in kinds])
    months, m = [], first
    while m <= last and len(months) < 24:
        start = m - timedelta(days=m.weekday())
        weeks_n = ((_add_months(m, 1) - start).days + 6) // 7
        cells = [start + timedelta(days=i) for i in range(weeks_n * 7)]
        months.append({"first": m, "weeks": [[{"date": d, "kinds": kinds.get(d, [])} for d in cells[w * 7:(w + 1) * 7]]
                                             for w in range(weeks_n)]})
        m = _add_months(m, 1)
    # finished work, for the «recent / 1–2 weeks / earlier» groups
    finished_on = {}
    for a, _s in groups["done"]:
        ends = [x.finished_at for x in a.attempts if x.user_id == current_user.id and x.finished_at]
        if ends:
            finished_on[a.id] = local_date(max(ends))
    return render_template("student/homework.html", todo=groups["todo"], done=groups["done"], teachers=teachers,
                           mission=mission, months=months, this_month=this_month, today_d=today_d, due_day=due_day,
                           finished_on=finished_on)


def _add_months(d, n):
    """First day of the month n months after d's month."""
    y, mo = divmod(d.month - 1 + n, 12)
    return date(d.year + y, mo + 1, 1)


def _own_assignment(assignment_id):
    a = db.session.get(Assignment, assignment_id)
    if not a or a.record.student_user_id != current_user.id:
        abort(404)
    return a


@bp.route("/homework/<int:assignment_id>")
@question_bank_access_required(tier="teacher_linked")
@student_required
def homework_detail(assignment_id):
    a = _own_assignment(assignment_id)
    state = homework_state(a, current_user.id)
    last = latest_attempt(a, current_user.id)
    open_attempt = next((x for x in a.attempts if x.user_id == current_user.id and not x.finished_at), None)
    left = int((a.due_at - utcnow()).total_seconds()) if a.due_at else None
    return render_template("student/homework_detail.html", a=a, state=state, last=last, open_attempt=open_attempt, left=left)


@bp.route("/homework/<int:assignment_id>/start", methods=["POST"])
@question_bank_access_required(tier="teacher_linked")
@student_required
def homework_start(assignment_id):
    a = _own_assignment(assignment_id)
    open_attempt = next((x for x in a.attempts if x.user_id == current_user.id and not x.finished_at), None)
    if open_attempt:
        return redirect(url_for("student.attempt_run", attempt_id=open_attempt.id))
    if a.checked_at:
        flash(_("Это задание уже проверено."), "info")
        return redirect(url_for("student.homework_detail", assignment_id=a.id))
    version = a.work.current_version
    att = Attempt(user=current_user, mode="homework", work_version=version, assignment=a, total=version.question_count)
    db.session.add(att)
    db.session.commit()
    return redirect(url_for("student.attempt_run", attempt_id=att.id))


# --------------------------------------------------------------------------- journal


@bp.route("/journal")
@question_bank_access_required
@student_required
def journal():
    if not current_app.config.get("SHOW_JOURNAL", False):
        abort(404)
    show = request.args.get("show", "open")
    base = (AttemptAnswer.query.join(Attempt).outerjoin(Question, AttemptAnswer.question_id == Question.id)
            .filter(Attempt.user_id == current_user.id, AttemptAnswer.is_correct.is_(False),
                    Attempt.finished_at.isnot(None),
                    or_(Question.answer_type.is_(None), Question.answer_type != "written",
                        AttemptAnswer.points.isnot(None))))
    days_shown = max(7, min(365, request.args.get("days", 14, type=int)))
    entries = base.filter(AttemptAnswer.resolved.is_(show == "resolved")).order_by(
        AttemptAnswer.answered_at.desc()).limit(1500).all()
    open_count = base.filter(AttemptAnswer.resolved.is_(False)).count()
    resolved_count = base.filter(AttemptAnswer.resolved.is_(True)).count()
    since = utcnow() - timedelta(days=7)
    breakdown = mistake_breakdown(current_user.id, since)
    days, more = journal_days(entries, days_shown)
    # «Работа над ошибками» from here: one question per open record, up to FIX_MAX
    fix_count = min(FIX_MAX, open_count) or MODES["darwin"]["count"]
    return render_template("student/journal.html", days=days, more=more, days_shown=days_shown, show=show, today_d=local_today(),
                           open_count=open_count, resolved_count=resolved_count, breakdown=breakdown,
                           fix_count=fix_count, fix_minutes=max(5, round(fix_count * PACE[2] / 60)),
                           week_total=sum(breakdown.values()))


def journal_days(entries, limit_days):
    """Mistakes grouped like a diary: day → practice/test → entries, with the day's topics on top."""
    from .models import local_date as to_local
    days, order, more = {}, [], False
    for e in entries:
        d = to_local(e.answered_at)
        if d not in days:
            if len(order) == limit_days:
                more = True  # older days are behind «Показать ещё»; the shown ones still get finished below
                break
            days[d] = {"date": d, "groups": {}, "group_order": [], "topics": defaultdict(int), "total": 0}
            order.append(d)
        day = days[d]
        day["total"] += 1
        day["topics"][e.skill.name if e.skill else _("Задача")] += 1
        g = day["groups"].get(e.attempt_id)
        if g is None:
            att = e.attempt
            if att.mode in MODES:
                title, kind = MODES[att.mode]["name"], _("Сессия")
            else:
                from .constants import WORK_KINDS
                title = att.work_version.title if att.work_version else _("Работа")
                kind = WORK_KINDS.get(att.mode) or _("Сборник")
            layout = version_layout(att.work_version) if att.work_version else None
            g = {"attempt": att, "title": title, "kind": kind, "rows": [], "topics": defaultdict(int),
                 "modules": (layout or {}).get("modules") or [],
                 "letters": "ABCDEFGH" if (layout or {}).get("format") in LATIN_FORMATS else None}
            day["groups"][e.attempt_id] = g
            day["group_order"].append(e.attempt_id)
        mods = g["modules"]
        label = _("Вопрос %(n)s", n=e.index + 1)
        if len(mods) > 1:
            for k, m in enumerate(mods, 1):
                if m["start"] <= e.index < m["end"]:
                    label = _("Модуль %(k)s", k=k) + " · " + _("Вопрос %(n)s", n=e.index - m["start"] + 1)
        g["rows"].append({"answer": e, "item": answer_item(e), "label": label})
        g["topics"][e.skill.name if e.skill else _("Задача")] += 1
    out = []
    # Sort dates newest to oldest so chronological flow is strictly correct
    for k in sorted(days.keys(), reverse=True):
        day = days[k]
        day["topics"] = sorted(day["topics"].items(), key=lambda t: -t[1])
        day["groups"] = [days[k]["groups"][g] for g in day["group_order"]]
        for g in day["groups"]:
            g["topics"] = sorted(g["topics"].items(), key=lambda t: -t[1])
            g["rows"].sort(key=lambda r: r["answer"].index)   # in question order
        out.append(day)
    return out, more


def _journal_mistakes(att):
    """The attempt's mistakes as the journal keeps them (written answers only once marked)."""
    rows = [a for a in att.answers if a.is_correct is False]
    out = []
    for a in sorted(rows, key=lambda a: a.index):
        item = answer_item(a)
        if item and item.get("answer_type") == "written" and a.points is None:
            continue
        out.append({"answer": a, "item": item, "blank": not a.given and not a.photo_path})
    return out


@bp.route("/journal/attempt/<int:attempt_id>")
@question_bank_access_required
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def journal_review(attempt_id):
    """One test's mistakes, one at a time: answer vs correct, explanation, reason, «Понял, дальше»."""
    if not current_app.config.get("SHOW_JOURNAL", False):
        abort(404)
    att = _own_attempt(attempt_id)
    if not att.finished_at:
        abort(404)
    every = _journal_mistakes(att)
    if not every:
        flash(_("В этой работе нет ошибок."), "info")
        return redirect(url_for("student.journal"))
    tab = request.args.get("tab", "all")
    if tab not in ("all", "wrong", "blank"):
        tab = "all"
    topic = request.args.get("topic", type=int)
    rows = [r for r in every if (tab == "all" or (tab == "blank") == r["blank"])
            and (not topic or r["answer"].skill_id == topic)]
    topics = defaultdict(lambda: [None, 0])
    for r in every:
        sk = r["answer"].skill
        if sk:
            topics[sk.id][0], topics[sk.id][1] = sk.name, topics[sk.id][1] + 1
    topics = sorted(((k, v[0], v[1]) for k, v in topics.items()), key=lambda t: -t[2])
    i = request.args.get("i", type=int)
    if i is None or not (0 <= i < len(rows)):
        i = next((k for k, r in enumerate(rows) if not r["answer"].resolved), 0)
    layout = version_layout(att.work_version) if att.work_version else {}
    if att.mode in MODES:
        title, kind = MODES[att.mode]["name"], _("Сессия")
    else:
        from .constants import WORK_KINDS
        title, kind = (att.work_version.title if att.work_version else _("Работа")), WORK_KINDS.get(att.mode) or _("Сборник")
    return render_template("student/journal_review.html", att=att, rows=rows, every=every, i=i, tab=tab, topic=topic,
                           topics=topics, title=title, kind=kind,
                           letters="ABCDEFGH" if layout.get("format") in LATIN_FORMATS else None,
                           counts={"all": len(every), "wrong": sum(1 for r in every if not r["blank"]),
                                   "blank": sum(1 for r in every if r["blank"]),
                                   "done": sum(1 for r in every if r["answer"].resolved)})


@bp.route("/journal/attempt/<int:attempt_id>/blank-reason", methods=["POST"])
@question_bank_access_required
@student_required
def journal_blank_reason(attempt_id):
    """«Всем пропущенным → Не хватило времени» in one click (only where no reason was chosen yet)."""
    if not current_app.config.get("SHOW_JOURNAL", False):
        abort(404)
    att = _own_attempt(attempt_id)
    n = 0
    for r in _journal_mistakes(att):
        if r["blank"] and not r["answer"].mistake_reason:
            r["answer"].mistake_reason = "time"
            n += 1
    db.session.commit()
    flash(_("Причина «Не хватило времени» поставлена: %(n)s.", n=n), "success")
    return redirect(url_for("student.journal_review", attempt_id=att.id, tab=request.form.get("tab", "blank")))


@bp.route("/journal/attempt/<int:attempt_id>/practice", methods=["POST"])
@question_bank_access_required
@student_required
def journal_practice(attempt_id):
    """A bank session on the skills where this test's mistakes were."""
    if not current_app.config.get("SHOW_JOURNAL", False):
        abort(404)
    import random
    att = _own_attempt(attempt_id)
    skills = {r["answer"].skill_id for r in _journal_mistakes(att) if r["answer"].skill_id}
    exam = (att.work_version.work.exam if att.work_version and att.work_version.work else None) or \
        (current_user.profile.exam if current_user.profile else None)
    pool = [q.id for q in Question.query.filter(Question.status == "published", Question.skill_id.in_(skills or {0})).all()
            if q.answer_type != "written" and (not exam or exam in (q.exams or []))]
    if not pool:
        flash(_("Для этих тем пока нет вопросов в банке."), "info")
        return redirect(url_for("student.journal_review", attempt_id=att.id))
    plan = random.sample(pool, min(20, len(pool)))
    bank = Attempt(user=current_user, mode="bank", plan=plan, position=0, total=len(plan), draft={"exam": exam})
    db.session.add(bank)
    db.session.commit()
    return redirect(url_for("bank.play", attempt_id=bank.id))


@bp.route("/journal/<int:answer_id>", methods=["POST"])
@question_bank_access_required
@student_required
def journal_update(answer_id):
    if not current_app.config.get("SHOW_JOURNAL", False):
        abort(404)
    ans = db.session.get(AttemptAnswer, answer_id)
    if not ans or ans.attempt.user_id != current_user.id or ans.is_correct:
        abort(404)
    if "reason" in request.form:
        reason = request.form.get("reason")
        ans.mistake_reason = reason if reason in MISTAKE_REASONS else None
    if request.form.get("resolve") == "1":
        ans.resolved = True
    if request.form.get("resolve") == "0":
        ans.resolved = False
    db.session.commit()
    back = request.form.get("next", "")
    if back.startswith("/journal/attempt/"):
        return redirect(back)
    return redirect(url_for("student.journal", show=request.form.get("show", "open")) + f"#e{ans.id}")


# --------------------------------------------------------------------------- Monday test & ranking


def _previous_monday_work(exam):
    upcoming_start = week_start(next_monday_test_start().date())
    return (Work.query.filter(Work.kind == "monday", Work.status == "published", Work.exam == exam,
                              Work.week_start < upcoming_start)
            .order_by(Work.week_start.desc()).first())


def _upcoming_monday_work(exam):
    upcoming_start = week_start(next_monday_test_start().date())
    return Work.query.filter_by(kind="monday", status="published", exam=exam, week_start=upcoming_start).first()


# scene per weekday (Mon … Sun); the π scene (4) is hidden for now — too heavy, Friday shows the mountains
SCENE_FOR_DAY = [0, 1, 2, 3, 0, 5, 6]


def _rank_payload(rows, old_places, me_id):
    """Ranking rows for the page: top 10 + the student's own row, movement and the gap to the next place."""
    out = []
    for i, a in enumerate(rows, 1):
        pr = a.user.profile
        out.append({"id": a.user_id, "place": i, "name": (a.user.name or "—").split()[0], "region": (pr.region if pr else "") or "",
                    "score": a.score or 0, "total": a.total or 10,
                    "delta": ((old_places[a.user_id] - i) if a.user_id in old_places else None) if old_places else False,
                    "me": a.user_id == me_id})
    me = next((r for r in out if r["me"]), None)
    gap = None
    if me and me["place"] > 1:
        above = out[me["place"] - 2]
        gap = {"place": above["place"], "tasks": above["score"] - me["score"]}
    return {"top": out[:10], "me": me, "count": len(out), "gap": gap}


def _weak_topics(user_id, limit=6):
    """Skills with the most open mistakes in the journal (labels on the Sunday world map)."""
    from sqlalchemy import func
    from .models import ContentNode
    rows = (db.session.query(ContentNode.name, func.count(AttemptAnswer.id))
            .join(AttemptAnswer, AttemptAnswer.skill_id == ContentNode.id).join(Attempt, AttemptAnswer.attempt_id == Attempt.id)
            .filter(Attempt.user_id == user_id, AttemptAnswer.is_correct.is_(False), AttemptAnswer.resolved.is_(False))
            .group_by(ContentNode.name).order_by(func.count(AttemptAnswer.id).desc()).limit(limit).all())
    return [name.lower() for name, _n in rows]


def monday_window_open():
    if current_app.config.get("MONDAY_TEST_ALWAYS_OPEN"):
        return True
    now = local_now()
    start = next_monday_test_start(now)
    return start <= now < start + timedelta(hours=5)


@bp.route("/monday")
@question_bank_access_required(tier="free_quota")
@student_required
def monday():
    p = current_user.profile
    scope = request.args.get("scope", "country")
    scope_value = {"region": p.region, "school": p.school}.get(scope)
    previous = _previous_monday_work(p.exam)
    upcoming = _upcoming_monday_work(p.exam)
    all_rows = monday_ranking(previous, limit=None, viewer_id=current_user.id)
    rows = monday_ranking(previous, scope if scope in ("region", "school") else None, scope_value, limit=None, viewer_id=current_user.id)
    my_place, my_attempt = user_rank(rows, current_user.id)
    start = next_monday_test_start()
    # school duel: my school vs the strongest other school by average score
    schools = defaultdict(list)
    for a in all_rows:
        if a.user.profile and a.user.profile.school:
            schools[a.user.profile.school].append(a.score)
    averages = {s: sum(v) / len(v) for s, v in schools.items()}
    mine = averages.get(p.school)
    rival = max(((s, v) for s, v in averages.items() if s != p.school), key=lambda x: x[1], default=None)
    prev_two = (Work.query.filter(Work.kind == "monday", Work.exam == p.exam, Work.status == "published")
                .order_by(Work.week_start.desc()).all())
    already_taken = upcoming and Attempt.query.filter(
        Attempt.user_id == current_user.id,
        Attempt.work_version_id.in_([v.id for v in upcoming.versions])).filter(Attempt.finished_at.isnot(None)).first()
    # ranking for all three scopes at once (switching needs no reload), movement vs the week before
    older = next((w for w in prev_two if previous and w.week_start and previous.week_start and w.week_start < previous.week_start), None)
    old_places = {a.user_id: i for i, a in enumerate(monday_ranking(older, limit=None, viewer_id=current_user.id), 1)} if older else {}
    ranks = {}
    for key, value in (("country", None), ("region", p.region), ("school", p.school)):
        lst = all_rows if key == "country" else (monday_ranking(previous, key, value, limit=None, viewer_id=current_user.id) if value else [])
        ranks[key] = _rank_payload(lst, old_places, current_user.id)
    country_place, _ca = user_rank(all_rows, current_user.id)
    strip = [bool(x.is_correct) for x in sorted(my_attempt.answers, key=lambda x: x.index)] if my_attempt else []
    from babel.dates import format_date
    from flask_babel import get_locale
    shown = start  # after taking this week's test, point at the following Monday
    if already_taken and upcoming and upcoming.week_start and start.date() <= upcoming.week_start:
        shown = start + timedelta(days=7)
    start_label = f"{format_date(shown.date(), 'EEE, d MMMM', locale=str(get_locale() or 'ru'))} · {shown.strftime('%H:%M')}"
    return render_template(
        "student/monday.html", start_label=start_label, previous=previous, upcoming=upcoming, rows=rows[:10], total=len(rows),
        ranks=ranks, country_place=country_place, strip=strip,
        my_place=my_place, my_attempt=my_attempt, scope=scope, countdown=countdown_label(start - local_now()),
        start=start, window_open=monday_window_open(), already_taken=already_taken,
        duel={"mine": (p.school, mine), "rival": rival} if mine is not None and rival else None,
        week_number=max(1, sum(1 for w in prev_two if w.week_start and w.week_start <= start.date())), seconds_left=max(0, int((start - local_now()).total_seconds())),
        scene_cycle=sorted(set(SCENE_FOR_DAY)), scene=SCENE_FOR_DAY[request.args.get("scene", local_today().weekday(), type=int) % 7], weak_topics=_weak_topics(current_user.id),
    )


@bp.route("/monday/start", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def monday_start():
    p = current_user.profile
    work = _upcoming_monday_work(p.exam)
    if not work or not monday_window_open():
        flash(_("Тест понедельника откроется в понедельник в 19:00."), "info")
        return redirect(url_for("student.monday"))
    if not has_question_bank_access(current_user):
        qids = [it.get("question_id") for it in (work.current_version.items if work.current_version else []) if it.get("question_id")]
        ok_q, _u, _r, _a = claim_free_question_access(current_user.id, qids, partial=False)
        if not ok_q:
            abort(403)
    existing = Attempt.query.filter(Attempt.user_id == current_user.id,
                                    Attempt.work_version_id.in_([v.id for v in work.versions])).first()
    if existing:
        return redirect(url_for("student.attempt_run", attempt_id=existing.id))
    att = Attempt(user=current_user, mode="monday", work_version=work.current_version,
                  total=work.current_version.question_count)
    db.session.add(att)
    db.session.commit()
    return redirect(url_for("student.attempt_run", attempt_id=att.id))


# --------------------------------------------------------------------------- profile


@bp.route("/exam/switch", methods=["POST"])
@student_required
def switch_exam():
    """Swaps the main exam with the second one. Each keeps its own goal and date."""
    p, other = current_user.profile, current_user.pref("second_exam")
    if p.exam and other in EXAMS and other != p.exam:
        plans = dict(current_user.pref("exam_plans") or {})
        plans[p.exam] = {"goal": p.goal_score, "date": p.exam_date.isoformat() if p.exam_date else None}
        saved = plans.get(other) or {}
        current_user.set_prefs(second_exam=p.exam, exam_plans=plans)
        p.exam, p.goal_score, p.exam_date = other, saved.get("goal"), _parse_date(saved.get("date"))
        db.session.commit()
        flash(_("Теперь готовимся к %(exam)s.", exam=EXAMS[other]["label"]), "success")
    return redirect(url_for("student.home"))


def _profile_account_rate_key():
    from flask_limiter.util import get_remote_address
    return f"user:{current_user.id}" if current_user.is_authenticated else f"ip:{get_remote_address()}"


@bp.route("/profile", methods=["GET", "POST"])
@student_required
@limiter.limit("15 per minute", methods=["POST"], exempt_when=lambda: request.form.get("action") != "join")
@limiter.limit("15 per minute", methods=["POST"], key_func=_profile_account_rate_key, exempt_when=lambda: request.form.get("action") != "join")
def profile():
    p = current_user.profile
    if request.method == "POST":
        action = request.form.get("action")
        if action == "profile":
            name = request.form.get("name", "").strip()
            if len(name) >= 2:
                current_user.name = name
            exam = request.form.get("exam")
            if exam in EXAMS:
                p.exam = exam
            p.exam_date = _parse_date(request.form.get("exam_date")) or p.exam_date
            p.goal_score = _goal_for(p.exam, request.form.get("goal_score"), p.goal_score)
            p.grade = request.form.get("grade", "").strip() or None
            p.region = request.form.get("region", "").strip() or None
            p.school = request.form.get("school", "").strip() or None
            lang = request.form.get("language")
            if lang in current_app.config["LANGUAGES"]:
                current_user.language = lang
            db.session.commit()
            flash(_("Профиль сохранён."), "success")
        elif action == "join":
            ok, msg = link_invite_code(current_user, request.form.get("invite_code"))
            flash(msg, "success" if ok else "error")
        elif action == "field":
            # one setting row saved on its own (the settings page edits a single value at a time)
            field, value = request.form.get("field"), request.form.get("value", "").strip()
            tab = request.form.get("tab") or "profile"
            if field == "name" and len(value) >= 2:
                current_user.name = value
            elif field == "exam" and value in EXAMS:
                p.exam = value
                e = EXAMS[value]
                if p.goal_score is not None and not e["min"] <= p.goal_score <= e["max"]:
                    p.goal_score = None  # the old goal belongs to another exam's scale
                if current_user.pref("second_exam") == value:
                    current_user.set_prefs(second_exam=None)
            elif field == "second_exam" and (not value or value == UNIVERSITY_EXAM or (value in EXAMS and value != p.exam)):
                current_user.set_prefs(second_exam=value or None)
            elif field == "exam_date":
                p.exam_date = _parse_date(value) or p.exam_date
            elif field == "goal_score":
                p.goal_score = _goal_for(p.exam, value, p.goal_score)
            elif field in ("grade", "region", "school"):
                setattr(p, field, value or None)
            elif field == "language" and value in current_app.config["LANGUAGES"]:
                current_user.language = value
            else:
                flash(_("Не получилось сохранить. Проверь значение."), "error")
                return redirect(url_for("student.profile") + "#" + tab)
            db.session.commit()
            flash(_("Сохранено."), "success")
            return redirect(url_for("student.profile") + "#" + tab)
        elif action == "appearance":
            theme = request.form.get("theme")
            if theme in ("light", "dark", "system"):
                current_user.theme = theme
            current_user.set_prefs(text="large" if request.form.get("text") == "large" else "normal",
                                   motion="reduce" if request.form.get("motion") else "full")
            db.session.commit()
            flash(_("Оформление сохранено."), "success")
            resp = redirect(url_for("student.profile") + "#look")
            if theme in ("light", "dark", "system"):
                resp.set_cookie("theme", theme, max_age=60 * 60 * 24 * 365, samesite="Lax")
            return resp
        elif action == "study":
            try:
                minutes = int(request.form.get("daily_goal", ""))
            except ValueError:
                minutes = p.daily_goal or 15
            p.daily_goal = max(5, min(minutes, 240))
            days = sorted({int(d) for d in request.form.getlist("study_days") if d.isdigit() and 0 <= int(d) <= 6})
            current_user.set_prefs(study_days=days or list(range(7)))
            db.session.commit()
            flash(_("Цель сохранена."), "success")
            return redirect(url_for("student.profile") + "#study")
        elif action == "practice":
            current_user.set_prefs(bank_timer=bool(request.form.get("bank_timer")), calc_open=bool(request.form.get("calc_open")),
                                   bank_view="one" if request.form.get("bank_view") == "one" else "sheet",
                                   session_explain="end" if request.form.get("session_explain") == "end" else "now")
            req_provider = (request.form.get("calculator_provider") or "").strip().lower()
            if req_provider in ("jsxgraph", "desmos"):
                desmos_ok = bool((current_app.config.get("DESMOS_API_KEY") or "").strip())
                p.calculator_provider = "desmos" if (req_provider == "desmos" and desmos_ok) else "jsxgraph"
            db.session.commit()
            flash(_("Настройки практики сохранены."), "success")
            return redirect(url_for("student.profile") + "#study")
        elif action == "privacy":
            current_user.set_prefs(hide_rank=bool(request.form.get("hide_rank")))
            db.session.commit()
            flash(_("Сохранено."), "success")
            return redirect(url_for("student.profile") + "#security")
        elif action == "email":
            email = request.form.get("email", "").strip().lower()
            if not current_user.check_password(request.form.get("password", "")):
                flash(_("Пароль неверный, почта осталась прежней."), "error")
            elif "@" not in email or "." not in email.split("@")[-1] or len(email) > 255:
                flash(_("Проверь email: в нём ошибка."), "error")
            elif User.query.filter(User.email == email, User.id != current_user.id).first():
                flash(_("Этот email уже зарегистрирован."), "error")
            else:
                current_user.email = email
                db.session.commit()
                flash(_("Почта изменена. Теперь входи с ней."), "success")
            return redirect(url_for("student.profile") + "#profile")
        elif action == "delete":
            if not current_user.check_password(request.form.get("password", "")):
                flash(_("Пароль неверный, аккаунт не удалён."), "error")
                return redirect(url_for("student.profile") + "#security")
            _delete_account(current_user)
            from flask_login import logout_user
            logout_user()
            flash(_("Аккаунт удалён."), "success")
            return redirect(url_for("auth.login"))
        elif action == "password":
            if not current_user.check_password(request.form.get("current", "")):
                flash(_("Текущий пароль неверный."), "error")
            elif len(request.form.get("new", "")) < 8:
                flash(_("Новый пароль должен быть не короче 8 символов."), "error")
            else:
                from flask_login import login_user
                current_user.set_password(request.form["new"])
                db.session.commit()
                login_user(current_user._get_current_object())
                flash(_("Пароль изменён."), "success")
        return redirect(url_for("student.profile") + ("#profile" if action == "join" else "#security" if action == "password" else "#exam"))
    from .student_links import student_current_teachers
    current_teachers = student_current_teachers(current_user.id)
    teachers = StudentRecord.query.filter_by(student_user_id=current_user.id).all()
    return render_template("student/profile.html", p=p, teachers=teachers, current_teachers=current_teachers)


def _delete_account(user):
    """Removes everything that identifies the student; results stay as anonymous numbers in teachers' statistics."""
    import secrets
    user.name = _("Удалённый пользователь")
    user.email = f"deleted-{user.id}-{secrets.token_hex(4)}@deleted.monday"
    user.set_password(secrets.token_urlsafe(32))
    user.avatar_path = None
    user.prefs = None
    user.is_blocked = True
    if user.profile:
        user.profile.grade = user.profile.region = user.profile.school = user.profile.country = None
        user.profile.age = None
        user.profile.parent_email = None
        user.profile.parent_code_hash = None
        user.profile.parent_code_expires_at = None
        user.profile.parent_code_sent_at = None
        user.profile.parent_code_attempts = 0
    for rec in StudentRecord.query.filter_by(student_user_id=user.id).all():
        rec.previous_student_user_id = user.id
        rec.student_user_id = None
        rec.linked_at = None
        rec.revoke_invite_code()
    from .support_images import delete_user_support_attachments
    delete_user_support_attachments(user.id)
    db.session.commit()


def _results_rows():
    """All finished work of the student, newest first: what the CSV and the PDF both show."""
    from .constants import WORK_KINDS
    kinds = {**{k: str(v) for k, v in WORK_KINDS.items()}, **{k: str(m["name"]) for k, m in MODES.items()}, "daily": _("Вопрос дня")}
    rows = []
    for a in (Attempt.query.options(joinedload(Attempt.work_version).joinedload(WorkVersion.work))
              .filter(Attempt.user_id == current_user.id, Attempt.finished_at.isnot(None))
              .order_by(Attempt.finished_at.desc()).all()):
        kind = kinds.get(a.mode, a.mode)
        seconds = a.time_used or 0
        rows.append({"date": local_date(a.finished_at), "mode": a.mode, "exam": a.work_version.work.exam if a.work_version else None,
                     "kind": kind, "title": a.work_version.title if a.work_version else kind,
                     "score": a.score, "total": a.total or 0, "seconds": seconds, "minutes": round(seconds / 60)})
    return rows


@bp.route("/profile/export.csv")
@question_bank_access_required
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_EXPORT", "10 per minute; 60 per hour"), key_func=abuse_rate_key)
def profile_export():
    """All finished work of the student as a table: date, what it was, score, time."""
    import csv
    import io
    out = io.StringIO()
    out.write("\ufeff")  # Excel opens UTF-8 with Cyrillic correctly
    w = csv.writer(out, delimiter=";")
    w.writerow([_("Дата"), _("Тип"), _("Название"), _("Баллы"), _("Из"), _("Минут")])
    for r in _results_rows():
        w.writerow([r["date"].isoformat(), r["kind"], r["title"], r["score"] if r["score"] is not None else "", r["total"] or "", r["minutes"]])
    resp = make_response(out.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = "attachment; filename=monday-results.csv"
    return resp


@bp.route("/profile/export.pdf")
@question_bank_access_required
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_EXPORT", "10 per minute; 60 per hour"), key_func=abuse_rate_key)
def profile_export_pdf():
    """The same results as a designed PDF, grouped by sector, to print or to show a parent or a teacher."""
    from .results_pdf import build_results_pdf
    exam = EXAMS.get(_exam())
    resp = make_response(build_results_pdf(_results_rows(), current_user.name or current_user.email, exam["label"] if exam else "", local_today()))
    resp.headers["Content-Type"] = "application/pdf"
    resp.headers["Content-Disposition"] = "attachment; filename=monday-results.pdf"
    return resp


# --------------------------------------------------------------------------- formula sheets


@bp.route("/formulas", methods=["GET", "POST"])
@question_bank_access_required
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def formulas():
    """The student's own reference sheets: branch → name → picture → formula.

    A sheet opens from the «Формулы» button in the sections chosen for it, for its own exam, and never in Monday tests.
    """
    import os
    import uuid
    from werkzeug.utils import secure_filename
    from .models import ReferenceSheet, SheetEntry

    def own_sheet(sheet_id):
        sh = db.session.get(ReferenceSheet, sheet_id or 0)
        if not sh or sh.user_id != current_user.id:
            abort(404)
        return sh

    if request.method == "POST":
        f = request.form
        action = f.get("action")
        if action == "create":
            title = f.get("title", "").strip()[:120]
            if len(title) < 2:
                flash(_("Назови лист, например «CSCA формулы»."), "error")
            else:
                count = ReferenceSheet.query.filter_by(user_id=current_user.id).count()
                sh = ReferenceSheet(user_id=current_user.id, title=title, exam=f.get("exam") if f.get("exam") in EXAMS else None,
                                    position=count)
                db.session.add(sh)
                db.session.commit()
                flash(_("Лист создан. Добавь первую формулу."), "success")
                return redirect(url_for("student.formulas", _anchor=f"sheet-{sh.id}"))
        elif action == "rename":
            sh = own_sheet(f.get("sheet_id", type=int))
            if len(f.get("title", "").strip()) >= 2:
                sh.title = f.get("title").strip()[:120]
                db.session.commit()
        elif action == "delete_sheet":
            db.session.delete(own_sheet(f.get("sheet_id", type=int)))
            db.session.commit()
            flash(_("Лист удалён."), "success")
        elif action == "add_entry":
            sh = own_sheet(f.get("sheet_id", type=int))
            branch = " ".join(f.get("branch", "").split())[:80]
            for e in sh.entries:  # same section typed in another case → one section
                if e.branch and e.branch.casefold() == branch.casefold():
                    branch = e.branch
                    break
            topics, formulas_, images = f.getlist("topic"), f.getlist("formula"), request.files.getlist("image")
            added = 0
            for i, topic in enumerate(topics):
                topic = topic.strip()[:120]
                formula = (formulas_[i] if i < len(formulas_) else "").strip()[:2000]
                upload = images[i] if i < len(images) else None
                if not topic and not formula and not (upload and upload.filename):
                    continue
                if not topic or not (formula or (upload and upload.filename)):
                    flash(_("Укажи название и формулу или картинку."), "error")
                    continue
                if formula and "$" not in formula:
                    formula = f"${formula}$"
                entry = SheetEntry(sheet=sh, branch=branch, topic=topic, formula=formula, position=len(sh.entries) + added)
                added += 1
                if upload and upload.filename:
                    ext = secure_filename(upload.filename).rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
                    if ext in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]:
                        from .images import store_image
                        entry.image_path = store_image(upload, f"sheet-{current_user.id}-{uuid.uuid4().hex[:10]}", kind="figure")
                    else:
                        flash(_("Картинка: только PNG, JPG или WEBP."), "error")
                db.session.add(entry)
            if added:
                db.session.commit()
            elif not any(t.strip() for t in topics):
                flash(_("Укажи название и формулу или картинку."), "error")
            return redirect(url_for("student.formulas", _anchor=f"sheet-{sh.id}"))
        elif action == "delete_entry":
            entry = db.session.get(SheetEntry, f.get("entry_id", type=int) or 0)
            if not entry or entry.sheet.user_id != current_user.id:
                abort(404)
            sid = entry.sheet_id
            db.session.delete(entry)
            db.session.commit()
            return redirect(url_for("student.formulas", _anchor=f"sheet-{sid}"))
        return redirect(url_for("student.formulas"))
    sheets = (ReferenceSheet.query.filter_by(user_id=current_user.id)
              .order_by(ReferenceSheet.position, ReferenceSheet.id).all())
    exam_filter = request.args.get("exam", "")
    cat = request.args.get("cat", "")
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "exam")
    tab = request.args.get("tab")
    if tab not in ("monday", "mine"):
        tab = "monday" if (q or exam_filter or cat or "sort" in request.args) else ("mine" if sheets else "monday")
    all_tpls = monday_formulas.templates_for(_exam())
    added = {t["id"]: len(monday_formulas.added_ids(current_user, t)) for t in all_tpls}
    templates = list(all_tpls)
    if exam_filter in EXAMS:
        templates = [t for t in templates if t["exam"] == exam_filter]
    if cat in monday_formulas.FORMULA_CATEGORIES:
        templates = [t for t in templates if cat in monday_formulas.TEMPLATE_CATEGORIES.get(t["id"], ())]
    if q:
        docs = []
        for t in templates:
            topic_names = " ".join(top["name"] + " " + top.get("en", "") for top in t["topics"])
            formula_names = " ".join(f["name"] + " " + f.get("en", "") for top in t["topics"] for f in top["formulas"])
            other = " ".join([t["exam"], EXAMS.get(t["exam"], {}).get("label", ""), t.get("en", ""), "Monday", topic_names, formula_names])
            docs.append((t, t["title"], other))
        templates = search(q, docs)
    if sort == "topics":
        templates.sort(key=lambda t: (-len(t["topics"]), _natural_key(t["title"])))
    elif sort == "formulas":
        templates.sort(key=lambda t: (-sum(len(top["formulas"]) for top in t["topics"]), _natural_key(t["title"])))
    elif sort == "title":
        templates.sort(key=lambda t: _natural_key(t["title"]))
    exam_groups = []
    if not (exam_filter or cat or q):
        exam_descriptions_ru = {
            "SAT": "Все формулы для SAT Math в одном месте: алгебра, продвинутая математика, анализ данных, геометрия и тригонометрия. Откройте, повторите и потренируйтесь на примерах.",
            "CSCA": "Формулы для математики CSCA: множества, функции, геометрия, вероятность и статистика. Заходите, повторяйте и закрепляйте их на понятных примерах.",
            "EGE": "Формулы профильной математики ЕГЭ — от алгебры и производной до стереометрии и экономических задач. Откройте нужный раздел и разберите примеры шаг за шагом.",
            "ENT": "Формулы для ЕНТ по математике и математической грамотности: уравнения, неравенства, анализ, геометрия. Заходите, повторяйте и тренируйтесь на примерах.",
            "OGE": "Всё нужное для ОГЭ по математике: алгебра, реальная математика, геометрия, вероятность. Откройте формулы, посмотрите схемы и закрепите их на примерах.",
            "ORT": "Формулы для ОРТ по математике: числа, алгебра, функции и логарифмы, геометрия, тригонометрия, вероятность. Откройте, повторите и тренируйтесь на примерах.",
        }
        grouped = {}
        for t in all_tpls:
            g = grouped.setdefault(t["exam"], {
                "code": t["exam"],
                "label": EXAMS.get(t["exam"], {}).get("label", t["exam"]),
                "exam_description_ru": exam_descriptions_ru.get(t["exam"], ""),
                "templates_count": 0,
                "topics_count": 0,
                "formulas_count": 0,
                "added_count": 0,
                "sections": [],
            })
            g["templates_count"] += 1
            g["topics_count"] += len(t["topics"])
            g["formulas_count"] += sum(len(top["formulas"]) for top in t["topics"])
            g["added_count"] += added[t["id"]]
            g["sections"].append(t["title"].split(" · ", 1)[-1])
        exam_groups = list(grouped.values())
    return render_template("student/formulas.html", sheets=sheets, tab=tab, templates=templates, added=added,
                           exam_groups=exam_groups, exam_filter=exam_filter, cat=cat, q=q, sort=sort,
                           formula_cats=monday_formulas.FORMULA_CATEGORIES)


@bp.route("/formulas/sheet/<int:sheet_id>/place", methods=["POST"])
@question_bank_access_required
@student_required
def formula_sheet_place(sheet_id):
    """One switch: show this sheet in a section or not. Called from the sheet list and from inside a running test."""
    from .models import SHEET_PLACES, ReferenceSheet
    sheet = db.session.get(ReferenceSheet, sheet_id)
    place = request.form.get("place")
    if not sheet or sheet.user_id != current_user.id or place not in SHEET_PLACES:
        abort(404)
    sheet.set_place(place, bool(request.form.get("on")))
    db.session.commit()
    return "", 204


def _split_tex(tex):
    """Split consecutive formulas on top-level `\\;;\\;` outside brackets/braces/parens."""
    parts, buf, depth, i = [], [], 0, 0
    while i < len(tex):
        ch = tex[i]
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth = max(0, depth - 1)
        if depth == 0 and tex.startswith(r"\;;\;", i):
            part = "".join(buf).strip()
            if part:
                parts.append(part)
            buf = []
            i += 5
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts or [tex]


@bp.route("/formulas/t/<template_id>")
@question_bank_access_required
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def formula_template(template_id):
    """A Monday template: its topics on the left, the chosen topic's formulas with worked examples on the right."""
    template = monday_formulas.find_template(template_id) or abort(404)
    topics = template["topics"]
    topic = next((t for t in topics if t["id"] == request.args.get("topic")), topics[0])
    return render_template("student/formula_template.html", template=template, topic=topic, bank_key=monday_formulas.bank_key(topic),
                           added=monday_formulas.added_ids(current_user, template), split_tex=_split_tex)


@bp.route("/formulas/t/<template_id>/add", methods=["POST"])
@question_bank_access_required
@student_required
def formula_add(template_id):
    template = monday_formulas.find_template(template_id) or abort(404)
    topic = next((t for t in template["topics"] if t["id"] == request.form.get("topic")), None) or abort(404)
    formula_id = request.form.get("formula") or None
    title = _("Мои формулы %(exam)s", exam=monday_formulas.exam_name(template["exam"]))
    new = monday_formulas.add_formulas(current_user, template, topic, title, formula_id)
    flash(_("Добавлено в «%(title)s»: %(n)s.", title=title, n=new) if new else _("Уже есть в твоих формулах."), "success" if new else "info")
    anchor = f"f-{formula_id}" if formula_id else None
    return redirect(url_for("student.formula_template", template_id=template_id, topic=topic["id"], _anchor=anchor))


@bp.route("/support", methods=["GET", "POST"])
@login_required
@limiter.limit("30 per hour", methods=["POST"])
def support():
    """Support page for students and staff: quick contact form (with optional WebP images), FAQ, and recent tickets."""
    if current_user.is_blocked:
        abort(403)
    if current_user.role == "teacher" and not current_user.is_approved:
        return redirect(url_for("auth.pending"))
    if current_user.role == "student" and not (current_user.profile and current_user.profile.onboarded):
        return redirect(url_for("student.onboarding"))

    from .models import Report
    from .support_images import (
        MAX_SUPPORT_REQUEST_BYTES,
        SupportImageError,
        _peek_non_empty,
        prepare_and_store_attachments,
    )

    subjects = [
        _("Техническая проблема"),
        _("Ошибка в задаче или формуле"),
        _("Вопрос по тесту понедельника"),
        _("Идея или предложение"),
    ]
    my_reports = (Report.query.filter(Report.author_id == current_user.id)
                  .order_by(Report.created_at.desc()).limit(6).all())
    wants_json = request.headers.get("X-Requested-With") == "fetch" or "application/json" in (request.headers.get("Accept") or "")

    def _err(msg: str, status: int = 400):
        if wants_json:
            return jsonify(ok=False, error=msg), status
        flash(msg, "error")
        return render_template("student/support.html", subjects=subjects, my_reports=my_reports), status

    if request.method == "POST":
        if request.content_length and request.content_length > MAX_SUPPORT_REQUEST_BYTES:
            return _err(_("Общий размер запроса превышает 5 МБ."), 413)

        subject = (request.form.get("subject") or "").strip()
        if subject not in subjects:
            subject = subjects[0]
        message = (request.form.get("message") or "").strip()[:1800]

        raw_files = request.files.getlist("images") or request.files.getlist("attachments")
        files = [f for f in raw_files if f and ((getattr(f, "filename", "") or "").strip() or _peek_non_empty(f))]

        if not message and not files:
            return _err(_("Опишите ваш вопрос или прикрепите изображение."), 400)

        body_text = f"[{subject}] {message}" if message else f"[{subject}]"
        report = Report(
            author_id=current_user.id,
            sender_role=current_user.role,
            kind="other",
            message=body_text,
        )
        db.session.add(report)
        try:
            attachments = prepare_and_store_attachments(report, files, current_user.id)
            db.session.commit()
        except SupportImageError as exc:
            db.session.rollback()
            status = 413 if "5 МБ" in str(exc) else 400
            return _err(str(exc), status)

        ok_msg = _("Сообщение отправлено! Мы скоро ответим.")
        if wants_json:
            return jsonify(
                ok=True,
                message=ok_msg,
                redirect=url_for("student.support"),
                message_id=report.id,
                attachment_ids=[a.id for a in attachments],
            )
        flash(ok_msg, "success")
        return redirect(url_for("student.support"))

    return render_template("student/support.html", subjects=subjects, my_reports=my_reports)


@bp.route("/subscription")
@student_required
def subscription():
    """Student subscription status, grandfathering details, and hosted Stripe Checkout plans."""
    from .billing import is_stripe_checkout_ready
    from .models import SubscriptionPlan

    status = subscription_status_summary(current_user)
    plans = SubscriptionPlan.query.filter_by(is_active=True).order_by(SubscriptionPlan.price_amount.asc()).all()
    if not plans:
        fallback_amount = int(current_app.config.get("PUBLIC_QBANK_PRICE_AMOUNT", 800) or 800)
        fallback_currency = (current_app.config.get("PUBLIC_QBANK_PRICE_CURRENCY") or "USD").strip().upper()
        plans_view = [{
            "id": None,
            "name": _("Подписка на банк вопросов"),
            "description": _("Полный самостоятельный доступ к банку вопросов, сессиям и сборникам."),
            "price_amount": fallback_amount,
            "currency": fallback_currency,
            "duration_days": 30,
        }]
    else:
        plans_view = [
            {
                "id": pl.id,
                "name": pl.name,
                "description": pl.description,
                "price_amount": pl.price_amount,
                "currency": pl.currency,
                "duration_days": pl.duration_days,
            }
            for pl in plans
        ]
    return render_template(
        "student/subscription.html",
        status=status,
        plans=plans_view,
        course_included=bool(current_app.config.get("COURSE_INCLUDED_IN_SUBSCRIPTION", True)),
        stripe_ready=is_stripe_checkout_ready(),
        has_stripe_customer=bool((current_user.stripe_customer_id or "").strip()),
        checkout_state=request.args.get("checkout"),
    )
