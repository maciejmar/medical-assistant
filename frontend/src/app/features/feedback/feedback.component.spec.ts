import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { AuthService } from '../../core/auth.service';
import { FeedbackNote } from '../../core/feedback.service';
import { FeedbackComponent } from './feedback.component';

const note = (over: Partial<FeedbackNote> = {}): FeedbackNote => ({
  id: 1, user_id: 2, author_name: 'Anna Nowak', author_email: 'anna@example.com', title: 'Kalendarz',
  content: 'Widok tygodnia', priority: 3, created_at: '2026-12-02T10:00:00Z', updated_at: '2026-12-02T10:00:00Z', mine: true, ...over,
});

function setup(admin: boolean) {
  TestBed.configureTestingModule({
    imports: [FeedbackComponent],
    providers: [provideHttpClient(), provideHttpClientTesting(), { provide: AuthService, useValue: { isAdmin: signal(admin) } }],
  });
  const fixture = TestBed.createComponent(FeedbackComponent);
  const http = TestBed.inject(HttpTestingController);
  fixture.detectChanges();
  return { fixture, http, el: fixture.nativeElement as HTMLElement };
}

const buttons = (el: HTMLElement, text: string) => Array.from(el.querySelectorAll('button')).filter((b) => b.textContent?.trim() === text);

describe('FeedbackComponent', () => {
  it('lekarz dodaje kafelek i zmienia ważność – kolor kafelka idzie w stronę czerwieni', () => {
    const { fixture, http, el } = setup(false);
    http.expectOne('/api/feedback').flush([note()]);
    fixture.detectChanges();
    expect(el.textContent).not.toContain('Wszystkich użytkowników');
    const tile = el.querySelector('article')!;
    expect(tile.className).toContain('bg-pink-400/15');

    buttons(el, 'Krytyczny')[0].click();
    const patch = http.expectOne('/api/feedback/1');
    expect(patch.request.body).toEqual({ priority: 5 });
    patch.flush(note({ priority: 5 }));
    fixture.detectChanges();
    expect(el.querySelector('article')!.className).toContain('bg-red-600/25');

    buttons(el, '+ Nowy kafelek')[0].click();
    const created = http.expectOne((r) => r.method === 'POST' && r.url === '/api/feedback');
    expect(created.request.body).toEqual({ priority: 3 });
    created.flush(note({ id: 2, title: '', content: '' }));
    fixture.detectChanges();
    expect(el.querySelectorAll('article').length).toBe(2);
  });

  it('admin widzi kafelki wszystkich i filtruje po ważności', () => {
    const { fixture, http, el } = setup(true);
    http.expectOne('/api/feedback').flush([]);
    fixture.detectChanges();
    buttons(el, 'Wszystkich użytkowników')[0].click();
    http.expectOne('/api/admin/feedback').flush([note({ mine: false, priority: 4, title: 'Eksport PDF' })]);
    http.expectOne('/api/admin/feedback/authors').flush([{ user_id: 2, full_name: 'Anna Nowak', email: 'anna@example.com', count: 1 }]);
    http.expectOne('/api/admin/feedback/access').flush([{ user_id: 2, full_name: 'Anna Nowak', email: 'anna@example.com', enabled: true, count: 1 }]);
    fixture.detectChanges();
    expect(el.textContent).toContain('Dostęp lekarzy do zakładki');
    const toggle = el.querySelector('input[aria-label="Zakładka Uwagi dla Anna Nowak"]') as HTMLInputElement;
    toggle.click();
    const put = http.expectOne('/api/admin/feedback/access/2');
    expect(put.request.body).toEqual({ enabled: false });
    put.flush({ enabled: false });
    fixture.detectChanges();
    expect(el.textContent).toContain('wyłączona dla 1');
    expect(el.textContent).toContain('Eksport PDF');
    expect(el.textContent).toContain('Anna Nowak');
    expect(el.querySelector('article textarea')).toBeNull();

    buttons(el, 'Wysoki')[0].click();
    const filtered = http.expectOne((r) => r.url === '/api/admin/feedback');
    expect(filtered.request.params.get('priority')).toBe('4');
    filtered.flush([]);
    http.expectOne('/api/admin/feedback/authors').flush([]);
    http.expectOne('/api/admin/feedback/access').flush([]);
  });

  it('lekarz z wyłączoną zakładką widzi komunikat zamiast kafelków', () => {
    const { fixture, http, el } = setup(false);
    http.expectOne('/api/feedback').flush({ detail: 'wyłączona' }, { status: 403, statusText: 'Forbidden' });
    fixture.detectChanges();
    expect(el.textContent).toContain('została wyłączona dla Twojego konta');
    expect(el.textContent).not.toContain('Nowy kafelek');
  });
});
