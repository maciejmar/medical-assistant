import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { BillingService, MySubscription, PERIOD_STATUS, SubscriptionPayment, SubscriptionPeriod, formatPln, monthsLabel } from '../../core/billing.service';
import { PaymentsTabsComponent } from './payments-tabs.component';

const STATUS_LABELS: Record<SubscriptionPayment['status'], { label: string; css: string }> = {
  pending: { label: 'Oczekuje na wpłatę', css: 'bg-amber-100 text-amber-800' },
  confirmed: { label: 'Opłacone', css: 'bg-emerald-100 text-emerald-800' },
  rejected: { label: 'Odrzucone', css: 'bg-red-100 text-red-700' },
  cancelled: { label: 'Anulowane', css: 'bg-slate-100 text-slate-600' },
};

const METHOD_LABELS: Record<SubscriptionPayment['method'], string> = {
  online: 'online',
  transfer: 'przelew',
  manual: 'przyznane przez administratora',
};

/** Abonament miesięczny (netto + VAT) – płatność raz w miesiącu, niezależna od kredytów LLM. */
@Component({
  selector: 'app-subscription',
  standalone: true,
  imports: [DatePipe, PaymentsTabsComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-4xl space-y-6">
      <app-payments-tabs />
      <div>
        <h1 class="text-2xl font-bold">Abonament</h1>
        <p class="text-sm text-slate-500">Miesięczna opłata za korzystanie z aplikacji (osobno od kredytów asystenta).</p>
      </div>

      @if (data(); as d) {
        <section class="card space-y-4">
          <div class="flex flex-wrap items-center gap-3">
            <span class="badge" [class]="badge(d).css">{{ badge(d).label }}</span>
            <span class="text-sm text-slate-600">Umowa od <strong>{{ d.contract_date | date: 'dd.MM.yyyy' }}</strong></span>
            @if (d.paid_through) {
              <span class="text-sm text-slate-600">· opłacony do <strong>{{ d.paid_through | date: 'dd.MM.yyyy' }}</strong></span>
            }
          </div>
          <div class="grid gap-3 sm:grid-cols-2">
            <div class="rounded-xl border border-slate-200 p-3">
              <p class="label">Bieżący miesiąc rozliczeniowy</p>
              @if (d.current_period; as c) {
                <p class="font-semibold">{{ c.start | date: 'dd.MM.yyyy' }} – {{ c.end | date: 'dd.MM.yyyy' }}</p>
                <p class="text-sm text-slate-600">
                  Termin wpłaty: <strong>{{ c.due_date | date: 'dd.MM.yyyy' }}</strong>
                  <span class="badge ml-1" [class]="period(c).css">{{ period(c).label }}</span>
                </p>
              } @else {
                <p class="text-sm text-slate-600">Rozliczenia zaczynają się {{ d.contract_date | date: 'dd.MM.yyyy' }}.</p>
              }
            </div>
            @if (!d.exempt) {
              <div class="rounded-xl border border-slate-200 p-3">
                <p class="label">Najbliższa wpłata pokryje</p>
                <p class="font-semibold">{{ d.next_unpaid.start | date: 'dd.MM.yyyy' }} – {{ d.next_unpaid.end | date: 'dd.MM.yyyy' }}</p>
                <p class="text-sm text-slate-600">Termin: <strong>{{ d.next_unpaid.due_date | date: 'dd.MM.yyyy' }}</strong></p>
              </div>
            }
          </div>
          @if (d.overdue_months > 0) {
            <p class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">
              Zaległość: <strong>{{ monthsLabel(d.overdue_months) }}</strong> ({{ pln(d.overdue_pln) }}) – od {{ d.overdue_since | date: 'dd.MM.yyyy' }}.
              Każda wpłata pokrywa najstarszy nieopłacony miesiąc.
            </p>
          }
          <dl class="grid gap-3 text-sm sm:grid-cols-3">
            <div><dt class="label">Netto / miesiąc</dt><dd class="font-semibold">{{ pln(d.price.net_pln) }}</dd></div>
            <div><dt class="label">VAT {{ vatPercent(d) }}</dt><dd class="font-semibold">{{ pln(d.price.vat_pln) }}</dd></div>
            <div><dt class="label">Do zapłaty (brutto)</dt><dd class="text-lg font-bold">{{ pln(d.price.gross_pln) }}</dd></div>
          </dl>
          <p class="text-xs text-slate-500">
            Miesiąc rozliczeniowy liczony jest od dnia podpisania umowy ({{ d.contract_date | date: 'd' }}. dnia miesiąca),
            a termin wpłaty mija dzień po jego zakończeniu. Każda opłata pokrywa kolejny nieopłacony miesiąc – możesz zapłacić wcześniej.
          </p>
        </section>

        <section class="card space-y-4">
          <h2 class="font-semibold">Opłać abonament za miesiąc</h2>
          @if (notice(); as n) {
            <p class="rounded-lg px-3 py-2 text-sm" [class]="n.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-100 text-slate-700'" role="status">{{ n.text }}</p>
          }
          <div class="flex flex-wrap gap-3">
            @if (d.payment.online_enabled) {
              <button type="button" class="btn-primary" [disabled]="busy()" (click)="payOnline()">Zapłać online {{ pln(d.price.gross_pln) }}</button>
            }
            <button type="button" class="btn-secondary" [disabled]="busy()" (click)="orderTransfer()">Przelew tradycyjny</button>
          </div>
          @if (d.payment.online_enabled) {
            <p class="text-xs text-slate-500">
              Płatność online: {{ methodsLabel(d.payment.online_methods) }} – abonament przedłużany od razu po opłaceniu.
              Przelew tradycyjny – po zaksięgowaniu wpłaty (zwykle 1 dzień roboczy).
            </p>
          }
          @if (error(); as e) {
            <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">{{ e }}</p>
          }
          @if (ordered(); as t) {
            <div class="rounded-xl border border-brand-200 bg-brand-50/60 p-4 text-sm" role="status">
              <p class="mb-2 font-semibold text-brand-800">Zamówienie przyjęte – wykonaj przelew:</p>
              <dl class="grid gap-x-4 gap-y-1 sm:grid-cols-[9rem_1fr]">
                <dt class="text-slate-500">Odbiorca</dt><dd class="font-medium">{{ d.payment.recipient }}</dd>
                <dt class="text-slate-500">Numer konta</dt>
                <dd class="font-mono font-medium">{{ d.payment.bank_account || 'numer konta przekaże administrator' }}</dd>
                <dt class="text-slate-500">Kwota</dt>
                <dd class="font-medium">{{ pln(t.gross_pln) }} ({{ pln(t.net_pln) }} netto + {{ pln(t.vat_pln) }} VAT)</dd>
                <dt class="text-slate-500">Tytuł przelewu</dt>
                <dd class="flex items-center gap-2 font-mono font-medium">{{ t.reference }}
                  <button type="button" class="rounded px-1.5 py-0.5 font-sans text-xs text-brand-700 hover:bg-brand-100" (click)="copy(t.reference)">{{ copied() ? 'Skopiowano' : 'Kopiuj' }}</button>
                </dd>
              </dl>
            </div>
          }
        </section>

        <section class="card">
          <h2 class="mb-3 font-semibold">Miesiące rozliczeniowe</h2>
          <div class="overflow-x-auto">
            <table class="w-full min-w-[30rem] text-sm">
              <thead>
                <tr class="text-left text-xs uppercase text-slate-500">
                  <th class="pb-2">Miesiąc</th><th class="pb-2">Okres</th><th class="pb-2">Termin wpłaty</th><th class="pb-2">Status</th>
                </tr>
              </thead>
              <tbody>
                @for (p of d.schedule; track p.index) {
                  <tr class="border-t border-slate-100">
                    <td class="py-1.5 pr-3 text-slate-500">{{ p.index + 1 }}.</td>
                    <td class="py-1.5 pr-3">{{ p.start | date: 'dd.MM.yyyy' }} – {{ p.end | date: 'dd.MM.yyyy' }}</td>
                    <td class="py-1.5 pr-3">{{ p.due_date | date: 'dd.MM.yyyy' }}</td>
                    <td class="py-1.5"><span class="badge" [class]="period(p).css">{{ period(p).label }}</span></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>

        @if (d.payments.length > 0) {
          <section class="card">
            <h2 class="mb-3 font-semibold">Historia opłat</h2>
            <ul class="divide-y divide-slate-100 text-sm">
              @for (p of d.payments; track p.id) {
                <li class="flex flex-wrap items-center gap-3 py-2">
                  <span class="w-24 font-semibold tabular-nums">{{ pln(p.gross_pln) }}</span>
                  <span class="badge" [class]="label(p).css">{{ label(p).label }}</span>
                  <span class="text-xs text-slate-500">{{ method(p) }}</span>
                  @if (p.period_start && p.period_end) {
                    <span class="text-xs text-slate-600">{{ p.period_start.slice(0, 10) | date: 'dd.MM.yyyy' }} – {{ p.period_end.slice(0, 10) | date: 'dd.MM.yyyy' }}</span>
                  }
                  <span class="font-mono text-xs text-slate-500">{{ p.reference }}</span>
                  <span class="ml-auto text-xs text-slate-500">{{ p.created_at | date: 'dd.MM.yyyy HH:mm' }}</span>
                  @if (p.status === 'pending' && p.method === 'transfer') {
                    <button type="button" class="text-xs font-medium text-slate-500 hover:text-red-600" (click)="cancel(p)">Anuluj</button>
                  }
                </li>
              }
            </ul>
          </section>
        }
      } @else {
        <p class="text-sm text-slate-500">Wczytywanie…</p>
      }
    </div>
  `,
})
export class SubscriptionComponent implements OnInit {
  private readonly api = inject(BillingService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);

  protected readonly data = signal<MySubscription | null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly ordered = signal<SubscriptionPayment | null>(null);
  protected readonly copied = signal(false);
  protected readonly notice = signal<{ ok: boolean; text: string } | null>(null);

  ngOnInit(): void {
    this.load();
    const params = this.route.snapshot.queryParamMap;
    const result = params.get('payment');
    if (result === 'success' && params.get('session_id')) {
      this.notice.set({ ok: true, text: 'Sprawdzamy płatność…' });
      this.api.syncSubscriptionCheckout(params.get('session_id')!).subscribe({
        next: (p) => {
          this.notice.set(
            p.status === 'confirmed'
              ? { ok: true, text: 'Płatność przyjęta – abonament przedłużony o miesiąc.' }
              : { ok: false, text: 'Płatność jest jeszcze przetwarzana – abonament zostanie przedłużony po jej zaksięgowaniu.' },
          );
          this.load();
        },
        error: () => this.notice.set({ ok: false, text: 'Nie udało się sprawdzić płatności – odśwież stronę za chwilę.' }),
      });
    } else if (result === 'cancelled') {
      this.notice.set({ ok: false, text: 'Płatność anulowana – nic nie zostało pobrane.' });
    }
    if (result) {
      void this.router.navigate([], { relativeTo: this.route, queryParams: {}, replaceUrl: true });
    }
  }

  protected pln(value: number): string {
    return formatPln(value);
  }

  protected badge(d: MySubscription): { label: string; css: string } {
    if (d.exempt) {
      return { label: 'Zwolniony z opłat', css: 'bg-slate-100 text-slate-700' };
    }
    if (d.overdue_months > 0) {
      return { label: 'Zaległość', css: 'bg-red-100 text-red-700' };
    }
    if (d.active) {
      return { label: 'Opłacony', css: 'bg-emerald-100 text-emerald-800' };
    }
    return d.current_period ? { label: 'Do zapłaty', css: 'bg-amber-100 text-amber-800' } : { label: 'Przed rozpoczęciem', css: 'bg-slate-100 text-slate-600' };
  }

  protected period(p: SubscriptionPeriod): { label: string; css: string } {
    return PERIOD_STATUS[p.status];
  }

  protected monthsLabel(n: number): string {
    return monthsLabel(n);
  }

  protected vatPercent(d: MySubscription): string {
    return `${Math.round(d.price.vat_rate * 100)}%`;
  }

  protected methodsLabel(methods: string[]): string {
    const names: Record<string, string> = { blik: 'BLIK', card: 'karta', p24: 'Przelewy24' };
    return methods.map((m) => names[m] ?? m).join(', ');
  }

  protected label(p: SubscriptionPayment) {
    return STATUS_LABELS[p.status] ?? STATUS_LABELS.pending;
  }

  protected method(p: SubscriptionPayment): string {
    return METHOD_LABELS[p.method] ?? p.method;
  }

  protected payOnline(): void {
    this.busy.set(true);
    this.error.set(null);
    this.api.subscriptionCheckout().subscribe({
      next: ({ url }) => this.redirect(url),
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(this.detail(err, 'Nie udało się rozpocząć płatności.'));
      },
    });
  }

  /** Przejście na stronę płatności operatora (wydzielone – podmieniane w testach). */
  protected redirect(url: string): void {
    window.location.assign(url);
  }

  protected orderTransfer(): void {
    this.busy.set(true);
    this.error.set(null);
    this.api.orderSubscriptionTransfer().subscribe({
      next: (p) => {
        this.busy.set(false);
        this.ordered.set(p);
        this.copied.set(false);
        this.load();
      },
      error: (err: unknown) => {
        this.busy.set(false);
        this.error.set(this.detail(err, 'Nie udało się złożyć zamówienia.'));
      },
    });
  }

  protected cancel(p: SubscriptionPayment): void {
    if (!confirm(`Anulować opłatę abonamentu ${p.reference}?`)) {
      return;
    }
    this.api.cancelSubscriptionPayment(p.id).subscribe({
      next: () => {
        if (this.ordered()?.id === p.id) {
          this.ordered.set(null);
        }
        this.load();
      },
    });
  }

  protected copy(text: string): void {
    void navigator.clipboard?.writeText(text).then(() => this.copied.set(true));
  }

  private detail(err: unknown, fallback: string): string {
    return err instanceof HttpErrorResponse && typeof err.error?.detail === 'string' ? err.error.detail : fallback;
  }

  private load(): void {
    this.api.subscription().subscribe({
      next: (d) => this.data.set(d),
      error: () => this.error.set('Nie udało się wczytać abonamentu.'),
    });
  }
}
