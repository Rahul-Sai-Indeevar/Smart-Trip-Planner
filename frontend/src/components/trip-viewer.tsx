"use client";

import dynamic from "next/dynamic";
import { motion } from "framer-motion";
import {
  CalendarDays,
  Check,
  Clock,
  MapPin,
  Wallet,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { AiItineraryGuide } from "@/components/ai-itinerary-guide";
import { ModeIcon } from "@/components/mode-icon";
import { TripDetails, TripGuidanceCard } from "@/components/trip-details";
import { Spinner } from "@/components/ui";
import { getCatalogueMapLocations } from "@/lib/api";
import { INDIA_MAP_BOUNDS, MODE_META } from "@/lib/constants";
import type {
  Leg,
  LocationSummary,
  MapBounds,
  TransportMode,
  TripPlanResponse,
  TripRequest,
} from "@/lib/types";
import { formatDuration, formatINR, pluralize } from "@/lib/utils";

const TripMap = dynamic(
  () => import("@/components/trip-map").then((module) => module.TripMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full w-full items-center justify-center bg-map-bg">
        <Spinner label="Drawing the map…" />
      </div>
    ),
  },
);

const EMPTY_LEGS: Leg[] = [];

interface TripViewerProps {
  plan: TripPlanResponse;
  request: TripRequest;
  initialOptionId?: string | null;
  onOptionChange?: (optionId: string) => void;
}

