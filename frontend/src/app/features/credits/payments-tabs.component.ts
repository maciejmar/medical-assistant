import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';

/** Zakładki sekcji płatności: kredyty LLM (doładowania) i abonament miesięczny. */
@Component({
  selector: 'app-payments-tabs',
  standalone: true,
  imports: [RouterLink, RouterLinkActive],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <nav class="flex gap-1 border-b border-slate-200" aria-label="Płatności">
      @for (tab of tabs; track tab.path) {
        <a
          [routerLink]="tab.path"
          routerLinkActive="!border-brand-600 !text-brand-700"
          ariaCurrentWhenActive="page"
          class="-mb-px border-b-2 border-transparent px-4 py-2 text-sm font-medium text-slate-500 hover:text-slate-800"
          >{{ tab.label }}</a
        >
      }
    </nav>
  `,
})
export class PaymentsTabsComponent {
  protected readonly tabs = [
    { path: '/kredyty', label: 'Kredyty' },
    { path: '/abonament', label: 'Abonament' },
  ];
}
