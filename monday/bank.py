"""Question bank: every published question of the student's exam, with filters and SAT-style practice.

/bank                      filters (difficulty, status, marked, answer type) + topics with checkboxes
/bank/start                builds a session from the chosen skills and filters
/bank/s/<id>/sheet?p=k     booklet: several questions per page with an answer sheet (default view)
/bank/s/<id>?i=k           one question, Bluebook-like: mark, eliminate, attempts, check, explanation
/bank/s/<id>/check|reveal  answers without reloading; /bank/mark and /bank/time keep the student's state
"""
import re
from collections import Counter, defaultdict

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user

from .access import question_bank_access_required, student_required
from .abuse import (
    abuse_rate_key,
    check_404_probe_guard,
    enforce_question_scrape_guard,
    rate_limit_value,
    record_404_probe,
)
from .subscriptions import claim_free_question_access, has_question_bank_access
from .constants import COLLECTION_EXAMS, EXAMS, FORMAT_FOR_EXAM, SCHOOL_EXAMS, TEST_FORMATS, UNIVERSITY_EXAM
from .extensions import db, limiter
from .formulas import sheets_for
from .models import Attempt, AttemptAnswer, BankState, ContentNode, Question, Work
from .services import content_tree, display_answer, is_correct, student_pool
from .content_i18n import localize
from .taxonomy import exam_view, keyset

bp = Blueprint("bank", __name__, url_prefix="/bank")

FILTERS = {
    "d": ("1", "2", "3"),                       # difficulty
    "st": ("correct", "incorrect", "none"),     # answered status
    "mk": ("yes", "no"),                        # marked for review
    "t": ("choice", "number"),                  # answer type
    "src": ("pack", "teacher"),                 # from compilations / made by teachers
}
LATIN = "ABCDEFGH"


# --------------------------------------------------------------------------- data


def _exam_arg():
    exam = request.values.get("exam")
    if exam in EXAMS or exam in COLLECTION_EXAMS:
        return exam
    return current_user.profile.exam if current_user.profile else None


def _filters(source):
    return {k: [v for v in source.getlist(k) if v in allowed] for k, allowed in FILTERS.items()}


def _states(user_id, qids=None):
    q = BankState.query.filter_by(user_id=user_id)
    if qids is not None:
        q = q.filter(BankState.question_id.in_(qids))
    return {s.question_id: s for s in q.all()}


def _last_answers(user_id):
    """Latest answer per question from any session or test (so the bank knows what was solved elsewhere)."""
    rows = (db.session.query(AttemptAnswer.question_id, AttemptAnswer.is_correct)
            .join(Attempt, Attempt.id == AttemptAnswer.attempt_id)
            .filter(Attempt.user_id == user_id, AttemptAnswer.question_id.isnot(None))
            .order_by(AttemptAnswer.answered_at).all())
    return {qid: ok for qid, ok in rows}


def _status(q, states, last):
    st = states.get(q.id)
    if st and st.attempts:
        return "correct" if st.last_correct else "incorrect"
    if q.id in last:
        return "correct" if last[q.id] else "incorrect"
    return "none"


def _collection_pool(exam):
    """Questions of the published collections of an olympiad or a university course. They are not in any exam's practice
    pool (see "bank" in packs.py), so this view of the bank is the only way to them apart from the tests themselves."""
    ids = {item["question_id"] for w in Work.query.filter_by(kind="collection", exam=exam, status="published").all()
           if w.current_version for item in w.current_version.items}
    return [q for q in Question.query.filter(Question.id.in_(ids)).all() if q.answer_type != "written"]


def _view(user, exam, pool):
    """The topics shown for an exam. Olympiads and courses have no route of their own: the master map, cut to what they cover."""
    if exam not in COLLECTION_EXAMS:
        return _logarithms_apart(exam_view(user, exam))
    have = {q.skill_id for q in pool}
    view = []
    for sec in exam_view(user, None):
        groups = [{**g, "skills": [s for s in g["skills"] if s["nodes"] & have]} for g in sec["groups"]]
        groups = [g for g in groups if g["skills"]]
        if groups:
            view.append({**sec, "groups": groups})
    if len(view) == 1:   # a course is one branch of the map: its subtopics are the useful tiles, not one tile for all of it
        view = [_own_tile(g) for g in view[0]["groups"]]
    return _logarithms_apart(view)


def _own_tile(group):
    """A subtopic as a tile of its own. It keeps its key, so its rows and counts work like any other topic's."""
    return {"key": group["key"], "name": group["name"], "en": "", "groups": [{**group, "key": None, "name": ""}]}


