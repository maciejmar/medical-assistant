import hashlib
import hmac
import json
import time

import pytest

from src import payments
from src.config import settings
from src.database import Role

from .conftest import create_user, login_headers

SECRET = "whsec_test"


def _signed(event: dict, secret: str = SECRET, at: int | None = None) -> tuple[bytes, str]:
    body = json.dumps(event).encode()
    timestamp = at or int(time.time())
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return body, f"t={timestamp},v1={digest}"


def test_signature_verification():
    body, header = _signed({"a": 1})
    assert payments.verify_signature(body, header, SECRET)
    assert not payments.verify_signature(body + b" ", header, SECRET)
    assert not payments.verify_signature(body, header, "inny-sekret")
    old_body, old_header = _signed({"a": 1}, at=int(time.time()) - 3600)
    assert not payments.verify_signature(old_body, old_header, SECRET), "stary podpis = replay"
    assert not payments.verify_signature(body, "garbage", SECRET)


@pytest.fixture
def stripe(monkeypatch):
    """Podstawiony Stripe: zapisuje żądania, sesje trzyma w słowniku."""
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(settings, "stripe_webhook_secret", SECRET)
    state: dict = {"requests": [], "sessions": {}}

    async def fake_request(method, path, data=None):
        state["requests"].append((method, path, data))
        if method == "POST" and path == "/checkout/sessions":
            sid = f"cs_test_{len(state['sessions']) + 1}"
            session = {
                "id": sid,
                "url": f"https://checkout.stripe.com/c/pay/{sid}",
                "amount_total": int(data["line_items[0][price_data][unit_amount]"]),
                "payment_status": "unpaid",
                "status": "open",
            }
            state["sessions"][sid] = session
            return session
        sid = path.split("/")[-1].split("?")[0]
        return state["sessions"][sid]

    monkeypatch.setattr(payments, "_request", fake_request)
    return state


async def _doctor(client):
    await create_user("doc@example.com", "Password123!")
    return await login_headers(client, "doc@example.com", "Password123!")


async def _webhook(client, event, secret=SECRET):
    body, header = _signed(event, secret)
    return await client.post(
        "/api/payments/stripe/webhook",
        content=body,
        headers={"Stripe-Signature": header, "Content-Type": "application/json"},
    )


def _completed(session: dict, **overrides) -> dict:
    obj = {**session, "payment_status": "paid", "status": "complete", **overrides}
    return {"type": "checkout.session.completed", "data": {"object": obj}}


async def test_blik_payment_confirms_credits_automatically(client, stripe, make_headers):
    doctor = await _doctor(client)
    admin = await make_headers("admin@example.com", Role.ADMIN)
    details = (await client.get("/api/billing/me", headers=doctor)).json()["payment"]
    assert details["online_enabled"] is True and details["online_methods"] == [
        "blik",
        "card",
        "p24",
    ]

    started = await client.post("/api/billing/checkout", json={"amount_pln": 50}, headers=doctor)
    assert started.status_code == 201, started.text
    assert started.json()["url"].startswith("https://checkout.stripe.com/")
    _, _, data = stripe["requests"][0]
    assert data["line_items[0][price_data][unit_amount]"] == "5000"
    assert data["line_items[0][price_data][currency]"] == "pln"
    assert not any(k.startswith("payment_method_types") for k in data), (
        "metody wybiera panel Stripe"
    )
    assert "session_id={CHECKOUT_SESSION_ID}" in data["success_url"]

    # Oczekująca płatność online nie trafia do listy przelewów admina.
    assert (await client.get("/api/admin/billing/topups", headers=admin)).json() == []

    session = stripe["sessions"]["cs_test_1"]
    assert (await _webhook(client, _completed(session), secret="zly")).status_code == 400
    assert (await _webhook(client, _completed(session))).status_code == 200
    assert (await _webhook(client, _completed(session))).status_code == 200  # ponowienie
    me = (await client.get("/api/billing/me", headers=doctor)).json()
    assert me["status"]["available_pln"] == 55.0, "doliczone dokładnie raz"
    assert me["topups"][0]["status"] == "confirmed"


