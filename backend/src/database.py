from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import Field, SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from .config import settings


class Role(StrEnum):
    DOCTOR = "ROLE_DOCTOR"
    ADMIN = "ROLE_ADMIN"
    PATIENT = "ROLE_PATIENT"


def utcnow() -> datetime:
    return datetime.now(UTC)


def _ts(index: bool = False):
    return Field(default_factory=utcnow, sa_type=DateTime(timezone=True), index=index)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True, max_length=254)
    full_name: str = Field(max_length=200)
    hashed_password: str
    role: str = Field(default=Role.DOCTOR.value, index=True)
    is_active: bool = Field(default=True)
    created_at: datetime = _ts()


class Patient(SQLModel, table=True):
    __tablename__ = "patients"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    birth_date: date | None = Field(default=None)
    icd_code: str | None = Field(default=None, max_length=20)
    diagnosis: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class PatientNote(SQLModel, table=True):
    __tablename__ = "patient_notes"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    content: str = Field(sa_column=Column(Text, nullable=False))
    source: str = Field(default="typed", max_length=20)
    created_at: datetime = _ts(index=True)


class ChatMessage(SQLModel, table=True):
    __tablename__ = "chat_history"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    conversation_id: str = Field(index=True, max_length=36)
    patient_id: int | None = Field(default=None)
    role: str = Field(max_length=20)
    content: str = Field(sa_column=Column(Text, nullable=False))
    sources: list | None = Field(default=None, sa_column=Column(JSON))
    total_tokens: int = Field(default=0)
    created_at: datetime = _ts(index=True)


class TokenUsage(SQLModel, table=True):
    __tablename__ = "token_usage"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(
        default=None, sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=True)
    )
    timestamp: datetime = _ts(index=True)
    model_name: str = Field(max_length=200, index=True)
    operation: str = Field(max_length=50, index=True)
    prompt_tokens: int = Field(default=0)
    completion_tokens: int = Field(default=0)
    total_tokens: int = Field(default=0)


class PatientAccount(SQLModel, table=True):
    """Powiązanie karty pacjenta (należącej do lekarza) z kontem użytkownika o roli pacjenta."""

    __tablename__ = "patient_accounts"

    id: int | None = Field(default=None, primary_key=True)
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), unique=True, nullable=False)
    )
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    )
    created_at: datetime = _ts()


class Recommendation(SQLModel, table=True):
    """Zalecenia terapeutyczne widoczne dla pacjenta w jego panelu."""

    __tablename__ = "patient_recommendations"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    title: str = Field(max_length=200)
    content: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = _ts(index=True)
    updated_at: datetime = _ts()


class PatientNotification(SQLModel, table=True):
    __tablename__ = "patient_notifications"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    recipient: str = Field(max_length=254)
    subject: str = Field(max_length=200)
    body: str = Field(sa_column=Column(Text, nullable=False))
    status: str = Field(max_length=20)
    error: str | None = Field(default=None, max_length=500)
    created_at: datetime = _ts(index=True)


class InterviewTemplate(SQLModel, table=True):
    """Szablon pytań wywiadu (jeden wiersz, id=1), edytowany przez administratora.
    Brak wiersza = domyślny szablon z pliku src/interview_template.txt."""

    __tablename__ = "interview_templates"

    id: int | None = Field(default=None, primary_key=True)
    questions: list = Field(sa_column=Column(JSON, nullable=False))
    updated_by: int | None = Field(
        default=None, sa_column=Column(Integer, ForeignKey("users.id"), nullable=True)
    )
    updated_at: datetime = _ts()


