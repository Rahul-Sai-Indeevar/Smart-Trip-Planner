"use client";

import type { Session, User } from "@supabase/supabase-js";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { getSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase";
import { safeNextPath } from "@/lib/utils";

interface AuthActionResult {
  error?: string;
  message?: string;
  needsConfirmation?: boolean;
}

interface AuthContextValue {
  user: User | null;
  session: Session | null;
  loading: boolean;
  configured: boolean;
  signIn: (email: string, password: string) => Promise<AuthActionResult>;
  signUp: (email: string, password: string) => Promise<AuthActionResult>;
  signInWithMagicLink: (email: string, next?: string) => Promise<AuthActionResult>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function friendlyAuthError(message: string | undefined): string {
  const text = (message || "").toLowerCase();
  if (text.includes("invalid login credentials")) {
    return "That email and password combination did not match. Try again or send yourself a magic link.";
  }
  if (text.includes("email not confirmed")) {
    return "Please confirm your email using the link we sent, then sign in.";
  }
  if (text.includes("already registered") || text.includes("already been registered")) {
    return "An account with this email already exists. Sign in instead, or use a magic link.";
  }
  if (text.includes("rate limit") || text.includes("too many")) {
    return "Too many attempts. Please wait a minute and try again.";
  }
  if (text.includes("password")) {
    return "Use a password with at least 8 characters.";
  }
  return "We couldn't complete sign-in right now. Please try again.";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const configured = isSupabaseConfigured();
  const [loading, setLoading] = useState(configured);

  useEffect(() => {
    const client = getSupabaseBrowserClient();
    if (!client) return;
    let active = true;
    client.auth.getSession().then(({ data }) => {
      if (!active) return;
      setSession(data.session ?? null);
      setUser(data.session?.user ?? null);
      setLoading(false);
    });
    const { data: listener } = client.auth.onAuthStateChange(
      (_event, nextSession) => {
        if (!active) return;
        setSession(nextSession ?? null);
        setUser(nextSession?.user ?? null);
        setLoading(false);
      },
    );
    return () => {
      active = false;
      listener.subscription.unsubscribe();
    };
  }, []);

  const signIn = useCallback(
    async (email: string, password: string): Promise<AuthActionResult> => {
      const client = getSupabaseBrowserClient();
      if (!client) {
        return { error: "Sign-in is not configured on this deployment yet." };
      }
      const { error } = await client.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (error) return { error: friendlyAuthError(error.message) };
      return {};
    },
    [],
  );

  const signUp = useCallback(
    async (email: string, password: string): Promise<AuthActionResult> => {
      const client = getSupabaseBrowserClient();
      if (!client) {
        return { error: "Sign-in is not configured on this deployment yet." };
      }
      if (password.length < 8) {
        return { error: "Use a password with at least 8 characters." };
      }
      const { data, error } = await client.auth.signUp({
        email: email.trim(),
        password,
        options: {
          emailRedirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent("/plan")}`,
        },
      });
      if (error) return { error: friendlyAuthError(error.message) };
      if (!data.session) {
        return {
          needsConfirmation: true,
          message:
            "Check your inbox to confirm your email, then sign in. You can keep planning as a guest in the meantime.",
        };
      }
      return {};
    },
    [],
  );

  const signInWithMagicLink = useCallback(
    async (email: string, next?: string): Promise<AuthActionResult> => {
      const client = getSupabaseBrowserClient();
      if (!client) {
        return { error: "Sign-in is not configured on this deployment yet." };
      }
      const redirectTo = `${window.location.origin}/auth/callback?next=${encodeURIComponent(safeNextPath(next))}`;
      const { error } = await client.auth.signInWithOtp({
        email: email.trim(),
        options: { emailRedirectTo: redirectTo },
      });
      if (error) return { error: friendlyAuthError(error.message) };
      return { message: "Check your inbox for a one-time sign-in link." };
    },
    [],
  );

  const signOut = useCallback(async () => {
    const client = getSupabaseBrowserClient();
    if (!client) return;
    await client.auth.signOut();
    setUser(null);
    setSession(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      session,
      loading,
      configured,
      signIn,
      signUp,
      signInWithMagicLink,
      signOut,
    }),
    [user, session, loading, configured, signIn, signUp, signInWithMagicLink, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