async def test_amount_mismatch_and_expiry_do_not_add_credits(client, stripe):
    doctor = await _doctor(client)
    await client.post("/api/billing/checkout", json={"amount_pln": 20}, headers=doctor)
    await client.post("/api/billing/checkout", json={"amount_pln": 100}, headers=doctor)
    first, second = stripe["sessions"]["cs_test_1"], stripe["sessions"]["cs_test_2"]

    await _webhook(client, _completed(first, amount_total=100))
    expired = {
        "type": "checkout.session.expired",
        "data": {"object": {**second, "status": "expired"}},
    }
    await _webhook(client, expired)

    me = (await client.get("/api/billing/me", headers=doctor)).json()
    assert me["status"]["available_pln"] == 5.0
    statuses = {t["amount_pln"]: t["status"] for t in me["topups"]}
    assert statuses == {20.0: "pending", 100.0: "cancelled"}


async def test_sync_after_return_confirms_when_webhook_is_late(client, stripe):
    doctor = await _doctor(client)
    await client.post("/api/billing/checkout", json={"amount_pln": 20}, headers=doctor)
    stripe["sessions"]["cs_test_1"].update(payment_status="paid", status="complete")

    synced = await client.post(
        "/api/billing/checkout/sync", json={"session_id": "cs_test_1"}, headers=doctor
    )
    assert synced.status_code == 200 and synced.json()["status"] == "confirmed"
    other = await create_user("other@example.com", "Password123!")
    assert other.id
    other_headers = await login_headers(client, "other@example.com", "Password123!")
    foreign = await client.post(
        "/api/billing/checkout/sync", json={"session_id": "cs_test_1"}, headers=other_headers
    )
    assert foreign.status_code == 404


async def test_online_payments_disabled_without_keys(client):
    doctor = await _doctor(client)
    me = (await client.get("/api/billing/me", headers=doctor)).json()
    assert me["payment"]["online_enabled"] is False
    response = await client.post("/api/billing/checkout", json={"amount_pln": 20}, headers=doctor)
    assert response.status_code == 503


# --- abonament miesięczny -----------------------------------------------------------------------


async def test_subscription_price_and_online_payment_extends_month(client, stripe):
    doctor = await _doctor(client)
    sub = (await client.get("/api/billing/subscription", headers=doctor)).json()
    assert sub["price"] == {
        "net_pln": 500.0,
        "vat_rate": 0.23,
        "vat_pln": 115.0,
        "gross_pln": 615.0,
    }
    assert sub["active"] is False and sub["paid_through"] is None

    started = await client.post("/api/billing/subscription/checkout", headers=doctor)
    assert started.status_code == 201, started.text
    _, _, data = stripe["requests"][0]
    assert data["line_items[0][price_data][unit_amount]"] == "61500"
    assert data["metadata[kind]"] == "subscription"
    assert "/abonament?payment=success" in data["success_url"]

    session = stripe["sessions"]["cs_test_1"]
    assert (await _webhook(client, _completed(session))).status_code == 200
    assert (await _webhook(client, _completed(session))).status_code == 200  # ponowienie
    sub = (await client.get("/api/billing/subscription", headers=doctor)).json()
    assert sub["active"] is True, "bieżący miesiąc rozliczeniowy opłacony"
    first = sub["payments"][0]
    assert first["status"] == "confirmed" and first["period_end"][:10] == sub["paid_through"]

    # Kolejna wpłata przedłuża od końca opłaconego okresu, a kredyty pozostają nietknięte.
    await client.post("/api/billing/subscription/checkout", headers=doctor)
    await _webhook(client, _completed(stripe["sessions"]["cs_test_2"]))
    sub2 = (await client.get("/api/billing/subscription", headers=doctor)).json()
    from datetime import date, timedelta

    next_start = date.fromisoformat(first["period_end"][:10]) + timedelta(days=1)
    assert sub2["payments"][0]["period_start"][:10] == next_start.isoformat()
    me = (await client.get("/api/billing/me", headers=doctor)).json()
    assert me["status"]["available_pln"] == 5.0 and me["topups"] == []