class PatientInterview(SQLModel, table=True):
    """Stan wywiadu pacjenta. `approved_items` to migawka [{question, answer}] z chwili
    zatwierdzenia – tylko ona trafia do kontekstu LLM (kolejne poprawki dopiero po ponownym
    zatwierdzeniu)."""

    __tablename__ = "patient_interviews"

    patient_id: int = Field(sa_column=Column(Integer, ForeignKey("patients.id"), primary_key=True))
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    status: str = Field(default="draft", max_length=20)
    approved_items: list | None = Field(default=None, sa_column=Column(JSON))
    approved_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class InterviewItem(SQLModel, table=True):
    """Pytanie wywiadu z odpowiedzią (wpisaną przez lekarza lub z transkrypcji nagrania)."""

    __tablename__ = "patient_interview_items"

    id: int | None = Field(default=None, primary_key=True)
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    position: int = Field(default=0)
    question: str = Field(sa_column=Column(Text, nullable=False))
    answer: str = Field(default="", sa_column=Column(Text, nullable=False))
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class InterviewItemForm(SQLModel, table=True):
    """Formularz, do którego należy pytanie (np. „ankyloglossia”). Brak wiersza = wywiad
    uniwersalny („interview”) – osobna tabela zamiast kolumny (create_all bez migracji)."""

    __tablename__ = "patient_interview_item_forms"

    item_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patient_interview_items.id"), primary_key=True)
    )
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    form: str = Field(max_length=30, index=True)


class PatientInterviewForm(SQLModel, table=True):
    """Stan dodatkowego formularza (np. diagnoza ankyloglosji) – odpowiednik PatientInterview
    (te same pola: status, migawka zatwierdzenia), klucz: pacjent + formularz."""

    __tablename__ = "patient_interview_forms"

    patient_id: int = Field(sa_column=Column(Integer, ForeignKey("patients.id"), primary_key=True))
    form: str = Field(sa_column=Column(String(30), primary_key=True))
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    status: str = Field(default="draft", max_length=20)
    approved_items: list | None = Field(default=None, sa_column=Column(JSON))
    approved_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class InterviewAudio(SQLModel, table=True):
    """Nagranie odpowiedzi pacjenta na pytanie wywiadu (osobna tabela, żeby lista pytań nie
    ładowała danych binarnych)."""

    __tablename__ = "patient_interview_audio"

    item_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patient_interview_items.id"), primary_key=True)
    )
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    content_type: str = Field(max_length=100)
    data: bytes = Field(sa_column=Column(LargeBinary, nullable=False))
    size: int = Field(default=0)
    created_at: datetime = _ts()


class PatientPlan(SQLModel, table=True):
    """Ustawienia planu działania pacjenta (brak wiersza = plan nie trafia do kontekstu LLM)."""

    __tablename__ = "patient_plans"

    patient_id: int = Field(sa_column=Column(Integer, ForeignKey("patients.id"), primary_key=True))
    include_in_context: bool = Field(default=False)
    updated_at: datetime = _ts()


class PlanStep(SQLModel, table=True):
    """Krok planu działania: status `planned` | `completed` | `suspended` | `infeasible`."""

    __tablename__ = "patient_plan_steps"

    id: int | None = Field(default=None, primary_key=True)
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    position: int = Field(default=0)
    title: str = Field(max_length=200)
    description: str = Field(default="", sa_column=Column(Text, nullable=False))
    status: str = Field(default="planned", max_length=20)
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class PatientEvent(SQLModel, table=True):
    """Wydarzenie w kalendarzu pacjenta – wspólne dla lekarza prowadzącego i pacjenta.

    type: `visit` | `consultation` | `stage_start` | `stage_end` | `other`.
    created_by/created_by_role – autor (bez klucza obcego, żeby usunięcie konta pacjenta nie
    blokowało usuwania; pacjent może edytować tylko własne wpisy).
    """

    __tablename__ = "patient_events"

    id: int | None = Field(default=None, primary_key=True)
    patient_id: int = Field(
        sa_column=Column(Integer, ForeignKey("patients.id"), index=True, nullable=False)
    )
    type: str = Field(max_length=20)
    title: str = Field(max_length=200)
    starts_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
    ends_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    all_day: bool = Field(default=False)
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", sa_column=Column(Text, nullable=False))
    plan_step_id: int | None = Field(default=None)
    created_by: int | None = Field(default=None)
    created_by_role: str = Field(default="doctor", max_length=20)
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class UserSubscription(SQLModel, table=True):
    """Subskrypcja użytkownika: miesięczne okno kredytów liczone od `started_at`
    (rocznica w kolejnych miesiącach) i limit w złotówkach. Brak wiersza = start konta,
    limit domyślny (BILLING_DEFAULT_LIMIT_PLN)."""

    __tablename__ = "user_subscriptions"

    user_id: int = Field(sa_column=Column(Integer, ForeignKey("users.id"), primary_key=True))
    started_at: datetime = Field(sa_type=DateTime(timezone=True))
    monthly_limit_pln: float = Field(default=20.0)
    updated_at: datetime = _ts()


