"""Kanban i kalendarz zadań (etap 6b, założenia KB1–KB4)."""

from tests.conftest import role_headers
from tests.test_tasks import _task, s  # noqa: F401  (fixture s)


def _board(client, s, status="todo"):  # noqa: F811
    rows = client.get(f"/api/v1/projects/{s['p']}/tasks", headers=s["m"]).json()
    return [t["title"] for t in sorted((t for t in rows if t["status"] == status), key=lambda t: t["position"])]


def test_new_tasks_go_to_end_and_move_reorders(client, s):  # noqa: F811
    a, b, c = (_task(client, s, title=x) for x in "ABC")
    assert _board(client, s) == ["A", "B", "C"]                       # KB3
    r = client.post(f"/api/v1/tasks/{c['id']}/move", headers=s["m"], json={"status": "todo", "position": 0})
    assert r.status_code == 200 and r.json()["position"] == 0
    assert _board(client, s) == ["C", "A", "B"]
    # sama zmiana kolejności nie trafia do historii (KB2)
    assert [h["action"] for h in client.get(f"/api/v1/tasks/{c['id']}", headers=s["m"]).json()["history"]] == [
        "create"]
    # przeniesienie do innej kolumny = zmiana statusu w historii
    client.post(f"/api/v1/tasks/{a['id']}/move", headers=s["m"], json={"status": "in_progress", "position": 99})
    assert _board(client, s) == ["C", "B"] and _board(client, s, "in_progress") == ["A"]
    hist = client.get(f"/api/v1/tasks/{a['id']}", headers=s["m"]).json()["history"]
    assert hist[-1]["changes"]["status"] == ["todo", "in_progress"]
    # zmiana statusu zwykłą ścieżką → koniec kolumny
    client.post(f"/api/v1/tasks/{c['id']}/status", headers=s["m"], json={"status": "in_progress"})
    assert _board(client, s, "in_progress") == ["A", "C"]
    assert b["id"]


def test_move_permissions(client, s):  # noqa: F811
    mine = _task(client, s, title="Moje")
    other = _task(client, s, title="Bez wykonawcy", assignee_employee_id=None)
    e = s["e"]
    r = client.post(f"/api/v1/tasks/{mine['id']}/move", headers=e, json={"status": "review", "position": 0})
    assert r.status_code == 200 and r.json()["status"] == "review"
    assert client.post(f"/api/v1/tasks/{mine['id']}/move", headers=e,
                       json={"status": "cancelled", "position": 0}).status_code == 403
    assert client.post(f"/api/v1/tasks/{other['id']}/move", headers=e,
                       json={"status": "done", "position": 0}).status_code == 403
    outsider = role_headers(client, "ACCOUNTANT")  # widzi projekt, ale nie jest wykonawcą
    assert client.post(f"/api/v1/tasks/{mine['id']}/move", headers=outsider,
                       json={"status": "todo", "position": 0}).status_code == 403


def test_calendar(client, s):  # noqa: F811
    _task(client, s, title="Grudzień", due_date="2026-12-10")
    _task(client, s, title="Styczeń", due_date="2027-01-05", assignee_employee_id=None)
    _task(client, s, title="Bez terminu")
    x = _task(client, s, title="Anulowane", due_date="2026-12-11")
    client.post(f"/api/v1/tasks/{x['id']}/status", headers=s["m"], json={"status": "cancelled"})
    url = "/api/v1/tasks/calendar?date_from=2026-12-01&date_to=2027-01-31"
    assert [t["title"] for t in client.get(url, headers=s["m"]).json()] == ["Grudzień", "Styczeń"]
    assert [t["title"] for t in client.get(url + "&mine=true", headers=s["e"]).json()] == ["Grudzień"]
    assert [t["title"] for t in client.get(url + f"&project_id={s['p']}", headers=s["e"]).json()] == [
        "Grudzień", "Styczeń"]
    # pracownik spoza projektu nic nie widzi
    s2 = client.post("/api/v1/projects", headers=s["m"], json={"number": "P-2", "name": "Inny"}).json()["id"]
    _task(client, {**s, "p": s2}, title="Cudze", due_date="2026-12-12", assignee_employee_id=None)
    assert "Cudze" not in [t["title"] for t in client.get(url, headers=s["e"]).json()]
    assert client.get("/api/v1/tasks/calendar?date_from=2026-01-01&date_to=2026-12-31",
                      headers=s["m"]).status_code == 422
    assert client.get("/api/v1/tasks/calendar?date_from=2026-12-31&date_to=2026-12-01",
                      headers=s["m"]).status_code == 422
