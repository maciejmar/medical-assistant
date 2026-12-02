import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { MySubscription } from '../../core/billing.service';
import { SubscriptionComponent } from './subscription.component';

const DATA: MySubscription = {
  price: { net_pln: 500, vat_rate: 0.23, vat_pln: 115, gross_pln: 615 },
  contract_date: '2026-08-10',
  first_due_date: null,
  exempt: false,
  active: false,
  paid_through: null,
  current_period: { index: 3, start: '2026-11-10', end: '2026-12-09', due_date: '2026-12-11', status: 'due' },
  next_unpaid: { index: 0, start: '2026-08-10', end: '2026-09-09', due_date: '2026-09-11', status: 'overdue' },
  overdue_months: 3,
  overdue_since: '2026-09-11',
  overdue_pln: 1845,
  schedule: [
    { index: 4, start: '2026-12-10', end: '2027-01-09', due_date: '2027-01-11', status: 'upcoming' },
    { index: 3, start: '2026-11-10', end: '2026-12-09', due_date: '2026-12-11', status: 'due' },
  ],
  payments: [],
  payment: { recipient: 'Webaby', bank_account: '12 3456 7890', amounts: [615], credits_per_pln: 100, online_enabled: true, online_methods: ['blik', 'card'] },
};

describe('SubscriptionComponent', () => {
  function setup() {
    TestBed.configureTestingModule({
      imports: [SubscriptionComponent],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    const fixture = TestBed.createComponent(SubscriptionComponent);
    const http = TestBed.inject(HttpTestingController);
    fixture.detectChanges();
    http.expectOne('/api/billing/subscription').flush(DATA);
    fixture.detectChanges();
    return { fixture, http, el: fixture.nativeElement as HTMLElement };
  }

  it('pokazuje cenę netto + VAT i przyjmuje zamówienie przelewu', () => {
    const { fixture, http, el } = setup();
    expect(el.textContent).toContain('Zaległość: 3 miesiące');
    expect(el.textContent).toMatch(/1\s?845,00/);
    expect(el.textContent).toContain('VAT 23%');
    expect(el.textContent).toContain('10.11.2026 – 09.12.2026');
    expect(el.textContent).toContain('Termin wpłaty: 11.12.2026');
    expect(el.textContent).toContain('Nadchodzący');
    expect(el.textContent).toMatch(/615,00/);
    expect(el.textContent).toContain('Kredyty');

    const transfer = Array.from(el.querySelectorAll('button')).find((b) => b.textContent?.includes('Przelew tradycyjny'))!;
    transfer.click();
    http.expectOne('/api/billing/subscription/transfer').flush({
      id: 4, user_id: 3, net_pln: 500, vat_pln: 115, gross_pln: 615, method: 'transfer', status: 'pending',
      reference: 'ABONAMENT-3-4', note: '', payment_method: '', period_start: null, period_end: null, created_at: '', confirmed_at: null,
    });
    http.expectOne('/api/billing/subscription').flush(DATA);
    fixture.detectChanges();
    expect(el.textContent).toContain('ABONAMENT-3-4');
    expect(el.textContent).toContain('12 3456 7890');
  });

  it('płatność online przekierowuje do operatora', () => {
    const { fixture, http, el } = setup();
    const redirects: string[] = [];
    (fixture.componentInstance as unknown as { redirect: (u: string) => void }).redirect = (u) => redirects.push(u);
    const pay = Array.from(el.querySelectorAll('button')).find((b) => b.textContent?.includes('Zapłać online'))!;
    pay.click();
    http.expectOne('/api/billing/subscription/checkout').flush({ payment_id: 1, url: 'https://checkout.stripe.com/x' });
    expect(redirects).toEqual(['https://checkout.stripe.com/x']);
  });
});