class CreditTopUp(SQLModel, table=True):
    """Doładowanie kredytów (przelew na konto firmy). `pending` → admin potwierdza wpływ
    (`confirmed`, kwota powiększa limit okna, w którym potwierdzono) albo odrzuca (`rejected`)."""

    __tablename__ = "credit_topups"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    amount_pln: float
    status: str = Field(default="pending", max_length=20, index=True)
    reference: str = Field(default="", max_length=60)
    note: str = Field(default="", max_length=300)
    created_at: datetime = _ts(index=True)
    confirmed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    confirmed_by: int | None = Field(default=None)


class PaymentSession(SQLModel, table=True):
    """Płatność online za doładowanie (sesja Stripe Checkout). Osobna tabela zamiast kolumn
    w credit_topups – bez migracji. Każda sesja potwierdza doładowanie co najwyżej raz."""

    __tablename__ = "payment_sessions"

    id: int | None = Field(default=None, primary_key=True)
    topup_id: int = Field(
        sa_column=Column(Integer, ForeignKey("credit_topups.id"), index=True, nullable=False)
    )
    user_id: int = Field(sa_column=Column(Integer, index=True, nullable=False))
    provider: str = Field(default="stripe", max_length=20)
    session_id: str = Field(max_length=255, unique=True, index=True)
    status: str = Field(default="open", max_length=20)  # open | paid | failed | expired
    payment_method: str = Field(default="", max_length=40)
    amount_pln: float
    created_at: datetime = _ts()
    completed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class SubscriptionAccount(SQLModel, table=True):
    """Umowa abonamentowa lekarza: data podpisania (wyznacza miesiące rozliczeniowe i terminy),
    opcjonalny termin pierwszej wpłaty ustawiony przez administratora, zwolnienie z opłat.
    Brak wiersza = późniejsza z SUBSCRIPTION_BILLING_START i daty założenia konta."""

    __tablename__ = "subscription_contracts"

    user_id: int = Field(sa_column=Column(Integer, ForeignKey("users.id"), primary_key=True))
    contract_date: date
    first_due_date: date | None = Field(default=None)
    exempt: bool = Field(default=False)
    note: str = Field(default="", max_length=300)
    updated_at: datetime = _ts()


class SubscriptionPrice(SQLModel, table=True):
    """Indywidualna kwota abonamentu lekarza (netto, PLN) ustawiona przez administratora.
    Brak wiersza = kwota domyślna SUBSCRIPTION_NET_PLN. Osobna tabela zamiast kolumny
    w `subscription_contracts` (create_all bez migracji). Zmiana dotyczy nowych wpłat
    i zaległości – wpłaty już zapisane zachowują swoją kwotę."""

    __tablename__ = "subscription_prices"

    user_id: int = Field(sa_column=Column(Integer, ForeignKey("users.id"), primary_key=True))
    net_pln: float
    updated_at: datetime = _ts()
    updated_by: int | None = Field(default=None)


