"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  RotateCcw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
} from "react";

import { Button, Spinner } from "@/components/ui";
import { getCatalogueFacets, getCatalogueLocations } from "@/lib/api";
import type {
  BudgetTier,
  CatalogueFacets,
  CataloguePage,
  LocationSummary,
} from "@/lib/types";
import { cn, formatINR } from "@/lib/utils";

const PAGE_SIZE = 6;
const BUDGET_LABELS: Record<BudgetTier, string> = {
  budget: "Budget-friendly",
  midrange: "Mid-range",
  premium: "Premium",
};

interface DiscoveryPanelProps {
  totalLocations: number;
  selectedPlace: string | null;
  onSelectPlace: (location: LocationSummary) => void;
  onVisibleLocationsChange: (items: LocationSummary[] | null) => void;
  onCatalogueTotalChange?: (total: number) => void;
}

export function DiscoveryPanel({
  totalLocations,
  selectedPlace,
  onSelectPlace,
  onVisibleLocationsChange,
  onCatalogueTotalChange,
}: DiscoveryPanelProps) {
  const filtersId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [region, setRegion] = useState("");
  const [theme, setTheme] = useState("");
  const [season, setSeason] = useState("");
  const [budgetTier, setBudgetTier] = useState<BudgetTier | "">("");
  const [page, setPage] = useState(1);
  const [facets, setFacets] = useState<CatalogueFacets | null>(null);
  const [facetsError, setFacetsError] = useState(false);
  const [result, setResult] = useState<CataloguePage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);

  const activeFilterCount = [region, theme, season, budgetTier].filter(Boolean).length;
  const hasActiveFilters = Boolean(
    query.trim() || activeFilterCount > 0,
  );

  useEffect(() => {
    const controller = new AbortController();
    getCatalogueFacets(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setFacets(data);
        setFacetsError(false);
        onCatalogueTotalChange?.(data.total);
      })
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        if (!controller.signal.aborted) setFacetsError(true);
      });
    return () => controller.abort();
  }, [reloadToken, onCatalogueTotalChange]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      getCatalogueLocations(
        {
          q: query.trim() || undefined,
          region: region || undefined,
          theme: theme || undefined,
          season: season || undefined,
          budget_tier: budgetTier || undefined,
          page,
          page_size: PAGE_SIZE,
        },
        controller.signal,
      )
        .then((data) => {
          if (controller.signal.aborted) return;
          setResult(data);
          setError(null);
        })
        .catch((reason: unknown) => {
          if (reason instanceof DOMException && reason.name === "AbortError") return;
          if (controller.signal.aborted) return;
          setError(
            reason instanceof Error
              ? reason.message
              : "Unable to load catalogue matches right now.",
          );
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, query.trim() ? 160 : 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query, region, theme, season, budgetTier, page, reloadToken]);

  useEffect(() => {
    if (!open && !filtersOpen) return;
    const closeOnOutsidePress = (event: Event) => {
      const target = event.target;
      if (target instanceof Node && !rootRef.current?.contains(target)) {
        setOpen(false);
        setFiltersOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        setFiltersOpen(false);
      }
    };
    document.addEventListener("mousedown", closeOnOutsidePress);
    document.addEventListener("touchstart", closeOnOutsidePress, { passive: true });
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutsidePress);
      document.removeEventListener("touchstart", closeOnOutsidePress);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open, filtersOpen]);

  useEffect(() => {
    onVisibleLocationsChange(
      hasActiveFilters && result && !error ? result.items : null,
    );
  }, [hasActiveFilters, result, error, onVisibleLocationsChange]);

  const clearFilters = () => {
    setRegion("");
    setTheme("");
    setSeason("");
    setBudgetTier("");
    setPage(1);
  };

  const clearAll = () => {
    setQuery("");
    clearFilters();
    setFiltersOpen(false);
  };

  const retry = () => {
    setError(null);
    setFacetsError(false);
    setLoading(true);
    setReloadToken((value) => value + 1);
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const first = result?.items[0];
    if (first) {
      onSelectPlace(first);
      setOpen(false);
      setFiltersOpen(false);
    }
  };

  const choosePlace = (location: LocationSummary) => {
    onSelectPlace(location);
    setOpen(false);
    setFiltersOpen(false);
  };

  const visibleStart = result && result.total > 0
    ? (result.page - 1) * result.page_size + 1
    : 0;
  const visibleEnd = result
    ? Math.min(result.page * result.page_size, result.total)
    : 0;

  return (
    <div ref={rootRef}>
      <div className="flex items-start gap-2">
        <form onSubmit={handleSubmit} className="relative min-w-0 flex-1">
          <Search
            className="pointer-events-none absolute left-3.5 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPage(1);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                setOpen(false);
                setFiltersOpen(false);
              }
            }}
            placeholder={`Search ${
              totalLocations > 0 ? totalLocations : "all"
            } destinations…`}
            aria-label="Search destinations on the map"
            autoComplete="off"
            className="field-input !bg-surface/95 !py-2.5 !pl-10 !pr-9 shadow-[0_10px_28px_-16px_rgb(var(--shadow-color)/0.45)] backdrop-blur"
          />
          {query ? (
            <button
              type="button"
              aria-label="Clear destination search"
              onClick={() => {
                setQuery("");
                setPage(1);
              }}
              className="absolute right-2.5 top-1/2 z-10 grid h-7 w-7 -translate-y-1/2 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-foreground"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </form>

        <button
          type="button"
          aria-label={`Filters${
            activeFilterCount > 0 ? ` (${activeFilterCount} active)` : ""
          }`}
          aria-expanded={filtersOpen}
          aria-controls={filtersId}
          onClick={() => {
            setFiltersOpen((value) => !value);
            setOpen(true);
          }}
          className={cn(
            "relative inline-flex h-11 shrink-0 items-center gap-1.5 rounded-xl border px-3 text-xs font-semibold shadow-[0_10px_28px_-16px_rgb(var(--shadow-color)/0.45)] backdrop-blur transition-colors",
            filtersOpen || activeFilterCount > 0
              ? "border-accent/50 bg-accent/12 text-foreground"
              : "border-line bg-surface/95 text-muted hover:bg-surface-2 hover:text-foreground",
          )}
        >
          <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
          <span className="hidden sm:inline">Filters</span>
          {activeFilterCount > 0 ? (
            <span className="grid h-5 min-w-5 place-items-center rounded-full bg-accent px-1 font-mono text-[10px] font-bold text-accent-foreground">
              {activeFilterCount}
            </span>
          ) : null}
        </button>
      </div>

      <AnimatePresence>
        {filtersOpen ? (
          <motion.div
            key="filters"
            id={filtersId}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.16 }}
            className="mt-2 rounded-2xl border border-line bg-surface p-3 shadow-[0_24px_50px_-18px_rgb(var(--shadow-color)/0.45)]"
          >
            <div className="flex items-center justify-between gap-2">
              <p className="font-mono text-[9px] font-bold uppercase tracking-[0.16em] text-muted">
                Narrow the map
              </p>
              {activeFilterCount > 0 ? (
                <button
                  type="button"
                  onClick={clearFilters}
                  className="inline-flex items-center gap-1 text-[10px] font-semibold text-muted underline-offset-4 hover:text-foreground hover:underline"
                >
                  <RotateCcw className="h-3 w-3" aria-hidden="true" />
                  Reset filters
                </button>
              ) : null}
            </div>

            {facetsError && !facets ? (
              <div className="mt-2 flex items-center justify-between gap-2 rounded-xl bg-danger-soft px-3 py-2 text-[11px] text-danger">
                <span>Filter options couldn’t load.</span>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={retry}
                >
                  Retry
                </Button>
              </div>
            ) : (
              <div className="mt-2.5 grid grid-cols-2 gap-2.5">
                <label className="block">
                  <span className="mb-1 block text-[10px] font-semibold text-muted">
                    Region
                  </span>
                  <select
                    aria-label="Filter by region"
                    value={region}
                    onChange={(event) => {
                      setRegion(event.target.value);
                      setPage(1);
                    }}
                    className="field-input !py-2 text-xs"
                  >
                    <option value="">All regions</option>
                    {facets?.regions.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="mb-1 block text-[10px] font-semibold text-muted">
                    Budget style
                  </span>
                  <select
                    aria-label="Filter by budget style"
                    value={budgetTier}
                    onChange={(event) => {
                      setBudgetTier(event.target.value as BudgetTier | "");
                      setPage(1);
                    }}
                    className="field-input !py-2 text-xs"
                  >
                    <option value="">Any budget</option>
                    {(facets?.budget_tiers ?? []).map((option) => (
                      <option key={option} value={option}>
                        {BUDGET_LABELS[option as BudgetTier] ?? option}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="mb-1 block text-[10px] font-semibold text-muted">
                    Theme
                  </span>
                  <select
                    aria-label="Filter by theme"
                    value={theme}
                    onChange={(event) => {
                      setTheme(event.target.value);
                      setPage(1);
                    }}
                    className="field-input !py-2 text-xs"
                  >
                    <option value="">All themes</option>
                    {facets?.themes.map((option) => (
                      <option key={option} value={option}>
                        {option.replaceAll("-", " ")}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="mb-1 block text-[10px] font-semibold text-muted">
                    Best season
                  </span>
                  <select
                    aria-label="Filter by best season"
                    value={season}
                    onChange={(event) => {
                      setSeason(event.target.value);
                      setPage(1);
                    }}
                    className="field-input !py-2 text-xs"
                  >
                    <option value="">Any season</option>
                    {facets?.seasons.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
          </motion.div>
        ) : null}
      </AnimatePresence>

      <AnimatePresence>
        {open ? (
          <motion.div
            key="results"
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.15 }}
            role="listbox"
            aria-label="Destination search results"
            className="mt-2 overflow-hidden rounded-2xl border border-line bg-surface p-1.5 shadow-[0_24px_50px_-18px_rgb(var(--shadow-color)/0.45)]"
          >
            <div className="flex items-center justify-between gap-2 px-3 pb-1.5 pt-1">
              <p className="font-mono text-[9px] font-bold uppercase tracking-[0.16em] text-muted">
                {hasActiveFilters ? "Matching destinations" : "Explore destinations"}
              </p>
              {result && !error ? (
                <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
                  {result.total} {result.total === 1 ? "place" : "places"}
                </span>
              ) : null}
            </div>

            {loading && !result ? (
              <div className="px-3 py-3">
                <Spinner label="Loading destinations…" />
              </div>
            ) : error ? (
              <div className="px-3 py-3 text-xs leading-relaxed text-danger">
                <p className="flex items-start gap-2">
                  <CircleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  {error}
                </p>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  className="mt-2"
                  onClick={retry}
                >
                  Retry
                </Button>
              </div>
            ) : result && result.items.length > 0 ? (
              <div
                className={cn(
                  "space-y-0.5 transition-opacity",
                  loading ? "opacity-60" : "opacity-100",
                )}
                aria-busy={loading}
              >
                {result.items.map((location) => (
                  <button
                    key={location.slug}
                    type="button"
                    role="option"
                    aria-selected={selectedPlace === location.name}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => choosePlace(location)}
                    className={cn(
                      "flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2 text-left transition-colors",
                      selectedPlace === location.name
                        ? "bg-sage-soft"
                        : "hover:bg-surface-2",
                    )}
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-semibold">
                        {location.name}
                      </span>
                      <span className="block truncate font-mono text-[10px] uppercase tracking-[0.1em] text-muted">
                        {location.state ?? "India"}
                        {location.region ? ` · ${location.region}` : ""}
                      </span>
                      {location.best_season ||
                      location.ideal_days ||
                      typeof location.avg_food_cost_per_day === "number" ||
                      location.budget_tier ? (
                        <span className="mt-0.5 block truncate text-[10px] text-muted">
                          {[
                            location.best_season,
                            location.ideal_days
                              ? `${location.ideal_days} ${
                                  location.ideal_days === 1 ? "day" : "days"
                                }`
                              : null,
                            typeof location.avg_food_cost_per_day === "number"
                              ? `${formatINR(location.avg_food_cost_per_day)}/day food`
                              : null,
                            location.budget_tier
                              ? BUDGET_LABELS[
                                  location.budget_tier as BudgetTier
                                ] ?? location.budget_tier
                              : null,
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      ) : null}
                    </span>
                    <span className="shrink-0 font-mono text-[9px] uppercase tracking-[0.1em] text-sage">
                      View
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="px-3 py-3">
                <p className="text-xs leading-relaxed text-muted">
                  {hasActiveFilters
                    ? "No destinations match these filters. Try a broader search or reset them."
                    : "No destinations are available yet."}
                </p>
                {hasActiveFilters ? (
                  <button
                    type="button"
                    onClick={clearAll}
                    className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-line px-2.5 py-1 text-[10px] font-semibold transition-colors hover:bg-surface-2"
                  >
                    <RotateCcw className="h-3 w-3" aria-hidden="true" />
                    Clear search & filters
                  </button>
                ) : null}
              </div>
            )}

            {result && result.total > 0 ? (
              <div className="mt-1 flex items-center justify-between gap-2 border-t border-line px-2 pb-0.5 pt-2">
                <span className="font-mono text-[9px] uppercase tracking-[0.08em] text-muted">
                  {visibleStart}–{visibleEnd} of {result.total}
                </span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    aria-label="Previous destination page"
                    disabled={result.page <= 1 || loading}
                    onClick={() => setPage((value) => Math.max(1, value - 1))}
                    className="grid h-7 w-7 place-items-center rounded-full border border-line text-muted transition-colors hover:bg-surface-2 hover:text-foreground disabled:opacity-35"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                  <span className="min-w-[4.4rem] text-center font-mono text-[9px] uppercase tracking-[0.08em] text-muted">
                    Page {result.page} of {Math.max(1, result.total_pages)}
                  </span>
                  <button
                    type="button"
                    aria-label="Next destination page"
                    disabled={result.page >= result.total_pages || loading}
                    onClick={() => setPage((value) => value + 1)}
                    className="grid h-7 w-7 place-items-center rounded-full border border-line text-muted transition-colors hover:bg-surface-2 hover:text-foreground disabled:opacity-35"
                  >
                    <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>
            ) : null}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
