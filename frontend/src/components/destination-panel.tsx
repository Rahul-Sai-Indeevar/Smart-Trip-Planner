"use client";

import Link from "next/link";
import Image from "next/image";
import { motion, useReducedMotion } from "framer-motion";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Compass,
  ExternalLink,
  Plus,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ModeIcon } from "@/components/mode-icon";
import { Button, Spinner } from "@/components/ui";
import { getLocationInfo } from "@/lib/api";
import { MODE_META } from "@/lib/constants";
import type { LocationInfo } from "@/lib/types";
import { formatDate, formatINR, safeHttpUrl } from "@/lib/utils";

interface DestinationPanelProps {
  placeName: string;
  onClose: () => void;
  onPlanFrom: (name: string) => void;
  onAddStop: (name: string) => void;
  isSource: boolean;
  isDestination: boolean;
  canAddStop: boolean;
}

export function DestinationPanel({
  placeName,
  onClose,
  onPlanFrom,
  onAddStop,
  isSource,
  isDestination,
  canAddStop,
}: DestinationPanelProps) {
  const reduceMotion = useReducedMotion();
  const auth = useAuth();
  const accessToken = auth.session?.access_token ?? null;
  const [info, setInfo] = useState<LocationInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [photoIndex, setPhotoIndex] = useState(0);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getLocationInfo(placeName, { includeAi: false }, controller.signal)
      .then((data) => {
        setAiError(null);
        setInfo(data);
        setLoading(false);
      })
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        setError(
          reason instanceof Error
            ? reason.message
            : "Unable to load this destination right now.",
        );
        setLoading(false);
      });
    return () => controller.abort();
  }, [placeName, reloadToken]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const handleAiNote = async () => {
    if (!accessToken) {
      setAiError("Sign in to generate an AI travel note.");
      return;
    }
    setAiLoading(true);
    setAiError(null);
    try {
      const updated = await getLocationInfo(placeName, {
        includeAi: true,
        accessToken,
      });
      setInfo(updated);
      if (!updated.ai_pitch) {
        setAiError(
          updated.ai_notice ??
            "An AI note is not available right now. The stored description above has you covered.",
        );
      }
    } catch (reason: unknown) {
      setAiError(
        reason instanceof Error
          ? reason.message
          : "An AI note is not available right now.",
      );
    } finally {
      setAiLoading(false);
    }
  };

  const images = info?.images ?? [];
  const safeIndex = images.length > 0 ? photoIndex % images.length : 0;
  const currentImage = images[safeIndex] ?? null;
  const photoSrc = currentImage
    ? safeHttpUrl(currentImage.thumb_url) ?? safeHttpUrl(currentImage.url)
    : null;
  const captionText = currentImage?.caption || currentImage?.alt_text || null;
  const sourceUrl = safeHttpUrl(currentImage?.source_page_url);
  const licenseUrl = safeHttpUrl(currentImage?.license_url);
  const infoSourceUrl = safeHttpUrl(info?.source_url);

  const addDisabled = isSource || isDestination || !canAddStop;
  const addLabel = isSource
    ? "Starting city"
    : isDestination
      ? "Stop added"
      : !canAddStop
        ? "8 stops is the max"
        : "Add stop";

  return (
    <motion.aside
      initial={{ opacity: 0, x: reduceMotion ? 0 : 28 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: reduceMotion ? 0 : 24 }}
      transition={{ duration: reduceMotion ? 0.01 : 0.24, ease: "easeOut" }}
      aria-label={`${placeName} destination details`}
      className="pointer-events-auto fixed inset-x-3 bottom-3 top-20 z-[1100] flex flex-col overflow-hidden rounded-3xl border border-line bg-surface shadow-[0_30px_70px_-24px_rgb(var(--shadow-color)/0.65)] sm:absolute sm:inset-y-3 sm:left-auto sm:right-3 sm:top-3 sm:w-[390px]"
    >
      <div className="relative h-52 shrink-0 overflow-hidden bg-surface-2 sm:h-56">
        {photoSrc ? (
          <Image
            key={photoSrc}
            src={photoSrc}
            alt={currentImage?.alt_text || `${placeName} view`}
            fill
            sizes="(max-width: 640px) 100vw, 390px"
            className="object-cover"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-sage-soft via-surface-2 to-gold-soft">
            <Compass className="h-12 w-12 text-sage/60" aria-hidden="true" />
          </div>
        )}
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-black/15" />

        <div className="absolute left-3 top-3 flex items-center gap-2">
          <span className="rounded-full border border-white/25 bg-black/40 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-white backdrop-blur">
            {info?.state ?? "India"}
          </span>
          {images.length > 1 ? (
            <span className="rounded-full border border-white/20 bg-black/35 px-2 py-1 font-mono text-[10px] text-white/90 backdrop-blur">
              {safeIndex + 1} / {images.length}
            </span>
          ) : null}
        </div>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close destination details"
          className="absolute right-3 top-3 grid h-9 w-9 place-items-center rounded-full border border-white/20 bg-black/40 text-white backdrop-blur transition-colors hover:bg-black/60"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>

        {images.length > 1 ? (
          <>
            <button
              type="button"
              aria-label="Previous photo"
              onClick={() =>
                setPhotoIndex((index) => (index - 1 + images.length) % images.length)
              }
              className="absolute left-3 top-1/2 grid h-9 w-9 -translate-y-1/2 place-items-center rounded-full border border-white/20 bg-black/40 text-white backdrop-blur transition-colors hover:bg-black/60"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-label="Next photo"
              onClick={() => setPhotoIndex((index) => (index + 1) % images.length)}
              className="absolute right-3 top-1/2 grid h-9 w-9 -translate-y-1/2 place-items-center rounded-full border border-white/20 bg-black/40 text-white backdrop-blur transition-colors hover:bg-black/60"
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </>
        ) : null}

        <div className="absolute bottom-3 left-4 right-4 flex items-end justify-between gap-3">
          <h2 className="font-display text-4xl font-semibold leading-none tracking-tight text-white drop-shadow-sm">
            {placeName}
          </h2>
          {info?.price_checked_at ? (
            <span className="shrink-0 rounded-full border border-white/20 bg-black/35 px-2 py-1 font-mono text-[9px] uppercase tracking-[0.12em] text-white/85 backdrop-blur">
              est. {formatDate(info.price_checked_at)}
            </span>
          ) : null}
        </div>
      </div>

      <div className="scroll-slim min-h-0 flex-1 overflow-y-auto p-5">
        {loading ? (
          <div className="space-y-3 py-2">
            <Spinner label="Opening destination notes…" />
            <div className="h-3 w-full animate-pulse rounded-full bg-surface-2" />
            <div className="h-3 w-11/12 animate-pulse rounded-full bg-surface-2" />
            <div className="h-3 w-8/12 animate-pulse rounded-full bg-surface-2" />
          </div>
        ) : error ? (
          <div role="alert" className="rounded-2xl border border-danger/25 bg-danger-soft p-4">
            <p className="text-sm font-semibold text-danger">
              We couldn’t load this destination.
            </p>
            <p className="mt-1 text-xs leading-relaxed text-danger/90">{error}</p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="mt-3"
              onClick={() => {
                setLoading(true);
                setError(null);
                setInfo(null);
                setAiError(null);
                setReloadToken((token) => token + 1);
              }}
            >
              Try again
            </Button>
          </div>
        ) : info ? (
          <div className="space-y-5">
            {currentImage ? (
              <div className="space-y-1.5">
                {captionText ? (
                  <p className="text-xs leading-relaxed text-foreground/90">
                    {captionText}
                  </p>
                ) : null}
                <p className="text-[11px] leading-relaxed text-muted">
                  Photo: {currentImage.author}
                  {licenseUrl ? (
                    <>
                      {" · "}
                      <a
                        href={licenseUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline decoration-line underline-offset-2 hover:text-foreground"
                      >
                        {currentImage.license_name}
                      </a>
                    </>
                  ) : (
                    <> · {currentImage.license_name}</>
                  )}
                  {sourceUrl ? (
                    <>
                      {" · "}
                      <a
                        href={sourceUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-0.5 underline decoration-line underline-offset-2 hover:text-foreground"
                      >
                        Wikimedia source
                        <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                      </a>
                    </>
                  ) : null}
                </p>
              </div>
            ) : null}

            <p className="text-sm leading-relaxed text-foreground/90">
              {info.description}
            </p>

            {infoSourceUrl ? (
              <a
                href={infoSourceUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-sage underline decoration-sage/30 underline-offset-4 hover:text-foreground"
              >
                Destination reference
                <ExternalLink className="h-3 w-3" aria-hidden="true" />
              </a>
            ) : null}

            <div className="rounded-2xl border border-line bg-surface-2/50 p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="grid h-7 w-7 place-items-center rounded-full bg-accent/12 text-accent">
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="text-xs font-bold">AI travel note</p>
                    <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                      optional · grounded in stored facts
                    </p>
                  </div>
                </div>
              </div>
              {info.ai_pitch ? (
                <p className="mt-3 text-sm leading-relaxed text-foreground/90">
                  {info.ai_pitch}
                </p>
              ) : !accessToken ? (
                <div className="mt-3">
                  {auth.loading ? (
                    <p className="text-xs leading-relaxed text-muted">
                      Checking your sign-in session…
                    </p>
                  ) : (
                    <>
                      <p className="text-xs leading-relaxed text-muted">
                        Sign in to generate an optional AI note from the stored
                        description. Guests can still read every detail and plan
                        a trip without an account.
                      </p>
                      {auth.configured ? (
                        <Link
                          href={`/login?next=${encodeURIComponent("/plan")}`}
                          className="mt-3 inline-flex h-8 items-center justify-center rounded-lg border border-line bg-surface px-3 text-xs font-semibold text-foreground transition-colors hover:bg-surface-2"
                        >
                          Sign in for AI notes
                        </Link>
                      ) : (
                        <p className="mt-2 text-[11px] leading-relaxed text-muted">
                          AI notes are not configured on this deployment.
                        </p>
                      )}
                    </>
                  )}
                  {aiError ? (
                    <p className="mt-2 text-[11px] leading-relaxed text-muted" role="status">
                      {aiError}
                    </p>
                  ) : null}
                </div>
              ) : (
                <div className="mt-3">
                  <p className="text-xs leading-relaxed text-muted">
                    Want a short editorial angle for this stop? Gemini will write
                    one using only the stored description above.
                  </p>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    className="mt-3"
                    loading={aiLoading}
                    onClick={handleAiNote}
                  >
                    {aiLoading ? "Writing a note…" : "Generate AI note"}
                  </Button>
                  {aiError ?? info.ai_notice ? (
                    <p className="mt-2 text-[11px] leading-relaxed text-muted" role="status">
                      {aiError ?? info.ai_notice}
                    </p>
                  ) : null}
                </div>
              )}
            </div>

            <section aria-labelledby="public-trips-heading">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h3
                  id="public-trips-heading"
                  className="font-mono text-[10px] font-bold uppercase tracking-[0.18em] text-muted"
                >
                  Routes through {placeName}
                </h3>
                <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[10px] text-muted">
                  {info.public_trips.length}
                </span>
              </div>
              {info.public_trips.length === 0 ? (
                <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-xs leading-relaxed text-muted">
                  No public demo routes pass through {placeName} yet. Start a plan
                  from here and make it your own.
                </p>
              ) : (
                <div className="space-y-3">
                  {info.public_trips.map((trip) => (
                    <article
                      key={trip.slug}
                      className="rounded-2xl border border-line bg-background/50 p-4"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <h4 className="font-display text-lg font-semibold leading-snug tracking-tight">
                          {trip.title}
                        </h4>
                        {trip.is_demo ? (
                          <span className="mt-0.5 shrink-0 rounded-full bg-gold-soft px-2 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.1em] text-gold">
                            demo
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-muted">
                        {trip.summary}
                      </p>
                      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-[11px] text-muted">
                        <span>{trip.author_name}</span>
                        <span aria-hidden="true">·</span>
                        <span>{trip.days} days</span>
                        <span aria-hidden="true">·</span>
                        <span>{formatINR(trip.budget_inr)}</span>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {trip.travel_modes.map((mode) => (
                          <span
                            key={mode}
                            className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.08em] text-muted"
                          >
                            <span
                              className="h-1.5 w-1.5 rounded-full"
                              style={{ background: MODE_META[mode].color }}
                            />
                            <ModeIcon mode={mode} className="h-3 w-3" />
                            {MODE_META[mode].label}
                          </span>
                        ))}
                      </div>
                      <p className="mt-3 font-mono text-[10px] leading-relaxed text-muted">
                        {trip.stops.map((stop) => stop.city).join(" → ")}
                      </p>
                    </article>
                  ))}
                </div>
              )}
            </section>

            <p className="border-t border-line pt-4 text-[11px] leading-relaxed text-muted">
              {info.pricing_note}
            </p>
          </div>
        ) : null}
      </div>

      <div className="shrink-0 border-t border-line bg-surface p-4">
        <div className="flex gap-2.5">
          <Button
            type="button"
            className="flex-1"
            disabled={isSource}
            onClick={() => onPlanFrom(placeName)}
          >
            {isSource ? "Starting city selected" : "Plan trip from here"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={addDisabled}
            onClick={() => onAddStop(placeName)}
            aria-label={`${addLabel}: ${placeName}`}
          >
            {isDestination ? (
              <Check className="h-4 w-4 text-sage" aria-hidden="true" />
            ) : (
              <Plus className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{addLabel}</span>
          </Button>
        </div>
      </div>
    </motion.aside>
  );
}
