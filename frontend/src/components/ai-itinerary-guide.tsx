"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, useReducedMotion } from "framer-motion";
import {
  Check,
  ExternalLink,
  Info,
  Lock,
  MapPin,
  Sparkles,
} from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { Button } from "@/components/ui";
import { ApiError, generateAiItinerary } from "@/lib/api";
import type { AiItineraryResponse, TripRequest } from "@/lib/types";
import { safeHttpUrl } from "@/lib/utils";

interface AiItineraryGuideProps {
  request: TripRequest;
  optionId: string;
  className?: string;
}

export function AiItineraryGuide({
  request,
  optionId,
  className,
}: AiItineraryGuideProps) {
  const auth = useAuth();
  const pathname = usePathname();
  const reduceMotion = useReducedMotion();
  const headingId = useId();
  const accessToken = auth.session?.access_token ?? null;
  const signInHref = `/login?next=${encodeURIComponent(pathname || "/plan")}`;
  const requestKey = JSON.stringify(request);
  const currentKey = `${optionId}:${requestKey}`;

  const [result, setResult] = useState<{
    key: string;
    guide: AiItineraryResponse;
  } | null>(null);
  const [errorState, setErrorState] = useState<{
    key: string;
    message: string;
    needsSignIn: boolean;
  } | null>(null);
  const [loadingKey, setLoadingKey] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const guide = result?.key === currentKey ? result.guide : null;
  const error = errorState?.key === currentKey ? errorState : null;
  const needsSignIn = error?.needsSignIn ?? false;
  const loading = loadingKey === currentKey;

  useEffect(() => {
    abortRef.current?.abort();
  }, [currentKey]);

  useEffect(() => {
    return () => abortRef.current?.abort();
  }, []);

  const handleGenerate = async () => {
    if (!accessToken) {
      setErrorState({
        key: currentKey,
        message: "Sign in to generate an AI day-by-day guide.",
        needsSignIn: true,
      });
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoadingKey(currentKey);
    setErrorState(null);
    setResult(null);
    try {
      const next = await generateAiItinerary(
        { request, option_id: optionId },
        accessToken,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setResult({ key: currentKey, guide: next });
    } catch (reason: unknown) {
      if (reason instanceof DOMException && reason.name === "AbortError") return;
      const authFailure = reason instanceof ApiError && reason.status === 401;
      setErrorState({
        key: currentKey,
        message:
          reason instanceof Error
            ? reason.message
            : "Unable to generate an AI guide right now.",
        needsSignIn: authFailure,
      });
    } finally {
      setLoadingKey((value) => (value === currentKey ? null : value));
    }
  };

  return (
    <section
      aria-labelledby={headingId}
      className={`overflow-hidden rounded-3xl border border-line bg-surface ${className ?? ""}`}
    >
      <div className="relative border-b border-line bg-gradient-to-br from-surface via-surface to-sage-soft/50 p-5">
        <div className="pointer-events-none absolute -right-8 -top-10 h-28 w-28 rounded-full bg-accent/10 blur-2xl" />
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-2xl bg-accent/12 text-accent">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            </span>
            <div>
              <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-muted">
                Optional AI layer
              </p>
              <h2
                id={headingId}
                className="mt-0.5 font-display text-2xl font-semibold leading-tight tracking-tight"
              >
                AI day-by-day guide
              </h2>
              <p className="mt-1 max-w-lg text-xs leading-relaxed text-muted">
                Grounded in this validated route, planned stops and stored
                destination notes. Stops, stays and activities stay in sync with
                your plan.
              </p>
            </div>
          </div>
          {guide ? (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              loading={loading}
              onClick={handleGenerate}
            >
              {loading ? "Refreshing…" : "Refresh guide"}
            </Button>
          ) : null}
        </div>
      </div>

      <div className="space-y-4 p-5">
        {!guide ? (
          <div className="rounded-2xl border border-dashed border-line bg-background/40 p-4">
            {!auth.configured ? (
              <p className="text-xs leading-relaxed text-muted">
                AI guides need Supabase sign-in configured on this deployment.
                Your route, budget breakdown and destination notes above are
                still complete without it.
              </p>
            ) : auth.loading ? (
              <p className="text-xs leading-relaxed text-muted">
                Checking your sign-in session…
              </p>
            ) : !accessToken ? (
              <>
                <p className="flex items-start gap-2 text-xs leading-relaxed text-muted">
                  <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage" aria-hidden="true" />
                  Sign in to generate an optional AI guide for this route.
                  Planning, comparing options, sharing and exporting stay
                  available without an account.
                </p>
                <Link
                  href={signInHref}
                  className="mt-3 inline-flex h-9 items-center justify-center rounded-xl bg-accent px-4 text-xs font-bold text-accent-foreground shadow-[0_10px_24px_-12px_color-mix(in_srgb,var(--accent)_75%,transparent)] transition-all hover:brightness-105"
                >
                  Sign in to generate
                </Link>
              </>
            ) : (
              <>
                <p className="text-xs leading-relaxed text-muted">
                  Generate a structured day-by-day note using Gemini. It can
                  only work with this route&apos;s stops, stays and planned
                  activities; raw HTML and invented prices are rejected.
                </p>
                <Button
                  type="button"
                  size="md"
                  className="mt-3"
                  loading={loading}
                  onClick={handleGenerate}
                >
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  {loading ? "Building your guide…" : "Generate AI guide"}
                </Button>
              </>
            )}
            {error ? (
              <div className="mt-3" role="alert">
                <p className="text-[11px] leading-relaxed text-muted">
                  {error.message}
                </p>
                {needsSignIn || (!accessToken && auth.configured) ? (
                  <Link
                    href={signInHref}
                    className="mt-2 inline-flex text-xs font-semibold text-sage underline decoration-sage/30 underline-offset-4 hover:text-foreground"
                  >
                    Sign in to continue
                  </Link>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : (
          <motion.div
            initial={reduceMotion ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: reduceMotion ? 0.01 : 0.25, ease: "easeOut" }}
            className="space-y-4"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[9px] font-bold uppercase tracking-[0.1em] ${
                  guide.generated_by === "gemini"
                    ? "bg-sage-soft text-sage"
                    : "bg-gold-soft text-gold"
                }`}
              >
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                {guide.generated_by === "gemini"
                  ? "Gemini · grounded"
                  : "Planner summary"}
              </span>
              <span className="rounded-full border border-line bg-background/50 px-2.5 py-1 font-mono text-[9px] font-semibold uppercase tracking-[0.08em] text-muted">
                {guide.option_label}
              </span>
              {guide.cached ? (
                <span className="rounded-full border border-line bg-background/50 px-2.5 py-1 font-mono text-[9px] font-semibold uppercase tracking-[0.08em] text-muted">
                  cached
                </span>
              ) : null}
            </div>

            {guide.notice ? (
              <p
                role="status"
                className="flex items-start gap-2 rounded-2xl border border-gold/30 bg-gold-soft/60 px-3.5 py-2.5 text-[11px] leading-relaxed text-foreground"
              >
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold" aria-hidden="true" />
                {guide.notice}
              </p>
            ) : null}

            <div>
              <h3 className="font-display text-2xl font-semibold leading-tight tracking-tight">
                {guide.headline}
              </h3>
              <p className="mt-1.5 text-sm leading-relaxed text-foreground/85">
                {guide.overview}
              </p>
            </div>

            <ol className="space-y-2.5">
              {guide.days.map((day) => (
                <li
                  key={day.day}
                  className="rounded-2xl border border-line bg-background/40 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex items-start gap-3">
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-accent/12 font-mono text-[10px] font-bold uppercase tracking-[0.04em] text-accent">
                        D{day.day}
                      </span>
                      <div>
                        <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-muted">
                          <MapPin className="h-3 w-3" aria-hidden="true" />
                          Day {day.day} · {day.city}
                        </p>
                        <h4 className="mt-0.5 text-sm font-bold leading-snug">
                          {day.title}
                        </h4>
                      </div>
                    </div>
                    <span className="rounded-full border border-line bg-surface px-2 py-0.5 text-[10px] text-muted">
                      Stay: {day.accommodation}
                    </span>
                  </div>
                  <p className="mt-2.5 text-xs leading-relaxed text-foreground/85">
                    {day.summary}
                  </p>
                  {day.activities.length > 0 ? (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {day.activities.map((activity) => (
                        <span
                          key={activity}
                          className="inline-flex items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 text-[10px] font-semibold text-foreground/85"
                        >
                          <Check className="h-3 w-3 text-sage" aria-hidden="true" />
                          {activity}
                        </span>
                      ))}
                    </div>
                  ) : null}
                  {day.tip ? (
                    <p className="mt-2.5 text-[11px] leading-relaxed text-muted">
                      {day.tip}
                    </p>
                  ) : null}
                </li>
              ))}
            </ol>

            {guide.sources.length > 0 ? (
              <div className="rounded-2xl border border-line bg-background/40 p-3.5">
                <p className="font-mono text-[9px] font-bold uppercase tracking-[0.16em] text-muted">
                  Grounding sources
                </p>
                <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5">
                  {guide.sources.map((source) => {
                    const href = safeHttpUrl(source.url);
                    return (
                      <li key={`${source.city}-${source.url}`} className="text-[11px]">
                        {href ? (
                          <a
                            href={href}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 font-semibold text-sage underline decoration-sage/30 underline-offset-4 hover:text-foreground"
                          >
                            {source.label}
                            <ExternalLink className="h-3 w-3" aria-hidden="true" />
                          </a>
                        ) : (
                          <span className="text-muted">{source.label}</span>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ) : null}

            <p className="text-[10px] leading-relaxed text-muted">
              {guide.pricing_note}
            </p>
          </motion.div>
        )}
      </div>
    </section>
  );
}
