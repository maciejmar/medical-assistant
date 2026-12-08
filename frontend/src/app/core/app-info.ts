/**
 * Dane marki i operatora aplikacji w jednym miejscu – zmiana nazwy aplikacji lub danych firmy
 * wymaga edycji tylko tego pliku (navbar, logowanie, stopka, polityka prywatności).
 */
export const APP_INFO = {
  /** Nazwa aplikacji wyświetlana w interfejsie i w dokumentach (np. polityce prywatności). */
  appName: 'Miologopeda',
  /** Skrócona nazwa firmy – operatora i administratora danych. */
  companyName: 'Webaby',
  /**
   * Pełne dane rejestrowe firmy (nazwa prawna, adres, NIP/KRS). Puste = sekcja pokazuje tylko
   * nazwę firmy i kontakt; uzupełnij przed publikacją ostatecznej wersji polityki.
   */
  companyLegalDetails: '',
  companyWebsite: 'https://webaby.io',
  contactEmail: 'contact@webaby.io',
  /** Data, od której obowiązuje bieżąca wersja polityki prywatności (DD.MM.RRRR). */
  privacyPolicyDate: '08.12.2026',
} as const;
