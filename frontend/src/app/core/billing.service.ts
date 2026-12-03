import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';

export interface CreditStatus {
  started_at: string;
  window_start: string;
  window_end: string;
  limit_pln: number;
  topups_pln: number;
  available_pln: number;
  used_pln: number;
  remaining_pln: number;
  /** Widok klienta – kredyty (1 kredyt = 0,01 zł). */
  limit_credits: number;
  topups_credits: number;
  available_credits: number;
  used_credits: number;
  remaining_credits: number;
  percent: number;
  exhausted: boolean;
}

export interface TopUp {
  id: number;
  user_id: number;
  amount_pln: number;
  status: 'pending' | 'confirmed' | 'rejected' | 'cancelled';
  reference: string;
  note: string;
  created_at: string;
  confirmed_at: string | null;
}

export interface PaymentDetails {
  recipient: string;
  bank_account: string;
  amounts: number[];
  /** Ile kredytów za 1 zł (domyślnie 100: 1 kredyt = 0,01 zł). */
  credits_per_pln: number;
  online_enabled: boolean;
  online_methods: string[];
}

export interface MyCredits {
  status: CreditStatus;
  topups: TopUp[];
  payment: PaymentDetails;
}

export interface SubscriptionPayment {
  id: number;
  user_id: number;
  net_pln: number;
  vat_pln: number;
  gross_pln: number;
  method: 'online' | 'transfer' | 'manual';
  status: 'pending' | 'confirmed' | 'rejected' | 'cancelled';
  reference: string;
  note: string;
  payment_method: string;
  period_start: string | null;
  period_end: string | null;
  created_at: string;
  confirmed_at: string | null;
}

/** Miesiąc rozliczeniowy: dni od–do (włącznie, RRRR-MM-DD) i termin wpłaty. */
export interface SubscriptionPeriod {
  index: number;
  start: string;
  end: string;
  due_date: string;
  status: 'paid' | 'overdue' | 'due' | 'upcoming' | 'exempt';
}

/** Stan abonamentu liczony od daty podpisania umowy. */
export interface SubscriptionState {
  contract_date: string;
  /** Termin pierwszej wpłaty ustawiony przez administratora (null = domyślny: dzień po końcu miesiąca). */
  first_due_date: string | null;
  exempt: boolean;
  active: boolean;
  paid_through: string | null;
  current_period: SubscriptionPeriod | null;
  next_unpaid: SubscriptionPeriod;
  /** Nieopłacone miesiące, których termin wpłaty już minął. */
  overdue_months: number;
  overdue_since: string | null;
  overdue_pln: number;
  /** Od najnowszego (z kolejnym miesiącem). */
  schedule: SubscriptionPeriod[];
}

export interface SubscriptionPrice {
  net_pln: number;
  vat_rate: number;
  vat_pln: number;
  gross_pln: number;
}

export interface MySubscription extends SubscriptionState {
  price: SubscriptionPrice;
  payments: SubscriptionPayment[];
  payment: PaymentDetails;
}

/** Abonament lekarza w panelu admina: harmonogram, zaległość i historia wpłat. */
export interface SubscriptionAccount extends SubscriptionState {
  user_id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  note: string;
  /** Miesięczna kwota lekarza (indywidualna albo domyślna). */
  price: SubscriptionPrice;
  /** true = administrator ustawił indywidualną kwotę netto. */
  custom_price: boolean;
  default_net_pln: number;
  total_paid_pln: number;
  payments: SubscriptionPayment[];
}

export const PERIOD_STATUS: Record<SubscriptionPeriod['status'], { label: string; css: string }> = {
  paid: { label: 'Opłacony', css: 'bg-emerald-100 text-emerald-800' },
  overdue: { label: 'Zaległy', css: 'bg-red-100 text-red-700' },
  due: { label: 'Do zapłaty', css: 'bg-amber-100 text-amber-800' },
  upcoming: { label: 'Nadchodzący', css: 'bg-slate-100 text-slate-600' },
  exempt: { label: 'Zwolniony', css: 'bg-slate-100 text-slate-600' },
};

export interface UserCredits {
  user_id: number;
  email: string;
  full_name: string;
  role: string;
  status: CreditStatus;
}

const PLN = new Intl.NumberFormat('pl-PL', { style: 'currency', currency: 'PLN', minimumFractionDigits: 2 });

export function formatPln(value: number): string {
  return PLN.format(value);
}

/** „1 miesiąc”, „3 miesiące”, „5 miesięcy”. */
export function monthsLabel(n: number): string {
  const last = n % 10;
  const lastTwo = n % 100;
  const word = n === 1 ? 'miesiąc' : last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14) ? 'miesiące' : 'miesięcy';
  return `${n} ${word}`;
}

/** Odmiana: 1 kredyt, 2–4 kredyty (bez 12–14), pozostałe – kredytów. */
export function creditsWord(value: number): string {
  const n = Math.abs(Math.round(value));
  if (n === 1) {
    return 'kredyt';
  }
  const last = n % 10;
  const lastTwo = n % 100;
  return last >= 2 && last <= 4 && (lastTwo < 12 || lastTwo > 14) ? 'kredyty' : 'kredytów';
}