class SubscriptionPayment(SQLModel, table=True):
    """Opłata abonamentowa (miesięczna, netto + VAT) – niezależna od kredytów LLM.
    `pending` → `confirmed` (online: webhook Stripe; przelew: administrator) przedłuża dostęp
    pokrywa kolejny nieopłacony miesiąc rozliczeniowy umowy (period_start / period_end – dni
    włącznie, północ UTC), więc zaległe miesiące spłacane są od najstarszego;
    `rejected` / `cancelled` – bez skutku. Sesja Stripe zapisana w wierszu (rozliczana raz)."""

    __tablename__ = "subscription_payments"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    net_pln: float
    vat_pln: float
    gross_pln: float
    method: str = Field(default="transfer", max_length=20)  # online | transfer | manual
    status: str = Field(default="pending", max_length=20, index=True)
    reference: str = Field(default="", max_length=60)
    note: str = Field(default="", max_length=300)
    stripe_session_id: str | None = Field(default=None, max_length=255, unique=True, index=True)
    payment_method: str = Field(default="", max_length=40)
    period_start: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    period_end: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    created_at: datetime = _ts(index=True)
    confirmed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    confirmed_by: int | None = Field(default=None)


class FeedbackNote(SQLModel, table=True):
    """Kafelek z uwagą / pomysłem na zmianę w aplikacji (lekarz lub administrator).
    `priority` 1–5: 1 = drobny … 5 = krytyczny. Edytuje autor; admin widzi i usuwa wszystkie."""

    __tablename__ = "feedback_notes"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    title: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=5000)
    priority: int = Field(default=3, index=True)
    created_at: datetime = _ts(index=True)
    updated_at: datetime = _ts()


class FeedbackAccess(SQLModel, table=True):
    """Dostęp lekarza do zakładki „Uwagi” – administrator może ją wyłączyć.
    Brak wiersza = zakładka włączona; administratorzy mają ją zawsze."""

    __tablename__ = "feedback_access"

    user_id: int = Field(sa_column=Column(Integer, ForeignKey("users.id"), primary_key=True))
    enabled: bool = Field(default=True)
    updated_at: datetime = _ts()
    updated_by: int | None = Field(default=None)


class GoldsetItem(SQLModel, table=True):
    """Pytanie testowe z odpowiedzią wzorcową (goldset) – poza bazą wiedzy RAG."""

    __tablename__ = "goldset_items"

    id: int | None = Field(default=None, primary_key=True)
    position: int = Field(default=0)
    title: str = Field(max_length=300)
    question: str = Field(sa_column=Column(Text, nullable=False))
    reference_answer: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class GoldsetRun(SQLModel, table=True):
    """Przebieg testu jakości: status, postęp, migawka ustawień RAG i wyniki zbiorcze."""

    __tablename__ = "goldset_runs"

    id: int | None = Field(default=None, primary_key=True)
    started_by: int | None = Field(default=None)
    status: str = Field(default="running", max_length=20)  # running|done|failed|cancelled
    total: int = Field(default=0)
    done: int = Field(default=0)
    errors: int = Field(default=0)
    note: str = Field(default="", max_length=300)
    settings: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    avg_score: float | None = Field(default=None)
    avg_similarity: float | None = Field(default=None)
    avg_latency_ms: int | None = Field(default=None)
    total_tokens: int = Field(default=0)
    started_at: datetime = _ts(index=True)
    finished_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class GoldsetResult(SQLModel, table=True):
    """Wynik jednego pytania w przebiegu (kopie pytania i tytułu – historia odporna na edycję)."""

    __tablename__ = "goldset_results"

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(
        sa_column=Column(Integer, ForeignKey("goldset_runs.id"), index=True, nullable=False)
    )
    item_id: int | None = Field(default=None)
    title: str = Field(default="", max_length=300)
    question: str = Field(default="", sa_column=Column(Text, nullable=False))
    answer: str = Field(default="", sa_column=Column(Text, nullable=False))
    sources: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    verdict: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    score: float = Field(default=0.0)
    similarity: float = Field(default=0.0)
    latency_ms: int = Field(default=0)
    tokens: int = Field(default=0)
    judge_tokens: int = Field(default=0)
    status: str = Field(default="ok", max_length=20)
    error: str | None = Field(default=None, max_length=500)
    created_at: datetime = _ts()


