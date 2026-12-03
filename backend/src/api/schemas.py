from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleName = Literal["ROLE_DOCTOR", "ROLE_ADMIN", "ROLE_PATIENT"]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=72)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PatientIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    birth_date: date | None = None
    icd_code: str | None = Field(default=None, max_length=20)
    diagnosis: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=5000)


class PatientOut(PatientIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class NoteIn(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    source: Literal["typed", "dictated"] = "typed"


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    content: str
    source: str
    created_at: datetime


class RecentNoteOut(BaseModel):
    note_id: int
    patient_id: int
    patient_name: str
    snippet: str
    source: str
    created_at: datetime


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=36)
    patient_id: int | None = None
    # Szablon promptu (pastylka) – plan wg szablonu, z opisami ćwiczeń z katalogu.
    template_id: int | None = None


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    sources: list | None
    total_tokens: int
    created_at: datetime
    template_name: str | None = None


class PatientChatMessageOut(ChatMessageOut):
    conversation_id: str


class ConversationOut(BaseModel):
    conversation_id: str
    title: str
    message_count: int
    updated_at: datetime


class TranscriptionOut(BaseModel):
    text: str


class UserPatch(BaseModel):
    is_active: bool | None = None
    role: RoleName | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    password: str | None = Field(default=None, min_length=8, max_length=72)


class UsageBucket(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    requests: int


class UsageByDay(UsageBucket):
    date: str


class UsageByUser(UsageBucket):
    user_id: int | None
    label: str


class UsageByModel(UsageBucket):
    model_name: str


class UsageByOperation(UsageBucket):
    operation: str


class UsageOut(BaseModel):
    days: int
    totals: UsageBucket
    by_day: list[UsageByDay]
    by_user: list[UsageByUser]
    by_model: list[UsageByModel]
    by_operation: list[UsageByOperation]


class SystemStatsOut(BaseModel):
    users_total: int
    users_active: int
    doctors: int
    admins: int
    patient_accounts: int
    patients_total: int
    conversations_total: int
    knowledge_base_documents: int | None


class UserCreateIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=72)
    role: RoleName = "ROLE_DOCTOR"


class LlmCallSummary(BaseModel):
    id: int
    timestamp: datetime
    user_id: int | None
    user_email: str | None
    operation: str
    model_name: str
    status: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    duration_ms: int
    preview: str


class LlmCallPage(BaseModel):
    total: int
    items: list[LlmCallSummary]


class LlmCallDetail(LlmCallSummary):
    request: list | dict
    response: str
    error: str | None


class PatientAccountIn(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, min_length=8, max_length=72)


class PatientAccountOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    is_active: bool


class RecommendationIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=20000)
    notify: bool = False


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    title: str
    content: str
    created_at: datetime
    updated_at: datetime


class NotificationIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    recipient: str
    subject: str
    body: str
    status: str
    error: str | None
    created_at: datetime


class PatientPortalOut(BaseModel):
    first_name: str
    last_name: str
    birth_date: date | None
    icd_code: str | None
    diagnosis: str | None
    doctor_name: str
    doctor_email: str
    recommendations: list[RecommendationOut]
    notifications: list[NotificationOut]


class KbDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    filename: str
    category: str
    audience: str
    icd10: str
    icd11: str
    tags: str
    chunks: int
    status: str
    error: str | None
    created_at: datetime
    indexed_at: datetime | None
    source_path: str | None
    pages: int
    visibility: Literal["shared", "private"]
    characters: int
    preview: str


