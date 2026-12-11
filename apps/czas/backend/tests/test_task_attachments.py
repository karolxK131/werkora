"""Załączniki zadań (KB5): dodaje każdy, kto widzi projekt; usuwa autor albo kierownik; pliki znikają z zadaniem."""

from app.core.config import settings
from app.core.db import SessionLocal
from app.files.models import StoredFile
from tests.test_tasks import _task, s  # noqa: F401  (fixture s)

PDF = b"%PDF-1.4\n%zadanie\n"


def _attach(client, task_id, h, name="rysunek.pdf", data=PDF):
    return client.post(f"/api/v1/tasks/{task_id}/attachments", headers=h,
                       files={"file": (name, data, "application/pdf")})


def test_employee_attaches_downloads_and_deletes_own(client, s):  # noqa: F811
    t = _task(client, s)
    r = _attach(client, t["id"], s["e"])
    assert r.status_code == 201, r.text
    [a] = r.json()["attachments"]
    assert a["file_name"] == "rysunek.pdf" and a["uploaded_by_name"] and a["can_delete"]
    dl = client.get(f"/api/v1/task-attachments/{a['id']}/download", headers=s["m"])
    assert dl.status_code == 200 and dl.content == PDF
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=s["m"]).json()["history"][-1]["action"] == "attach"
    r = client.delete(f"/api/v1/task-attachments/{a['id']}", headers=s["e"])
    assert r.status_code == 200 and r.json()["attachments"] == []


def test_only_author_or_manager_deletes_and_outsider_sees_nothing(client, s):  # noqa: F811
    t = _task(client, s)
    a = _attach(client, t["id"], s["m"]).json()["attachments"][0]
    assert a["can_delete"]
    assert client.delete(f"/api/v1/task-attachments/{a['id']}", headers=s["e"]).status_code == 403
    assert _attach(client, t["id"], s["e"], name="x.exe", data=b"MZ").status_code == 422
    # zadanie w projekcie, którego pracownik nie widzi → 404 przy dodawaniu i pobieraniu
    p2 = client.post("/api/v1/projects", headers=s["o"], json={"name": "Tajny"}).json()["id"]
    t2 = client.post(f"/api/v1/projects/{p2}/tasks", headers=s["o"], json={"title": "Poufne"}).json()
    a2 = _attach(client, t2["id"], s["o"]).json()["attachments"][0]
    assert _attach(client, t2["id"], s["e"]).status_code == 404
    assert client.get(f"/api/v1/task-attachments/{a2['id']}/download", headers=s["e"]).status_code == 404


def test_task_delete_removes_files(client, s):  # noqa: F811
    t = _task(client, s)
    _attach(client, t["id"], s["m"])
    with SessionLocal() as db:
        key = db.query(StoredFile).one().storage_key
    assert (settings.files_dir / key).is_file()
    assert client.delete(f"/api/v1/tasks/{t['id']}", headers=s["m"]).status_code == 204
    assert not (settings.files_dir / key).exists()
    with SessionLocal() as db:
        assert db.query(StoredFile).count() == 0
