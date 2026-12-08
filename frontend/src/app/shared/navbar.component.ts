import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { filter } from 'rxjs';
import { APP_INFO } from '../core/app-info';
import { AuthService } from '../core/auth.service';
import { BillingService, formatCredits } from '../core/billing.service';
import { FeedbackService } from '../core/feedback.service';
import { CreditRingComponent } from './credit-ring.component';

@Component({
  selector: 'app-navbar',
  standalone: true,
  imports: [RouterLink, RouterLinkActive, CreditRingComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div class="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3">
        <a [routerLink]="auth.homeRoute()" class="flex items-center gap-3 text-brand-700" [attr.aria-label]="appName + ' – strona główna'">
          <img src="assets/images/logopedic-logo-384.png" alt="" width="120" height="120" class="h-[120px] w-[120px] rounded-full bg-white object-cover ring-1 ring-slate-200" />
          <span class="flex flex-col leading-tight">
            <span class="text-2xl font-bold">{{ appName }}</span>
            <span class="text-sm font-medium tracking-wide text-brand-600">AI-Agent</span>
          </span>
        </a>

        <button
          type="button"
          class="btn-secondary sm:hidden"
          [attr.aria-expanded]="open()"
          aria-label="Menu"
          (click)="open.set(!open())"
        >
          ☰
        </button>

        <nav
          class="absolute left-0 right-0 top-full flex-col gap-1 border-b border-slate-200 bg-white p-3 sm:static sm:flex sm:flex-row sm:items-center sm:gap-2 sm:border-0 sm:p-0"
          [class.hidden]="!open()"
          [class.flex]="open()"
        >
          @if (auth.canTreat()) {
            <a routerLink="/dashboard" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Pacjenci</a>
            <a routerLink="/kalendarz" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Kalendarz</a>
            <a routerLink="/chat" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Asystent</a>
            @if (feedback.enabled()) {
              <a routerLink="/uwagi" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" title="Uwagi i pomysły na zmiany w aplikacji" (click)="open.set(false)">Uwagi</a>
            }
          }
          @if (auth.isAdmin()) {
            <a routerLink="/admin" routerLinkActive="bg-brand-50 text-brand-700" [routerLinkActiveOptions]="{ exact: true }" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Panel administratora</a>
            <a routerLink="/admin/knowledge" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Baza wiedzy</a>
            <a routerLink="/admin/llm" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Log LLM</a>
            <a routerLink="/admin/testy" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Testy jakości</a>
          }
          @if (auth.isPatient()) {
            <a routerLink="/patient" routerLinkActive="bg-brand-50 text-brand-700" class="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-100" (click)="open.set(false)">Mój panel</a>
          }
          @if (auth.canTreat() && billing.mine(); as mine) {
            <a routerLink="/kredyty" class="flex items-center gap-2 rounded-lg px-2 py-1 hover:bg-slate-100 sm:ml-2" title="Kredyty – szczegóły i doładowanie" (click)="open.set(false)">
              <app-credit-ring [status]="mine.status" [size]="40" />
              <span class="leading-tight">
                <span class="block text-[10px] font-semibold uppercase tracking-wide" [class]="mine.status.exhausted ? 'text-red-600' : 'text-slate-400'">Kredyty</span>
                <span class="block text-xs font-semibold tabular-nums text-slate-700">{{ credits(mine.status.used_credits, false) }} / {{ credits(mine.status.available_credits, false) }}</span>
              </span>
            </a>
          }
          <span class="px-3 py-1 text-xs text-slate-500 sm:ml-2">{{ auth.user()?.full_name }}</span>
          <button type="button" class="btn-secondary" (click)="auth.logout()">Wyloguj</button>
          <a href="https://webaby.io" target="_blank" rel="noopener noreferrer" class="shrink-0 px-3 py-1 sm:ml-3 sm:border-l sm:border-slate-200 sm:pl-5" aria-label="Webaby – twórca aplikacji">
            <!-- shrink-0 + max-w-none: ciasny pasek nie może zwęzić logo przy stałej wysokości (rozciągnięcie w pionie). -->
            <img src="assets/images/webabylogo-mark.png" alt="Webaby" width="45" height="64" class="h-16 w-auto max-w-none object-contain opacity-80 transition hover:opacity-100" />
          </a>
        </nav>
      </div>
    </header>
  `,
})
export class NavbarComponent {
  protected readonly auth = inject(AuthService);
  protected readonly appName = APP_INFO.appName;
  protected readonly billing = inject(BillingService);
  protected readonly feedback = inject(FeedbackService);
  protected readonly open = signal(false);

  protected credits(value: number, withWord = true): string {
    return formatCredits(value, withWord);
  }

  constructor() {
    // Wskaźnik kredytów odświeżany przy każdej zmianie strony (lekarz i administrator).
    inject(Router)
      .events.pipe(
        filter((e) => e instanceof NavigationEnd),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe(() => {
        if (this.auth.canTreat()) {
          this.billing.refresh();
          this.feedback.refreshAccess();
        }
      });
  }
}
