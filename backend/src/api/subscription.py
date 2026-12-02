"""Abonament miesięczny (osobno od kredytów LLM): opłata netto + VAT raz w miesiącu.

Płatność online (Stripe Checkout – BLIK, karta, Przelewy24; ten sam webhook co doładowania)
albo przelewem tradycyjnym potwierdzanym przez administratora. Każda potwierdzona wpłata
przedłuża dostęp o jeden miesiąc: od końca ostatniego opłaconego okresu, a gdy ten już minął –
od chwili potwierdzenia. Na razie abonament jest informacyjny (nie blokuje funkcji aplikacji).
"""

import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from .. import mailer, payments
from ..auth import CurrentAdmin, CurrentDoctor, SessionDep
from ..billing import _aware as _aware_dt
from ..billing import add_months
from ..config import settings
from ..database import Role, SubscriptionPayment, User, utcnow
from ..llm import _in_background
from .schemas import (
    CheckoutSyncIn,
    ManualSubscriptionIn,
    MySubscriptionOut,
    PaymentDetailsOut,
    SubscriptionCheckoutOut,
    SubscriptionPaymentOut,
    SubscriptionPriceOut,
    UserSubscriptionStatusOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["subscription"])

RETURN_PATH = "/abonament"
MAX_PENDING_TRANSFERS = 1


def price() -> SubscriptionPriceOut:
    net = round(settings.subscription_net_pln, 2)
    vat = round(net * settings.subscription_vat_rate, 2)
    return SubscriptionPriceOut(
        net_pln=net, vat_rate=settings.subscription_vat_rate, vat_pln=vat, gross_pln=net + vat
    )


def _aware(value: datetime | None) -> datetime | None:
    return None if value is None else _aware_dt(value)


async def paid_until(session: AsyncSession, user_id: int) -> datetime | None:
    value = (
        await session.exec(
            select(func.max(SubscriptionPayment.period_end)).where(
                SubscriptionPayment.user_id == user_id,
                SubscriptionPayment.status == "confirmed",
            )
        )
    ).one()
    return _aware(value)


async def _confirm(
    session: AsyncSession, payment: SubscriptionPayment, admin_id: int | None = None
) -> None:
    """Ustawia okres opłacony wpłatą (miesiąc) i status `confirmed` – bez commita."""
    now = utcnow()
    until = await paid_until(session, payment.user_id)
    start = until if until and until > now else now
    payment.period_start = start
    payment.period_end = add_months(start, 1)
    payment.status = "confirmed"
    payment.confirmed_at = now
    payment.confirmed_by = admin_id
    session.add(payment)


def _new_payment(user_id: int, method: str) -> SubscriptionPayment:
    p = price()
    return SubscriptionPayment(
        user_id=user_id,
        net_pln=p.net_pln,
        vat_pln=p.vat_pln,
        gross_pln=p.gross_pln,
        method=method,
    )


async def _payments(session: AsyncSession, user_id: int, limit: int = 24) -> list:
    rows = await session.exec(
        select(SubscriptionPayment)
        .where(SubscriptionPayment.user_id == user_id)
        .order_by(col(SubscriptionPayment.created_at).desc())
        .limit(limit)
    )
    return list(rows.all())


@router.get("/billing/subscription", response_model=MySubscriptionOut)
async def my_subscription(session: SessionDep, user: CurrentDoctor) -> MySubscriptionOut:
    until = await paid_until(session, user.id)  # type: ignore[arg-type]
    p = price()
    return MySubscriptionOut(
        price=p,
        paid_until=until,
        active=bool(until and until > utcnow()),
        payments=[
            SubscriptionPaymentOut.model_validate(x)
            for x in await _payments(session, user.id)  # type: ignore[arg-type]
        ],
        payment=PaymentDetailsOut(
            recipient=settings.topup_recipient,
            bank_account=settings.topup_bank_account,
            amounts=[p.gross_pln],
            credits_per_pln=settings.billing_credits_per_pln,
            online_enabled=payments.is_configured(),
            online_methods=payments.payment_methods() if payments.is_configured() else [],
        ),
    )


