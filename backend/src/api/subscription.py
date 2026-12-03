"""Abonament miesięczny (osobno od kredytów LLM): opłata netto + VAT raz w miesiącu.

Płatność online (Stripe Checkout – BLIK, karta, Przelewy24; ten sam webhook co doładowania)
albo przelewem tradycyjnym potwierdzanym przez administratora.

Harmonogram liczony od daty podpisania umowy (`contract_date`; domyślnie późniejsza
z SUBSCRIPTION_BILLING_START i daty założenia konta). Miesiąc rozliczeniowy k trwa od
`umowa + k miesięcy` do dnia przed `umowa + k+1 miesięcy` (rocznica; 31. dnia w krótszym miesiącu
– ostatni dzień miesiąca). Termin wpłaty za miesiąc mija dzień po jego zakończeniu, czyli
`umowa + k+1 miesięcy + 1 dzień`: umowa 1.12 → termin 2.01, umowa 10.02 → 11. każdego miesiąca,
umowa 31. → zawsze 1. dnia miesiąca. Administrator może ustawić inny termin pierwszej wpłaty
(`first_due_date`) – kolejne terminy co miesiąc od niego.

Wpłaty pokrywają kolejne miesiące po kolei (n-ta potwierdzona wpłata = miesiąc n), więc zaległe
miesiące spłacane są od najstarszego. Zaległość = nieopłacone miesiące, których termin już minął,
× aktualna cena brutto lekarza. Administrator może ustawić lekarzowi indywidualną kwotę netto
(`subscription_prices`; brak = SUBSCRIPTION_NET_PLN) – dotyczy nowych wpłat i zaległości,
wpłaty już zapisane zachowują swoją kwotę. Konto zwolnione (`exempt`) nie ma zaległości.
Daty – kalendarz Polski.
Na razie abonament jest informacyjny (nie blokuje funkcji aplikacji).
"""

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, status
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from .. import mailer, payments
from ..auth import CurrentAdmin, CurrentDoctor, SessionDep
from ..billing import _aware as _aware_dt
from ..billing import add_months
from ..config import settings
from ..database import (
    Role,
    SubscriptionAccount,
    SubscriptionPayment,
    SubscriptionPrice,
    User,
    utcnow,
)
from ..llm import _in_background
from .schemas import (
    CheckoutSyncIn,
    ManualSubscriptionIn,
    MySubscriptionOut,
    PaymentDetailsOut,
    SubscriptionAccountOut,
    SubscriptionAccountPatch,
    SubscriptionCheckoutOut,
    SubscriptionPaymentOut,
    SubscriptionPeriodOut,
    SubscriptionPriceOut,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["subscription"])

RETURN_PATH = "/abonament"
MAX_PENDING_TRANSFERS = 1
MAX_OVERDUE_MONTHS = 120
SCHEDULE_LENGTH = 24
TIMEZONE = ZoneInfo("Europe/Warsaw")


def price(net_pln: float | None = None) -> SubscriptionPriceOut:
    """Cena miesięczna z kwoty netto (domyślnie SUBSCRIPTION_NET_PLN)."""
    net = round(settings.subscription_net_pln if net_pln is None else net_pln, 2)
    vat = round(net * settings.subscription_vat_rate, 2)
    return SubscriptionPriceOut(
        net_pln=net,
        vat_rate=settings.subscription_vat_rate,
        vat_pln=vat,
        gross_pln=round(net + vat, 2),
    )


async def custom_net(session: AsyncSession, user_id: int) -> float | None:
    row = await session.get(SubscriptionPrice, user_id)
    return None if row is None else row.net_pln


async def price_for(session: AsyncSession, user_id: int) -> SubscriptionPriceOut:
    """Cena lekarza: indywidualna kwota ustawiona przez administratora albo domyślna."""
    return price(await custom_net(session, user_id))


def local_date(value: datetime) -> date:
    return _aware_dt(value).astimezone(TIMEZONE).date()


def today() -> date:
    return local_date(utcnow())


# --- harmonogram (czyste funkcje na datach) ---------------------------------------------------


def period_start(contract: date, k: int) -> date:
    return add_months(contract, k)


def period_end(contract: date, k: int) -> date:
    """Ostatni dzień miesiąca rozliczeniowego k (włącznie)."""
    return add_months(contract, k + 1) - timedelta(days=1)


def due_date(contract: date, k: int, first_due: date | None = None) -> date:
    """Termin wpłaty za miesiąc k: dzień po jego zakończeniu albo co miesiąc od terminu admina."""
    if first_due is not None:
        return add_months(first_due, k)
    return add_months(contract, k + 1) + timedelta(days=1)


@dataclass(frozen=True)
class Period:
    index: int
    start: date
    end: date
    due_date: date
    status: str  # paid | overdue | due (bieżący, termin nie minął) | upcoming | exempt


