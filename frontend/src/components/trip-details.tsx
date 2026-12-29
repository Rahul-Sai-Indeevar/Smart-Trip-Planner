import {
  CalendarDays,
  Clock,
  Hotel,
  MapPin,
  Sparkles,
  Ticket,
  Utensils,
  Wallet,
} from "lucide-react";

import { ModeIcon } from "@/components/mode-icon";
import { MODE_META } from "@/lib/constants";
import type {
  BudgetBreakdown,
  ServicePattern,
  TripGuidance,
  TripOption,
} from "@/lib/types";
import {
  formatDuration,
  formatINR,
  pluralize,
  safeHttpUrl,
} from "@/lib/utils";

const BUDGET_ROWS: Array<{
  key: keyof Pick<
    BudgetBreakdown,
    "transport" | "accommodation" | "food" | "activities" | "contingency"
  >;
  label: string;
  color: string;
}> = [
  { key: "transport", label: "Transport", color: "var(--accent)" },
  { key: "accommodation", label: "Stay", color: "var(--sage)" },
  { key: "food", label: "Food", color: "var(--gold)" },
  { key: "activities", label: "Activities", color: "#8b5cf6" },
  { key: "contingency", label: "Buffer", color: "var(--muted)" },
];

export function TripGuidanceCard({ guidance }: { guidance: TripGuidance }) {
  const budget =
    guidance.budget.note && guidance.budget.surplus > 0
      ? { ...guidance.budget, note: guidance.budget.note }
      : null;
  const time =
    guidance.time.note &&
    guidance.time.ideal_days !== null &&
    guidance.time.extra_days !== null &&
    guidance.time.extra_days > 0
      ? {
          ...guidance.time,
          ideal_days: guidance.time.ideal_days,
          extra_days: guidance.time.extra_days,
          note: guidance.time.note,
        }
      : null;

  if (!budget && !time) return null;

  return (
    <section
      aria-labelledby="trip-guidance-heading"
      className="rounded-2xl border border-gold/30 bg-gold-soft/35 p-4"
    >
      <div className="flex items-start gap-2.5">
        <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-gold" aria-hidden="true" />
        <div>
          <h3
            id="trip-guidance-heading"
            className="font-display text-xl font-semibold tracking-tight"
          >
            Budget &amp; time check
          </h3>
          <p className="mt-0.5 text-[11px] leading-relaxed text-muted">
            Practical adjustments based on your entered budget and trip length.
          </p>
        </div>
      </div>

      <div
        className={`mt-3 grid gap-3 ${budget && time ? "lg:grid-cols-2" : ""}`}
      >
        {budget ? (
          <div className="rounded-xl border border-line bg-surface/80 p-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="flex items-center gap-1.5 text-xs font-bold">
                <Wallet className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                Recommended budget: {formatINR(budget.recommended)}
              </p>
              <span className="rounded-full bg-sage-soft px-2 py-0.5 font-mono text-[9px] font-bold uppercase tracking-[0.08em] text-sage">
                {formatINR(budget.surplus)} surplus
              </span>
            </div>
            <p className="mt-1 text-[10px] leading-relaxed text-muted">
              You entered {formatINR(budget.requested)}. This is the highest
              calculated cost across the route options, including premium
              transport choices.
            </p>
            <p className="mt-2 text-[11px] leading-relaxed text-foreground/85">
              {budget.note}
            </p>
          </div>
        ) : null}

        {time ? (
          <div className="rounded-xl border border-line bg-surface/80 p-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="flex items-center gap-1.5 text-xs font-bold">
                <CalendarDays className="h-3.5 w-3.5 text-gold" aria-hidden="true" />
                Enough time: {time.ideal_days}{" "}
                {time.ideal_days === 1 ? "day" : "days"}
              </p>
              <span className="rounded-full bg-gold-soft px-2 py-0.5 font-mono text-[9px] font-bold uppercase tracking-[0.08em] text-gold">
                {time.extra_days} extra {time.extra_days === 1 ? "day" : "days"}
              </span>
            </div>
            <p className="mt-1 text-[10px] leading-relaxed text-muted">
              You entered {time.requested_days}{" "}
              {time.requested_days === 1 ? "day" : "days"}.
            </p>
            <p className="mt-2 text-[11px] leading-relaxed text-foreground/85">
              {time.note}
            </p>
            {time.nearby_places.length > 0 ? (
              <div className="mt-2.5">
                <p className="font-mono text-[9px] font-bold uppercase tracking-[0.12em] text-muted">
                  Nearby plan-ready places for extra days
                </p>
                <ul className="mt-1.5 space-y-1.5">
                  {time.nearby_places.map((place) => {
                    const detail = [
                      place.distance_km !== null
                        ? `${Math.round(place.distance_km)} km${
                            place.nearest_to ? ` from ${place.nearest_to}` : " away"
                          }`
                        : null,
                      place.ideal_days !== null
                        ? `${place.ideal_days} ideal ${
                            place.ideal_days === 1 ? "day" : "days"
                          }`
                        : null,
                    ]
                      .filter(Boolean)
                      .join(" ? ");
                    return (
                      <li
                        key={place.slug ?? place.name}
                        className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5 rounded-lg border border-line/70 bg-background/40 px-2.5 py-1.5 text-[11px]"
                      >
                        <span className="font-semibold">
                          {place.name}
                          {place.state ? (
                            <span className="font-normal text-muted">
                              {" "}
                              ? {place.state}
                            </span>
                          ) : null}
                        </span>
                        {detail ? (
                          <span className="font-mono text-[9px] text-muted">
                            {detail}
                          </span>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </section>
  );
}

export function BudgetBreakdownCard({
  budget,
}: {
  budget: BudgetBreakdown;
}) {
  const total = Math.max(budget.total, 1);
  return (
    <section
      aria-labelledby="budget-heading"
      className="rounded-2xl border border-line bg-surface p-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3
            id="budget-heading"
            className="font-display text-xl font-semibold tracking-tight"
          >
            Budget breakdown
          </h3>
          <p className="mt-0.5 text-[11px] text-muted">
            Strict cap {formatINR(budget.requested)}
          </p>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-sage-soft px-2.5 py-1 font-mono text-[10px] font-bold text-sage">
          <Wallet className="h-3 w-3" aria-hidden="true" />
          {formatINR(budget.remaining)} left
        </span>
      </div>

      <div className="mt-4 space-y-3">
        {BUDGET_ROWS.map(({ key, label, color }) => {
          const value = budget[key];
          const percent = Math.min(100, Math.max(0, (value / total) * 100));
          return (
            <div key={key}>
              <div className="flex items-center justify-between gap-3 text-xs">
                <span className="font-semibold text-foreground/85">{label}</span>
                <span className="font-mono text-[11px] text-muted">
                  {formatINR(value)}
                </span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-2">
                <div
                  className="h-full rounded-full"
                  style={{ width: `${percent}%`, background: color }}
                />
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3.5">
        <span className="text-xs font-bold">Estimated total</span>
        <span className="font-display text-2xl font-semibold leading-none tracking-tight">
          {formatINR(budget.total)}
        </span>
      </div>
    </section>
  );
}

function formatClockTime(value: string | null): string | null {
  if (!value) return null;
  const match = /^\d{2}:\d{2}/.exec(value);
  return match ? match[0] : null;
}

function ServicePatternDetails({
  patterns,
}: {
  patterns: ServicePattern[];
}) {
  return (
    <details className="group mt-2 rounded-lg border border-line/70 bg-surface-2/35 px-3 py-2">
      <summary className="cursor-pointer list-none font-mono text-[9px] font-bold uppercase tracking-[0.1em] text-gold marker:hidden">
        <span className="inline-flex items-center gap-1.5">
          <Clock className="h-3 w-3" aria-hidden="true" />
          Indicative service windows ({patterns.length})
          <span className="text-muted group-open:hidden">+</span>
          <span className="hidden text-muted group-open:inline">−</span>
        </span>
      </summary>
      <div className="mt-2 space-y-2.5">
        {patterns.map((pattern) => {
          const first = formatClockTime(pattern.first_departure);
          const last = formatClockTime(pattern.last_departure);
          const sourceUrl = safeHttpUrl(pattern.source_url);
          return (
            <div
              key={pattern.pattern_key}
              className="border-t border-line/60 pt-2 first:border-t-0 first:pt-0"
            >
              <p className="text-[11px] font-semibold text-foreground">
                {pattern.service_name}
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[9px] uppercase tracking-[0.06em] text-muted">
                {first && last ? (
                  <span className="rounded-full border border-line bg-background/60 px-2 py-0.5">
                    {first}–{last}
                  </span>
                ) : null}
                {pattern.frequency_minutes ? (
                  <span className="rounded-full border border-line bg-background/60 px-2 py-0.5">
                    ~every {formatDuration(pattern.frequency_minutes)}
                  </span>
                ) : null}
                {pattern.departures_per_day ? (
                  <span className="rounded-full border border-line bg-background/60 px-2 py-0.5">
                    {pattern.departures_per_day}/day planning cadence
                  </span>
                ) : null}
                {pattern.operating_days.length > 0 ? (
                  <span className="rounded-full border border-line bg-background/60 px-2 py-0.5">
                    {pattern.operating_days.join(", ")}
                  </span>
                ) : null}
              </div>
              {pattern.notes ? (
                <p className="mt-1.5 text-[10px] leading-relaxed text-muted">
                  {pattern.notes}
                </p>
              ) : null}
              <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[9px] uppercase tracking-[0.06em] text-muted">
                <span>Indicative only — confirm before booking</span>
                {sourceUrl ? (
                  <a
                    href={sourceUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="text-accent underline decoration-dotted underline-offset-2"
                  >
                    Source
                  </a>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </details>
  );
}

export function RouteLegList({ option }: { option: TripOption }) {
  return (
    <section
      aria-labelledby="route-legs-heading"
      className="rounded-2xl border border-line bg-surface p-4"
    >
      <div className="flex items-center justify-between gap-3">
        <h3
          id="route-legs-heading"
          className="font-display text-xl font-semibold tracking-tight"
        >
          Route & transport
        </h3>
        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
          {pluralize(option.travel_route.legs.length, "leg")}
        </span>
      </div>
      <ol className="mt-3 space-y-2.5">
        {option.travel_route.legs.map((leg, index) => {
          const meta = MODE_META[leg.mode];
          return (
            <li
              key={`${leg.from}-${leg.to}-${leg.mode}-${index}`}
              className="rounded-xl border border-line/70 bg-background/45 px-3 py-2.5"
            >
              <div className="flex items-center gap-3">
                <span
                  className="grid h-8 w-8 shrink-0 place-items-center rounded-full"
                  style={{
                    color: meta.color,
                    background: `color-mix(in srgb, ${meta.color} 15%, transparent)`,
                  }}
                  title={meta.label}
                >
                  <ModeIcon mode={leg.mode} className="h-4 w-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-bold">
                    {leg.from}{" "}
                    <span className="px-0.5 text-muted" aria-hidden="true">
                      →
                    </span>{" "}
                    {leg.to}
                  </p>
                  <p className="mt-0.5 flex flex-wrap items-center gap-x-2 font-mono text-[10px] uppercase tracking-[0.08em] text-muted">
                    <span style={{ color: meta.color }}>{meta.label}</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-2.5 w-2.5" aria-hidden="true" />
                      {formatDuration(leg.time_mins)}
                    </span>
                  </p>
                </div>
                <span className="shrink-0 font-mono text-[11px] font-semibold">
                  {formatINR(leg.cost)}
                </span>
              </div>
              {leg.service_patterns && leg.service_patterns.length > 0 ? (
                <ServicePatternDetails patterns={leg.service_patterns} />
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function ItineraryTimeline({ option }: { option: TripOption }) {
  const stopsWithDays = option.itinerary.map((stop, index) => {
    const startDay =
      1 +
      option.itinerary
        .slice(0, index)
        .reduce((sum, previousStop) => sum + previousStop.days, 0);
    return { stop, startDay, endDay: startDay + stop.days - 1 };
  });
  return (
    <section aria-labelledby="itinerary-heading">
      <div className="mb-3 flex items-center justify-between gap-3 px-1">
        <h3
          id="itinerary-heading"
          className="font-display text-xl font-semibold tracking-tight"
        >
          Days & stops
        </h3>
        <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
          {pluralize(option.itinerary.length, "stop")}
        </span>
      </div>
      <ol className="space-y-3">
        {stopsWithDays.map(({ stop, startDay, endDay }) => {
          const dayLabel =
            stop.days === 1
              ? `Day ${startDay}`
              : `Days ${startDay}–${endDay}`;
          return (
            <li
              key={stop.city}
              className="relative rounded-2xl border border-line bg-surface p-4"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-mono text-[10px] font-bold uppercase tracking-[0.14em] text-accent">
                    {dayLabel}
                  </p>
                  <h4 className="mt-1 flex items-center gap-1.5 font-display text-2xl font-semibold leading-none tracking-tight">
                    <MapPin className="h-5 w-5 text-sage" aria-hidden="true" />
                    {stop.city}
                  </h4>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-mono text-[11px] font-semibold">
                    {formatINR(stop.city_cost)}
                  </p>
                  <p className="text-[10px] text-muted">stay + food + fun</p>
                </div>
              </div>

              <div className="mt-3 flex items-start gap-2.5 rounded-xl bg-surface-2/60 px-3 py-2.5">
                <Hotel className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sage" aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold">{stop.accommodation.name}</p>
                  <p className="mt-0.5 text-[10px] text-muted">
                    {stop.accommodation.type ?? "Stay"} · {stop.nights}{" "}
                    {stop.nights === 1 ? "night" : "nights"} ·{" "}
                    {formatINR(stop.accommodation.cost)} / night
                  </p>
                </div>
              </div>

              {stop.activities.length > 0 ? (
                <div className="mt-3">
                  <p className="mb-1.5 flex items-center gap-1.5 font-mono text-[9px] font-bold uppercase tracking-[0.14em] text-muted">
                    <Ticket className="h-3 w-3" aria-hidden="true" />
                    Ideas to book
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {stop.activities.map((activity, index) => (
                      <span
                        key={`${activity.name}-${index}`}
                        className="inline-flex items-center gap-1.5 rounded-full border border-line bg-background/50 px-2.5 py-1 text-[11px]"
                      >
                        {activity.name}
                        <span className="font-mono text-[9px] text-muted">
                          {formatINR(activity.cost)}
                        </span>
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function TripDetails({
  option,
  pricingNote,
}: {
  option: TripOption;
  pricingNote?: string | null;
}) {
  return (
    <div className="space-y-5">
      <BudgetBreakdownCard budget={option.budget} />
      <RouteLegList option={option} />
      <ItineraryTimeline option={option} />
      <div className="flex items-start gap-2 rounded-2xl border border-line bg-surface-2/50 p-3.5 text-[11px] leading-relaxed text-muted">
        <Utensils className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold" aria-hidden="true" />
        <p>
          {pricingNote ??
            "Costs are indicative INR estimates reviewed on 23 December 2026 — not live booking prices. Each destination day is costed as one night and travel time is not subtracted from sightseeing days."}
        </p>
      </div>
    </div>
  );
}
