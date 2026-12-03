import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { Observable } from 'rxjs';
import { BillingService, PERIOD_STATUS, SubscriptionAccount, SubscriptionPayment, SubscriptionPeriod, formatPln, monthsLabel } from '../../core/billing.service';

const STATUS_LABELS: Record<SubscriptionPayment['status'], { label: string; css: string }> = {
  pending: { label: 'Oczekuje', css: 'bg-amber-100 text-amber-800' },
  confirmed: { label: 'Opłacone', css: 'bg-emerald-100 text-emerald-800' },
  rejected: { label: 'Odrzucone', css: 'bg-red-100 text-red-700' },
  cancelled: { label: 'Anulowane', css: 'bg-slate-100 text-slate-600' },
};

const METHOD_LABELS: Record<SubscriptionPayment['method'], string> = {
  online: 'online',
  transfer: 'przelew',
  manual: 'ręcznie (admin)',
};

/**
 * Abonamenty lekarzy: przelewy do potwierdzenia, lista lekarzy ze stanem (opłacony do, zaległość,
 * suma wpłat), początkiem naliczania, indywidualną kwotą abonamentu i zwolnieniem z opłat
 * oraz historią wpłat każdego lekarza.
 */
@Component({
  selector: 'app-subscriptions-admin',
  standalone: true,
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (pending().length > 0) {
      <section class="card mt-6 border-amber-300" aria-labelledby="subs-pending-heading">
        <h2 id="subs-pending-heading" class="mb-3 font-semibold">Przelewy abonamentowe do potwierdzenia ({{ pending().length }})</h2>
        <p class="mb-3 text-xs text-slate-500">Potwierdzenie pokrywa najstarszy nieopłacony miesiąc lekarza.</p>
        <ul class="divide-y divide-slate-100 text-sm">
          @for (p of pending(); track p.id) {
            <li class="flex flex-wrap items-center gap-3 py-2">
              <span class="w-24 font-semibold tabular-nums">{{ pln(p.gross_pln) }}</span>
              <span class="min-w-0 flex-1">{{ userName(p.user_id) }}</span>
              <span class="font-mono text-xs text-slate-600">{{ p.reference }}</span>
              <span class="text-xs text-slate-500">{{ p.created_at | date: 'dd.MM.yyyy HH:mm' }}</span>
              <button type="button" class="btn-primary !px-3 !py-1 !text-xs" [disabled]="busy()" (click)="decide(p, true)">Wpłata zaksięgowana</button>
              <button type="button" class="btn-secondary !px-3 !py-1 !text-xs" [disabled]="busy()" (click)="decide(p, false)">Odrzuć</button>
            </li>
          }
        </ul>
      </section>
    }

    <section class="card mt-6" aria-labelledby="subs-heading">
      <div class="mb-3 flex flex-wrap items-end gap-4">
        <div class="min-w-0 flex-1">
          <h2 id="subs-heading" class="font-semibold">Abonamenty lekarzy</h2>
          <p class="text-xs text-slate-500">
            Miesiąc rozliczeniowy liczony od daty umowy; termin wpłaty – dzień po końcu miesiąca (umowa 31. dnia → zawsze 1. dnia)
            albo co miesiąc od ustawionego terminu pierwszej wpłaty. Zaległość = nieopłacone miesiące po terminie.
          </p>
        </div>
        <dl class="flex gap-5 text-sm">
          <div><dt class="label">Lekarzy</dt><dd class="font-semibold">{{ accounts().length }}</dd></div>
          <div><dt class="label">Z zaległością</dt><dd class="font-semibold" [class.text-red-600]="overdueCount() > 0">{{ overdueCount() }}</dd></div>
          <div><dt class="label">Suma zaległości</dt><dd class="font-semibold" [class.text-red-600]="overdueTotal() > 0">{{ pln(overdueTotal()) }}</dd></div>
        </dl>
        <label class="flex items-center gap-2 text-sm">
          <input type="checkbox" [checked]="onlyOverdue()" (change)="onlyOverdue.set($any($event.target).checked)" />
          Tylko z zaległością
        </label>
      </div>
      @if (error(); as e) {
        <p class="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">{{ e }}</p>
      }
      <div class="overflow-x-auto">
        <table class="w-full min-w-[72rem] text-sm">
          <thead>
            <tr class="text-left text-xs uppercase text-slate-500">
              <th class="pb-2">Lekarz</th>
              <th class="pb-2">Stan</th>
              <th class="pb-2">Kwota / mies.</th>
              <th class="pb-2">Umowa / termin 1. wpłaty</th>
              <th class="pb-2">Bieżący miesiąc</th>
              <th class="pb-2">Opłacony do</th>
              <th class="pb-2">Zaległość</th>
              <th class="pb-2">Wpłacono</th>
              <th class="pb-2">Zwolniony</th>
              <th class="pb-2 text-right">Akcje</th>
            </tr>
          </thead>
          <tbody>
            @for (a of visible(); track a.user_id) {
              <tr class="border-t border-slate-100 align-middle">
                <td class="py-2 pr-3">
                  <span class="block font-medium">{{ a.full_name }}</span>
                  <span class="block text-xs text-slate-500">{{ a.email }}{{ a.is_active ? '' : ' · zablokowany' }}</span>
                </td>
                <td class="py-2 pr-3"><span class="badge" [class]="state(a).css">{{ state(a).label }}</span></td>
                <td class="py-2 pr-3">
                  <label class="flex items-center gap-1 text-[11px] text-slate-500">
                    <input
                      type="number"
                      min="2"
                      step="0.01"
                      class="field !w-24 !py-1 !text-xs tabular-nums"
                      [class.!border-brand-500]="a.custom_price"
                      [value]="a.price.net_pln"
                      [disabled]="busy()"
                      (change)="savePrice(a, $any($event.target).value)"
                      (keydown.enter)="$any($event.target).blur()"
                      [attr.aria-label]="'Kwota abonamentu netto ' + a.email"
                    />
                    zł netto
                  </label>
                  <span class="block text-[11px] text-slate-500">{{ pln(a.price.gross_pln) }} brutto</span>
                  @if (a.custom_price) {
                    <button type="button" class="text-[11px] text-brand-700 hover:underline" [disabled]="busy()" (click)="savePrice(a, '')">
                      przywróć domyślną ({{ pln(a.default_net_pln) }})
                    </button>
                  } @else {
                    <span class="block text-[11px] text-slate-400">domyślna</span>
                  }
                </td>
                <td class="py-2 pr-3">
                  <label class="flex items-center gap-1 text-[11px] text-slate-500">umowa
                    <input type="date" class="field !w-36 !py-1 !text-xs" [value]="a.contract_date" [disabled]="busy()" (change)="saveContract(a, $any($event.target).value)" [attr.aria-label]="'Data umowy ' + a.email" />
                  </label>
                  <label class="mt-1 flex items-center gap-1 text-[11px] text-slate-500">1. wpłata
                    <input type="date" class="field !w-36 !py-1 !text-xs" [value]="a.first_due_date ?? ''" [disabled]="busy()" (change)="saveFirstDue(a, $any($event.target).value)" [attr.aria-label]="'Termin pierwszej wpłaty ' + a.email" />
                  </label>
                  @if (a.first_due_date) {
                    <button type="button" class="text-[11px] text-brand-700 hover:underline" [disabled]="busy()" (click)="saveFirstDue(a, '')">przywróć domyślny</button>
                  } @else {
                    <span class="block text-[11px] text-slate-400">domyślnie: dzień po końcu miesiąca</span>
                  }
                </td>
                <td class="py-2 pr-3 text-xs">
                  @if (a.current_period; as c) {
                    <span class="block">{{ c.start | date: 'dd.MM' }} – {{ c.end | date: 'dd.MM.yyyy' }}</span>
                    <span class="block text-slate-500">termin {{ c.due_date | date: 'dd.MM.yyyy' }}</span>
                    <span class="badge mt-0.5" [class]="period(c).css">{{ period(c).label }}</span>
                  } @else {
                    <span class="text-slate-400">od {{ a.contract_date | date: 'dd.MM.yyyy' }}</span>
                  }
                </td>
                <td class="py-2 pr-3 text-xs">{{ a.paid_through ? (a.paid_through | date: 'dd.MM.yyyy') : '—' }}</td>
                <td class="py-2 pr-3 text-xs">
                  @if (a.overdue_months > 0) {
                    <span class="block font-semibold text-red-600">{{ pln(a.overdue_pln) }}</span>
                    <span class="block text-slate-500">{{ months(a.overdue_months) }} · od {{ a.overdue_since | date: 'dd.MM.yyyy' }}</span>
                  } @else {
                    <span class="text-slate-400">brak</span>
                  }
                </td>
                <td class="py-2 pr-3 tabular-nums">{{ pln(a.total_paid_pln) }}</td>
                <td class="py-2 pr-3">
                  <input type="checkbox" [checked]="a.exempt" [disabled]="busy()" (change)="toggleExempt(a, $any($event.target).checked)" [attr.aria-label]="'Zwolniony z opłat ' + a.email" />
                </td>
                <td class="py-2 text-right whitespace-nowrap">
                  <button type="button" class="btn-secondary !px-2 !py-1 !text-xs" [attr.aria-expanded]="expanded() === a.user_id" (click)="toggle(a)">
                    Historia ({{ a.payments.length }})
                  </button>
                  <button type="button" class="btn-secondary ml-1 !px-2 !py-1 !text-xs" [disabled]="busy()" (click)="grantMonth(a)">+1 mies.</button>
                </td>
              </tr>
              @if (expanded() === a.user_id) {
                <tr class="bg-slate-50/70">
                  <td colspan="10" class="px-3 py-3">
                    <p class="mb-1 text-xs font-semibold uppercase text-slate-500">Miesiące rozliczeniowe</p>
                    <ul class="mb-3 flex flex-wrap gap-2 text-xs">
                      @for (p of a.schedule; track p.index) {
                        <li class="rounded-lg border border-slate-200 bg-white px-2 py-1">
                          {{ p.start | date: 'dd.MM.yy' }} – {{ p.end | date: 'dd.MM.yy' }} · termin {{ p.due_date | date: 'dd.MM.yy' }}
                          <span class="badge ml-1" [class]="period(p).css">{{ period(p).label }}</span>
                        </li>
                      }
                    </ul>
                    <p class="mb-1 text-xs font-semibold uppercase text-slate-500">Historia wpłat</p>
                    @if (a.payments.length === 0) {
                      <p class="text-xs text-slate-500">Brak wpłat.</p>
                    } @else {
                      <table class="w-full text-xs">
                        <thead>
                          <tr class="text-left uppercase text-slate-500">
                            <th class="pb-1">Data</th><th class="pb-1">Kwota brutto</th><th class="pb-1">Forma</th>
                            <th class="pb-1">Status</th><th class="pb-1">Okres</th><th class="pb-1">Tytuł</th>
                          </tr>
                        </thead>
                        <tbody>
                          @for (p of a.payments; track p.id) {
                            <tr class="border-t border-slate-200">
                              <td class="py-1 pr-3">{{ p.created_at | date: 'dd.MM.yyyy HH:mm' }}</td>
                              <td class="py-1 pr-3 tabular-nums">{{ pln(p.gross_pln) }}</td>
                              <td class="py-1 pr-3">{{ method(p) }}{{ p.payment_method ? ' (' + p.payment_method + ')' : '' }}</td>
                              <td class="py-1 pr-3"><span class="badge" [class]="label(p).css">{{ label(p).label }}</span></td>
                              <td class="py-1 pr-3">
                                @if (p.period_start && p.period_end) {
                                  {{ p.period_start.slice(0, 10) | date: 'dd.MM.yyyy' }} – {{ p.period_end.slice(0, 10) | date: 'dd.MM.yyyy' }}
                                } @else { — }
                              </td>
                              <td class="py-1 font-mono text-slate-600">{{ p.reference }}</td>
                            </tr>
                          }
                        </tbody>
                      </table>
                    }
                  </td>
                </tr>
              }
            } @empty {
              <tr><td colspan="10" class="py-3 text-sm text-slate-500">{{ onlyOverdue() ? 'Nikt nie ma zaległości.' : 'Brak kont lekarzy.' }}</td></tr>
            }
          </tbody>
        </table>
      </div>
    </section>
  `,
})
export class SubscriptionsAdminComponent implements OnInit {
  private readonly api = inject(BillingService);

  protected readonly accounts = signal<SubscriptionAccount[]>([]);
  protected readonly pending = signal<SubscriptionPayment[]>([]);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly expanded = signal<number | null>(null);
  protected readonly onlyOverdue = signal(false);

  protected readonly visible = computed(() => (this.onlyOverdue() ? this.accounts().filter((a) => a.overdue_months > 0) : this.accounts()));
  protected readonly overdueCount = computed(() => this.accounts().filter((a) => a.overdue_months > 0).length);
  protected readonly overdueTotal = computed(() => this.accounts().reduce((sum, a) => sum + a.overdue_pln, 0));
  private readonly names = computed(() => new Map(this.accounts().map((a) => [a.user_id, `${a.full_name} (${a.email})`])));

  ngOnInit(): void {
    this.load();
  }

  protected pln(value: number): string {
    return formatPln(value);
  }

  protected months(n: number): string {
    return monthsLabel(n);
  }

  protected userName(id: number): string {
    return this.names().get(id) ?? `Użytkownik #${id}`;
  }

  protected state(a: SubscriptionAccount): { label: string; css: string } {
    if (a.exempt) {
      return { label: 'Zwolniony', css: 'bg-slate-100 text-slate-700' };
    }
    if (a.overdue_months > 0) {
      return { label: 'Zaległość', css: 'bg-red-100 text-red-700' };
    }
    if (a.active) {
      return { label: 'Opłacony', css: 'bg-emerald-100 text-emerald-800' };
    }
    return a.current_period ? { label: 'Do zapłaty', css: 'bg-amber-100 text-amber-800' } : { label: 'Przed rozpoczęciem', css: 'bg-slate-100 text-slate-600' };
  }

  protected label(p: SubscriptionPayment) {
    return STATUS_LABELS[p.status] ?? STATUS_LABELS.pending;
  }

  protected method(p: SubscriptionPayment): string {
    return METHOD_LABELS[p.method] ?? p.method;
  }

  protected toggle(a: SubscriptionAccount): void {
    this.expanded.set(this.expanded() === a.user_id ? null : a.user_id);
  }

  protected period(p: SubscriptionPeriod): { label: string; css: string } {
    return PERIOD_STATUS[p.status];
  }

  protected saveContract(a: SubscriptionAccount, value: string): void {
    if (value && value !== a.contract_date) {
      this.run(this.api.updateSubscriptionAccount(a.user_id, { contract_date: value }));
    }
  }

  /** Pusta wartość = termin domyślny (dzień po zakończeniu miesiąca rozliczeniowego). */
  protected saveFirstDue(a: SubscriptionAccount, value: string): void {
    this.run(this.api.updateSubscriptionAccount(a.user_id, { first_due_date: value || null }));
  }

  /** Indywidualna kwota netto; pusta wartość = kwota domyślna. Dotyczy nowych wpłat i zaległości. */
  protected savePrice(a: SubscriptionAccount, value: string): void {
    const raw = String(value ?? '').replace(',', '.').trim();
    if (!raw) {
      this.run(this.api.updateSubscriptionAccount(a.user_id, { net_pln: null }));
      return;
    }
    const net = Math.round(Number(raw) * 100) / 100;
    if (!Number.isFinite(net) || net < 2) {
      this.error.set('Kwota abonamentu musi wynosić co najmniej 2 zł netto.');
      this.load();
      return;
    }
    if (net !== a.price.net_pln) {
      this.run(this.api.updateSubscriptionAccount(a.user_id, { net_pln: net }));
    }
  }

  protected toggleExempt(a: SubscriptionAccount, exempt: boolean): void {
    this.run(this.api.updateSubscriptionAccount(a.user_id, { exempt }));
  }

  protected grantMonth(a: SubscriptionAccount): void {
    if (confirm(`Dopisać ${a.full_name} opłacony miesiąc abonamentu bez wpłaty w systemie?`)) {
      this.run(this.api.manualSubscription(a.user_id, 'przedłużenie przez administratora'));
    }
  }

  protected decide(p: SubscriptionPayment, confirmed: boolean): void {
    const question = confirmed
      ? `Potwierdzić wpłatę abonamentu ${this.pln(p.gross_pln)} (${p.reference})?`
      : `Odrzucić opłatę abonamentu ${p.reference}?`;
    if (confirm(question)) {
      this.run(confirmed ? this.api.confirmSubscriptionPayment(p.id) : this.api.rejectSubscriptionPayment(p.id));
    }
  }

  private run(request: Observable<unknown>): void {
    this.busy.set(true);
    this.error.set(null);
    request.subscribe({
      next: () => {
        this.busy.set(false);
        this.load();
      },
      error: () => {
        this.busy.set(false);
        this.error.set('Nie udało się zapisać zmian.');
      },
    });
  }

  private load(): void {
    this.api.subscriptionAccounts().subscribe({
      next: (rows) => this.accounts.set(rows),
      error: () => this.error.set('Nie udało się wczytać abonamentów.'),
    });
    this.api.subscriptionPayments('pending').subscribe({ next: (p) => this.pending.set(p) });
  }
}
