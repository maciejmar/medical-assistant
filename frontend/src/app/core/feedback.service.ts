import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable } from 'rxjs';

/** Priorytet kafelka: 1 = drobny … 5 = krytyczny. */
export type FeedbackPriority = 1 | 2 | 3 | 4 | 5;

export interface FeedbackNote {
  id: number;
  user_id: number;
  author_name: string;
  author_email: string;
  title: string;
  content: string;
  priority: FeedbackPriority;
  created_at: string;
  updated_at: string;
  mine: boolean;
}

export interface FeedbackUserAccess {
  user_id: number;
  full_name: string;
  email: string;
  enabled: boolean;
  count: number;
}

export interface FeedbackAuthor {
  user_id: number;
  full_name: string;
  email: string;
  count: number;
}

/**
 * Poziomy ważności od najniższego: kolor kafelka przechodzi od niebieskiego przez odcienie
 * czerwieni do czerwonawego tła (tło półprzezroczyste – tekst zawsze czytelny).
 */
export const PRIORITIES: { value: FeedbackPriority; label: string; tile: string; button: string }[] = [
  { value: 1, label: 'Drobny', tile: 'border-blue-400 bg-blue-400/10', button: 'border-blue-400 bg-blue-400/20 text-blue-900' },
  { value: 2, label: 'Niski', tile: 'border-indigo-400 bg-indigo-400/15', button: 'border-indigo-400 bg-indigo-400/25 text-indigo-900' },
  { value: 3, label: 'Średni', tile: 'border-pink-400 bg-pink-400/15', button: 'border-pink-400 bg-pink-400/25 text-pink-900' },
  { value: 4, label: 'Wysoki', tile: 'border-rose-500 bg-rose-500/20', button: 'border-rose-500 bg-rose-500/30 text-rose-950' },
  { value: 5, label: 'Krytyczny', tile: 'border-red-600 bg-red-600/25', button: 'border-red-600 bg-red-600/35 text-red-950' },
];

export function priorityOf(value: number) {
  return PRIORITIES.find((p) => p.value === value) ?? PRIORITIES[2];
}

@Injectable({ providedIn: 'root' })
export class FeedbackService {
  private readonly http = inject(HttpClient);

  /** Czy zakładka „Uwagi” jest dostępna dla zalogowanego (admin może ją wyłączyć lekarzowi). */
  readonly enabled = signal(false);

  refreshAccess(): void {
    this.http.get<{ enabled: boolean }>('/api/feedback/access').subscribe({
      next: ({ enabled }) => this.enabled.set(enabled),
      error: () => this.enabled.set(false),
    });
  }

  mine(): Observable<FeedbackNote[]> {
    return this.http.get<FeedbackNote[]>('/api/feedback');
  }

  create(note: { title?: string; content?: string; priority?: FeedbackPriority }): Observable<FeedbackNote> {
    return this.http.post<FeedbackNote>('/api/feedback', note);
  }

  update(id: number, patch: { title?: string; content?: string; priority?: FeedbackPriority }): Observable<FeedbackNote> {
    return this.http.patch<FeedbackNote>(`/api/feedback/${id}`, patch);
  }

  remove(id: number): Observable<void> {
    return this.http.delete<void>(`/api/feedback/${id}`);
  }

  // --- administrator ---

  all(filters: { user_id?: number | null; priority?: number | null } = {}): Observable<FeedbackNote[]> {
    const params: Record<string, string> = {};
    if (filters.user_id) {
      params['user_id'] = String(filters.user_id);
    }
    if (filters.priority) {
      params['priority'] = String(filters.priority);
    }
    return this.http.get<FeedbackNote[]>('/api/admin/feedback', { params });
  }

  accessList(): Observable<FeedbackUserAccess[]> {
    return this.http.get<FeedbackUserAccess[]>('/api/admin/feedback/access');
  }

  setAccess(userId: number, enabled: boolean): Observable<{ enabled: boolean }> {
    return this.http.put<{ enabled: boolean }>(`/api/admin/feedback/access/${userId}`, { enabled });
  }

  authors(): Observable<FeedbackAuthor[]> {
    return this.http.get<FeedbackAuthor[]>('/api/admin/feedback/authors');
  }
}
