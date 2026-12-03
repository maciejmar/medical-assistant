import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { SubscriptionAccount } from '../../core/billing.service';
import { SubscriptionsAdminComponent } from './subscriptions-admin.component';

const payment = {
  id: 1, user_id: 2, net_pln: 500, vat_pln: 115, gross_pln: 615, method: 'online' as const, status: 'confirmed' as const,
  reference: 'ABONAMENT-2-1', note: '', payment_method: 'blik', period_start: '2026-10-01T00:00:00Z',
  period_end: '2026-10-31T00:00:00Z', created_at: '2026-10-02T10:00:00Z', confirmed_at: '2026-10-02T10:01:00Z',
};

const ACCOUNTS: SubscriptionAccount[] = [
  {
    user_id: 2, email: 'anna@example.com', full_name: 'Anna Nowak', is_active: true, contract_date: '2026-10-01',
    first_due_date: null, exempt: false, note: '', paid_through: '2026-10-31', active: false, overdue_months: 1,
    current_period: { index: 2, start: '2026-12-01', end: '2026-12-31', due_date: '2027-01-02', status: 'due' },
    next_unpaid: { index: 1, start: '2026-11-01', end: '2026-11-30', due_date: '2026-12-02', status: 'overdue' },
    schedule: [{ index: 1, start: '2026-11-01', end: '2026-11-30', due_date: '2026-12-02', status: 'overdue' }],
    overdue_since: '2026-12-02', overdue_pln: 615, total_paid_pln: 615, payments: [payment],
    price: { net_pln: 500, vat_rate: 0.23, vat_pln: 115, gross_pln: 615 }, custom_price: false, default_net_pln: 500,
  },
  {
    user_id: 3, email: 'jan@example.com', full_name: 'Jan Kowalski', is_active: true, contract_date: '2026-12-01',
    first_due_date: '2026-12-15', exempt: false, note: '', paid_through: '2026-12-31', active: true, overdue_months: 0,
    current_period: { index: 0, start: '2026-12-01', end: '2026-12-31', due_date: '2026-12-15', status: 'paid' },
    next_unpaid: { index: 1, start: '2027-01-01', end: '2027-01-31', due_date: '2027-01-15', status: 'upcoming' },
    schedule: [],
    overdue_since: null, overdue_pln: 0, total_paid_pln: 615, payments: [],
    price: { net_pln: 300, vat_rate: 0.23, vat_pln: 69, gross_pln: 369 }, custom_price: true, default_net_pln: 500,
  },
];

describe('SubscriptionsAdminComponent', () => {
  it('pokazuje lekarzy z zaległościami i historię wpłat', () => {
    TestBed.configureTestingModule({
      imports: [SubscriptionsAdminComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    const fixture = TestBed.createComponent(SubscriptionsAdminComponent);
    const http = TestBed.inject(HttpTestingController);
    fixture.detectChanges();
    http.expectOne('/api/admin/billing/subscriptions/accounts').flush(ACCOUNTS);
    http.expectOne((r) => r.url === '/api/admin/billing/subscriptions').flush([]);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;

    expect(el.textContent).toContain('Anna Nowak');
    expect(el.textContent).toContain('1 miesiąc');
    expect(el.textContent).toContain('termin 02.01.2027');
    expect(el.textContent).toContain('przywróć domyślny');
    expect(el.textContent).not.toContain('ABONAMENT-2-1');

    const history = Array.from(el.querySelectorAll('button')).find((b) => b.textContent?.includes('Historia (1)'))!;
    history.click();
    fixture.detectChanges();
    expect(el.textContent).toContain('ABONAMENT-2-1');
    expect(el.textContent).toContain('online (blik)');
    expect(el.textContent).toContain('01.10.2026 – 31.10.2026');
    expect(el.textContent).toContain('Zaległy');

    const filter = el.querySelector('input[type="checkbox"]') as HTMLInputElement;
    filter.click();
    fixture.detectChanges();
    expect(el.textContent).not.toContain('Jan Kowalski');
  });

  it('admin zmienia kwotę abonamentu lekarza i przywraca domyślną', () => {
    TestBed.configureTestingModule({
      imports: [SubscriptionsAdminComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    const fixture = TestBed.createComponent(SubscriptionsAdminComponent);
    const http = TestBed.inject(HttpTestingController);
    fixture.detectChanges();
    http.expectOne('/api/admin/billing/subscriptions/accounts').flush(ACCOUNTS);
    http.expectOne((r) => r.url === '/api/admin/billing/subscriptions').flush([]);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('369,00');
    expect(el.textContent).toContain('przywróć domyślną');

    const input = el.querySelector('input[aria-label="Kwota abonamentu netto anna@example.com"]') as HTMLInputElement;
    expect(input.value).toBe('500');
    input.value = '450';
    input.dispatchEvent(new Event('change'));
    const req = http.expectOne('/api/admin/billing/subscriptions/accounts/2');
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ net_pln: 450 });
    req.flush(ACCOUNTS[0]);
    http.expectOne('/api/admin/billing/subscriptions/accounts').flush(ACCOUNTS);
    http.expectOne((r) => r.url === '/api/admin/billing/subscriptions').flush([]);
    fixture.detectChanges();

    const reset = Array.from(el.querySelectorAll('button')).find((b) => b.textContent?.includes('przywróć domyślną'))!;
    reset.click();
    const resetReq = http.expectOne('/api/admin/billing/subscriptions/accounts/3');
    expect(resetReq.request.body).toEqual({ net_pln: null });
  });
});