class KbDocumentPatch(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    category: Literal["disorder", "icd", "technique", "diagnostics"]
    audience: Literal["children", "adults", "all"]
    icd10: str = Field(default="", max_length=50)
    icd11: str = Field(default="", max_length=50)
    tags: str = Field(default="", max_length=500)
    visibility: Literal["shared", "private"] | None = None


class KbImportRecentOut(BaseModel):
    path: str
    title: str
    status: Literal["created", "updated", "failed"]
    pages: int
    chunks: int
    error: str | None


class KbImportProgressOut(BaseModel):
    phase: Literal["idle", "scan", "ocr", "extract", "embed", "done"]
    fraction: float
    elapsed_seconds: int
    eta_seconds: int | None
    units_total: int
    units_done: int
    unchanged: int
    created: int
    updated: int
    failed: int
    unit_title: str
    unit_path: str
    unit_kind: str
    step_done: int
    step_total: int
    recent: list[KbImportRecentOut]


class KbOcrEngineOut(BaseModel):
    name: str
    label: str


class KbSearchTestIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    document_id: int | None = None


class KbSearchRowOut(BaseModel):
    id: str
    title: str
    document_id: int | None
    snippet: str
    score: float
    dense_rank: int | None
    sparse_rank: int | None
    fusion_rank: int | None
    candidate: bool
    selected: bool


class KbSearchFocusOut(BaseModel):
    document_id: int
    title: str
    chunks: int
    best_score: float | None
    verdict: str


class KbSearchTestOut(BaseModel):
    question: str
    rewritten_query: str
    filters: dict[str, str]
    top_k: int
    top_n: int
    min_score: float
    rows: list[KbSearchRowOut]
    focus: KbSearchFocusOut | None


class KbReprocessIn(BaseModel):
    engine: str | None = Field(default=None, max_length=50)
    force_ocr: bool = True
    rebuild_index: bool = False


class KbImportStatusOut(BaseModel):
    source_dir: str
    source_available: bool
    running: bool
    label: str
    ocr_engine: str
    ocr_engines: list[KbOcrEngineOut]
    started_at: datetime | None
    finished_at: datetime | None
    progress: KbImportProgressOut
    summary: str
    failed: list[str]
    error: str | None
    trigger: str
    auto_scan_seconds: int


class KbStoredFileOut(BaseModel):
    path: str
    changed: bool


class KnowledgeBaseOut(BaseModel):
    builtin_documents: int
    documents: list[KbDocumentOut]


class InterviewItemIn(BaseModel):
    id: int
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(default="", max_length=20000)


class InterviewSaveIn(BaseModel):
    items: list[InterviewItemIn] = Field(max_length=200)


class InterviewQuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class InterviewItemOut(BaseModel):
    id: int
    position: int
    question: str
    answer: str
    has_audio: bool
    updated_at: datetime


class InterviewOut(BaseModel):
    status: str
    approved_at: datetime | None
    updated_at: datetime
    items: list[InterviewItemOut]


class InterviewRecordingOut(BaseModel):
    item: InterviewItemOut
    transcript: str | None
    error: str | None = None


class InterviewTemplateIn(BaseModel):
    questions: list[str] = Field(max_length=200)


class InterviewTemplateOut(BaseModel):
    questions: list[str]
    is_default: bool
    updated_at: datetime | None


PlanStatus = Literal["planned", "completed", "suspended", "infeasible"]


class PlanStepIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20000)
    status: PlanStatus = "planned"


class PlanStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    title: str
    description: str
    status: PlanStatus
    created_at: datetime
    updated_at: datetime


class PlanOut(BaseModel):
    include_in_context: bool
    steps: list[PlanStepOut]


class PlanSettingsIn(BaseModel):
    include_in_context: bool


class PlanOrderIn(BaseModel):
    step_ids: list[int] = Field(max_length=500)


EventType = Literal["visit", "consultation", "stage_start", "stage_end", "other"]


class EventIn(BaseModel):
    type: EventType
    title: str = Field(min_length=1, max_length=200)
    starts_at: datetime
    ends_at: datetime | None = None
    all_day: bool = False
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=5000)
    plan_step_id: int | None = None
    # Lekarz potwierdził zapis mimo kolizji z innym wydarzeniem (pole nie jest zapisywane).
    allow_overlap: bool = False


class EventOut(BaseModel):
    id: int
    type: EventType
    title: str
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    location: str
    description: str
    plan_step_id: int | None
    plan_step_title: str | None
    created_by_role: str
    editable: bool
    updated_at: datetime