def _logarithms_apart(view):
    """Logarithms get a tile of their own beside the main topics, right after «Функции» where the map keeps them.
    The tile keeps the subtopic's key, so its rows and counts work like any other topic's."""
    node = ContentNode.query.filter_by(code="log_def").first()
    out = []
    for sec in view:
        logs = [g for g in sec["groups"] if node and g["key"] and any(node.id in s["nodes"] for s in g["skills"])]
        rest = [g for g in sec["groups"] if g not in logs]
        if rest:
            out.append({**sec, "groups": rest})
        out += [_own_tile(g) for g in logs]
    return out


def _pool(user, exam):
    """Published questions of the exam, in tree order. The tree is the exam's route plus any other node
    that has questions for this exam, so the bank holds the same questions as «Сессии» and the skill map."""
    pool = _collection_pool(exam) if exam in COLLECTION_EXAMS else student_pool(exam)
    have = {q.skill_id for q in pool}
    tree = []
    for t in content_tree(user):
        subs = [{"node": s["node"], "nodes": [n for n in s["nodes"] if not exam or n.in_exam(exam) or n.id in have]}
                for s in t["subtopics"]]
        subs = [s for s in subs if s["nodes"]]
        if subs:
            tree.append({"node": t["node"], "subtopics": subs})
    order = {}
    for t in tree:
        for s in t["subtopics"]:
            for n in s["nodes"]:
                order[n.id] = len(order)
    qs = [q for q in pool if q.skill_id in order]
    qs.sort(key=lambda q: (order[q.skill_id], q.difficulty or 2, q.id))
    return tree, qs


def _match(q, f, status, states):
    if f["d"] and str(q.difficulty or 2) not in f["d"]:
        return False
    if f["st"] and status not in f["st"]:
        return False
    if f["mk"]:
        marked = bool(states.get(q.id) and states[q.id].marked)
        if ("yes" if marked else "no") not in f["mk"]:
            return False
    if f["t"] and (q.answer_type or "choice") not in f["t"]:
        return False
    if f["src"] and ("pack" if q.source else "teacher") not in f["src"]:
        return False
    return True


def _matching(user, exam, f):
    tree, pool = _pool(user, exam)
    states = _states(user.id)
    last = _last_answers(user.id)
    rows, every = [], []
    for q in pool:
        status = _status(q, states, last)
        every.append((q, status))
        if _match(q, f, status, states):
            rows.append((q, status))
    return tree, pool, rows, states, every  # every: all of the exam's questions with their status


def clock(seconds):
    seconds = int(seconds or 0)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# --------------------------------------------------------------------------- pages


@bp.route("/")
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def index():
    exam = _exam_arg()
    f = _filters(request.args)
    tree, pool, rows, states, every = _matching(current_user, exam, f)

    # the exam's own view of the map (SAT: official domains; others: the master map)
    view = _view(current_user, exam, pool)
    ks = keyset(view)
    per_node, total_node = Counter(q.skill_id for q, _st in rows), Counter(q.skill_id for q in pool)
    count = {k: sum(per_node[n] for n in ids) for k, ids in ks.items()}
    total = {k: sum(total_node[n] for n in ids) for k, ids in ks.items()}
    topics = [sec for sec in view if total.get(sec["key"])]

    # per topic: how the matching questions split by difficulty, and how many are already answered
    by_diff, by_done = defaultdict(Counter), Counter()
    for q, st in rows:
        by_diff[q.skill_id][q.difficulty or 2] += 1
        if st != "none":
            by_done[q.skill_id] += 1
    diff = {k: [sum(by_diff[n][d] for n in ids) for d in (1, 2, 3)] for k, ids in ks.items()}
    done = {k: sum(by_done[n] for n in ids) for k, ids in ks.items()}

    # the progress card always shows the whole exam, whatever filters are on
    answered = sum(1 for _q, st in every if st != "none")
    correct = sum(1 for _q, st in every if st == "correct")
    seconds = sum(states[q.id].seconds for q, _st in every if q.id in states)
    marked = sum(1 for q, _st in every if q.id in states and states[q.id].marked)
    n = len(every)
    stats = {
        "total": n, "answered": answered, "marked": marked,
        "correct": correct, "wrong": answered - correct,
        "percent": round(100 * answered / n) if n else 0,
        "ok_w": round(100 * correct / n, 1) if n else 0,
        "bad_w": round(100 * (answered - correct) / n, 1) if n else 0,
        "time": clock(seconds) if seconds else "—",
    }
    active = any(f.values())
    return render_template("student/bank.html", exam=exam, f=f, active=active, topics=topics, stats=stats, matching=len(rows),
                           pool_size=len(pool), count=count, total=total, diff=diff, done=done)