async def _notify_admin(user: User, payment: SubscriptionPayment) -> None:
    try:
        await mailer.send_email(
            settings.admin_email,
            f"Abonament {payment.gross_pln:.2f} zł (przelew) – {user.full_name}",
            f"Użytkownik {user.full_name} ({user.email}) zamówił opłatę abonamentu "
            f"{payment.net_pln:.2f} zł netto + VAT = {payment.gross_pln:.2f} zł brutto.\n"
            f"Tytuł przelewu: {payment.reference}\n\n"
            f"Po zaksięgowaniu wpłaty potwierdź ją w panelu administratora: "
            f"{settings.app_public_url}/admin",
        )
    except Exception:
        logger.warning("Nie wysłano powiadomienia o abonamencie %s do administratora", payment.id)


@router.post(
    "/billing/subscription/transfer",
    response_model=SubscriptionPaymentOut,
    status_code=status.HTTP_201_CREATED,
)
async def order_transfer(session: SessionDep, user: CurrentDoctor) -> SubscriptionPayment:
    """Zamówienie opłaty abonamentu przelewem – okres dochodzi po potwierdzeniu przez admina."""
    pending = (
        await session.exec(
            select(SubscriptionPayment).where(
                SubscriptionPayment.user_id == user.id,
                SubscriptionPayment.status == "pending",
                SubscriptionPayment.method == "transfer",
            )
        )
    ).all()
    if len(pending) >= MAX_PENDING_TRANSFERS:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Masz już oczekującą opłatę abonamentu – poczekaj na jej zaksięgowanie albo ją anuluj",
        )
    payment = _new_payment(user.id, "transfer")  # type: ignore[arg-type]
    session.add(payment)
    await session.flush()
    payment.reference = f"ABONAMENT-{user.id}-{payment.id}"
    await session.commit()
    await session.refresh(payment)
    _in_background(_notify_admin(user, payment))
    return payment


