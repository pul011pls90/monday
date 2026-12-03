"""A bank session runs from short questions to long ones (ORT: comparisons first, then by size)."""
from monday.bank import _is_compare, print_height
from monday.extensions import db
from monday.models import Attempt, Question
from test_app import APP
from test_formulas import new_student


def _plan(c, exam):
    r = c.post("/bank/start", data={"exam": exam})
    att_id = int(r.location.split("/s/")[1].split("/")[0])
    with APP.app_context():
        plan = db.session.get(Attempt, att_id).plan
        qs = {q.id: q for q in Question.query.filter(Question.id.in_(plan))}
        return [qs[i] for i in plan]


def test_print_height_grows_with_content():
    short = {"text": "Вычислите: $57^2 - 43^2$.", "options": ["1400", "1300"]}
    tall = {"text": "Вычислите: $\\frac{1}{10} - \\frac{3}{5}$ и запишите ответ " * 3, "options": ["$\\frac{1}{x}$"] * 5}
    assert print_height(short) < print_height(tall)
    assert print_height({**short, "image_path": "a.png"}) > print_height(short)


def test_bank_session_runs_short_to_long():
    c, _ = new_student("bankorder")
    for exam in ("SAT", "ORT"):
        qs = _plan(c, exam)
        assert len(qs) > 3
        parts = [0 if exam == "ORT" and _is_compare(q.material) else 1 for q in qs]
        assert parts == sorted(parts)
        for part in set(parts):  # within each answer kind: short to long
            for kind in ("choice", "number"):
                hs = [print_height(q) for q, pt in zip(qs, parts) if pt == part and q.answer_type == kind]
                assert hs == sorted(hs)


def test_booklet_pages_mix_kinds_and_fill_up():
    from types import SimpleNamespace
    from monday.bank import booklet_pages, mixed_order
    qs = {k: SimpleNamespace(id=k, material=[], text=f"Вычислите {k}", options=[] if k % 3 else ["1", "2", "3", "4"],
                             image_path=None, answer_type="choice" if k % 3 == 0 else "number") for k in range(30)}
    plan = mixed_order(list(qs), qs, "ALG10")
    assert sorted(plan) == sorted(qs)
    items = [(i, {"text": qs[qid].text, "options": qs[qid].options, "answer_type": qs[qid].answer_type})
             for i, qid in enumerate(plan)]
    pages = booklet_pages(items)
    first = [it for row in pages[0]["rows"] for _i, it in row]
    assert len(first) > 6  # more than three rows of short questions
    assert {it["answer_type"] for it in first} == {"choice", "number"}
    for row in pages[0]["rows"]:  # the two questions in a row are of one kind
        assert len({it["answer_type"] for _i, it in row}) == 1
