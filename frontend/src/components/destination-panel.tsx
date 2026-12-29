"use client";

import Link from "next/link";
import Image from "next/image";
import { motion, useReducedMotion } from "framer-motion";
import {
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Clock,
  Compass,
  ExternalLink,
  MapPin,
  Plus,
  Sparkles,
  Utensils,
  Wallet,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ModeIcon } from "@/components/mode-icon";
import { Button, Spinner } from "@/components/ui";
import { getLocationInfo, getLocationRecommendations } from "@/lib/api";
import { MODE_META } from "@/lib/constants";
import type {
  CatalogueRecommendations,
  LocationInfo,
  LocationSummary,
  RecommendedLocation,
} from "@/lib/types";
import { formatDate, formatDuration, formatINR, safeHttpUrl } from "@/lib/utils";

const BUDGET_LABELS: Record<string, string> = {
  budget: "Budget-friendly",
  midrange: "Mid-range",
  premium: "Premium",
};

function RecommendationCard({
  location,
  kind,
  onSelect,
}: {
  location: RecommendedLocation;
  kind: "nearby" | "similar";
  onSelect?: (location: LocationSummary) => void;
}) {
  const facts = [
    location.best_season ? `Best ${location.best_season}` : null,
    location.ideal_days
      ? `${location.ideal_days} ${location.ideal_days === 1 ? "day" : "days"}`
      : null,
    typeof location.avg_food_cost_per_day === "number"
      ? `${formatINR(location.avg_food_cost_per_day)}/day food est.`
      : null,
    location.budget_tier
      ? BUDGET_LABELS[location.budget_tier] ?? location.budget_tier
      : null,
  ].filter(Boolean);
  const sharedThemes = location.shared_themes ?? [];
  const sharedActivityTags = location.shared_activity_tags ?? [];

  return (
    <button
      type="button"
      onClick={() => onSelect?.(location)}
      aria-label={`Inspect ${location.name}`}
      className="group flex w-full items-start justify-between gap-3 rounded-2xl border border-line bg-background/50 p-3.5 text-left transition-colors hover:bg-surface-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage/50"
    >
      <span className="min-w-0">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="font-display text-base font-semibold leading-snug tracking-tight">
            {location.name}
          </span>
          {kind === "nearby" && location.distance_km !== null ? (
            <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em] text-muted">
              {Math.round(location.distance_km)} km away
            </span>
          ) : null}
          {location.coverage_level !== "full" ? (
            <span className="rounded-full border border-line px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em] text-muted">
              Overview
            </span>
          ) : null}
        </span>
        <span className="mt-0.5 block font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
          {[location.state ?? "India", location.region]
            .filter(Boolean)
            .join(" · ")}
        </span>
        {facts.length > 0 ? (
          <span className="mt-2 block text-[11px] leading-relaxed text-foreground/80">
            {facts.join(" · ")}
          </span>
        ) : location.coverage_level !== "full" ? (
          <span className="mt-2 block text-[11px] leading-relaxed text-muted">
            Season, stay duration and cost estimates are not yet verified.
          </span>
        ) : null}
        {sharedThemes.length > 0 || sharedActivityTags.length > 0 ? (
          <span className="mt-1.5 block text-[10px] leading-relaxed text-muted">
            {sharedThemes.length > 0 ? (
              <span className="block">
                Similar tags: {sharedThemes.join(", ").replaceAll("-", " ")}
              </span>
            ) : null}
            {sharedActivityTags.length > 0 ? (
              <span className="block">
                Shared activity tags:{" "}
                {sharedActivityTags.join(", ").replaceAll("-", " ")}
              </span>
            ) : null}
          </span>
        ) : null}
      </span>
      <ChevronRight
        className="mt-1 h-4 w-4 shrink-0 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-foreground"
        aria-hidden="true"
      />
    </button>
  );
}

interface DestinationPanelProps {
  placeName: string;
  onClose: () => void;
  onPlanFrom: (name: string) => void;
  onAddStop: (name: string) => void;
  onSelectPlace?: (location: LocationSummary) => void;
  isSource: boolean;
  isDestination: boolean;
  canAddStop: boolean;
}

