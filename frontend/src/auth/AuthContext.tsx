import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { configureAuth } from "../api/client";
import { authApi } from "../api/endpoints";
import type { User } from "../api/types";
import { clearSession, loadSession, saveSession, type Session } from "./storage";

interface AuthState {
  user: User | null;
  /** True until a stored session has been checked against the API. */
  initializing: boolean;
  /** Why the user was signed out (shown on the login page), if not by choice. */
  notice: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  startGuest: () => Promise<void>;
  /** Registers the current guest in place: same account, all data kept. */
  convertGuest: (email: string, password: string) => Promise<void>;
  logout: (notice?: string) => void;
  clearNotice: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

const EXPIRED = "Your session has ended. Please sign in again.";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => loadSession());
  const [initializing, setInitializing] = useState(() => loadSession() !== null);
  const [notice, setNotice] = useState<string | null>(null);

  const logout = useCallback((reason?: string) => {
    clearSession();
    setSession(null);
    setNotice(reason ?? null);
  }, []);

  const begin = useCallback((token: string, expiresAt: string, user: User) => {
    const next = { token, expiresAt, user };
    saveSession(next);
    setSession(next);
    setNotice(null);
  }, []);

  const signIn = useCallback(
    async (email: string, password: string) => {
      const token = await authApi.login(email, password);
      // Store the token first so the /me call below is authenticated.
      saveSession({ token: token.access_token, expiresAt: token.expires_at, user: null });
      try {
        begin(token.access_token, token.expires_at, await authApi.me());
      } catch (error) {
        clearSession();
        throw error;
      }
    },
    [begin],
  );

  // The API client reads the token from storage on every call (so it's never stale) and reports
  // 401s here, which ends the session everywhere in the app.
  useEffect(() => {
    configureAuth({
      getToken: () => loadSession()?.token ?? null,
      onUnauthorized: () => logout(EXPIRED),
    });
  }, [logout]);

  // Re-validate a stored session once (the account may have been deleted or the guest purged).
  useEffect(() => {
    const stored = loadSession();
    if (!stored) return;
    authApi
      .me()
      .then((user) => {
        const refreshed = { ...stored, user };
        saveSession(refreshed);
        setSession(refreshed);
      })
      .catch(() => {
        // 401 is handled by onUnauthorized; network errors keep the cached session.
      })
      .finally(() => setInitializing(false));
  }, []);

  // Sign out exactly when the token expires, even if the tab stays open.
  useEffect(() => {
    if (!session) return;
    const ms = new Date(session.expiresAt).getTime() - Date.now();
    const timer = window.setTimeout(() => logout(EXPIRED), Math.max(0, Math.min(ms, 2 ** 31 - 1)));
    return () => window.clearTimeout(timer);
  }, [session, logout]);

  const value = useMemo<AuthState>(
    () => ({
      user: session?.user ?? null,
      initializing,
      notice,
      login: async (email, password) => {
        await signIn(email, password);
      },
      register: async (email, password) => {
        await authApi.register(email, password);
        await signIn(email, password);
      },
      startGuest: async () => {
        const guest = await authApi.guest();
        begin(guest.access_token, guest.expires_at, guest.user);
      },
      convertGuest: async (email, password) => {
        const converted = await authApi.convertGuest(email, password);
        begin(converted.access_token, converted.expires_at, converted.user);
      },
      logout: (reason?: string) => logout(reason),
      clearNotice: () => setNotice(null),
    }),
    [session, initializing, notice, begin, logout, signIn],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
