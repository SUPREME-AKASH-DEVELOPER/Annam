import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { api, loadSession, saveSession } from "./api";
import type { Session } from "./types";

interface AuthValue {
  session: Session | null;
  ready: boolean;
  signIn: (email: string, password: string) => Promise<Session>;
  /** Create an organisation and its first user, then sign in as them. */
  signUp: (payload: unknown) => Promise<Session>;
  signOut: () => void;
  /** Store a session the API just handed back, after a settings change. */
  applySession: (session: Session) => void;
  isBusiness: boolean;
  isNgo: boolean;
  isAdmin: boolean;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => loadSession());
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Confirm the stored token still works before trusting the saved session.
    let cancelled = false;
    const stored = loadSession();
    if (!stored) {
      setReady(true);
      return;
    }
    api
      .me()
      .then((fresh) => {
        if (cancelled) return;
        saveSession(fresh);
        setSession(fresh);
      })
      .catch(() => {
        if (cancelled) return;
        saveSession(null);
        setSession(null);
      })
      .finally(() => !cancelled && setReady(true));
    return () => {
      cancelled = true;
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const fresh = await api.login(email, password);
    saveSession(fresh);
    setSession(fresh);
    return fresh;
  }, []);

  const signUp = useCallback(async (payload: unknown) => {
    const fresh = await api.register(payload);
    saveSession(fresh);
    setSession(fresh);
    return fresh;
  }, []);

  const applySession = useCallback((fresh: Session) => {
    saveSession(fresh);
    setSession(fresh);
  }, []);

  const signOut = useCallback(() => {
    saveSession(null);
    setSession(null);
  }, []);

  const value = useMemo<AuthValue>(
    () => ({
      session,
      ready,
      signIn,
      signUp,
      signOut,
      applySession,
      isBusiness: session?.organization?.kind === "business",
      isNgo: session?.organization?.kind === "ngo",
      isAdmin: session?.user?.role === "admin",
    }),
    [session, ready, signIn, signUp, signOut, applySession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