async def test_subscription_transfer_confirmed_by_admin(client, make_headers):
    doctor = await _doctor(client)
    admin = await make_headers("admin@example.com", Role.ADMIN)
    ordered = await client.post("/api/billing/subscription/transfer", headers=doctor)
    assert ordered.status_code == 201 and ordered.json()["reference"].startswith("ABONAMENT-")
    again = await client.post("/api/billing/subscription/transfer", headers=doctor)
    assert again.status_code == 409

    pending = (await client.get("/api/admin/billing/subscriptions", headers=admin)).json()
    assert [p["id"] for p in pending] == [ordered.json()["id"]]
    assert (await client.get("/api/admin/billing/topups", headers=admin)).json() == []
    done = await client.post(
        f"/api/admin/billing/subscriptions/{ordered.json()['id']}/confirm", headers=admin
    )
    assert done.status_code == 200 and done.json()["status"] == "confirmed"
    accounts = (await client.get("/api/admin/billing/subscriptions/accounts", headers=admin)).json()
    assert [a["email"] for a in accounts] == ["doc@example.com"], "tylko lekarze, bez adminów"
    assert accounts[0]["active"] and accounts[0]["total_paid_pln"] == 615.0
    assert [p["status"] for p in accounts[0]["payments"]] == ["confirmed"]
    assert (await client.get("/api/billing/subscription", headers=doctor)).json()["active"]


def test_billing_month_and_due_dates_follow_contract_day():
    from datetime import date

    from src.api.subscription import due_date, period_end, period_start

    # Umowa 1.12 → miesiąc 1.12–31.12, termin 2.01; potem 2.02.
    assert (period_start(date(2026, 12, 1), 0), period_end(date(2026, 12, 1), 0)) == (
        date(2026, 12, 1),
        date(2026, 12, 31),
    )
    assert due_date(date(2026, 12, 1), 0) == date(2027, 1, 2)
    assert due_date(date(2026, 12, 1), 1) == date(2027, 2, 2)
    # Umowa 10.02 → termin 11. każdego miesiąca.
    assert [due_date(date(2027, 2, 10), k).day for k in range(12)] == [11] * 12
    # Umowa 31. dnia → termin zawsze 1. dnia miesiąca (także po lutym i miesiącach 30-dniowych).
    assert {due_date(date(2026, 12, 31), k).day for k in range(24)} == {1}
    assert due_date(date(2026, 12, 31), 0) == date(2027, 2, 1)
    # Termin pierwszej wpłaty ustawiony przez admina – kolejne co miesiąc od niego.
    assert due_date(date(2026, 12, 1), 0, date(2026, 12, 15)) == date(2026, 12, 15)
    assert due_date(date(2026, 12, 1), 2, date(2026, 12, 15)) == date(2027, 2, 15)


