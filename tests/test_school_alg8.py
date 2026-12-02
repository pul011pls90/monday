"""«Школа» · Алгебра 8 (Мерзляк): topic tests and a bank option of their own, apart from the exam tracks."""
import json
import os

from monday.extensions import db
from monday.models import Attempt, Question, Work
from monday.services import parse_number, version_layout
from monday.taxonomy import MASTER
from test_app import APP, client, login, ok

PACK = os.path.join(os.path.dirname(__file__), "..", "monday", "data", "packs", "merzlyak_alg8_2022.json")


def pack():
    with open(PACK, encoding="utf-8") as f:
        return json.load(f)


def test_every_question_is_valid():
    codes = {c for _b, _n, subs in MASTER for _s, _m, skills in subs for c, *_r in skills}
    p = pack()
    questions = p["questions"]
    assert len(questions) == 300 and len({q["id"] for q in questions}) == 300
    assert p["exam"] == "ALG8" and p["bank"] is False
    for q in questions:
        assert q["skill"] in codes, q["id"]
        assert "<br" not in q["text"] and "<b>" not in q["text"], q["id"]
        if q["answer_type"] == "choice":
            assert 0 <= int(q["correct"]) < len(q["options"]) and len(set(q["options"])) == len(q["options"]), q["id"]
        else:
            assert all(parse_number(v)[0] is not None for v in q["correct"].split("|")), q["id"]
    pictures = {q["image"] for q in questions if q.get("image")}
    assert len(pictures) == 11 and all(os.path.exists(os.path.join(PACK[:-5], "figures", f)) for f in pictures)
    by_id = {q["id"]: q for q in questions}
    assert by_id["m8_q185"]["options"][int(by_id["m8_q185"]["correct"])] == r"$\pi > 3{,}(14)$"
    assert by_id["m8_q143"]["correct"] == "21" and "всего" in by_id["m8_q143"]["text"]


def test_topic_tests_are_published_in_school():
    with APP.app_context():
        works = Work.query.filter_by(exam="ALG8").all()
        assert len(works) == 12 and all(w.status == "published" and w.category == "school" for w in works)
        assert all(w.description.startswith("Темы: ") for w in works)
        assert all(version_layout(w.current_version)["format"] in (None, "plain") for w in works)
        assert all(q.status == "draft" for q in Question.query.filter_by(source="merzlyak_alg8_2022").all())
    c = login(client(), "student@monday.kg", "student123")
    page = ok(c, "/collections?cat=school").get_data(as_text=True)
    assert "Алгебра 8 · 1. Рациональные дроби" in page and "Princeton" not in page


def test_bank_option_and_session():
    c = login(client(), "student@monday.kg", "student123")
    page = ok(c, "/bank/?exam=ALG8").get_data(as_text=True)
    assert 'value="ALG8" checked' in page and "Алгебра 8" in page
    r = c.post("/bank/start", data={"exam": "ALG8"})
    att_id = int(r.location.split("/bank/s/")[1].split("/")[0])
    with APP.app_context():
        assert db.session.get(Attempt, att_id).plan
    assert "· Алгебра 8" in ok(c, r.location).get_data(as_text=True)


def test_a_topic_test_can_be_handed_in():
    s = login(client(), "student@monday.kg", "student123")
    with APP.app_context():
        w = Work.query.filter(Work.exam == "ALG8", Work.title.like("Алгебра 8 · 7.%")).one()
        wid, items = w.id, w.current_version.items
    run = s.post(f"/works/{wid}/start").headers["Location"]
    page = ok(s, run).get_data(as_text=True)
    assert "/uploads/packs/merzlyak_alg8_2022/m8_q140.svg" in page
    idx = next(i for i, it in enumerate(items) if it["answer_type"] == "number")
    s.post(run, data={f"q{idx}": items[idx]["correct"].split("|")[0]})
    with APP.app_context():
        att = db.session.get(Attempt, int(run.rstrip("/").split("/")[-1]))
        assert att.finished_at and att.score >= 1
