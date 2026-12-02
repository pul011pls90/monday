"""Booklet view: the time spent shows in the tools bar and adds up on the attempt."""
from monday.extensions import db
from monday.models import Attempt
from test_app import APP
from test_formulas import new_student


def test_sheet_time_adds_up_and_shows():
    c, _ = new_student("sheettime")
    r = c.post("/bank/start", data={"exam": "SAT"})
    url = r.location
    att_id = int(url.split("/s/")[1].split("/")[0])
    body = c.get(url).data.decode()
    assert "data-sheet-timer" in body and "bb-foot" in body
    assert c.post(f"/bank/s/{att_id}/sheet-time", data={"seconds": "75"}).status_code == 204
    c.post(f"/bank/s/{att_id}/sheet-time", data={"seconds": "99999"})
    with APP.app_context():
        assert db.session.get(Attempt, att_id).draft["seconds"] == 75 + 3600
    assert "61:15" not in c.get(url).data.decode() and "1:01:15" in c.get(url).data.decode()