class CreditStatusOut(BaseModel):
    started_at: datetime
    window_start: datetime
    window_end: datetime
    limit_pln: float
    topups_pln: float
    available_pln: float
    used_pln: float
    remaining_pln: float
    # Widok klienta: kredyty (1 kredyt = 1/credits_per_pln zł).
    limit_credits: int = 0
    topups_credits: int = 0
    available_credits: int = 0
    used_credits: int = 0
    remaining_credits: int = 0
    percent: float
    exhausted: bool


class TopUpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    amount_pln: float
    status: str
    reference: str
    note: str
    created_at: datetime
    confirmed_at: datetime | None


class TopUpIn(BaseModel):
    amount_pln: float = Field(gt=0, le=10000)


class PaymentDetailsOut(BaseModel):
    recipient: str
    bank_account: str
    amounts: list[float]
    credits_per_pln: int = 100
    online_enabled: bool = False
    online_methods: list[str] = []


class CheckoutOut(BaseModel):
    topup_id: int
    url: str


class CheckoutSyncIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=255)


class MyCreditsOut(BaseModel):
    status: CreditStatusOut
    topups: list[TopUpOut]
    payment: PaymentDetailsOut


class UserCreditsOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: str
    status: CreditStatusOut


class SubscriptionPatch(BaseModel):
    monthly_limit_pln: float | None = Field(default=None, ge=0, le=100000)
    started_at: datetime | None = None


class ManualTopUpIn(BaseModel):
    amount_pln: float = Field(gt=0, le=100000)
    note: str = Field(default="", max_length=300)


class SubscriptionPaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    net_pln: float
    vat_pln: float
    gross_pln: float
    method: str
    status: str
    reference: str
    note: str
    payment_method: str
    period_start: datetime | None
    period_end: datetime | None
    created_at: datetime
    confirmed_at: datetime | None


class SubscriptionPriceOut(BaseModel):
    net_pln: float
    vat_rate: float
    vat_pln: float
    gross_pln: float


class SubscriptionPeriodOut(BaseModel):
    """Miesiąc rozliczeniowy: dni od–do (włącznie) i termin wpłaty."""

    index: int
    start: date
    end: date
    due_date: date
    status: Literal["paid", "overdue", "due", "upcoming", "exempt"]


class SubscriptionStateOut(BaseModel):
    contract_date: date
    first_due_date: date | None = None  # ustawiony przez administratora (None = domyślny)
    exempt: bool = False
    active: bool
    paid_through: date | None
    current_period: SubscriptionPeriodOut | None
    next_unpaid: SubscriptionPeriodOut
    overdue_months: int = 0
    overdue_since: date | None = None
    overdue_pln: float = 0.0
    schedule: list[SubscriptionPeriodOut] = []


class MySubscriptionOut(SubscriptionStateOut):
    price: SubscriptionPriceOut
    payments: list[SubscriptionPaymentOut]
    payment: PaymentDetailsOut


class SubscriptionCheckoutOut(BaseModel):
    payment_id: int
    url: str


class SubscriptionAccountOut(SubscriptionStateOut):
    user_id: int
    email: str
    full_name: str
    is_active: bool
    note: str
    price: SubscriptionPriceOut
    custom_price: bool = False  # indywidualna kwota (inna niż SUBSCRIPTION_NET_PLN)
    default_net_pln: float
    total_paid_pln: float
    payments: list[SubscriptionPaymentOut]


class SubscriptionAccountPatch(BaseModel):
    contract_date: date | None = None
    first_due_date: date | None = None  # jawne null = przywróć termin domyślny
    exempt: bool | None = None
    note: str | None = Field(default=None, max_length=300)
    # Kwota netto lekarza; jawne null = przywróć domyślną. Minimum Stripe dla PLN to 2 zł.
    net_pln: float | None = Field(default=None, ge=2, le=100000)


class ManualSubscriptionIn(BaseModel):
    note: str = Field(default="", max_length=300)


class FeedbackNoteIn(BaseModel):
    title: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=5000)
    priority: int = Field(default=3, ge=1, le=5)


class FeedbackNotePatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=5000)
    priority: int | None = Field(default=None, ge=1, le=5)