export function DestinationPanel({
  placeName,
  onClose,
  onPlanFrom,
  onAddStop,
  onSelectPlace,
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
  const [recommendations, setRecommendations] =
    useState<CatalogueRecommendations | null>(null);
  const [recommendationsLoading, setRecommendationsLoading] = useState(false);
  const [recommendationsError, setRecommendationsError] = useState<
    string | null
  >(null);
  const [recommendationsReloadToken, setRecommendationsReloadToken] =
    useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getLocationInfo(placeName, { includeAi: false }, controller.signal)
      .then((data) => {
        setAiError(null);
        setRecommendations(null);
        setRecommendationsError(null);
        setRecommendationsLoading(true);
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
    if (!info?.slug) return;
    const controller = new AbortController();
    getLocationRecommendations(info.slug, {
      limit: 4,
      signal: controller.signal,
    })
      .then((data) => {
        if (controller.signal.aborted) return;
        setRecommendations(data);
        setRecommendationsLoading(false);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof DOMException && reason.name === "AbortError") {
          return;
        }
        setRecommendationsError(
          "Nearby and similar places couldn’t load right now.",
        );
        setRecommendationsLoading(false);
      });
    return () => controller.abort();
  }, [info?.slug, recommendationsReloadToken]);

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
  const coverageLevel = info?.coverage_level ?? "full";
  const detailsLimited =
    Boolean(info?.details_limited) || coverageLevel !== "full";
  const coverageLabel =
    coverageLevel === "standard"
      ? "Standard coverage"
      : coverageLevel === "basic"
        ? "Basic coverage"
        : "Limited coverage";
  const coverageNote =
    info?.coverage_note ??
    (detailsLimited
      ? "Details limited: verified stays, activities, nearby excursions and detailed schedules are not available for this destination yet. Confirm locally or with official sources before travelling."
      : null);
  const hotels = detailsLimited ? [] : info?.hotels ?? [];
  const activities = detailsLimited ? [] : info?.activities ?? [];
  const excursions = detailsLimited ? [] : info?.nearby_excursions ?? [];
  const highlights = info?.highlights ?? [];
  const themes = info?.themes ?? [];
  const budgetLabel =
    info?.budget_tier === "budget"
      ? "Budget-friendly"
      : info?.budget_tier === "midrange"
        ? "Mid-range"
        : info?.budget_tier === "premium"
          ? "Premium"
          : null;

  const planningUnavailable = Boolean(info) && detailsLimited;
  const addDisabled =
    planningUnavailable || isSource || isDestination || !canAddStop;
  const addLabel = planningUnavailable
    ? "Overview only"
    : isSource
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

            {detailsLimited && coverageNote ? (
              <div
                role="note"
                aria-label={`${coverageLabel}: details limited`}
                className="flex items-start gap-2.5 rounded-2xl border border-gold/25 bg-gold-soft/50 p-3.5"
              >
                <CircleAlert
                  className="mt-0.5 h-4 w-4 shrink-0 text-gold"
                  aria-hidden="true"
                />
                <div>
                  <p className="font-mono text-[10px] font-bold uppercase tracking-[0.12em] text-foreground">
                    {coverageLabel} · details limited
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-muted">
                    {coverageNote}
                  </p>
                </div>
              </div>
            ) : null}

            {info.region ||
            info.best_season ||
            info.ideal_days ||
            budgetLabel ||
            typeof info.avg_food_cost_per_day === "number" ||
            themes.length > 0 ? (
              <div className="space-y-3 rounded-2xl border border-line bg-surface-2/40 p-4">
                <div className="grid grid-cols-2 gap-2.5 text-[11px]">
                  {info.region ? (
                    <div className="flex items-start gap-2">
                      <MapPin
                        className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage"
                        aria-hidden="true"
                      />
                      <span>
                        <span className="block font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                          Region
                        </span>
                        <span className="font-semibold text-foreground">
                          {info.region}
                        </span>
                      </span>
                    </div>
                  ) : null}
                  {info.best_season ? (
                    <div className="flex items-start gap-2">
                      <CalendarDays
                        className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage"
                        aria-hidden="true"
                      />
                      <span>
                        <span className="block font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                          Best season
                        </span>
                        <span className="font-semibold text-foreground">
                          {info.best_season}
                        </span>
                      </span>
                    </div>
                  ) : null}
                  {info.ideal_days ? (
                    <div className="flex items-start gap-2">
                      <Clock
                        className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage"
                        aria-hidden="true"
                      />
                      <span>
                        <span className="block font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                          Ideal stay
                        </span>
                        <span className="font-semibold text-foreground">
                          {info.ideal_days}{" "}
                          {info.ideal_days === 1 ? "day" : "days"}
                        </span>
                      </span>
                    </div>
                  ) : null}
                  {budgetLabel ? (
                    <div className="flex items-start gap-2">
                      <Wallet
                        className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage"
                        aria-hidden="true"
                      />
                      <span>
                        <span className="block font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                          Budget style
                        </span>
                        <span className="font-semibold text-foreground">
                          {budgetLabel}
                        </span>
                      </span>
                    </div>
                  ) : null}
                  {typeof info.avg_food_cost_per_day === "number" ? (
                    <div className="flex items-start gap-2">
                      <Utensils
                        className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage"
                        aria-hidden="true"
                      />
                      <span>
                        <span className="block font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                          Food estimate
                        </span>
                        <span className="font-semibold text-foreground">
                          {formatINR(info.avg_food_cost_per_day)} / day
                        </span>
                      </span>
                    </div>
                  ) : null}
                </div>
                {detailsLimited &&
                !info.best_season &&
                !info.ideal_days &&
                !budgetLabel &&
                typeof info.avg_food_cost_per_day !== "number" ? (
                  <p className="text-[11px] leading-relaxed text-muted">
                    Best season, ideal stay and daily cost estimates are not yet
                    verified for this destination.
                  </p>
                ) : null}
                {themes.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {themes.map((theme) => (
                      <span
                        key={theme}
                        className="rounded-full border border-line bg-surface px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em] text-muted"
                      >
                        {theme.replaceAll("-", " ")}
                      </span>
                    ))}
                  </div>
                ) : null}
                {info.last_verified_at ? (
                  <p className="text-[10px] leading-relaxed text-muted">
                    Editorial guidance verified {formatDate(info.last_verified_at)}.
                    Confirm live timings, prices and access before travelling.
                  </p>
                ) : null}
              </div>
            ) : null}

            {highlights.length > 0 ? (
              <section aria-labelledby="places-to-explore-heading">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h3
                    id="places-to-explore-heading"
                    className="font-mono text-[10px] font-bold uppercase tracking-[0.18em] text-muted"
                  >
                    Places to explore
                  </h3>
                  <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[10px] text-muted">
                    {highlights.length}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {highlights.map((highlight) => {
                    const highlightSourceUrl = safeHttpUrl(highlight.source_url);
                    return (
                      <article
                        key={highlight.name}
                        className="rounded-2xl border border-line bg-background/50 p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <h4 className="font-display text-base font-semibold leading-snug tracking-tight">
                              {highlight.name}
                            </h4>
                            {highlight.category ? (
                              <span className="mt-1.5 inline-block rounded-full border border-line px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em] text-muted">
                                {highlight.category.replaceAll("-", " ")}
                              </span>
                            ) : null}
                          </div>
                          {highlightSourceUrl ? (
                            <a
                              href={highlightSourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              aria-label={`${highlight.name} reference`}
                              className="mt-0.5 shrink-0 text-muted transition-colors hover:text-foreground"
                            >
                              <ExternalLink
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            </a>
                          ) : null}
                        </div>
                        <p className="mt-2 text-xs leading-relaxed text-muted">
                          {highlight.description}
                        </p>
                      </article>
                    );
                  })}
                </div>
              </section>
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
                        description. Guests can still read the available details
                        and plan a trip without an account.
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

            {excursions.length > 0 ? (
              <section aria-labelledby="nearby-excursions-heading">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h3
                    id="nearby-excursions-heading"
                    className="font-mono text-[10px] font-bold uppercase tracking-[0.18em] text-muted"
                  >
                    Nearby escapes
                  </h3>
                  <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[10px] text-muted">
                    {excursions.length}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {excursions.map((excursion) => {
                    const excursionSourceUrl = safeHttpUrl(excursion.source_url);
                    return (
                      <article
                        key={excursion.slug}
                        className="rounded-2xl border border-line bg-background/50 p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <h4 className="font-display text-lg font-semibold leading-snug tracking-tight">
                            {excursion.name}
                          </h4>
                          {excursionSourceUrl ? (
                            <a
                              href={excursionSourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              aria-label={`${excursion.name} reference`}
                              className="mt-0.5 text-muted transition-colors hover:text-foreground"
                            >
                              <ExternalLink
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            </a>
                          ) : null}
                        </div>
                        {excursion.description ? (
                          <p className="mt-1.5 text-xs leading-relaxed text-muted">
                            {excursion.description}
                          </p>
                        ) : null}
                        <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1.5 text-[11px] text-muted">
                          {excursion.distance_km !== null ? (
                            <span className="inline-flex items-center gap-1">
                              <MapPin
                                className="h-3 w-3"
                                aria-hidden="true"
                              />
                              {excursion.distance_km} km away
                            </span>
                          ) : null}
                          {excursion.travel_time_mins !== null ? (
                            <span className="inline-flex items-center gap-1">
                              <Clock
                                className="h-3 w-3"
                                aria-hidden="true"
                              />
                              {formatDuration(excursion.travel_time_mins)} travel
                            </span>
                          ) : null}
                          {excursion.ideal_duration_hours !== null ? (
                            <span>
                              Ideal {excursion.ideal_duration_hours}h visit
                            </span>
                          ) : null}
                          {excursion.best_season ? (
                            <span>{excursion.best_season}</span>
                          ) : null}
                        </div>
                        {excursion.themes.length > 0 ? (
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            {excursion.themes.map((theme) => (
                              <span
                                key={theme}
                                className="rounded-full border border-line px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em] text-muted"
                              >
                                {theme.replaceAll("-", " ")}
                              </span>
                            ))}
                          </div>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              </section>
            ) : null}

            {activities.length > 0 ? (
              <section aria-labelledby="curated-activities-heading">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h3
                    id="curated-activities-heading"
                    className="font-mono text-[10px] font-bold uppercase tracking-[0.18em] text-muted"
                  >
                    Curated things to do
                  </h3>
                  <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[10px] text-muted">
                    {activities.length}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {activities.map((activity) => {
                    const activitySourceUrl = safeHttpUrl(activity.source_url);
                    return (
                      <article
                        key={activity.name}
                        className="rounded-2xl border border-line bg-background/50 p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <h4 className="font-display text-base font-semibold leading-snug tracking-tight">
                            {activity.name}
                          </h4>
                          {activitySourceUrl ? (
                            <a
                              href={activitySourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              aria-label={`${activity.name} reference`}
                              className="mt-0.5 shrink-0 text-muted transition-colors hover:text-foreground"
                            >
                              <ExternalLink
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            </a>
                          ) : null}
                        </div>
                        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted">
                          {activity.cost !== null ? (
                            <span className="font-semibold text-foreground">
                              {activity.cost === 0
                                ? "Free"
                                : formatINR(activity.cost)}
                            </span>
                          ) : (
                            <span className="text-muted">
                              Fee not stated
                            </span>
                          )}
                          {activity.duration_hours !== null ? (
                            <span className="inline-flex items-center gap-1">
                              <Clock
                                className="h-3 w-3"
                                aria-hidden="true"
                              />
                              {activity.duration_hours}h
                            </span>
                          ) : null}
                          {activity.category ? (
                            <span className="rounded-full border border-line px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em]">
                              {activity.category.replaceAll("-", " ")}
                            </span>
                          ) : null}
                        </div>
                        {activity.description ? (
                          <p className="mt-2 text-xs leading-relaxed text-muted">
                            {activity.description}
                          </p>
                        ) : null}
                        {activity.booking_note ? (
                          <p className="mt-2 text-[11px] leading-relaxed text-muted">
                            {activity.booking_note}
                          </p>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              </section>
            ) : null}

            {hotels.length > 0 ? (
              <section aria-labelledby="stay-styles-heading">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h3
                    id="stay-styles-heading"
                    className="font-mono text-[10px] font-bold uppercase tracking-[0.18em] text-muted"
                  >
                    Stay styles
                  </h3>
                  <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[10px] text-muted">
                    {hotels.length}
                  </span>
                </div>
                <p className="mb-3 text-[11px] leading-relaxed text-muted">
                  Demo booking categories for planning, not specific properties or
                  live room quotes.
                </p>
                <div className="space-y-2.5">
                  {hotels.map((hotel) => {
                    const hotelSourceUrl = safeHttpUrl(hotel.source_url);
                    return (
                      <article
                        key={hotel.name}
                        className="rounded-2xl border border-line bg-background/50 p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div>
                            <h4 className="font-display text-base font-semibold leading-snug tracking-tight">
                              {hotel.name}
                            </h4>
                            <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px] text-muted">
                              {hotel.type ? (
                                <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[9px] uppercase tracking-[0.08em]">
                                  {hotel.type}
                                </span>
                              ) : null}
                              {hotel.cost_per_night !== null ? (
                                <span className="font-semibold text-foreground">
                                  {formatINR(hotel.cost_per_night)} / night
                                </span>
                              ) : null}
                            </div>
                          </div>
                          {hotelSourceUrl ? (
                            <a
                              href={hotelSourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              aria-label={`${hotel.name} reference`}
                              className="mt-0.5 shrink-0 text-muted transition-colors hover:text-foreground"
                            >
                              <ExternalLink
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            </a>
                          ) : null}
                        </div>
                        {hotel.area ? (
                          <p className="mt-2 inline-flex items-center gap-1 text-xs text-muted">
                            <MapPin
                              className="h-3 w-3"
                              aria-hidden="true"
                            />
                            {hotel.area}
                          </p>
                        ) : null}
                        {hotel.amenities.length > 0 ? (
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {hotel.amenities.map((amenity) => (
                              <span
                                key={amenity}
                                className="rounded-full border border-line px-2 py-0.5 text-[10px] text-muted"
                              >
                                {amenity}
                              </span>
                            ))}
                          </div>
                        ) : null}
                        {hotel.booking_note ? (
                          <p className="mt-2 text-[11px] leading-relaxed text-muted">
                            {hotel.booking_note}
                          </p>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
              </section>
            ) : null}

            {recommendationsLoading ||
            recommendationsError ||
            recommendations ? (
              <section aria-labelledby="recommended-places-heading">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h3
                    id="recommended-places-heading"
                    className="font-mono text-[10px] font-bold uppercase tracking-[0.18em] text-muted"
                  >
                    Recommended places
                  </h3>
                  {recommendations ? (
                    <span className="rounded-full bg-surface-2 px-2 py-0.5 font-mono text-[10px] text-muted">
                      {recommendations.nearby.length +
                        recommendations.similar.length}
                    </span>
                  ) : null}
                </div>
                {recommendationsLoading ? (
                  <div className="rounded-2xl border border-line bg-surface-2/40 p-4">
                    <Spinner label="Finding nearby and similar places…" />
                  </div>
                ) : recommendationsError ? (
                  <div
                    role="alert"
                    className="rounded-2xl border border-line bg-surface-2/40 p-4"
                  >
                    <p className="text-xs leading-relaxed text-muted">
                      {recommendationsError}
                    </p>
                    <Button
                      type="button"
                      variant="secondary"
                      size="sm"
                      className="mt-2.5"
                      onClick={() => {
                        setRecommendationsError(null);
                        setRecommendationsLoading(true);
                        setRecommendationsReloadToken((token) => token + 1);
                      }}
                    >
                      Retry recommendations
                    </Button>
                  </div>
                ) : recommendations &&
                  recommendations.nearby.length +
                    recommendations.similar.length >
                    0 ? (
                  <div className="space-y-4">
                    {recommendations.nearby.length > 0 ? (
                      <div>
                        <h4 className="mb-2 font-mono text-[9px] font-bold uppercase tracking-[0.14em] text-muted">
                          Nearby places
                        </h4>
                        <div className="space-y-2">
                          {recommendations.nearby.map((location) => (
                            <RecommendationCard
                              key={`nearby-${location.slug}`}
                              location={location}
                              kind="nearby"
                              onSelect={onSelectPlace}
                            />
                          ))}
                        </div>
                      </div>
                    ) : null}
                    {recommendations.similar.length > 0 ? (
                      <div>
                        <h4 className="mb-2 font-mono text-[9px] font-bold uppercase tracking-[0.14em] text-muted">
                          Similar places
                        </h4>
                        <div className="space-y-2">
                          {recommendations.similar.map((location) => (
                            <RecommendationCard
                              key={`similar-${location.slug}`}
                              location={location}
                              kind="similar"
                              onSelect={onSelectPlace}
                            />
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-xs leading-relaxed text-muted">
                    No nearby or similar destinations are available yet.
                  </p>
                )}
              </section>
            ) : null}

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
        {planningUnavailable ? (
          <p className="mb-2.5 rounded-xl border border-line bg-surface-2/60 px-3 py-2 text-[11px] leading-relaxed text-muted">
            Planning needs verified stays, activities and route estimates for
            every stop. You can browse this destination, but choose a
            plan-ready city to build a trip.
          </p>
        ) : null}
        <div className="flex gap-2.5">
          <Button
            type="button"
            className="flex-1"
            disabled={isSource || planningUnavailable}
            onClick={() => onPlanFrom(placeName)}
          >
            {planningUnavailable
              ? "Overview only — not plan-ready"
              : isSource
                ? "Starting city selected"
                : "Plan trip from here"}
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