@dataclass(frozen=True)
class AccountState:
    contract_date: date
    first_due_date: date | None
    exempt: bool
    paid_count: int
    current: Period | None
    next_unpaid: Period
    overdue_months: int
    overdue_since: date | None
    overdue_pln: float
    schedule: list[Period]

    @property
    def paid_through(self) -> date | None:
        return None if self.paid_count == 0 else period_end(self.contract_date, self.paid_count - 1)

    @property
    def active(self) -> bool:
        return self.exempt or (self.current is not None and self.current.status == "paid")


def account_state(
    account: SubscriptionAccount,
    paid_count: int,
    on: date | None = None,
    gross_pln: float | None = None,
) -> AccountState:
    on = on or today()
    gross = price().gross_pln if gross_pln is None else gross_pln
    contract, first_due = account.contract_date, account.first_due_date

    def period(k: int) -> Period:
        due = due_date(contract, k, first_due)
        start = period_start(contract, k)
        if k < paid_count:
            state = "paid"
        elif account.exempt:
            state = "exempt"
        elif due < on:
            state = "overdue"
        elif start <= on:
            state = "due"
        else:
            state = "upcoming"
        return Period(k, start, period_end(contract, k), due, state)

    current_index = -1
    while (
        current_index < MAX_OVERDUE_MONTHS * 2 and period_start(contract, current_index + 1) <= on
    ):
        current_index += 1
    overdue = 0
    if not account.exempt:
        while (
            overdue < MAX_OVERDUE_MONTHS
            and due_date(contract, paid_count + overdue, first_due) < on
        ):
            overdue += 1
    last = max(current_index + 1, paid_count)
    schedule = [period(k) for k in range(max(0, last - SCHEDULE_LENGTH + 1), last + 1)]
    return AccountState(
        contract_date=contract,
        first_due_date=first_due,
        exempt=account.exempt,
        paid_count=paid_count,
        current=period(current_index) if current_index >= 0 else None,
        next_unpaid=period(paid_count),
        overdue_months=overdue,
        overdue_since=due_date(contract, paid_count, first_due) if overdue else None,
        overdue_pln=round(overdue * gross, 2),
        schedule=list(reversed(schedule)),
    )


def _period_out(p: Period | None) -> SubscriptionPeriodOut | None:
    return None if p is None else SubscriptionPeriodOut.model_validate(p, from_attributes=True)


def default_contract_date(user: User) -> date:
    """Późniejsza z SUBSCRIPTION_BILLING_START i daty założenia konta."""
    created = local_date(user.created_at)
    try:
        configured = date.fromisoformat(settings.subscription_billing_start.strip()[:10])
    except ValueError:
        logger.error("Nieprawidłowy SUBSCRIPTION_BILLING_START – liczę od założenia konta")
        return created
    return max(created, configured)


async def account_for(session: AsyncSession, user: User) -> SubscriptionAccount:
    row = await session.get(SubscriptionAccount, user.id)
    if row is not None:
        return row
    return SubscriptionAccount(user_id=user.id, contract_date=default_contract_date(user))  # type: ignore[arg-type]


async def _confirmed(session: AsyncSession, user_id: int) -> list[SubscriptionPayment]:
    """Potwierdzone wpłaty w kolejności pokrywania miesięcy."""
    rows = await session.exec(
        select(SubscriptionPayment)
        .where(SubscriptionPayment.user_id == user_id, SubscriptionPayment.status == "confirmed")
        .order_by(col(SubscriptionPayment.confirmed_at), col(SubscriptionPayment.id))
    )
    return list(rows.all())


def _midnight(value: date) -> datetime:
    return datetime.combine(value, time(), tzinfo=UTC)


def _assign(payment: SubscriptionPayment, account: SubscriptionAccount, k: int) -> None:
    payment.period_start = _midnight(period_start(account.contract_date, k))
    payment.period_end = _midnight(period_end(account.contract_date, k))


async def _renumber(session: AsyncSession, user: User) -> None:
    """Po zmianie daty umowy – przelicza okresy zapisane przy potwierdzonych wpłatach."""
    account = await account_for(session, user)
    for k, payment in enumerate(await _confirmed(session, user.id)):  # type: ignore[arg-type]
        _assign(payment, account, k)
        session.add(payment)


async def _state(session: AsyncSession, user: User) -> AccountState:
    paid = len(await _confirmed(session, user.id))  # type: ignore[arg-type]
    gross = (await price_for(session, user.id)).gross_pln  # type: ignore[arg-type]
    return account_state(await account_for(session, user), paid, gross_pln=gross)


async def _confirm(
    session: AsyncSession, payment: SubscriptionPayment, admin_id: int | None = None
) -> None:
    """Wpłata pokrywa pierwszy nieopłacony miesiąc; status `confirmed` – bez commita."""
    user = await session.get(User, payment.user_id)
    account = await account_for(session, user)  # type: ignore[arg-type]
    _assign(payment, account, len(await _confirmed(session, payment.user_id)))
    payment.status = "confirmed"
    payment.confirmed_at = utcnow()
    payment.confirmed_by = admin_id
    session.add(payment)