class LlmCall(SQLModel, table=True):
    """Pełny zapis żądania wysłanego do LLM i otrzymanej odpowiedzi (wgląd dla administratora)."""

    __tablename__ = "llm_calls"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int | None = Field(
        default=None, sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=True)
    )
    timestamp: datetime = _ts(index=True)
    model_name: str = Field(max_length=200)
    operation: str = Field(max_length=50, index=True)
    request: list | dict = Field(sa_column=Column(JSON, nullable=False))
    response: str = Field(default="", sa_column=Column(Text, nullable=False))
    status: str = Field(default="ok", max_length=20)
    error: str | None = Field(default=None, max_length=1000)
    prompt_tokens: int = Field(default=0)
    completion_tokens: int = Field(default=0)
    total_tokens: int = Field(default=0)
    duration_ms: int = Field(default=0)


class KbDocument(SQLModel, table=True):
    """Plik wgrany przez administratora do bazy wiedzy. Tekst jest przechowywany, żeby można
    było odtworzyć indeks Qdrant (np. po zmianie modelu embeddingów)."""

    __tablename__ = "kb_documents"

    id: int | None = Field(default=None, primary_key=True)
    title: str = Field(max_length=300)
    filename: str = Field(max_length=300)
    category: str = Field(max_length=30)
    audience: str = Field(max_length=20)
    icd10: str = Field(default="", max_length=50)
    icd11: str = Field(default="", max_length=50)
    tags: str = Field(default="", max_length=500)
    text: str = Field(sa_column=Column(Text, nullable=False))
    chunks: int = Field(default=0)
    status: str = Field(default="pending", max_length=20)
    error: str | None = Field(default=None, max_length=1000)
    uploaded_by: int | None = Field(
        default=None, sa_column=Column(Integer, ForeignKey("users.id"), nullable=True)
    )
    # Import z katalogu: ścieżka względna pliku/grupy zdjęć i suma kontrolna treści źródłowej –
    # pozwalają pominąć niezmienione materiały przy kolejnym imporcie.
    source_path: str | None = Field(default=None, max_length=500, index=True)
    content_hash: str = Field(default="", max_length=64)
    pages: int = Field(default=0)
    created_at: datetime = _ts(index=True)
    indexed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class KbPrivateDocument(SQLModel, table=True):
    """Dokument bazy wiedzy widoczny tylko dla właściciela (brak wpisu = wiedza wspólna).
    Osobna tabela zamiast kolumny w kb_documents – bez migracji istniejącej tabeli."""

    __tablename__ = "kb_private_documents"

    document_id: int = Field(
        sa_column=Column(Integer, ForeignKey("kb_documents.id"), primary_key=True)
    )
    owner_id: int = Field(
        sa_column=Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    )
    created_at: datetime = _ts()


