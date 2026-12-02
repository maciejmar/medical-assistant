from src.database import Role

from .conftest import create_user, login_headers


async def test_feedback_tiles_own_and_admin_view(client, make_headers):
    await create_user("doc@example.com", "Password123!")
    doctor = await login_headers(client, "doc@example.com", "Password123!")
    await create_user("doc2@example.com", "Password123!")
    other = await login_headers(client, "doc2@example.com", "Password123!")
    admin = await make_headers("admin@example.com", Role.ADMIN)

    created = await client.post(
        "/api/feedback",
        json={"title": "Kalendarz", "content": "Widok tygodnia", "priority": 5},
        headers=doctor,
    )
    assert created.status_code == 201, created.text
    note = created.json()
    assert note["mine"] is True and note["priority"] == 5
    await client.post(
        "/api/feedback", json={"content": "Ciemny motyw", "priority": 1}, headers=other
    )
    assert (
        await client.post("/api/feedback", json={"priority": 6}, headers=doctor)
    ).status_code == 422

    # Lekarz widzi tylko swoje i nie może zmieniać cudzych.
    mine = (await client.get("/api/feedback", headers=doctor)).json()
    assert [n["id"] for n in mine] == [note["id"]]
    assert (
        await client.patch(f"/api/feedback/{note['id']}", json={"priority": 2}, headers=other)
    ).status_code == 404
    updated = await client.patch(
        f"/api/feedback/{note['id']}",
        json={"priority": 4, "content": "Widok tygodnia i dnia"},
        headers=doctor,
    )
    assert updated.json()["priority"] == 4 and updated.json()["content"] == "Widok tygodnia i dnia"

    # Admin: wszystkie, filtr po autorze i priorytecie, lista autorów.
    assert (await client.get("/api/admin/feedback", headers=doctor)).status_code == 403
    every = (await client.get("/api/admin/feedback", headers=admin)).json()
    assert [n["priority"] for n in every] == [4, 1], "od najważniejszych"
    assert all(n["mine"] is False for n in every)
    by_user = (
        await client.get("/api/admin/feedback", params={"user_id": note["user_id"]}, headers=admin)
    ).json()
    assert [n["author_email"] for n in by_user] == ["doc@example.com"]
    by_priority = (
        await client.get("/api/admin/feedback", params={"priority": 1}, headers=admin)
    ).json()
    assert [n["content"] for n in by_priority] == ["Ciemny motyw"]
    authors = (await client.get("/api/admin/feedback/authors", headers=admin)).json()
    assert {a["email"]: a["count"] for a in authors} == {
        "doc@example.com": 1,
        "doc2@example.com": 1,
    }

    # Usuwa autor albo admin.
    assert (await client.delete(f"/api/feedback/{note['id']}", headers=other)).status_code == 404
    assert (await client.delete(f"/api/feedback/{note['id']}", headers=admin)).status_code == 204


async def test_patients_have_no_feedback_tab(client):
    await create_user("pat@example.com", "Password123!", Role.PATIENT)
    patient = await login_headers(client, "pat@example.com", "Password123!")
    assert (await client.get("/api/feedback", headers=patient)).status_code == 403


async def test_admin_can_disable_feedback_tab_per_doctor(client, make_headers):
    doc = await create_user("doc@example.com", "Password123!")
    doctor = await login_headers(client, "doc@example.com", "Password123!")
    admin = await make_headers("admin@example.com", Role.ADMIN)
    await client.post("/api/feedback", json={"content": "Pomysł"}, headers=doctor)
    assert (await client.get("/api/feedback/access", headers=doctor)).json() == {"enabled": True}

    off = await client.put(
        f"/api/admin/feedback/access/{doc.id}", json={"enabled": False}, headers=admin
    )
    assert off.status_code == 200 and off.json() == {"enabled": False}
    assert (await client.get("/api/feedback/access", headers=doctor)).json() == {"enabled": False}
    blocked = await client.get("/api/feedback", headers=doctor)
    assert blocked.status_code == 403 and "wyłączona" in blocked.json()["detail"]
    assert (await client.post("/api/feedback", json={}, headers=doctor)).status_code == 403

    access = (await client.get("/api/admin/feedback/access", headers=admin)).json()
    assert access == [
        {
            "user_id": doc.id,
            "full_name": "Test doc@example.com",
            "email": "doc@example.com",
            "enabled": False,
            "count": 1,
        }
    ]
    assert len((await client.get("/api/admin/feedback", headers=admin)).json()) == 1, (
        "kafelki zostają widoczne dla admina"
    )
    assert (await client.get("/api/feedback/access", headers=admin)).json() == {"enabled": True}

    await client.put(f"/api/admin/feedback/access/{doc.id}", json={"enabled": True}, headers=admin)
    assert (await client.get("/api/feedback", headers=doctor)).status_code == 200
