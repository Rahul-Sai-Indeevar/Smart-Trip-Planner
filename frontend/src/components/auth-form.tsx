"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Eye,
  EyeOff,
  Info,
  Lock,
  Mail,
  Sparkles,
} from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui";
import { cn, safeNextPath } from "@/lib/utils";

type Mode = "signin" | "signup";

interface AuthFormProps {
  next?: string | null;
  onSuccess?: () => void;
  showGuestLink?: boolean;
  className?: string;
}

const EMAIL_PATTERN = /^\S+@\S+\.\S+$/;

export function AuthForm({
  next,
  onSuccess,
  showGuestLink = true,
  className,
}: AuthFormProps) {
  const router = useRouter();
  const idPrefix = useId();
  const { configured, signIn, signUp, signInWithMagicLink } = useAuth();

  const [mode, setMode] = useState<Mode>("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState<"password" | "magic" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const destination = safeNextPath(next);

  const switchMode = (nextMode: Mode) => {
    setMode(nextMode);
    setError(null);
    setMessage(null);
    setConfirmPassword("");
  };

  const finishSignIn = () => {
    onSuccess?.();
    router.push(destination);
    router.refresh();
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setMessage(null);
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError("Enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Use a password with at least 8 characters.");
      return;
    }
    if (mode === "signup" && password !== confirmPassword) {
      setError("The passwords do not match yet.");
      return;
    }

    setSubmitting("password");
    const result =
      mode === "signin"
        ? await signIn(email, password)
        : await signUp(email, password);
    setSubmitting(null);

    if (result.error) {
      setError(result.error);
      return;
    }
    if (result.needsConfirmation) {
      setMessage(result.message ?? "Check your inbox to confirm your email.");
      return;
    }
    finishSignIn();
  };

  const handleMagicLink = async () => {
    setError(null);
    setMessage(null);
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError("Enter your email address first and we'll send a one-time link.");
      return;
    }
    setSubmitting("magic");
    const result = await signInWithMagicLink(email, destination);
    setSubmitting(null);
    if (result.error) {
      setError(result.error);
      return;
    }
    setMessage(result.message ?? "Check your inbox for a sign-in link.");
  };

  return (
    <div className={cn("w-full", className)}>
      <div className="mb-5 flex items-center justify-between gap-3">
        <div className="inline-flex rounded-full border border-line bg-surface-2/70 p-1">
          {(["signin", "signup"] as const).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => switchMode(option)}
              aria-pressed={mode === option}
              className={cn(
                "rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all",
                mode === option
                  ? "bg-foreground text-background shadow-sm"
                  : "text-muted hover:text-foreground",
              )}
            >
              {option === "signin" ? "Sign in" : "Create account"}
            </button>
          ))}
        </div>
        <span className="hidden items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-muted sm:inline-flex">
          <Lock className="h-3 w-3" aria-hidden="true" />
          private by default
        </span>
      </div>

      {!configured ? (
        <div className="mb-4 flex items-start gap-2.5 rounded-2xl border border-gold/30 bg-gold-soft/70 p-3.5 text-xs leading-relaxed text-foreground">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-gold" aria-hidden="true" />
          <p>
            Accounts are not connected on this deployment yet. You can still plan
            as a guest, compare routes and export your itinerary. Saving and
            sharing unlock once Supabase Auth is configured.
          </p>
        </div>
      ) : null}

      <form onSubmit={handleSubmit} className="space-y-3.5" noValidate>
        <div>
          <label
            htmlFor={`${idPrefix}-email`}
            className="mb-1.5 block text-xs font-semibold text-muted"
          >
            Email address
          </label>
          <div className="relative">
            <Mail
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
              aria-hidden="true"
            />
            <input
              id={`${idPrefix}-email`}
              type="email"
              inputMode="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              className="field-input !pl-10"
              disabled={!configured}
            />
          </div>
        </div>

        <div>
          <label
            htmlFor={`${idPrefix}-password`}
            className="mb-1.5 block text-xs font-semibold text-muted"
          >
            Password
          </label>
          <div className="relative">
            <Lock
              className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
              aria-hidden="true"
            />
            <input
              id={`${idPrefix}-password`}
              type={showPassword ? "text" : "password"}
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              required
              minLength={8}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="At least 8 characters"
              className="field-input !pl-10 !pr-11"
              disabled={!configured}
            />
            <button
              type="button"
              onClick={() => setShowPassword((value) => !value)}
              className="absolute right-2.5 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
          {mode === "signup" ? (
            <p className="mt-1.5 text-[11px] text-muted">
              Use 8+ characters. We never store your password — Supabase Auth does.
            </p>
          ) : null}
        </div>

        <AnimatePresence initial={false}>
          {mode === "signup" ? (
            <motion.div
              key="confirm-password"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-hidden"
            >
              <label
                htmlFor={`${idPrefix}-confirm`}
                className="mb-1.5 block text-xs font-semibold text-muted"
              >
                Confirm password
              </label>
              <div className="relative">
                <Lock
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
                  aria-hidden="true"
                />
                <input
                  id={`${idPrefix}-confirm`}
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  placeholder="Repeat your password"
                  className="field-input !pl-10"
                  disabled={!configured}
                />
              </div>
            </motion.div>
          ) : null}
        </AnimatePresence>

        <AnimatePresence initial={false}>
          {error ? (
            <motion.p
              key="error"
              role="alert"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="rounded-xl border border-danger/25 bg-danger-soft px-3.5 py-2.5 text-xs leading-relaxed text-danger"
            >
              {error}
            </motion.p>
          ) : null}
          {message ? (
            <motion.p
              key="message"
              role="status"
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="rounded-xl border border-sage/25 bg-sage-soft px-3.5 py-2.5 text-xs leading-relaxed text-sage"
            >
              {message}
            </motion.p>
          ) : null}
        </AnimatePresence>

        <Button
          type="submit"
          size="lg"
          className="w-full"
          loading={submitting === "password"}
          disabled={!configured || submitting !== null}
        >
          {submitting === "password" ? (
            mode === "signin" ? "Signing in…" : "Creating account…"
          ) : (
            <>
              {mode === "signin" ? "Sign in to your trips" : "Create my account"}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </>
          )}
        </Button>
      </form>

      <div className="my-4 flex items-center gap-3">
        <span className="h-px flex-1 bg-line" />
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted">
          or passwordless
        </span>
        <span className="h-px flex-1 bg-line" />
      </div>

      <Button
        type="button"
        variant="secondary"
        size="lg"
        className="w-full"
        loading={submitting === "magic"}
        disabled={!configured || submitting !== null}
        onClick={handleMagicLink}
      >
        {submitting === "magic" ? (
          "Sending magic link…"
        ) : (
          <>
            <Sparkles className="h-4 w-4 text-accent" aria-hidden="true" />
            Email me a one-time sign-in link
          </>
        )}
      </Button>

      {showGuestLink ? (
        <p className="mt-4 text-center text-xs text-muted">
          Just exploring?{" "}
          <Link
            href="/plan"
            className="font-semibold text-foreground underline decoration-accent/60 decoration-2 underline-offset-4 hover:text-accent"
          >
            Plan as a guest
          </Link>{" "}
          — no account needed until you save.
        </p>
      ) : null}

      {mode === "signup" ? (
        <p className="mt-3 text-center text-[11px] leading-relaxed text-muted">
          By creating an account you agree to keep shared itineraries respectful
          and accurate. Demo public trips on the map are editorial examples.
        </p>
      ) : null}
    </div>
  );
}