async def test_subscription_arrears_are_paid_oldest_month_first(client, make_headers):
    from datetime import date, timedelta

    from src.api.subscription import today
    from src.billing import add_months

    doctor = await _doctor(client)
    admin = await make_headers("admin@example.com", Role.ADMIN)
    me = (await client.get("/api/auth/me", headers=doctor)).json()
    contract = add_months(today(), -3) - timedelta(days=5)
    url = f"/api/admin/billing/subscriptions/accounts/{me['id']}"
    patched = await client.patch(url, json={"contract_date": contract.isoformat()}, headers=admin)
    assert patched.status_code == 200, patched.text
    body = patched.json()
    # Terminy za 3 pełne miesiące minęły; bieżący (4.) – do zapłaty w terminie.
    assert body["overdue_months"] == 3 and body["overdue_pln"] == 1845.0
    assert body["overdue_since"] == (add_months(contract, 1) + timedelta(days=1)).isoformat()
    assert body["current_period"]["index"] == 3 and body["current_period"]["status"] == "due"
    assert body["schedule"][0]["index"] == 4, "harmonogram od najnowszego, z kolejnym miesiącem"

    ordered = (await client.post("/api/billing/subscription/transfer", headers=doctor)).json()
    done = await client.post(
        f"/api/admin/billing/subscriptions/{ordered['id']}/confirm", headers=admin
    )
    assert done.json()["period_start"][:10] == contract.isoformat(), "pokrywa najstarszy miesiąc"
    sub = (await client.get("/api/billing/subscription", headers=doctor)).json()
    assert sub["overdue_months"] == 2 and sub["active"] is False
    assert sub["paid_through"] == (add_months(contract, 1) - timedelta(days=1)).isoformat()

    # Zmiana daty umowy przelicza okresy zapisane przy wpłatach.
    moved = contract + timedelta(days=2)
    body = (
        await client.patch(url, json={"contract_date": moved.isoformat()}, headers=admin)
    ).json()
    assert body["payments"][0]["period_start"][:10] == moved.isoformat()

    # Termin pierwszej wpłaty w przyszłości → brak zaległości; null przywraca domyślny.
    later = date.fromisoformat(body["current_period"]["end"]) + timedelta(days=30)
    body = (
        await client.patch(url, json={"first_due_date": later.isoformat()}, headers=admin)
    ).json()
    assert body["overdue_months"] == 0 and body["first_due_date"] == later.isoformat()
    body = (await client.patch(url, json={"first_due_date": None}, headers=admin)).json()
    assert body["first_due_date"] is None and body["overdue_months"] == 2

    await client.post(f"/api/admin/billing/users/{me['id']}/subscription", json={}, headers=admin)
    body = (await client.patch(url, json={"exempt": True}, headers=admin)).json()
    assert body["overdue_months"] == 0 and len(body["payments"]) == 2
    assert body["total_paid_pln"] == 615.0, "przedłużenie ręczne to nie wpłata"


async def test_admin_sets_individual_subscription_amount(client, stripe, make_headers):
    from datetime import timedelta

    from src.api.subscription import today
    from src.billing import add_months

    doctor = await _doctor(client)
    admin = await make_headers("admin@example.com", Role.ADMIN)
    me = (await client.get("/api/auth/me", headers=doctor)).json()
    url = f"/api/admin/billing/subscriptions/accounts/{me['id']}"
    contract = add_months(today(), -2) - timedelta(days=5)
    await client.patch(url, json={"contract_date": contract.isoformat()}, headers=admin)
    old = (await client.post("/api/billing/subscription/transfer", headers=doctor)).json()

    body = (await client.patch(url, json={"net_pln": 300}, headers=admin)).json()
    assert body["custom_price"] is True and body["default_net_pln"] == 500.0
    assert body["price"] == {
        "net_pln": 300.0,
        "vat_rate": 0.23,
        "vat_pln": 69.0,
        "gross_pln": 369.0,
    }
    assert body["overdue_months"] == 2 and body["overdue_pln"] == 738.0, "zaległość wg nowej kwoty"
    assert body["payments"][0]["gross_pln"] == 615.0, "zamówiona wcześniej wpłata bez zmian"

    sub = (await client.get("/api/billing/subscription", headers=doctor)).json()
    assert sub["price"]["gross_pln"] == 369.0 and sub["payment"]["amounts"] == [369.0]
    await client.post("/api/billing/subscription/checkout", headers=doctor)
    assert stripe["requests"][-1][2]["line_items[0][price_data][unit_amount]"] == "36900"
    await client.delete(f"/api/billing/subscription/payments/{old['id']}", headers=doctor)
    ordered = (await client.post("/api/billing/subscription/transfer", headers=doctor)).json()
    assert ordered["net_pln"] == 300.0 and ordered["gross_pln"] == 369.0

    bad = await client.patch(url, json={"net_pln": 1}, headers=admin)
    assert bad.status_code == 422, "poniżej minimum Stripe"
    other = await client.get("/api/admin/billing/subscriptions/accounts", headers=admin)
    assert other.json()[0]["price"]["net_pln"] == 300.0
    body = (await client.patch(url, json={"net_pln": None}, headers=admin)).json()
    assert body["custom_price"] is False and body["price"]["gross_pln"] == 615.0
    body = (await client.patch(url, json={"net_pln": 500}, headers=admin)).json()
    assert body["custom_price"] is False, "kwota równa domyślnej = brak indywidualnej"