class FeedbackNoteOut(BaseModel):
    id: int
    user_id: int
    author_name: str
    author_email: str
    title: str
    content: str
    priority: int
    created_at: datetime
    updated_at: datetime
    mine: bool


class FeedbackAuthorOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    count: int


class FeedbackAccessOut(BaseModel):
    enabled: bool


class FeedbackAccessIn(BaseModel):
    enabled: bool


class FeedbackUserAccessOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    enabled: bool
    count: int


class SuggestionSourceOut(BaseModel):
    index: int
    title: str
    snippet: str


class PlanSuggestionOut(BaseModel):
    kind: Literal["diagnostics", "therapy"]
    title: str
    description: str
    rationale: str
    sources: list[SuggestionSourceOut]
    grounded: bool


class GoldsetItemIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    question: str = Field(min_length=1, max_length=20000)
    reference_answer: str = Field(min_length=1, max_length=20000)


class GoldsetItemOut(GoldsetItemIn):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    updated_at: datetime


class GoldsetParseIn(BaseModel):
    text: str = Field(min_length=1, max_length=500000)


class GoldsetReplaceIn(BaseModel):
    items: list[GoldsetItemIn] = Field(max_length=500)


class GoldsetRunIn(BaseModel):
    item_ids: list[int] | None = None
    note: str = Field(default="", max_length=300)


class GoldsetRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    total: int
    done: int
    errors: int
    note: str
    settings: dict
    avg_score: float | None
    avg_similarity: float | None
    avg_latency_ms: int | None
    total_tokens: int
    started_at: datetime
    finished_at: datetime | None


class GoldsetResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int | None
    title: str
    question: str
    answer: str
    sources: list
    verdict: dict
    score: float
    similarity: float
    latency_ms: int
    tokens: int
    judge_tokens: int
    status: str
    error: str | None


class GoldsetRunDetailOut(BaseModel):
    run: GoldsetRunOut
    results: list[GoldsetResultOut]


class DoctorEventOut(EventOut):
    """Wydarzenie w zbiorczym kalendarzu lekarza – z pacjentem, którego dotyczy."""

    patient_id: int
    patient_name: str


class ExerciseAliasOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alias: str


class ExerciseAliasIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)


class ExerciseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    document_title: str = ""
    number: str
    name: str
    goal: str
    tools: str
    description: str
    page: int | None
    complete: bool
    verified: bool
    updated_at: datetime
    aliases: list[ExerciseAliasOut] = []


class ExerciseIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    number: str = Field(default="", max_length=20)
    goal: str = Field(default="", max_length=5000)
    tools: str = Field(default="", max_length=2000)
    description: str = Field(default="", max_length=10000)
    page: int | None = Field(default=None, ge=0, le=100000)
    verified: bool = True


class ExerciseCandidateOut(BaseModel):
    document_id: int
    title: str
    markers: int
    exercises: int


class ExtractionIn(BaseModel):
    document_ids: list[int] = Field(min_length=1, max_length=50)


class ExtractionStatusOut(BaseModel):
    status: Literal["running", "done", "failed", "cancelled"]
    document_ids: list[int]
    total_windows: int
    done_windows: int
    found: int
    tokens: int
    current: str
    error: str | None
    started_at: str
    finished_at: str | None


class ExerciseMatchIn(BaseModel):
    text: str = Field(min_length=1, max_length=50000)


class ExerciseMatchOut(BaseModel):
    name: str
    score: float
    alias: bool = False
    exercise: ExerciseOut | None


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    body: str = Field(min_length=1, max_length=30000)
    requires_patient: bool = True
    long_answer: bool = True
    position: int = Field(default=0, ge=0, le=1000)
    # Tylko administrator: szablon wspólny dla wszystkich lekarzy.
    shared: bool = False


class TemplateOut(BaseModel):
    id: int
    name: str
    description: str
    body: str
    requires_patient: bool
    long_answer: bool
    position: int
    shared: bool
    editable: bool
    updated_at: datetime


class TemplateCoverageIn(BaseModel):
    body: str = Field(min_length=1, max_length=30000)


class TemplateCoverageOut(BaseModel):
    name: str
    found: bool
    exercise_name: str = ""
    source: str = ""