/** „1 250 kredytów” – klient widzi kredyty, nie złotówki. */
export function formatCredits(value: number, withWord = true): string {
  // Separator tysięcy (twarda spacja) także dla 4 cyfr: „2 000 / 5 500”, nie „2000 / 5500”.
  const grouped = String(Math.round(value)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  return withWord ? `${grouped} ${creditsWord(value)}` : grouped;
}

/** Ile kredytów za kwotę doładowania w złotówkach. */
export function creditsForPln(amountPln: number, creditsPerPln = 100): number {
  return Math.round(amountPln * creditsPerPln);
}

/** Poziom wskaźnika: ok < 75% ≤ warn < 100% ≤ exhausted. */
export function creditLevel(status: CreditStatus): 'ok' | 'warn' | 'exhausted' {
  if (status.exhausted) {
    return 'exhausted';
  }
  return status.percent >= 75 ? 'warn' : 'ok';
}

export const EXHAUSTED_MESSAGE = 'Wykorzystano limit kredytów – przechodzimy na tańsze modele.';

@Injectable({ providedIn: 'root' })
export class BillingService {
  private readonly http = inject(HttpClient);

  /** Ostatnio pobrany stan kredytów zalogowanego użytkownika (wskaźnik w nawigacji, czat). */
  readonly mine = signal<MyCredits | null>(null);

  refresh(): void {
    this.http.get<MyCredits>('/api/billing/me').subscribe({
      next: (data) => this.mine.set(data),
      error: () => undefined,
    });
  }

  me(): Observable<MyCredits> {
    return this.http.get<MyCredits>('/api/billing/me').pipe(tap((data) => this.mine.set(data)));
  }

  orderTopUp(amount: number): Observable<TopUp> {
    return this.http.post<TopUp>('/api/billing/topups', { amount_pln: amount });
  }

  /** Płatność online (Stripe Checkout) – zwraca adres strony płatności operatora. */
  startCheckout(amount: number): Observable<{ topup_id: number; url: string }> {
    return this.http.post<{ topup_id: number; url: string }>('/api/billing/checkout', { amount_pln: amount });
  }

  /** Po powrocie od operatora – odczyt stanu płatności (gdyby powiadomienie operatora się spóźniało). */
  syncCheckout(sessionId: string): Observable<TopUp> {
    return this.http.post<TopUp>('/api/billing/checkout/sync', { session_id: sessionId });
  }

  cancelTopUp(id: number): Observable<void> {
    return this.http.delete<void>(`/api/billing/topups/${id}`);
  }

  // --- abonament miesięczny (osobno od kredytów) ---

  subscription(): Observable<MySubscription> {
    return this.http.get<MySubscription>('/api/billing/subscription');
  }

  subscriptionCheckout(): Observable<{ payment_id: number; url: string }> {
    return this.http.post<{ payment_id: number; url: string }>('/api/billing/subscription/checkout', {});
  }

  syncSubscriptionCheckout(sessionId: string): Observable<SubscriptionPayment> {
    return this.http.post<SubscriptionPayment>('/api/billing/subscription/checkout/sync', { session_id: sessionId });
  }

  orderSubscriptionTransfer(): Observable<SubscriptionPayment> {
    return this.http.post<SubscriptionPayment>('/api/billing/subscription/transfer', {});
  }

  cancelSubscriptionPayment(id: number): Observable<void> {
    return this.http.delete<void>(`/api/billing/subscription/payments/${id}`);
  }

  // --- administrator ---

  subscriptionPayments(status: string | null = 'pending'): Observable<SubscriptionPayment[]> {
    return this.http.get<SubscriptionPayment[]>('/api/admin/billing/subscriptions', { params: { status_filter: status ?? '' } });
  }

  subscriptionAccounts(): Observable<SubscriptionAccount[]> {
    return this.http.get<SubscriptionAccount[]>('/api/admin/billing/subscriptions/accounts');
  }

  updateSubscriptionAccount(
    userId: number,
    patch: { contract_date?: string; first_due_date?: string | null; exempt?: boolean; note?: string; net_pln?: number | null },
  ): Observable<SubscriptionAccount> {
    return this.http.patch<SubscriptionAccount>(`/api/admin/billing/subscriptions/accounts/${userId}`, patch);
  }

  confirmSubscriptionPayment(id: number): Observable<SubscriptionPayment> {
    return this.http.post<SubscriptionPayment>(`/api/admin/billing/subscriptions/${id}/confirm`, {});
  }

  rejectSubscriptionPayment(id: number): Observable<SubscriptionPayment> {
    return this.http.post<SubscriptionPayment>(`/api/admin/billing/subscriptions/${id}/reject`, {});
  }

  manualSubscription(userId: number, note: string): Observable<SubscriptionPayment> {
    return this.http.post<SubscriptionPayment>(`/api/admin/billing/users/${userId}/subscription`, { note });
  }

  usersCredits(): Observable<UserCredits[]> {
    return this.http.get<UserCredits[]>('/api/admin/billing/users');
  }

  updateSubscription(userId: number, patch: { monthly_limit_pln?: number; started_at?: string }): Observable<CreditStatus> {
    return this.http.patch<CreditStatus>(`/api/admin/billing/users/${userId}`, patch);
  }

  topUps(status: string | null = 'pending'): Observable<TopUp[]> {
    const params: Record<string, string> = status ? { status_filter: status } : { status_filter: '' };
    return this.http.get<TopUp[]>('/api/admin/billing/topups', { params });
  }

  confirmTopUp(id: number): Observable<TopUp> {
    return this.http.post<TopUp>(`/api/admin/billing/topups/${id}/confirm`, {});
  }

  rejectTopUp(id: number): Observable<TopUp> {
    return this.http.post<TopUp>(`/api/admin/billing/topups/${id}/reject`, {});
  }

  manualTopUp(userId: number, amount: number, note: string): Observable<TopUp> {
    return this.http.post<TopUp>(`/api/admin/billing/users/${userId}/topups`, { amount_pln: amount, note });
  }
}
