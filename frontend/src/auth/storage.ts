import type { User } from "../api/types";

// The access token is kept in localStorage so a page reload keeps you signed in. Trade-off:
// any script running on this origin could read it, so the app renders no untrusted HTML.
// Tokens are short-lived (60 min; guests 24 h) and every request is re-checked by the API.
const KEY = "careermatch.session";

export interface Session {
  token: string;
  expiresAt: string;
  user: User | null;
}

export function loadSession(now = Date.now()): Session | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const session = JSON.parse(raw) as Session;
    if (!session.token || new Date(session.expiresAt).getTime() <= now) {
      localStorage.removeItem(KEY);
      return null;
    }
    return session;
  } catch {
    localStorage.removeItem(KEY);
    return null;
  }
}

export function saveSession(session: Session): void {
  localStorage.setItem(KEY, JSON.stringify(session));
}

export function clearSession(): void {
  localStorage.removeItem(KEY);
}