@bp.route("/start", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def start():
    exam = _exam_arg()
    f = _filters(request.form)
    tree, pool_all, rows, _states_, _every = _matching(current_user, exam, f)

    # the chosen entries (any level of the exam view) → master skills
    ks = keyset(_view(current_user, exam, pool_all))
    chosen = [k for k in request.form.getlist("k") if k in ks]
    only = request.form.get("only")
    if only in ks:
        chosen = [only]
    leaves = set().union(*(ks[k] for k in chosen)) if chosen else set()
    picked = [q for q, _st in rows if not chosen or q.skill_id in leaves]
    if exam == "ORT":  # like the paper test: comparisons (part 1) before the other questions (part 2)
        picked.sort(key=lambda q: 0 if _is_compare(q.material) else 1)
    plan = [q.id for q in picked]
    try:
        limit = int(request.form.get("limit") or 0)
    except ValueError:
        limit = 0
    if limit > 0:
        plan = plan[:limit]
    if not plan:
        from flask import flash
        flash(_("По этим фильтрам вопросов нет. Сними часть фильтров."), "error")
        return redirect(url_for("bank.index", exam=exam, **f))
    if not has_question_bank_access(current_user):
        ok_q, _used, _rem, allowed_plan = claim_free_question_access(current_user.id, plan, partial=True)
        if not ok_q or not allowed_plan:
            abort(403)
        plan = allowed_plan
    # short questions first, long ones last (ORT: within each part), so a page reads easily and neighbours match in size
    plan = mixed_order(plan, {q.id: q for q in picked}, exam)
    att = Attempt(user=current_user, mode="bank", plan=plan, position=0, total=len(plan), draft={"exam": exam})
    db.session.add(att)
    db.session.commit()
    if (request.form.get("view") or current_user.pref("bank_view")) == "one":
        return redirect(url_for("bank.play", attempt_id=att.id))
    return redirect(url_for("bank.sheet", attempt_id=att.id))


def _own_bank_attempt(attempt_id):
    check_404_probe_guard()
    att = db.session.get(Attempt, attempt_id)
    if not att or att.user_id != current_user.id or att.mode != "bank":
        record_404_probe("bank._own_bank_attempt")
        abort(404)
    return att


def _letters(exam):
    return LATIN if exam in ("SAT", "CSCA", UNIVERSITY_EXAM) else None


def _bank_grid(att, plan, states, diff, *, current_i=None, current_p=None, page_of=None):
    """Build question status + difficulty cells for both single-question and booklet views."""
    grid = []
    for k, qid in enumerate(plan):
        st = states.get(qid)
        state = ""
        if st and st.attempts:
            state = "is-ok" if st.last_correct else "is-bad"
        if page_of is not None:
            pk = page_of.get(k, 0)
            href = url_for("bank.sheet", attempt_id=att.id, p=pk, q=k)
            is_current = pk == current_p
        else:
            href = url_for("bank.play", attempt_id=att.id, i=k)
            is_current = k == current_i
        grid.append({
            "n": k + 1,
            "state": state,
            "marked": bool(st and st.marked),
            "d": diff.get(qid) or 2,
            "href": href,
            "current": is_current,
        })
    return grid


@bp.route("/s/<int:attempt_id>")
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def play(attempt_id):
    att = _own_bank_attempt(attempt_id)
    plan = att.plan or []
    i = request.args.get("i", type=int)
    i = att.position if i is None else i
    i = max(0, min(len(plan) - 1, i))
    if att.position != i:
        att.position = i
        db.session.commit()
    question = db.session.get(Question, plan[i])
    if question is None:
        abort(404)
    enforce_question_scrape_guard(current_user, [question.id], source="bank.play")
    if not has_question_bank_access(current_user):
        ok_q, _u, _r, _a = claim_free_question_access(current_user.id, [question.id])
        if not ok_q:
            abort(403)
    exam = (att.draft or {}).get("exam")
    states = _states(current_user.id, plan)
    last = _last_answers(current_user.id)
    checked_ids = {a.question_id for a in att.answers}
    diff = dict(db.session.query(Question.id, Question.difficulty).filter(Question.id.in_(plan)).all())
    grid = _bank_grid(att, plan, states, diff, current_i=i)
    fmt = TEST_FORMATS.get(FORMAT_FOR_EXAM.get(exam, ""), TEST_FORMATS["plain"])
    state = states.get(question.id)
    return render_template("student/bank_play.html", att=att, i=i, n=len(plan), question=question,
                           item=localize(question.snapshot()), state=state, grid=grid, checked=len(checked_ids),
                           letters=_letters(exam), exam=exam, calculator=fmt["calculator"] or exam is None,
                           sheets=sheets_for(current_user, exam), sheet_place="bank", seen_before=question.id in last)


# --------------------------------------------------------------------------- booklet view

# A page is filled with rows up to a height budget: short questions two to a row, long ones one per row;
# a question with a picture has a page of its own.


def _is_compare(material):
    return any((b or {}).get("type") == "columns" for b in (material or []))


def _plain_len(text):
    """Rough printed length: LaTeX commands and braces don't take space on the page."""
    t = re.sub(r"\\[a-zA-Z]+", "", text or "")
    return len(re.sub(r"[{}$^_\\]", "", t))


def _is_wide(item):
    """Long questions get a full row; short ones share a row with a neighbour."""
    if _is_compare(item.get("material")):
        return False
    if any((b or {}).get("type") == "passage" for b in (item.get("material") or [])):
        return True
    opts = item.get("options") or []
    return (_plain_len(item.get("text")) > 170 or any(_plain_len(o) > 42 for o in opts)
            or sum(_plain_len(o) for o in opts) > 150)


_TALL = re.compile(r"\\(?:d?frac|sqrt|sum|int|begin|binom|overline)")


def _lines(text, per_line):
    """How many printed lines a piece of text takes: wrapped length, plus a line for each tall formula."""
    if not text:
        return 0
    return max(1, -(-_plain_len(text) // per_line)) + min(3, len(_TALL.findall(text)))


def print_height(q):
    """Rough height of a question on the page, in lines. Used to order a bank session from short to long."""
    get = q.get if isinstance(q, dict) else (lambda k, d=None: getattr(q, k, d))
    material = get("material") or []
    h = _lines(get("text"), 70)
    for b in material:
        b = b or {}
        if b.get("type") == "passage":
            h += _lines(b.get("text") or "", 70) + 2
        elif b.get("type") == "table":
            h += len(b.get("rows") or []) + 1
        else:
            h += 3
    opts = get("options") or []
    h += sum(_lines(o, 40) for o in opts) if opts else 1  # a typed answer: one hint line
    if get("image_path"):
        h += 12
    return h


def mixed_order(plan, by_id, exam):
    """Short questions first, long ones last (ORT: within each part), and choice and typed-answer questions taken in turns,
    two at a time, so every page mixes both kinds while the two questions in a row stay alike."""
    size = {qid: print_height(q) for qid, q in by_id.items()}
    out = []
    for part in (0, 1):
        groups = {}
        for qid in plan:
            q = by_id.get(qid)
            if q is None or (0 if exam == "ORT" and _is_compare(q.material) else 1) != part:
                continue
            groups.setdefault(q.answer_type == "number", []).append(qid)
        lists = [sorted(g, key=lambda qid: size.get(qid, 0)) for g in groups.values()]
        taken = [0] * len(lists)
        while any(t < len(lst) for t, lst in zip(taken, lists)):
            # the kind that is furthest behind its share goes next
            k = min((k for k in range(len(lists)) if taken[k] < len(lists[k])), key=lambda k: taken[k] / len(lists[k]))
            out += lists[k][taken[k]:taken[k] + 2]
            taken[k] += 2
    return out + [qid for qid in plan if qid not in by_id]


BOOKLET_ROWS = 4  # at most this many rows (8 questions) on one booklet page
BOOKLET_LINES = 40  # and about this much text: a page of short questions fills the screen, long ones get fewer rows


def _row_height(row):
    return max(print_height(it) for _i, it in row) + 2  # + the number, the check line and the gap


def booklet_pages(items):
    """items: [(index, item)] → pages: [{"rows": [[(i, item), …], …], "compare": bool}].
    Short questions go two to a row, long ones one to a row, rows fill a page up to BOOKLET_LINES (at most BOOKLET_ROWS
    rows); a question with a picture
    has a page of its own. Comparisons and other questions never share a page (ORT parts); order is kept."""
    pages, state = [], {"rows": [], "kind": None, "lines": 0}

    def close():
        if state["rows"]:
            pages.append({"rows": state["rows"], "compare": state["kind"]})
        state["rows"], state["lines"] = [], 0

    def add(row):
        h = _row_height(row)
        if len(state["rows"]) >= BOOKLET_ROWS or (state["rows"] and state["lines"] + h > BOOKLET_LINES):
            close()
        state["rows"].append(row)
        state["lines"] += h

    pending = None  # a short question waiting for a neighbour
    for i, item in items:
        cmp = _is_compare(item.get("material"))
        if state["kind"] is not None and cmp != state["kind"]:
            if pending:
                add([pending])
                pending = None
            close()
        state["kind"] = cmp
        if item.get("image_path"):
            if pending:
                add([pending])
                pending = None
            close()
            state["rows"].append([(i, item)])
            close()
        elif _is_wide(item):
            if pending:
                add([pending])
                pending = None
            add([(i, item)])
        elif pending:
            add([pending, (i, item)])
            pending = None
        else:
            pending = (i, item)
    if pending:
        add([pending])
    close()
    return pages


@bp.route("/s/<int:attempt_id>/sheet")
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_VIEW", "120 per minute; 1000 per hour"), key_func=abuse_rate_key)
def sheet(attempt_id):
    att = _own_bank_attempt(attempt_id)
    plan = att.plan or []
    exam = (att.draft or {}).get("exam")
    qs = {q.id: q for q in Question.query.filter(Question.id.in_(plan)).all()}
    items = [(k, localize(qs[qid].snapshot())) for k, qid in enumerate(plan) if qid in qs]
    pages = booklet_pages(items)
    p = max(0, min(len(pages) - 1, request.args.get("p", type=int) or 0))
    q = request.args.get("q", type=int)  # coming from the one-question view: open the page with that question
    if q is not None:
        p = next((k for k, pg in enumerate(pages) if any(i == q for row in pg["rows"] for i, _it in row)), p)
    if pages:
        page_qids = [it["question_id"] for row in pages[p]["rows"] for _i, it in row if it.get("question_id")]
        if page_qids:
            enforce_question_scrape_guard(current_user, page_qids, source="bank.sheet")
        if not has_question_bank_access(current_user):
            ok_q, _u, _r, _a = claim_free_question_access(current_user.id, page_qids, partial=False)
            if not ok_q:
                abort(403)
    done = {}
    for a in sorted(att.answers, key=lambda a: a.id):  # the latest check of each question in this session
        done[a.index] = {"given": a.given, "ok": a.is_correct}
    st = _states(current_user.id, plan)
    for k, qid in enumerate(plan):  # later re-checks live in the bank state
        s_ = st.get(qid)
        if k in done and s_ and s_.attempts:
            done[k] = {"given": s_.last_given, "ok": bool(s_.last_correct), "revealed": bool(s_.revealed)}
    page_state = []
    for pg in pages:
        idx = [i for row in pg["rows"] for i, _it in row]
        page_state.append("is-ok" if idx and all(done.get(i, {}).get("ok") for i in idx)
                          else ("is-part" if any(i in done for i in idx) else ""))
    fmt = TEST_FORMATS.get(FORMAT_FOR_EXAM.get(exam, ""), TEST_FORMATS["plain"])
    ranges = []
    for pg in pages:
        idx = [i for row in pg["rows"] for i, _it in row]
        ranges.append(f"{idx[0] + 1}" if len(idx) == 1 else f"{idx[0] + 1}–{idx[-1] + 1}")
    diff = dict(db.session.query(Question.id, Question.difficulty).filter(Question.id.in_(plan)).all())
    page_of = {k: pk for pk, pg in enumerate(pages) for row in pg["rows"] for k, _it in row}
    grid = _bank_grid(att, plan, st, diff, current_p=p, page_of=page_of)
    return render_template("student/bank_sheet.html", att=att, exam=exam, pages=pages, p=p, page_state=page_state, ranges=ranges,
                           boxed=exam in SCHOOL_EXAMS,
                           page=pages[p] if pages else {"rows": [], "compare": False}, done=done, grid=grid, n=len(plan),
                           letters=_letters(exam), calculator=fmt["calculator"] or exam is None, sheets=sheets_for(current_user, exam), sheet_place="bank",
                           checked=len({a.question_id for a in att.answers}),
                           has_number=any(it.get("answer_type") == "number" for row in (pages[p]["rows"] if pages else [])
                                          for _i, it in row))


def _state_for(qid):
    st = BankState.query.filter_by(user_id=current_user.id, question_id=qid).first()
    if st is None:
        st = BankState(user_id=current_user.id, question_id=qid)
        db.session.add(st)
    return st


def _answer_payload(question, letters):
    L = letters or "АБВГДЕЖЗ"
    item = localize(question.snapshot())
    if question.answer_type == "number":
        correct_text = display_answer(question.correct)
    else:
        k = int(question.correct)
        correct_text = f"{L[k]}) {(item.get('options') or [''])[k]}"
    return {"correct": question.correct, "correct_text": correct_text,
            "explanation": item.get("explanation") or _("Учитель не добавил объяснение."),
            "video_url": question.video_url or ""}


def _seconds_arg():
    s = request.form.get("seconds", type=int) or 0
    return max(0, min(s, 3600))


@bp.route("/s/<int:attempt_id>/check", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def check(attempt_id):
    att = _own_bank_attempt(attempt_id)
    i = request.form.get("i", type=int)
    if i is None or not 0 <= i < len(att.plan or []):
        abort(400)
    question = db.session.get(Question, att.plan[i])
    if question is None:
        abort(404)
    enforce_question_scrape_guard(current_user, [question.id], source="bank.check")
    if not has_question_bank_access(current_user):
        ok_q, _u, _r, _a = claim_free_question_access(current_user.id, [question.id])
        if not ok_q:
            return jsonify(ok=False, error="daily_limit_reached"), 403
    given = (request.form.get("given") or "").strip()
    if not given:
        return jsonify(error=_("Выберите или введите ответ.")), 400
    ok = is_correct(question, given)
    st = _state_for(question.id)
    st.attempts = (st.attempts or 0) + 1
    st.last_correct = ok
    st.last_given = given[:255]
    st.seconds = (st.seconds or 0) + _seconds_arg()
    # the first try in this session counts for skills and the journal
    if not any(a.index == i for a in att.answers):
        db.session.add(AttemptAnswer(attempt=att, index=i, question=question, skill_id=question.skill_id,
                                     given=given[:255], is_correct=ok))
        att.score = (att.score or 0) + (1 if ok else 0)
    db.session.commit()
    out = {"ok": ok, "attempts": st.attempts, "checked": len({a.question_id for a in att.answers})}
    if ok or st.revealed:
        out.update(_answer_payload(question, _letters((att.draft or {}).get("exam"))))
    return jsonify(out)


@bp.route("/s/<int:attempt_id>/reveal", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def reveal(attempt_id):
    att = _own_bank_attempt(attempt_id)
    i = request.form.get("i", type=int)
    if i is None or not 0 <= i < len(att.plan or []):
        abort(400)
    question = db.session.get(Question, att.plan[i])
    if question is None:
        abort(404)
    enforce_question_scrape_guard(current_user, [question.id], source="bank.reveal")
    if not has_question_bank_access(current_user):
        ok_q, _u, _r, _a = claim_free_question_access(current_user.id, [question.id])
        if not ok_q:
            return jsonify(ok=False, error="daily_limit_reached"), 403
    st = _state_for(question.id)
    if not st.attempts:
        return jsonify(error=_("Сначала ответь — потом объяснение.")), 409
    st.revealed = True
    db.session.commit()
    return jsonify(_answer_payload(question, _letters((att.draft or {}).get("exam"))))


@bp.route("/mark", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def mark():
    qid = request.form.get("question_id", type=int)
    if not qid or not db.session.get(Question, qid):
        abort(400)
    st = _state_for(qid)
    st.marked = request.form.get("on") == "1"
    db.session.commit()
    return jsonify(marked=st.marked)


@bp.route("/s/<int:attempt_id>/sheet-time", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def sheet_time(attempt_id):
    """Booklet view: add the seconds spent on a page to the attempt's running total."""
    att = _own_bank_attempt(attempt_id)
    draft = dict(att.draft or {})
    draft["seconds"] = int(draft.get("seconds") or 0) + _seconds_arg()
    att.draft = draft
    db.session.commit()
    return ("", 204)


@bp.route("/time", methods=["POST"])
@question_bank_access_required(tier="free_quota")
@student_required
@limiter.limit(lambda: rate_limit_value("QBANK_RATE_LIMIT_ACTION", "90 per minute; 600 per hour"), key_func=abuse_rate_key)
def time_spent():
    qid = request.form.get("question_id", type=int)
    if not qid or not db.session.get(Question, qid):
        abort(400)
    st = _state_for(qid)
    st.seconds = (st.seconds or 0) + _seconds_arg()
    db.session.commit()
    return ("", 204)