async def _new_payment(session: AsyncSession, user_id: int, method: str) -> SubscriptionPayment:
    p = await price_for(session, user_id)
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
    state = await _state(session, user)
    p = await price_for(session, user.id)  # type: ignore[arg-type]
    return MySubscriptionOut(
        price=p,
        **_state_fields(state),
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


def _state_fields(state: AccountState) -> dict:
    return {
        "contract_date": state.contract_date,
        "first_due_date": state.first_due_date,
        "exempt": state.exempt,
        "active": state.active,
        "paid_through": state.paid_through,
        "current_period": _period_out(state.current),
        "next_unpaid": _period_out(state.next_unpaid),
        "overdue_months": state.overdue_months,
        "overdue_since": state.overdue_since,
        "overdue_pln": state.overdue_pln,
        "schedule": [_period_out(x) for x in state.schedule],
    }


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
    payment = await _new_payment(session, user.id, "transfer")  # type: ignore[arg-type]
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
    payment = await _new_payment(session, user.id, "online")  # type: ignore[arg-type]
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


async def _doctor(session: AsyncSession, user_id: int) -> User:
    user = await session.get(User, user_id)
    if user is None or user.role != Role.DOCTOR.value:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nie znaleziono lekarza")
    return user


async def _account_out(
    session: AsyncSession, user: User, history: list[SubscriptionPayment]
) -> SubscriptionAccountOut:
    account = await account_for(session, user)
    confirmed = [p for p in history if p.status == "confirmed"]
    custom = await custom_net(session, user.id)  # type: ignore[arg-type]
    p = price(custom)
    state = account_state(account, len(confirmed), gross_pln=p.gross_pln)
    return SubscriptionAccountOut(
        user_id=user.id,  # type: ignore[arg-type]
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        note=account.note,
        price=p,
        custom_price=custom is not None,
        default_net_pln=price().net_pln,
        **_state_fields(state),
        total_paid_pln=round(sum(p.gross_pln for p in confirmed if p.method != "manual"), 2),
        payments=[SubscriptionPaymentOut.model_validate(p) for p in history],
    )


@router.get("/admin/billing/subscriptions/accounts", response_model=list[SubscriptionAccountOut])
async def accounts(session: SessionDep, admin: CurrentAdmin) -> list[SubscriptionAccountOut]:
    """Lekarze (to oni płacą abonament): harmonogram, zaległości i pełna historia wpłat."""
    doctors = list(
        (
            await session.exec(
                select(User).where(User.role == Role.DOCTOR.value).order_by(col(User.full_name))
            )
        ).all()
    )
    rows = await session.exec(
        select(SubscriptionPayment)
        .where(col(SubscriptionPayment.user_id).in_([d.id for d in doctors]))
        .order_by(col(SubscriptionPayment.created_at).desc())
    )
    history: dict[int, list[SubscriptionPayment]] = {}
    for payment in rows.all():
        history.setdefault(payment.user_id, []).append(payment)
    return [await _account_out(session, d, history.get(d.id, [])) for d in doctors]  # type: ignore[arg-type]


@router.patch(
    "/admin/billing/subscriptions/accounts/{user_id}", response_model=SubscriptionAccountOut
)
async def update_account(
    user_id: int, body: SubscriptionAccountPatch, session: SessionDep, admin: CurrentAdmin
) -> SubscriptionAccountOut:
    """Data umowy, termin pierwszej wpłaty i kwota netto (null = domyślne), zwolnienie, notatka."""
    user = await _doctor(session, user_id)
    account = await account_for(session, user)
    if body.contract_date is not None:
        account.contract_date = body.contract_date
    if "first_due_date" in body.model_fields_set:
        account.first_due_date = body.first_due_date
    if body.exempt is not None:
        account.exempt = body.exempt
    if body.note is not None:
        account.note = body.note.strip()
    account.updated_at = utcnow()
    session.add(account)
    if "net_pln" in body.model_fields_set:
        await _set_price(session, user_id, body.net_pln, admin.id)  # type: ignore[arg-type]
    await session.flush()
    await _renumber(session, user)
    await session.commit()
    return await _account_out(session, user, await _payments(session, user_id, limit=500))


async def _set_price(
    session: AsyncSession, user_id: int, net_pln: float | None, admin_id: int
) -> None:
    """Indywidualna kwota netto; None albo kwota równa domyślnej usuwa wpis (cena domyślna)."""
    row = await session.get(SubscriptionPrice, user_id)
    if net_pln is None or round(net_pln, 2) == price().net_pln:
        if row is not None:
            await session.delete(row)
        return
    row = row or SubscriptionPrice(user_id=user_id, net_pln=0)
    row.net_pln = round(net_pln, 2)
    row.updated_at = utcnow()
    row.updated_by = admin_id
    session.add(row)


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
    """Przelew zaksięgowany – pokrywa pierwszy nieopłacony miesiąc rozliczeniowy."""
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
    await _doctor(session, user_id)
    payment = await _new_payment(session, user_id, "manual")
    payment.note = body.note.strip()
    session.add(payment)
    await session.flush()
    payment.reference = f"ABONAMENT-RECZNE-{user_id}-{payment.id}"
    await _confirm(session, payment, admin.id)
    await session.commit()
    await session.refresh(payment)
    return payment