class KbExercise(SQLModel, table=True):
    """Ćwiczenie/technika wyodrębniona z dokumentu bazy wiedzy (katalog ćwiczeń).

    Całe ćwiczenie w jednym rekordzie – niezależnie od podziału tekstu na fragmenty RAG – żeby
    szablony z zamkniętą listą ćwiczeń dostawały dokładne opisy zamiast przypadkowych fragmentów.
    Widoczność jak dokumentu źródłowego (wspólny / prywatny)."""

    __tablename__ = "kb_exercises"

    id: int | None = Field(default=None, primary_key=True)
    document_id: int = Field(
        sa_column=Column(Integer, ForeignKey("kb_documents.id"), index=True, nullable=False)
    )
    number: str = Field(default="", max_length=20)
    name: str = Field(max_length=300)
    # Nazwa znormalizowana (małe litery, bez diakrytyków i cudzysłowów) – do dopasowania nazw.
    key: str = Field(max_length=300, index=True)
    goal: str = Field(default="", sa_column=Column(Text, nullable=False))
    tools: str = Field(default="", sa_column=Column(Text, nullable=False))
    description: str = Field(default="", sa_column=Column(Text, nullable=False))
    page: int | None = Field(default=None)
    complete: bool = Field(default=True)
    # Sprawdzone/poprawione przez administratora – ponowne wyodrębnianie go nie nadpisuje.
    verified: bool = Field(default=False)
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class KbExerciseAlias(SQLModel, table=True):
    """Inna nazwa ćwiczenia z katalogu, przypisana ręcznie przez administratora – np. nazwa
    z promptu lekarza („„guzik” – opór w centrum”) dla ćwiczenia z książki („Guzik – centrum”).
    Osobna tabela zamiast kolumny w kb_exercises – bez migracji istniejącej tabeli."""

    __tablename__ = "kb_exercise_aliases"

    id: int | None = Field(default=None, primary_key=True)
    exercise_id: int = Field(
        sa_column=Column(Integer, ForeignKey("kb_exercises.id"), index=True, nullable=False)
    )
    alias: str = Field(max_length=300)
    key: str = Field(max_length=300, index=True, unique=True)
    created_at: datetime = _ts()


class PromptTemplate(SQLModel, table=True):
    """Szablon promptu (pastylka w czacie), np. „Etap 2 · Wydolność”.

    owner_id = None – szablon wspólny (widzą wszyscy, edytuje administrator); inaczej prywatny
    szablon lekarza. seed_key – szablony startowe wpisywane przy pierwszym uruchomieniu (bez
    nadpisywania późniejszych zmian). Bez klucza obcego do users – usuwane jawnie z kontem."""

    __tablename__ = "prompt_templates"

    id: int | None = Field(default=None, primary_key=True)
    owner_id: int | None = Field(default=None, index=True)
    name: str = Field(max_length=80)
    description: str = Field(default="", max_length=300)
    body: str = Field(sa_column=Column(Text, nullable=False))
    requires_patient: bool = Field(default=True)
    long_answer: bool = Field(default=True)
    position: int = Field(default=0)
    active: bool = Field(default=True)
    seed_key: str | None = Field(default=None, max_length=50, index=True)
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class ChatMessageTemplate(SQLModel, table=True):
    """Szablon użyty przy pytaniu w czacie (etykieta w historii rozmowy).
    Osobna tabela zamiast kolumny w chat_history – bez migracji istniejącej tabeli."""

    __tablename__ = "chat_message_templates"

    message_id: int = Field(primary_key=True)
    template_id: int | None = Field(default=None)
    template_name: str = Field(max_length=80)


class OcrCacheEntry(SQLModel, table=True):
    """Pamięć podręczna OCR per silnik: (SHA-256 obrazu, klucz silnika z parametrami).
    Pozwala porównywać i przełączać silniki bez utraty wcześniejszych odczytów."""

    __tablename__ = "kb_ocr_results"

    sha256: str = Field(primary_key=True, max_length=64)
    engine: str = Field(primary_key=True, max_length=120)
    text: str = Field(sa_column=Column(Text, nullable=False))
    confidence: float = Field(default=0.0)
    created_at: datetime = _ts()


class OcrPage(SQLModel, table=True):
    """Pierwotna pamięć podręczna OCR (tylko Tesseract, przed wprowadzeniem wyboru silnika) –
    odczytywana jako wyniki silnika o kluczu LEGACY_TESSERACT_KEY."""

    __tablename__ = "kb_ocr_pages"

    sha256: str = Field(primary_key=True, max_length=64)
    text: str = Field(sa_column=Column(Text, nullable=False))
    confidence: float = Field(default=0.0)
    created_at: datetime = _ts()


engine = create_async_engine(settings.db_url, pool_pre_ping=True)
session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