export function TripViewer({
  plan,
  request,
  initialOptionId,
  onOptionChange,
}: TripViewerProps) {
  const defaultOption =
    plan.options.find((option) => option.id === initialOptionId) ??
    plan.options.find((option) => option.id === plan.recommended_option_id) ??
    plan.options[0];

  const [selectedOptionId, setSelectedOptionId] = useState(
    defaultOption?.id ?? "",
  );
  const [locations, setLocations] = useState<LocationSummary[]>([]);
  const [mapBounds, setMapBounds] = useState<MapBounds>(INDIA_MAP_BOUNDS);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      getCatalogueMapLocations(mapBounds, { signal: controller.signal })
        .then((page) => {
          if (!controller.signal.aborted) setLocations(page.items);
        })
        .catch(() => {
          // Route lines still render from the stored leg coordinates.
        });
    }, 180);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [mapBounds]);

  const handleViewportChange = useCallback((bounds: MapBounds) => {
    setMapBounds((previous) =>
      previous.min_lat === bounds.min_lat &&
      previous.max_lat === bounds.max_lat &&
      previous.min_lon === bounds.min_lon &&
      previous.max_lon === bounds.max_lon
        ? previous
        : bounds,
    );
  }, []);

  const selectedOption = useMemo(
    () =>
      plan.options.find((option) => option.id === selectedOptionId) ??
      defaultOption ??
      null,
    [defaultOption, plan.options, selectedOptionId],
  );

  const selectedLegs = selectedOption?.travel_route.legs ?? EMPTY_LEGS;

  const uniqueModes = useMemo(() => {
    const seen: TransportMode[] = [];
    for (const leg of selectedLegs) {
      if (!seen.includes(leg.mode)) seen.push(leg.mode);
    }
    return seen;
  }, [selectedLegs]);

  if (!selectedOption) {
    return (
      <div className="rounded-3xl border border-line bg-surface p-6 text-sm text-muted">
        This saved plan doesn’t contain any route options.
      </div>
    );
  }

  const totalDays = selectedOption.itinerary.reduce(
    (sum, stop) => sum + stop.days,
    0,
  );

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: "easeOut" }}
      className="space-y-5"
    >
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-2xl border border-line bg-surface p-4">
          <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-muted">
            <Wallet className="h-3 w-3" aria-hidden="true" />
            Total estimate
          </p>
          <p className="mt-1.5 font-display text-3xl font-semibold leading-none tracking-tight">
            {formatINR(selectedOption.total_cost)}
          </p>
          <p className="mt-1 text-[10px] text-muted">
            {formatINR(selectedOption.budget.remaining)} under budget
          </p>
        </div>
        <div className="rounded-2xl border border-line bg-surface p-4">
          <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-muted">
            <Clock className="h-3 w-3" aria-hidden="true" />
            Travel time
          </p>
          <p className="mt-1.5 font-display text-3xl font-semibold leading-none tracking-tight">
            {formatDuration(selectedOption.total_time_mins)}
          </p>
          <p className="mt-1 text-[10px] text-muted">
            {pluralize(selectedOption.travel_route.legs.length, "leg")}
          </p>
        </div>
        <div className="rounded-2xl border border-line bg-surface p-4">
          <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-muted">
            <CalendarDays className="h-3 w-3" aria-hidden="true" />
            Trip length
          </p>
          <p className="mt-1.5 font-display text-3xl font-semibold leading-none tracking-tight">
            {totalDays} days
          </p>
          <p className="mt-1 text-[10px] text-muted">
            {request.return_to_source ? "return loop" : "one-way route"}
          </p>
        </div>
        <div className="rounded-2xl border border-line bg-surface p-4">
          <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-muted">
            <MapPin className="h-3 w-3" aria-hidden="true" />
            Stops
          </p>
          <p className="mt-1.5 font-display text-3xl font-semibold leading-none tracking-tight">
            {selectedOption.itinerary.length}
          </p>
          <p className="mt-1 truncate text-[10px] text-muted">
            from {request.source}
          </p>
        </div>
      </div>

      {plan.guidance ? <TripGuidanceCard guidance={plan.guidance} /> : null}

      {plan.options.length > 1 ? (
        <section
          aria-labelledby="trip-options-heading"
          className="rounded-2xl border border-line bg-surface p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              id="trip-options-heading"
              className="font-display text-xl font-semibold tracking-tight"
            >
              Route options
            </h2>
            <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
              {plan.options.length} budget-safe plans
            </span>
          </div>
          <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
            {plan.options.map((option) => {
              const active = option.id === selectedOption.id;
              return (
                <button
                  key={option.id}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    setSelectedOptionId(option.id);
                    onOptionChange?.(option.id);
                  }}
                  className={`rounded-2xl border p-3.5 text-left transition-all ${
                    active
                      ? "border-accent bg-accent/[0.06] shadow-[0_10px_24px_-20px_color-mix(in_srgb,var(--accent)_80%,transparent)]"
                      : "border-line bg-background/40 hover:bg-surface-2"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="flex flex-wrap items-center gap-1.5 text-sm font-bold">
                        {option.label}
                        {option.recommended ? (
                          <span className="rounded-full bg-sage-soft px-2 py-0.5 font-mono text-[9px] font-bold uppercase tracking-[0.08em] text-sage">
                            best fit
                          </span>
                        ) : null}
                      </p>
                      <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.06em] text-muted">
                        {formatINR(option.total_cost)} ·{" "}
                        {formatDuration(option.total_time_mins)} travel
                      </p>
                    </div>
                    <span
                      className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border ${
                        active
                          ? "border-accent bg-accent text-accent-foreground"
                          : "border-line text-transparent"
                      }`}
                    >
                      <Check className="h-3 w-3" aria-hidden="true" />
                    </span>
                  </div>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {option.modes.map((mode) => (
                      <span
                        key={mode}
                        className="inline-flex items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.06em] text-muted"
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
                </button>
              );
            })}
          </div>
        </section>
      ) : null}

      <div className="overflow-hidden rounded-3xl border border-line bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
          <div>
            <p className="font-display text-lg font-semibold tracking-tight">
              Map & route
            </p>
            <p className="text-[11px] text-muted">
              {request.source} → {request.destinations.join(" → ")}
              {request.return_to_source ? ` → ${request.source}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {uniqueModes.map((mode) => (
              <span
                key={mode}
                className="inline-flex items-center gap-1.5 rounded-full border border-line px-2 py-1 font-mono text-[9px] font-semibold uppercase tracking-[0.06em] text-muted"
              >
                <svg width="18" height="6" aria-hidden="true">
                  <line
                    x1="1"
                    y1="3"
                    x2="17"
                    y2="3"
                    stroke={MODE_META[mode].color}
                    strokeWidth="3"
                    strokeDasharray={MODE_META[mode].dashArray}
                    strokeLinecap="round"
                  />
                </svg>
                {MODE_META[mode].label}
              </span>
            ))}
          </div>
        </div>
        <div className="h-[340px] sm:h-[420px]">
          <TripMap
            locations={locations}
            onViewportChange={handleViewportChange}
            legs={selectedLegs}
          />
        </div>
      </div>

      <TripDetails option={selectedOption} />
      <AiItineraryGuide request={request} optionId={selectedOption.id} />
    </motion.div>
  );
}
