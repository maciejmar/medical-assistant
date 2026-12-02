import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { AuthService } from '../../core/auth.service';
import { HttpErrorResponse } from '@angular/common/http';
import { FeedbackAuthor, FeedbackNote, FeedbackPriority, FeedbackService, FeedbackUserAccess, PRIORITIES, priorityOf } from '../../core/feedback.service';

type View = 'mine' | 'all';

/**
 * Uwagi i pomysły na zmiany (lekarze i administratorzy): kafelki z tytułem, treścią i priorytetem
 * (kolor od niebieskiego do czerwonego). Administrator przełącza się na kafelki wszystkich
 * użytkowników z filtrem po autorze i ważności.
 */
@Component({
  selector: 'app-feedback',
  standalone: true,
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="mx-auto max-w-7xl space-y-5">
      <div class="flex flex-wrap items-end gap-3">
        <div class="min-w-0 flex-1">
          <h1 class="text-2xl font-bold">Uwagi i pomysły</h1>
          <p class="text-sm text-slate-500">
            Zapisz, co przeszkadza Ci w pracy z aplikacją albo co warto zmienić, i ustaw ważność – każdy kafelek to jedna uwaga.
          </p>
        </div>
        @if (view() === 'mine' && !disabled()) {
          <button type="button" class="btn-primary" [disabled]="busy()" (click)="add()">+ Nowy kafelek</button>
        }
      </div>

      @if (auth.isAdmin()) {
        <div class="flex flex-wrap items-center gap-3">
          <div class="flex rounded-lg border border-slate-200 bg-white p-0.5 text-sm" role="tablist" aria-label="Widok uwag">
            <button type="button" role="tab" class="rounded-md px-3 py-1.5 font-medium" [class]="view() === 'mine' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'" [attr.aria-selected]="view() === 'mine'" (click)="setView('mine')">Moje</button>
            <button type="button" role="tab" class="rounded-md px-3 py-1.5 font-medium" [class]="view() === 'all' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'" [attr.aria-selected]="view() === 'all'" (click)="setView('all')">Wszystkich użytkowników</button>
          </div>
          @if (view() === 'all') {
            <label class="flex items-center gap-2 text-sm">
              <span class="text-slate-500">Autor</span>
              <select class="field !w-auto !py-1.5" [value]="authorFilter() ?? ''" (change)="setAuthor($any($event.target).value)" aria-label="Filtr autora">
                <option value="">Wszyscy</option>
                @for (a of authors(); track a.user_id) {
                  <option [value]="a.user_id">{{ a.full_name }} ({{ a.count }})</option>
                }
              </select>
            </label>
            <div class="flex flex-wrap items-center gap-1 text-sm" role="group" aria-label="Filtr ważności">
              <span class="mr-1 text-slate-500">Ważność</span>
              <button type="button" class="rounded-full border px-2.5 py-1 text-xs font-medium" [class]="priorityFilter() === null ? 'border-slate-700 bg-slate-700 text-white' : 'border-slate-300 bg-white text-slate-600'" (click)="setPriority(null)">Wszystkie</button>
              @for (p of prioritiesDesc; track p.value) {
                <button type="button" class="rounded-full border px-2.5 py-1 text-xs font-medium" [class]="p.button + (priorityFilter() === p.value ? ' ring-2 ring-slate-700 ring-offset-1' : ' opacity-70')" [attr.aria-pressed]="priorityFilter() === p.value" (click)="setPriority(p.value)">{{ p.label }}</button>
              }
            </div>
          }
        </div>
      }

      @if (view() === 'all') {
        <details class="card" (toggle)="onAccessToggle($any($event.target).open)">
          <summary class="cursor-pointer text-sm font-semibold">
            Dostęp lekarzy do zakładki
            @if (disabledCount() > 0) {
              <span class="ml-1 font-normal text-slate-500">(wyłączona dla {{ disabledCount() }})</span>
            }
          </summary>
          <p class="mt-2 text-xs text-slate-500">
            Wyłączenie ukrywa zakładkę „Uwagi” u lekarza i blokuje dodawanie kafelków; jego dotychczasowe kafelki zostają widoczne tutaj.
          </p>
          <ul class="mt-2 divide-y divide-slate-100 text-sm">
            @for (u of access(); track u.user_id) {
              <li class="flex flex-wrap items-center gap-3 py-2">
                <span class="min-w-0 flex-1">
                  <span class="font-medium">{{ u.full_name }}</span>
                  <span class="text-xs text-slate-500"> · {{ u.email }} · kafelków: {{ u.count }}</span>
                </span>
                <label class="flex items-center gap-2 text-xs font-medium" [class]="u.enabled ? 'text-emerald-700' : 'text-slate-500'">
                  <input type="checkbox" [checked]="u.enabled" (change)="setAccess(u, $any($event.target).checked)" [attr.aria-label]="'Zakładka Uwagi dla ' + u.full_name" />
                  {{ u.enabled ? 'Włączona' : 'Wyłączona' }}
                </label>
              </li>
            } @empty {
              <li class="py-2 text-slate-500">Brak kont lekarzy.</li>
            }
          </ul>
        </details>
      }

      @if (error(); as e) {
        <p class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">{{ e }}</p>
      }

      @if (disabled()) {
        <p class="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700" role="status">
          Zakładka „Uwagi” została wyłączona dla Twojego konta przez administratora.
        </p>
      } @else if (loaded()) {
        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          @for (n of notes(); track n.id) {
            <article class="flex min-h-[14rem] flex-col gap-2 rounded-2xl border-l-4 border-t border-r border-b p-4 shadow-sm transition-colors" [class]="tile(n)" [attr.aria-label]="'Uwaga – ważność ' + label(n.priority)">
              @if (n.mine) {
                <input class="w-full rounded-lg border border-transparent bg-white/60 px-2 py-1 font-semibold text-slate-900 placeholder:text-slate-400 focus:border-slate-300 focus:bg-white focus:outline-none" maxlength="200" placeholder="Tytuł (opcjonalnie)" [value]="n.title" (blur)="save(n, { title: $any($event.target).value })" aria-label="Tytuł uwagi" />
                <textarea class="min-h-[7rem] w-full flex-1 resize-y rounded-lg border border-transparent bg-white/60 px-2 py-1 text-sm text-slate-800 placeholder:text-slate-400 focus:border-slate-300 focus:bg-white focus:outline-none" maxlength="5000" placeholder="Opisz uwagę albo pomysł na zmianę…" [value]="n.content" (blur)="save(n, { content: $any($event.target).value })" aria-label="Treść uwagi"></textarea>
              } @else {
                <h2 class="font-semibold text-slate-900">{{ n.title || 'Bez tytułu' }}</h2>
                <p class="flex-1 whitespace-pre-line text-sm text-slate-800">{{ n.content || '—' }}</p>
              }

              <div class="flex flex-wrap gap-1" role="group" aria-label="Ważność">
                @for (p of priorities; track p.value) {
                  @if (n.mine) {
                    <button type="button" class="rounded-full border px-2 py-0.5 text-[11px] font-medium transition" [class]="p.button + (n.priority === p.value ? ' ring-2 ring-slate-800 ring-offset-1' : ' opacity-50 hover:opacity-100')" [attr.aria-pressed]="n.priority === p.value" (click)="save(n, { priority: p.value })">{{ p.label }}</button>
                  } @else if (n.priority === p.value) {
                    <span class="rounded-full border px-2 py-0.5 text-[11px] font-medium" [class]="p.button">{{ p.label }}</span>
                  }
                }
              </div>

              <div class="flex items-center gap-2 text-[11px] text-slate-600">
                @if (!n.mine) {
                  <span class="font-medium text-slate-700">{{ n.author_name }}</span>
                  <span>·</span>
                }
                <span>{{ n.updated_at | date: 'dd.MM.yyyy HH:mm' }}</span>
                @if (saved() === n.id) {
                  <span class="text-emerald-700" role="status">Zapisano</span>
                }
                @if (n.mine || auth.isAdmin()) {
                  <button type="button" class="ml-auto font-medium text-slate-500 hover:text-red-700" (click)="remove(n)">Usuń</button>
                }
              </div>
            </article>
          } @empty {
            <p class="text-sm text-slate-500 sm:col-span-2 lg:col-span-3">
              {{ view() === 'mine' ? 'Nie masz jeszcze żadnych uwag – kliknij „Nowy kafelek”.' : 'Brak uwag dla wybranych filtrów.' }}
            </p>
          }
        </div>
      } @else {
        <p class="text-sm text-slate-500">Wczytywanie…</p>
      }
    </div>
  `,
})
export class FeedbackComponent implements OnInit {
  protected readonly auth = inject(AuthService);
  private readonly api = inject(FeedbackService);

  protected readonly priorities = PRIORITIES;
  protected readonly prioritiesDesc = [...PRIORITIES].reverse();
  protected readonly view = signal<View>('mine');
  protected readonly notes = signal<FeedbackNote[]>([]);
  protected readonly loaded = signal(false);
  protected readonly authors = signal<FeedbackAuthor[]>([]);
  protected readonly authorFilter = signal<number | null>(null);
  protected readonly priorityFilter = signal<FeedbackPriority | null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly saved = signal<number | null>(null);
  protected readonly disabled = signal(false);
  protected readonly access = signal<FeedbackUserAccess[]>([]);
  protected readonly disabledCount = computed(() => this.access().filter((u) => !u.enabled).length);

  ngOnInit(): void {
    this.load();
  }

  protected tile(n: FeedbackNote): string {
    return priorityOf(n.priority).tile;
  }

  protected label(value: number): string {
    return priorityOf(value).label;
  }

  protected setView(view: View): void {
    this.view.set(view);
    this.load();
  }

  protected setAuthor(value: string): void {
    this.authorFilter.set(value ? Number(value) : null);
    this.load();
  }

  protected setPriority(value: FeedbackPriority | null): void {
    this.priorityFilter.set(value);
    this.load();
  }

  protected onAccessToggle(open: boolean): void {
    if (open) {
      this.loadAccess();
    }
  }

  protected setAccess(u: FeedbackUserAccess, enabled: boolean): void {
    this.api.setAccess(u.user_id, enabled).subscribe({
      next: () => this.access.update((list) => list.map((x) => (x.user_id === u.user_id ? { ...x, enabled } : x))),
      error: () => {
        this.error.set('Nie udało się zmienić dostępu.');
        this.loadAccess();
      },
    });
  }

  protected add(): void {
    this.busy.set(true);
    this.error.set(null);
    this.api.create({ priority: 3 }).subscribe({
      next: (note) => {
        this.busy.set(false);
        this.notes.update((list) => [note, ...list]);
      },
      error: () => {
        this.busy.set(false);
        this.error.set('Nie udało się dodać kafelka.');
      },
    });
  }

  /** Zapis pola po opuszczeniu (tytuł, treść) albo po kliknięciu ważności – tylko gdy coś się zmieniło. */
  protected save(n: FeedbackNote, patch: { title?: string; content?: string; priority?: FeedbackPriority }): void {
    const changed = (Object.keys(patch) as (keyof typeof patch)[]).some((k) => patch[k] !== n[k]);
    if (!changed) {
      return;
    }
    this.api.update(n.id, patch).subscribe({
      next: (note) => {
        // Kafelek zostaje w miejscu (bez przeskakiwania podczas edycji); kolejność po odświeżeniu.
        this.notes.update((list) => list.map((x) => (x.id === note.id ? note : x)));
        this.saved.set(note.id);
        setTimeout(() => this.saved.update((id) => (id === note.id ? null : id)), 2000);
      },
      error: () => this.error.set('Nie udało się zapisać zmian.'),
    });
  }

  protected remove(n: FeedbackNote): void {
    const who = n.mine ? '' : ` użytkownika ${n.author_name}`;
    if (!confirm(`Usunąć kafelek${who}${n.title ? ` „${n.title}”` : ''}?`)) {
      return;
    }
    this.api.remove(n.id).subscribe({
      next: () => {
        this.notes.update((list) => list.filter((x) => x.id !== n.id));
        if (this.view() === 'all') {
          this.loadAuthors();
        }
      },
      error: () => this.error.set('Nie udało się usunąć kafelka.'),
    });
  }

  private load(): void {
    this.error.set(null);
    const request =
      this.view() === 'all' ? this.api.all({ user_id: this.authorFilter(), priority: this.priorityFilter() }) : this.api.mine();
    request.subscribe({
      next: (notes) => {
        this.notes.set(notes);
        this.loaded.set(true);
      },
      error: (err: unknown) => {
        this.loaded.set(true);
        if (err instanceof HttpErrorResponse && err.status === 403 && this.view() === 'mine') {
          this.disabled.set(true);
        } else {
          this.error.set('Nie udało się wczytać uwag.');
        }
      },
    });
    if (this.view() === 'all') {
      this.loadAuthors();
      this.loadAccess();
    }
  }

  private loadAccess(): void {
    this.api.accessList().subscribe({ next: (a) => this.access.set(a) });
  }

  private loadAuthors(): void {
    this.api.authors().subscribe({ next: (a) => this.authors.set(a) });
  }
}
