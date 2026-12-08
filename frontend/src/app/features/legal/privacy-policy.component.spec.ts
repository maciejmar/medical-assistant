import { provideHttpClient } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { APP_INFO } from '../../core/app-info';
import { PrivacyPolicyComponent } from './privacy-policy.component';

describe('PrivacyPolicyComponent', () => {
  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      imports: [PrivacyPolicyComponent],
      providers: [provideRouter([]), provideHttpClient()],
    });
  });

  it('pokazuje nazwę aplikacji i firmy z APP_INFO oraz kontakt', () => {
    const fixture = TestBed.createComponent(PrivacyPolicyComponent);
    fixture.detectChanges();
    const el: HTMLElement = fixture.nativeElement;
    expect(el.querySelector('h1')?.textContent).toContain(APP_INFO.appName);
    expect(el.textContent).toContain(APP_INFO.companyName);
    const mail = el.querySelector('a[href^="mailto:"]') as HTMLAnchorElement;
    expect(mail.getAttribute('href')).toBe(`mailto:${APP_INFO.contactEmail}`);
  });

  it('bez logowania link powrotu prowadzi do logowania', () => {
    const fixture = TestBed.createComponent(PrivacyPolicyComponent);
    fixture.detectChanges();
    const back = fixture.nativeElement.querySelector('header a') as HTMLAnchorElement;
    expect(back.getAttribute('href')).toBe('/login');
  });
});
