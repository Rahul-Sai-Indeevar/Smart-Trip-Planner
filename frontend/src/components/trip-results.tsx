"use client";

import { motion } from "framer-motion";
import {
  BookmarkPlus,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  Route,
  Wallet,
} from "lucide-react";

import { AiItineraryGuide } from "@/components/ai-itinerary-guide";
import { ModeIcon } from "@/components/mode-icon";
import { TripDetails, TripGuidanceCard } from "@/components/trip-details";
import { Button } from "@/components/ui";
import { MODE_META } from "@/lib/constants";
import type { TripPlanResponse, TripRequest } from "@/lib/types";
import { formatDuration, formatINR } from "@/lib/utils";

interface TripResultsProps {
  plan: TripPlanResponse;
  request: TripRequest;
  selectedOptionId: string;
  onSelectOption: (optionId: string) => void;
  showAllOptions: boolean;
  onToggleOptions: () => void;
  onSave: () => void;
  onExport: () => void;
}

export function TripResults({
  plan,
  request,
  selectedOptionId,
  onSelectOption,
  showAllOptions,
  onToggleOptions,
  onSave,
  onExport,
}: TripResultsProps) {
  const selectedOption =
    plan.options.find((option) => option.id === selectedOptionId) ??
    plan.options[0];

  if (!selectedOption) return null;

  return (
    <motion.section
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      aria-label="Trip plan results"
      className="space-y-4"
    >
      <div className="relative overflow-hidden rounded-3xl border border-line bg-gradient-to-br from-surface via-surface to-sage-soft/60 p-5">
        <div className="pointer-events-none absolute -right-10 -top-12 h-36 w-36 rounded-full bg-accent/12 blur-2xl" />
        <p className="font-mono text-[10px] font-bold uppercase tracking-[0.2em] text-accent">
          Route optimised
        </p>
        <h2 className="mt-2 font-display text-3xl font-semibold leading-[1.02] tracking-tight">
          Your smart plan is ready.
        </h2>
        <p className="mt-2 text-xs leading-relaxed text-muted">{plan.message}</p>

        <div className="mt-5 grid grid-cols-2 gap-2.5">
          <div className="rounded-2xl border border-line bg-surface/80 p-3">
            <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.12em] text-muted">
              <Wallet className="h-3 w-3" aria-hidden="true" />
              Total estimate
            </p>
            <p className="mt-1 font-display text-2xl font-semibold leading-none tracking-tight">
              {formatINR(selectedOption.total_cost)}
            </p>
          </div>
          <div className="rounded-2xl border border-line bg-surface/80 p-3">
            <p className="flex items-center gap-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.12em] text-muted">
              <Clock className="h-3 w-3" aria-hidden="true" />
              Travel time
            </p>
            <p className="mt-1 font-display text-2xl font-semibold leading-none tracking-tight">
              {formatDuration(selectedOption.total_time_mins)}
            </p>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-line bg-surface/70 px-3 py-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
            <Route className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
            {selectedOption.label}
            {selectedOption.recommended ? (
              <span className="rounded-full bg-sage-soft px-2 py-0.5 font-mono text-[9px] font-bold uppercase tracking-[0.08em] text-sage">
                recommended
              </span>
            ) : null}
          </span>
          <span className="flex flex-wrap items-center gap-1.5">
            {selectedOption.modes.map((mode) => (
              <span
                key={mode}
                className="inline-flex items-center gap-1 rounded-full border border-line bg-surface px-2 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.06em] text-muted"
                title={MODE_META[mode].label}
              >
                <ModeIcon mode={mode} className="h-3 w-3" />
                {MODE_META[mode].label}
              </span>
            ))}
          </span>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2.5">
          <Button type="button" onClick={onSave} size="md">
            <BookmarkPlus className="h-4 w-4" aria-hidden="true" />
            Save trip
          </Button>
          <Button type="button" variant="secondary" onClick={onExport} size="md">
            <Download className="h-4 w-4" aria-hidden="true" />
            Export JSON
          </Button>
        </div>
      </div>

      {plan.guidance ? <TripGuidanceCard guidance={plan.guidance} /> : null}

      {plan.options.length > 1 ? (
        <div>
          <button
            type="button"
            onClick={onToggleOptions}
            aria-expanded={showAllOptions}
            className="flex w-full items-center justify-between gap-3 rounded-2xl border border-line bg-surface px-4 py-3 text-left transition-colors hover:bg-surface-2"
          >
            <span>
              <span className="block text-sm font-bold">
                {showAllOptions ? "Hide route options" : "Compare all route options"}
              </span>
              <span className="mt-0.5 block text-[11px] text-muted">
                {plan.options.length} budget-safe options to weigh up
              </span>
            </span>
            {showAllOptions ? (
              <ChevronUp className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 shrink-0 text-muted" aria-hidden="true" />
            )}
          </button>

          {showAllOptions ? (
            <div className="mt-2.5 space-y-2.5" role="group" aria-label="Route options">
              {plan.options.map((option) => {
                const active = option.id === selectedOption.id;
                return (
                  <button
                    key={option.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => onSelectOption(option.id)}
                    className={`w-full rounded-2xl border p-3.5 text-left transition-all ${
                      active
                        ? "border-accent bg-accent/[0.06] shadow-[0_10px_24px_-20px_color-mix(in_srgb,var(--accent)_80%,transparent)]"
                        : "border-line bg-surface hover:bg-surface-2"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="flex flex-wrap items-center gap-1.5 text-sm font-bold">
                          {option.label}
                          {option.recommended ? (
                            <span className="rounded-full bg-sage-soft px-2 py-0.5 font-mono text-[9px] font-bold uppercase tracking-[0.08em] text-sage">
                              best fit
                            </span>
                          ) : null}
                        </p>
                        <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[10px] uppercase tracking-[0.08em] text-muted">
                          <span>{formatDuration(option.total_time_mins)} travel</span>
                          <span aria-hidden="true">·</span>
                          <span>{formatINR(option.total_cost)}</span>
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
          ) : null}
        </div>
      ) : null}

      <TripDetails option={selectedOption} />
      <AiItineraryGuide request={request} optionId={selectedOption.id} />
    </motion.section>
  );
}
