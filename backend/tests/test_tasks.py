"""Zadania w projektach (etap 6a): uprawnienia Z1–Z5, moje zadania, komentarze, historia, przypomnienie."""

from datetime import date, timedelta

import pytest

from tests.conftest import role_headers
from tests.test_projects import START, _link, _uid


@pytest.fixture
def s(client, owner):
    t = {"valid_from": str(START), "contract_type": "UOP", "manager_user_id": _uid("manager@firma.pl")}
    emp = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Jan", "last_name": "Testowy", "cooperation_start": str(START), "terms": t}).json()["id"]
    other = client.post("/api/v1/employees", headers=owner, json={
        "first_name": "Ewa", "last_name": "Obca", "cooperation_start": str(START), "terms": t}).json()["id"]
    _link("employee@firma.pl", emp)
    m = role_headers(client, "MANAGER")
    p = client.post("/api/v1/projects", headers=m, json={"number": "P-1", "name": "Hala A"}).json()["id"]
    assert client.post(f"/api/v1/projects/{p}/members", headers=m, json={"employee_id": emp}).status_code == 201
    return {"emp": emp, "other": other, "e": role_headers(client, "EMPLOYEE"), "m": m, "o": owner, "p": p}


def _task(client, s, **kw):
    body = {"title": "Montaż rozdzielnicy", "assignee_employee_id": s["emp"], **kw}
    r = client.post(f"/api/v1/projects/{s['p']}/tasks", headers=s["m"], json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_manager_creates_task_assignee_must_be_member(client, s):
    t = _task(client, s, priority="high", due_date="2026-12-20")
    assert t["assignee_name"] == "Jan Testowy" and t["status"] == "todo" and t["can_edit"]
    assert [h["action"] for h in t["history"]] == ["create"]
    r = client.post(f"/api/v1/projects/{s['p']}/tasks", headers=s["m"],
                    json={"title": "X", "assignee_employee_id": s["other"]})
    assert r.status_code == 422
    # pracownik nie tworzy zadań
    assert client.post(f"/api/v1/projects/{s['p']}/tasks", headers=s["e"], json={"title": "X"}).status_code == 403


def test_employee_sees_and_moves_own_task(client, s):
    t = _task(client, s)
    mine = client.get("/api/v1/me/tasks", headers=s["e"]).json()
    assert [x["id"] for x in mine] == [t["id"]] and mine[0]["can_change_status"] and not mine[0]["can_edit"]
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=s["e"], json={"status": "done"})
    assert r.status_code == 200 and r.json()["completed_at"]
    assert client.get("/api/v1/me/tasks", headers=s["e"]).json() == []
    assert len(client.get("/api/v1/me/tasks?include_done=true", headers=s["e"]).json()) == 1
    # Z4: wykonawca nie anuluje ani nie edytuje
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=s["e"], json={"status": "cancelled"})
    assert r.status_code == 403
    assert client.put(f"/api/v1/tasks/{t['id']}", headers=s["e"], json={"title": "Y"}).status_code == 403
    # ponowne otwarcie czyści datę zakończenia
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=s["e"], json={"status": "in_progress"})
    assert r.json()["completed_at"] is None
    hist = r.json()["history"]
    assert [h["changes"].get("status") for h in hist[1:]] == [["todo", "done"], ["done", "in_progress"]]


def test_task_not_visible_outside_project(client, s):
    t = _task(client, s, assignee_employee_id=None)
    p2 = client.post("/api/v1/projects", headers=s["o"], json={"name": "Tajny"}).json()["id"]
    t2 = client.post(f"/api/v1/projects/{p2}/tasks", headers=s["o"], json={"title": "Poufne"}).json()
    assert client.get(f"/api/v1/tasks/{t2['id']}", headers=s["e"]).status_code == 404
    assert client.get(f"/api/v1/projects/{p2}/tasks", headers=s["e"]).status_code == 404
    # członek zespołu widzi zadanie bez wykonawcy, ale nie zmienia jego statusu
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=s["e"]).status_code == 200
    assert client.post(f"/api/v1/tasks/{t['id']}/status", headers=s["e"], json={"status": "done"}).status_code == 403


def test_update_records_history_and_filters(client, s):
    t = _task(client, s)
    _task(client, s, title="Drugie", assignee_employee_id=None, status="done")
    body = {"title": "Montaż rozdzielnicy RG", "priority": "urgent", "status": "in_progress",
            "assignee_employee_id": None, "due_date": None, "description": "Hala A, oś 3"}
    r = client.put(f"/api/v1/tasks/{t['id']}", headers=s["m"], json=body)
    assert r.status_code == 200
    ch = r.json()["history"][-1]["changes"]
    assert ch["title"] == ["Montaż rozdzielnicy", "Montaż rozdzielnicy RG"]
    assert ch["assignee_employee_id"] == ["Jan Testowy", None]
    open_ = client.get(f"/api/v1/projects/{s['p']}/tasks?status=open", headers=s["m"]).json()
    assert [x["title"] for x in open_] == ["Montaż rozdzielnicy RG"]
    assert len(client.get(f"/api/v1/projects/{s['p']}/tasks", headers=s["m"]).json()) == 2
    assert client.delete(f"/api/v1/tasks/{t['id']}", headers=s["e"]).status_code == 403
    assert client.delete(f"/api/v1/tasks/{t['id']}", headers=s["m"]).status_code == 204
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=s["m"]).status_code == 404


def test_comments_author_edits_manager_deletes(client, s):
    t = _task(client, s)
    r = client.post(f"/api/v1/tasks/{t['id']}/comments", headers=s["e"], json={"body": "  Brak kabla 5x16  "})
    assert r.status_code == 201
    c = r.json()["comments"][0]
    assert c["body"] == "Brak kabla 5x16" and c["can_edit"]
    assert client.post(f"/api/v1/tasks/{t['id']}/comments", headers=s["e"], json={"body": "  "}).status_code == 422
    assert client.put(f"/api/v1/task-comments/{c['id']}", headers=s["m"], json={"body": "X"}).status_code == 403
    r = client.put(f"/api/v1/task-comments/{c['id']}", headers=s["e"], json={"body": "Brak kabla 5x25"})
    assert r.json()["comments"][0]["edited_at"]
    assert client.get("/api/v1/me/tasks", headers=s["e"]).json()[0]["comments_count"] == 1
    r = client.delete(f"/api/v1/task-comments/{c['id']}", headers=s["m"])
    assert r.status_code == 200 and r.json()["comments"] == []


def test_overdue_reminder(client, s):
    _task(client, s, due_date=str(date.today() - timedelta(days=1)))
    _task(client, s, title="Na później", due_date=str(date.today() + timedelta(days=3)))
    rem = [x for x in client.get("/api/v1/me/reminders", headers=s["e"]).json() if x["kind"] == "tasks_overdue"]
    assert rem == [{"kind": "tasks_overdue", "level": "warning", "link": "/moje-zadania",
                    "message": "Zadania po terminie: 1"}]
    mine = client.get("/api/v1/me/tasks", headers=s["e"]).json()
    assert [x["overdue"] for x in mine] == [True, False]
