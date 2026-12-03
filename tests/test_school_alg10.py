"""«Школа» · Алгебра и начала анализа 10–11 (Алимов): 20 topic tests and a bank option, like Алгебра 8."""
import json
import os

from monday.extensions import db
from monday.models import Attempt, ContentNode, Question, Work
from monday.services import parse_number, version_layout
from monday.taxonomy import MASTER, _add_missing
from test_app import APP, client, login, ok

PACK = os.path.join(os.path.dirname(__file__), "..", "monday", "data", "packs", "alimov_alg10_11_2007.json")


def pack():
    with open(PACK, encoding="utf-8") as f:
        return json.load(f)


def test_every_question_is_valid():
    codes = {c for _b, _n, subs in MASTER for _s, _m, skills in subs for c, *_r in skills}
    p = pack()
    questions = p["questions"]
    ids = [q["id"] for q in questions]
    assert len(ids) == len(set(ids)) == 606
    assert {i[:8] for i in ids} == {f"a10_q{n:03d}" for n in range(1, 601)}
    assert p["exam"] == "ALG10" and p["bank"] is False
    for q in questions:
        assert q["skill"] in codes, q["id"]
        assert "<br" not in q["text"] and "Варианты" not in q["text"], q["id"]
        assert q["explanation"] and q["source"]["where"], q["id"]
        if q["answer_type"] == "choice":
            assert 0 <= int(q["correct"]) < len(q["options"]) and len(set(q["options"])) == len(q["options"]), q["id"]
        else:
            assert all(parse_number(v)[0] is not None for v in q["correct"].split("|")), q["id"]
    pictures = {q["image"] for q in questions if q.get("image")}
    assert len(pictures) == 100 and all(os.path.exists(os.path.join(PACK[:-5], "figures", f)) for f in pictures)
    assert sum(1 for q in questions if q.get("image")) == 103
    collected = [i for c in p["collections"] for i in c["questions"]]
    assert sorted(collected) == sorted(ids) and len(p["collections"]) == 20


def test_audit_fixes_are_in():
    by_id = {q["id"]: q for q in pack()["questions"]}

    def key(qid):
        q = by_id[qid]
        return q["options"][int(q["correct"])] if q["answer_type"] == "choice" else q["correct"]

    assert r"\frac{2}{3}" in by_id["a10_q138"]["text"] and key("a10_q138") == "Первое меньше"
    assert r"-\frac{\pi}{2} < \alpha" in by_id["a10_q461"]["text"] and key("a10_q461") == r"$-\frac{\pi}{3}$"
    assert key("a10_q472") == r"$-\frac{\pi}{4}$"
    assert "x \\ge 0" in by_id["a10_q057"]["text"] and "основание может быть отрицательным" in by_id["a10_q071"]["text"]
    assert by_id["a10_q578"]["image"] == "a10_q578.svg" and "закрашенной на рисунке" in by_id["a10_q578"]["text"]
    assert key("a10_q258") == r"$\operatorname{tg}^2\alpha\sin^2\alpha$" and key("a10_q294") == r"$\operatorname{tg} 2\alpha$"
    assert key("a10_q036") == "81/2|40.5" and key("a10_q591") == "6928"
    assert by_id["a10_q385"]["image"] == "a10_q384.svg"
    assert by_id["a10_q389"]["image"] == by_id["a10_q394"]["image"] == "a10_q388.svg"
    assert key("a10_q055") == "Рисунок А" and key("a10_q064") == "Рисунок Г" and key("a10_q508") == "Рисунок Б"
    assert "Постройте" not in by_id["a10_q409"]["text"]


def test_integral_skills_reach_an_existing_map():
    calc = next(subs for b, _n, subs in MASTER if b == "b-calc")
    with APP.app_context():
        branch = ContentNode.query.filter_by(code="b-calc").one()
        by_code = {n.code: n for n in ContentNode.query.filter(ContentNode.code.isnot(None)).all()}
        for code in ("s-integral", "antiderivative", "integral"):
            by_code.pop(code)
        with db.session.no_autoflush:
            _add_missing(by_code, branch, calc)
            sub = by_code["s-integral"]
            assert sub.parent is branch and sub.id is None
            assert by_code["antiderivative"].parent is sub and by_code["integral"].parent is sub
            assert by_code["derivative"].id is not None
        db.session.rollback()


def test_topic_tests_are_published_in_school():
    with APP.app_context():
        works = Work.query.filter_by(exam="ALG10").all()
        assert len(works) == 20 and all(w.status == "published" and w.category == "school" for w in works)
        assert all(w.description.startswith("Темы: ") for w in works)
        assert all(version_layout(w.current_version)["format"] in (None, "plain") for w in works)
        assert all(q.status == "draft" for q in Question.query.filter_by(source="alimov_alg10_11_2007").all())
        assert Question.query.filter_by(source="alimov_alg10_11_2007").count() == 606
    c = login(client(), "student@monday.kg", "student123")
    page = ok(c, "/collections?cat=school").get_data(as_text=True)
    assert "Алгебра 10–11 · 1. Действительные числа и корни" in page


def test_bank_option_and_session():
    c = login(client(), "student@monday.kg", "student123")
    page = ok(c, "/bank/?exam=ALG10").get_data(as_text=True)
    assert 'value="ALG10" checked' in page and "Алгебра 10–11" in page
    r = c.post("/bank/start", data={"exam": "ALG10"})
    att_id = int(r.location.split("/bank/s/")[1].split("/")[0])
    with APP.app_context():
        assert db.session.get(Attempt, att_id).plan
    sheet = ok(c, r.location).get_data(as_text=True)
    assert "· Алгебра 10–11" in sheet
    assert "bb-grid--boxed" in sheet and 2 <= sheet.count('class="bb-box"') <= 8  # boxed like ORT, at most 8 a page
    import re
    for i in re.findall(r'class="bb-box__answer">\s*<input class="input input--mono" name="c(\d+)"', sheet):
        assert f'name="q{i}"' in sheet  # a typed answer has a box under the question and a line on the sheet
    ort = c.post("/bank/start", data={"exam": "ORT"})
    assert "bb-grid--boxed" not in ok(c, ort.location).get_data(as_text=True)


def test_a_topic_test_can_be_handed_in():
    s = login(client(), "student@monday.kg", "student123")
    with APP.app_context():
        w = Work.query.filter(Work.exam == "ALG10", Work.title.like("Алгебра 10–11 · 20.%")).one()
        wid, items = w.id, w.current_version.items
    run = s.post(f"/works/{wid}/start").headers["Location"]
    page = ok(s, run).get_data(as_text=True)
    assert "/uploads/packs/alimov_alg10_11_2007/a10_q578.svg" in page
    idx = next(i for i, it in enumerate(items) if it["answer_type"] == "number")
    s.post(run, data={f"q{idx}": items[idx]["correct"].split("|")[0]})
    with APP.app_context():
        att = db.session.get(Attempt, int(run.rstrip("/").split("/")[-1]))
        assert att.finished_at and att.score >= 1
