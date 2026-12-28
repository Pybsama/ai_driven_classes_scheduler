"""The whole product loop over HTTP: import -> constrain -> solve -> pin -> re-solve ->
diff -> export."""

import io
import time

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.auth import DEV_SCHOOL_ID
from app.main import app
from app.repositories.factory import get_repository
from app.worker.queue import get_queue

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client():
    get_repository.cache_clear()
    get_queue.cache_clear()
    with TestClient(app) as test_client:
        yield test_client


def wait_for(client, run_id: str) -> dict:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        run = client.get(f"/runs/{run_id}").json()
        if run["state"] in ("SUCCEEDED", "FAILED"):
            return run
        time.sleep(0.2)
    raise AssertionError("run did not finish")


def test_full_product_loop(client):
    assert client.get("/health").json()["status"] == "ok"

    sample = client.get("/import/sample?classes=4").content
    files = {"files": ("sample.xlsx", sample, XLSX)}
    preview = client.post("/import/preview", files=files).json()
    assert preview["ok"] and not preview["committed"]
    assert client.get("/roster").json()["teachers"] == []
    assert client.post("/import/commit", files=files).json()["committed"]

    overview = client.get("/overview").json()
    assert overview["counts"]["classes"] == 4

    assert client.post("/presets/tn_sport_before_16").status_code == 200
    teacher = client.get("/roster").json()["teachers"][0]
    proposal = client.post("/copilot/propose", json={"message": f"{teacher['code']} can't teach on Monday"}).json()
    assert client.post(f"/copilot/proposals/{proposal['id']}/approve").json()["state"] == "APPROVED"
    assert len(client.get("/constraints").json()) == 2

    created = client.post("/runs", json={"time_limit_seconds": 10})
    assert created.status_code == 202
    first = wait_for(client, created.json()["id"])
    assert first["status"] in ("OPTIMAL", "FEASIBLE"), first["message"]
    sessions = first["result_json"]["assignments"]
    assert not any(a["teacher_id"] == teacher["id"] and a["day"] == 1 for a in sessions)

    pinned = sessions[0]
    key = {k: pinned[k] for k in ("requirement_id", "day", "slot_index")}
    assert client.post(f"/runs/{first['id']}/pins", json=key).status_code == 201

    client.post("/copilot/propose", json={"message": "x"})  # an unrelated, unapproved proposal
    # Moving a locked session replaces its pin rather than leaving two.
    other = sessions[1]
    other_key = {k: other[k] for k in ("requirement_id", "day", "slot_index")}
    client.post(f"/runs/{first['id']}/pins", json=other_key)
    client.post(f"/runs/{first['id']}/pins", json={**other_key, "target_day": other["day"],
                                                   "target_slot_index": other["slot_index"]})
    pins = [r for r in client.get("/constraints").json() if r["type"] == "PIN_SESSION"]
    assert len(pins) == 2, pins

    block = client.post("/constraints", json={
        "type": "BLOCK_TIME", "params": {"target_type": "TEACHER", "target_id": sessions[-1]["teacher_id"],
                                         "days": [sessions[-1]["day"]]}})
    assert block.status_code == 201, block.text
    second = wait_for(client, client.post(
        "/runs", json={"time_limit_seconds": 10, "base_run_id": first["id"]}).json()["id"])
    assert second["status"] in ("OPTIMAL", "FEASIBLE"), second["result_json"]["diagnostics"]
    after = second["result_json"]["assignments"]
    assert any(a["pinned"] and all(a[k] == v for k, v in key.items()) for a in after)
    changes = client.get(f"/runs/{second['id']}/diff").json()["changes"]
    assert 0 < len(changes) < len(after) / 3

    for view in ("class", "teacher", "room"):
        excel = client.get(f"/runs/{second['id']}/export?format=xlsx&view={view}")
        assert excel.status_code == 200
        assert "All sessions" in load_workbook(io.BytesIO(excel.content)).sheetnames
        pdf = client.get(f"/runs/{second['id']}/export?format=pdf&view={view}")
        assert pdf.content.startswith(b"%PDF")
    summaries = client.get("/runs").json()
    assert len(summaries) == 2 and "result_json" not in summaries[0]


def test_errors_are_reported_cleanly(client):
    assert client.get("/runs/nope").status_code == 404
    bad = client.post("/constraints", json={"type": "BLOCK_TIME", "params": {"target_type": "TEACHER",
                                                                             "target_id": "ghost", "days": [1]}})
    assert bad.status_code == 422 and "Unknown teacher" in bad.json()["detail"]
    assert client.post("/roster/teachers", json={"full_name": ""}).status_code == 422
    empty = wait_for(client, client.post("/runs", json={"mode": "EXAM", "time_limit_seconds": 5}).json()["id"])
    assert empty["status"] == "MODEL_INVALID"
    assert client.get(f"/runs/{empty['id']}/export").status_code == 409


def test_roster_crud_cascades_lessons(client):
    teacher = client.post("/roster/teachers", json={"full_name": "A", "code": "A1"}).json()
    group = client.post("/roster/class_groups", json={"class_name": "1A", "grade_level": "1", "student_count": 20}).json()
    lesson = client.post("/roster/requirements", json={
        "teacher_id": teacher["id"], "class_group_id": group["id"], "subject_name": "Maths"})
    assert lesson.status_code == 201
    assert client.post("/roster/teachers", json={"full_name": "B", "code": "a1"}).status_code == 409
    patched = client.patch(f"/roster/teachers/{teacher['id']}", json={"max_weekly_slots": 10})
    assert patched.json()["max_weekly_slots"] == 10 and patched.json()["full_name"] == "A"
    assert client.delete(f"/roster/teachers/{teacher['id']}").status_code == 204
    assert client.get("/roster").json()["requirements"] == []


def test_custom_time_slots_and_weights(client):
    custom = [{"day_of_week": 1, "start_time": "09:00", "end_time": "10:00", "is_peak_morning": True}]
    assert client.put("/slots/RAMADAN", json=custom).json()["custom"] is True
    assert len(client.get("/slots/RAMADAN").json()["slots"]) == 1
    overlap = custom + [{"day_of_week": 1, "start_time": "09:30", "end_time": "10:30"}]
    assert client.put("/slots/RAMADAN", json=overlap).status_code == 422
    assert client.delete("/slots/RAMADAN").json()["custom"] is False
    weights = client.get("/weights/STANDARD").json()["weights"]
    weights["teacher_gap"] = 9
    assert client.put("/weights/STANDARD", json=weights).status_code == 200
    assert client.get("/weights/STANDARD").json()["weights"]["teacher_gap"] == 9
    assert get_repository().get_school(DEV_SCHOOL_ID)["name"] == "Demo Lycée"