@router.delete(
    "/billing/subscription/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def cancel_payment(payment_id: int, session: SessionDep, user: CurrentDoctor) -> None:
    payment = await session.get(SubscriptionPayment, payment_id)
    if payment is None or payment.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono płatności")
    if payment.status != "pending" or payment.method != "transfer":
        raise HTTPException(status.HTTP_409_CONFLICT, "Można anulować tylko oczekujący przelew")
    payment.status = "cancelled"
    session.add(payment)
    await session.commit()


# --- płatność online (Stripe Checkout) ----------------------------------------------------------


@router.post(
    "/billing/subscription/checkout",
    response_model=SubscriptionCheckoutOut,
    status_code=status.HTTP_201_CREATED,
)
async def start_checkout(session: SessionDep, user: CurrentDoctor) -> SubscriptionCheckoutOut:
    if not payments.is_configured():
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Płatności online są wyłączone")
    payment = _new_payment(user.id, "online")  # type: ignore[arg-type]
    session.add(payment)
    await session.flush()
    payment.reference = f"ABONAMENT-{user.id}-{payment.id}"
    try:
        checkout = await payments.create_checkout(
            amount_pln=payment.gross_pln,
            reference=payment.reference,
            email=user.email,
            product_name=(
                f"Miologopeda – abonament miesięczny ({payment.net_pln:.2f} zł netto + VAT)"
            ),
            return_path=RETURN_PATH,
            kind="subscription",
        )
    except payments.PaymentError as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    payment.stripe_session_id = str(checkout["id"])
    session.add(payment)
    await session.commit()
    return SubscriptionCheckoutOut(payment_id=payment.id, url=str(checkout["url"]))  # type: ignore[arg-type]


async def _by_session(session: AsyncSession, session_id: str) -> SubscriptionPayment | None:
    return (
        await session.exec(
            select(SubscriptionPayment).where(SubscriptionPayment.stripe_session_id == session_id)
        )
    ).first()


async def _settle(
    session: AsyncSession, payment: SubscriptionPayment, checkout: dict, event: str = ""
) -> SubscriptionPayment:
    """Stan sesji Stripe → płatność abonamentu (idempotentnie: rozliczana tylko z `pending`)."""
    if payment.status != "pending":
        return payment
    if event == "checkout.session.async_payment_failed":
        payment.status = "rejected"
    elif checkout.get("payment_status") == "paid":
        if int(checkout.get("amount_total") or 0) != round(payment.gross_pln * 100):
            logger.error("Kwota sesji %s nie zgadza się z abonamentem", payment.stripe_session_id)
            return payment
        payment.payment_method = payments.method_of(checkout)
        await _confirm(session, payment)
    elif checkout.get("status") == "expired":
        payment.status = "cancelled"
    else:
        return payment  # w toku (np. Przelewy24 – rozliczenie asynchroniczne)
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


async def handle_stripe_event(session: AsyncSession, event: str, checkout: dict) -> bool:
    """Wywoływane z webhooka Stripe; True = sesja należy do abonamentu (obsłużona tutaj)."""
    payment = await _by_session(session, str(checkout.get("id")))
    if payment is None:
        return False
    await _settle(session, payment, checkout, event)
    return True


@router.post("/billing/subscription/checkout/sync", response_model=SubscriptionPaymentOut)
async def sync_checkout(
    body: CheckoutSyncIn, session: SessionDep, user: CurrentDoctor
) -> SubscriptionPayment:
    payment = await _by_session(session, body.session_id)
    if payment is None or payment.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono płatności")
    try:
        checkout = await payments.retrieve_checkout(body.session_id)
    except payments.PaymentError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc
    return await _settle(session, payment, checkout)


# --- administrator ----------------------------------------------------------------------------


@router.get("/admin/billing/subscriptions", response_model=list[SubscriptionPaymentOut])
async def list_payments(
    session: SessionDep, admin: CurrentAdmin, status_filter: str | None = "pending"
) -> list[SubscriptionPayment]:
    query = (
        select(SubscriptionPayment).order_by(col(SubscriptionPayment.created_at).desc()).limit(200)
    )
    if status_filter:
        query = query.where(SubscriptionPayment.status == status_filter)
    if status_filter == "pending":
        # Płatności online potwierdza operator – admin rozpatruje tylko przelewy tradycyjne.
        query = query.where(SubscriptionPayment.method == "transfer")
    return list((await session.exec(query)).all())


@router.get("/admin/billing/subscriptions/users", response_model=list[UserSubscriptionStatusOut])
async def users_status(session: SessionDep, admin: CurrentAdmin) -> list[UserSubscriptionStatusOut]:
    users = await session.exec(
        select(User.id).where(col(User.role).in_([Role.DOCTOR.value, Role.ADMIN.value]))
    )
    rows = await session.exec(
        select(SubscriptionPayment.user_id, func.max(SubscriptionPayment.period_end))
        .where(SubscriptionPayment.status == "confirmed")
        .group_by(SubscriptionPayment.user_id)
    )
    until = {uid: _aware(end) for uid, end in rows.all()}
    now = utcnow()
    return [
        UserSubscriptionStatusOut(
            user_id=uid,  # type: ignore[arg-type]
            paid_until=until.get(uid),
            active=bool(until.get(uid) and until[uid] > now),  # type: ignore[operator]
        )
        for uid in users.all()
    ]


async def _decide(
    session: AsyncSession, payment_id: int, admin: User, confirmed: bool
) -> SubscriptionPayment:
    payment = await session.get(SubscriptionPayment, payment_id)
    if payment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono płatności")
    if payment.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Płatność została już rozpatrzona")
    if confirmed:
        await _confirm(session, payment, admin.id)
    else:
        payment.status = "rejected"
        payment.confirmed_at = utcnow()
        payment.confirmed_by = admin.id
        session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


@router.post(
    "/admin/billing/subscriptions/{payment_id}/confirm", response_model=SubscriptionPaymentOut
)
async def confirm_payment(
    payment_id: int, session: SessionDep, admin: CurrentAdmin
) -> SubscriptionPayment:
    """Przelew zaksięgowany – dostęp przedłużony o miesiąc."""
    return await _decide(session, payment_id, admin, True)


@router.post(
    "/admin/billing/subscriptions/{payment_id}/reject", response_model=SubscriptionPaymentOut
)
async def reject_payment(
    payment_id: int, session: SessionDep, admin: CurrentAdmin
) -> SubscriptionPayment:
    return await _decide(session, payment_id, admin, False)


@router.post(
    "/admin/billing/users/{user_id}/subscription",
    response_model=SubscriptionPaymentOut,
    status_code=status.HTTP_201_CREATED,
)
async def manual_payment(
    user_id: int, body: ManualSubscriptionIn, session: SessionDep, admin: CurrentAdmin
) -> SubscriptionPayment:
    """Miesiąc abonamentu przyznany przez administratora (wpłata poza systemem, rabat)."""
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono użytkownika")
    payment = _new_payment(user_id, "manual")
    payment.note = body.note.strip()
    session.add(payment)
    await session.flush()
    payment.reference = f"ABONAMENT-RECZNE-{user_id}-{payment.id}"
    await _confirm(session, payment, admin.id)
    await session.commit()
    await session.refresh(payment)
    return payment
