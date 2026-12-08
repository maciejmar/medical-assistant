import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { APP_INFO } from '../../core/app-info';
import { AuthService } from '../../core/auth.service';

/**
 * Polityka prywatności – strona publiczna (bez logowania), link w stopce. Nazwa aplikacji
 * i dane firmy pochodzą z `APP_INFO`, więc zmiana marki nie wymaga edycji tekstu.
 */
@Component({
  selector: 'app-privacy-policy',
  standalone: true,
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <article class="card mx-auto max-w-4xl space-y-6 text-sm leading-relaxed text-slate-700">
      <header class="space-y-1">
        <a [routerLink]="backLink()" class="text-sm font-medium text-brand-700 hover:underline">← Powrót</a>
        <h1 class="text-2xl font-bold text-slate-900">Polityka prywatności aplikacji {{ app.appName }}</h1>
        <p class="text-slate-500">Obowiązuje od {{ app.privacyPolicyDate }}</p>
      </header>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">1. Postanowienia ogólne</h2>
        <p>
          Niniejsza polityka prywatności opisuje, w jaki sposób przetwarzamy dane osobowe w aplikacji internetowej
          {{ app.appName }} (dalej: „Aplikacja”) – asystencie wspierającym pracę logopedów. Dokument został przygotowany
          zgodnie z Rozporządzeniem Parlamentu Europejskiego i Rady (UE) 2016/679 z dnia 27 kwietnia 2016 r. (RODO) oraz
          ustawą z dnia 10 maja 2018 r. o ochronie danych osobowych.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">2. Administrator danych</h2>
        <p>
          Administratorem danych osobowych użytkowników Aplikacji (logopedów i innych osób posiadających konto) jest
          {{ app.companyName }}@if (app.companyLegalDetails) {, {{ app.companyLegalDetails }}} (dalej: „Administrator”, „my”).
        </p>
        <p>
          We wszystkich sprawach dotyczących danych osobowych można się z nami kontaktować pod adresem e-mail
          <a class="font-medium text-brand-700 hover:underline" [href]="'mailto:' + app.contactEmail">{{ app.contactEmail }}</a>.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">3. Dane pacjentów – powierzenie przetwarzania</h2>
        <p>
          Dane pacjentów (w tym dane o stanie zdrowia), które logopeda wprowadza do Aplikacji, przetwarzamy wyłącznie
          w imieniu i na polecenie tego logopedy. W tym zakresie administratorem danych pacjentów jest logopeda
          (lub placówka, w której pracuje), a {{ app.companyName }} działa jako podmiot przetwarzający w rozumieniu art. 28
          RODO, na podstawie umowy powierzenia przetwarzania danych. Pacjenci, którzy chcą skorzystać ze swoich praw,
          powinni w pierwszej kolejności kontaktować się ze swoim logopedą.
        </p>
        <p>
          Dane pacjentów są dostępne wyłącznie dla logopedy, który je wprowadził, oraz – w zakresie udostępnionym przez
          logopedę – dla samego pacjenta w panelu pacjenta. Nie wykorzystujemy ich do własnych celów.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">4. Jakie dane przetwarzamy</h2>
        <ul class="list-disc space-y-1 pl-5">
          <li><strong>Dane konta</strong> – imię i nazwisko, adres e-mail, hasło (przechowywane wyłącznie w postaci skrótu kryptograficznego), rola w Aplikacji.</li>
          <li><strong>Dane wprowadzane przez użytkownika</strong> – karty pacjentów, notatki, wywiady, plany terapii, terminy w kalendarzu, szablony oraz treść rozmów z asystentem.</li>
          <li><strong>Nagrania głosowe</strong> – gdy użytkownik korzysta z dyktowania lub nagrywania wywiadu; służą do zamiany mowy na tekst.</li>
          <li><strong>Dane rozliczeniowe</strong> – historia abonamentu, wpłat i doładowań. Danych kart płatniczych nie przechowujemy – przetwarza je operator płatności.</li>
          <li><strong>Uwagi i zgłoszenia</strong> – treści przesłane przez użytkownika w zakładce „Uwagi” lub w korespondencji z nami.</li>
          <li><strong>Dane techniczne</strong> – adres IP, informacje o przeglądarce, logi serwera i dzienniki zdarzeń niezbędne do zapewnienia bezpieczeństwa i działania usługi.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">5. Cele i podstawy prawne przetwarzania</h2>
        <ul class="list-disc space-y-1 pl-5">
          <li>założenie i prowadzenie konta oraz świadczenie usług Aplikacji – art. 6 ust. 1 lit. b RODO (wykonanie umowy);</li>
          <li>obsługa płatności, wystawianie dokumentów księgowych i ich przechowywanie – art. 6 ust. 1 lit. c RODO (obowiązek prawny);</li>
          <li>zapewnienie bezpieczeństwa, zapobieganie nadużyciom, rozliczanie zużycia usług AI, ustalanie i dochodzenie roszczeń, kontakt z użytkownikiem oraz rozwijanie Aplikacji na podstawie zgłoszonych uwag – art. 6 ust. 1 lit. f RODO (prawnie uzasadniony interes Administratora);</li>
          <li>przetwarzanie danych pacjentów – w imieniu logopedy, na podstawie umowy powierzenia (art. 28 RODO); podstawą po stronie logopedy jest w szczególności art. 9 ust. 2 lit. h RODO.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">6. Asystent AI i anonimizacja</h2>
        <p>
          Aplikacja korzysta z modeli językowych (sztucznej inteligencji) do odpowiadania na pytania i przygotowywania
          propozycji. Zanim tekst zostanie przekazany do modelu językowego, Aplikacja automatycznie usuwa z niego imiona
          i nazwiska pacjentów, numery PESEL, numery telefonów oraz adresy, zastępując je znacznikami.
        </p>
        <p>
          Przekazywane treści nie są wykorzystywane do trenowania modeli. Dziennik zapytań do modeli przechowujemy
          w postaci zanonimizowanej, przez ograniczony czas, w celu kontroli jakości i rozliczania zużycia.
          Nagrania głosowe są przesyłane do usługi transkrypcji wyłącznie w celu zamiany mowy na tekst.
        </p>
        <p>
          Odpowiedzi asystenta mają charakter pomocniczy i nie zastępują oceny specjalisty. Aplikacja nie podejmuje
          wobec użytkowników ani pacjentów decyzji opartych wyłącznie na zautomatyzowanym przetwarzaniu, w tym
          profilowaniu, które wywoływałyby skutki prawne.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">7. Odbiorcy danych</h2>
        <p>Dane mogą być przekazywane wyłącznie podmiotom, które pomagają nam świadczyć usługę, w szczególności:</p>
        <ul class="list-disc space-y-1 pl-5">
          <li>dostawcom serwerów i infrastruktury, na której działa Aplikacja;</li>
          <li>dostawcom usług modeli językowych i transkrypcji mowy (w zakresie opisanym w pkt 6);</li>
          <li>operatorowi płatności online (Stripe) – przy płatnościach kartą, BLIK lub szybkim przelewem;</li>
          <li>dostawcy usług poczty elektronicznej – przy wysyłce powiadomień e-mail;</li>
          <li>podmiotom świadczącym usługi księgowe i prawne;</li>
          <li>organom publicznym – wyłącznie gdy wynika to z przepisów prawa.</li>
        </ul>
        <p>
          Podmioty te przetwarzają dane na podstawie umów z Administratorem i wyłącznie zgodnie z naszymi poleceniami
          albo – jak operator płatności – jako odrębni administratorzy, na zasadach opisanych w ich politykach prywatności.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">8. Przekazywanie danych poza EOG</h2>
        <p>
          Co do zasady przetwarzamy dane na terenie Europejskiego Obszaru Gospodarczego. Jeżeli którykolwiek z naszych
          dostawców przetwarza dane poza EOG, odbywa się to wyłącznie przy zapewnieniu odpowiednich zabezpieczeń
          wymaganych przez RODO, w szczególności na podstawie decyzji Komisji Europejskiej stwierdzającej odpowiedni
          stopień ochrony lub standardowych klauzul umownych.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">9. Okres przechowywania danych</h2>
        <ul class="list-disc space-y-1 pl-5">
          <li>dane konta i dane wprowadzone do Aplikacji – przez czas korzystania z konta, a po jego usunięciu przez okres niezbędny do zakończenia rozliczeń i wygaśnięcia ewentualnych roszczeń;</li>
          <li>dane pacjentów – do czasu ich usunięcia przez logopedę lub zakończenia umowy powierzenia;</li>
          <li>dokumenty rozliczeniowe – przez okres wymagany przepisami podatkowymi (co do zasady 5 lat od końca roku podatkowego);</li>
          <li>logi techniczne i dziennik zapytań AI – przez ograniczony czas, nie dłużej niż jest to potrzebne do celów, dla których zostały zebrane.</li>
        </ul>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">10. Prawa osób, których dane dotyczą</h2>
        <p>Każdej osobie, której dane przetwarzamy, przysługuje prawo do:</p>
        <ul class="list-disc space-y-1 pl-5">
          <li>dostępu do swoich danych i otrzymania ich kopii;</li>
          <li>sprostowania (poprawienia) danych;</li>
          <li>usunięcia danych;</li>
          <li>ograniczenia przetwarzania;</li>
          <li>przenoszenia danych;</li>
          <li>wniesienia sprzeciwu wobec przetwarzania opartego na prawnie uzasadnionym interesie.</li>
        </ul>
        <p>
          Aby skorzystać z tych praw, napisz do nas na adres {{ app.contactEmail }}. Przysługuje również prawo wniesienia
          skargi do Prezesa Urzędu Ochrony Danych Osobowych (ul. Stawki 2, 00-193 Warszawa), jeśli uznasz, że
          przetwarzanie danych narusza przepisy RODO.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">11. Dobrowolność podania danych</h2>
        <p>
          Podanie danych jest dobrowolne, ale niezbędne do założenia konta i korzystania z Aplikacji. Bez podania danych
          wymaganych w formularzu rejestracji świadczenie usługi nie jest możliwe.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">12. Bezpieczeństwo danych</h2>
        <p>
          Stosujemy środki techniczne i organizacyjne odpowiednie do charakteru przetwarzanych danych, w tym szyfrowane
          połączenie (HTTPS), przechowywanie haseł w postaci skrótów kryptograficznych, kontrolę dostępu opartą na rolach,
          rozdzielenie danych poszczególnych użytkowników oraz regularne aktualizacje oprogramowania.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">13. Pliki cookies i pamięć przeglądarki</h2>
        <p>
          Aplikacja nie używa plików cookies reklamowych ani analitycznych. W pamięci przeglądarki (localStorage)
          zapisywane są wyłącznie token logowania i podstawowe dane konta, niezbędne do utrzymania sesji – usuwane
          po wylogowaniu.
          Strona płatności operatora (Stripe) może stosować własne pliki cookies, zgodnie z polityką tego operatora.
        </p>
      </section>

      <section class="space-y-2">
        <h2 class="text-lg font-semibold text-slate-900">14. Zmiany polityki prywatności</h2>
        <p>
          Polityka prywatności może być aktualizowana, np. w związku ze zmianą przepisów lub funkcji Aplikacji.
          O istotnych zmianach poinformujemy użytkowników w Aplikacji lub drogą e-mailową. Aktualna wersja jest zawsze
          dostępna na tej stronie.
        </p>
      </section>
    </article>
  `,
})
export class PrivacyPolicyComponent {
  protected readonly app = APP_INFO;
  private readonly auth = inject(AuthService);

  protected backLink(): string {
    return this.auth.isAuthenticated() ? this.auth.homeRoute() : '/login';
  }
}
