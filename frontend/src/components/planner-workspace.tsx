"use client";

import dynamic from "next/dynamic";
import { useRouter, useSearchParams } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  BookmarkPlus,
  CalendarDays,
  ChevronDown,
  CircleAlert,
  Compass,
  LoaderCircle,
  LocateFixed,
  MapPinned,
  Route,
  Search,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";

import { useAuth } from "@/components/auth-provider";
import { DestinationPanel } from "@/components/destination-panel";
import { LocationPicker } from "@/components/location-picker";
import { ModeIcon } from "@/components/mode-icon";
import { TripResults } from "@/components/trip-results";
import { Button, Eyebrow, Spinner } from "@/components/ui";
import { ApiError, getLocations, planTrip } from "@/lib/api";
import {
  DEFAULT_BUDGET,
  MAX_BUDGET,
  MAX_DAYS,
  MAX_DESTINATIONS,
  MIN_BUDGET,
  MODE_META,
  PENDING_TRIP_KEY,
  PREFERENCES,
  TRANSPORT_MODES,
} from "@/lib/constants";
import { downloadTripJson } from "@/lib/export";
import { getSupabaseBrowserClient } from "@/lib/supabase";
import type {
  Leg,
  LocationCard,
  TransportMode,
  TripPlanResponse,
  TripRequest,
} from "@/lib/types";
import {
  buildTripTitle,
  cn,
  findNearestLocation,
  formatINR,
  haversineKm,
} from "@/lib/utils";

const TripMap = dynamic(
  () => import("@/components/trip-map").then((module) => module.TripMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full w-full items-center justify-center bg-map-bg">
        <Spinner label="Loading the map…" />
      </div>
    ),
  },
);

const EMPTY_LEGS: Leg[] = [];

interface QuickRoute {
  id: string;
  label: string;
  hint: string;
  source: string;
  destinations: string[];
  days: number;
  budget: number;
}

const QUICK_ROUTES: QuickRoute[] = [
  {
    id: "tamil-nadu",
    label: "Tamil Nadu loop",
    hint: "7 days · from Hyderabad",
    source: "Hyderabad",
    destinations: ["Chennai", "Rameshwaram", "Madurai", "Coimbatore", "Ooty"],
    days: 7,
    budget: 80000,
  },
  {
    id: "andaman",
    label: "Andaman escape",
    hint: "5 days · from Chennai",
    source: "Chennai",
    destinations: ["Port Blair", "Havelock Island"],
    days: 5,
    budget: 90000,
  },
  {
    id: "golden-triangle",
    label: "Golden Triangle",
    hint: "5 days · from Delhi",
    source: "Delhi",
    destinations: ["Agra", "Jaipur"],
    days: 5,
    budget: 60000,
  },
];

const BUDGET_PRESETS = [40000, 80000, 120000, 200000];

interface PlanErrorState {
  message: string;
  code?: string;
  minimumBudget?: number;
}

interface GeoStatus {
  tone: "success" | "error";
  text: string;
}

interface PendingTripPayload {
  request: TripRequest;
  plan: TripPlanResponse;
  selectedOptionId: string;
  startDate: string;
}

function clampBudget(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_BUDGET;
  return Math.min(MAX_BUDGET, Math.max(MIN_BUDGET, value));
}

export function PlannerWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const auth = useAuth();
  const formRef = useRef<HTMLElement | null>(null);
  const resultsRef = useRef<HTMLDivElement | null>(null);
  const planAbortRef = useRef<AbortController | null>(null);
  const restoredPendingRef = useRef(false);
  const sourceParamHandledRef = useRef(false);

  const [locations, setLocations] = useState<LocationCard[]>([]);
  const [locationsLoading, setLocationsLoading] = useState(true);
  const [locationsError, setLocationsError] = useState<string | null>(null);
  const [locationsReloadToken, setLocationsReloadToken] = useState(0);

  const [selectedPlace, setSelectedPlace] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);

  const [source, setSource] = useState("");
  const [destinations, setDestinations] = useState<string[]>([]);
  const [stopDraft, setStopDraft] = useState("");
  const [daysInput, setDaysInput] = useState("5");
  const [startDate, setStartDate] = useState("");
  const [budgetInput, setBudgetInput] = useState(String(DEFAULT_BUDGET));
  const [preference, setPreference] = useState("any");
  const [modes, setModes] = useState<TransportMode[]>([]);
  const [returnToSource, setReturnToSource] = useState(true);
  const [geoBusy, setGeoBusy] = useState(false);
  const [geoStatus, setGeoStatus] = useState<GeoStatus | null>(null);

  const [planning, setPlanning] = useState(false);
  const [planError, setPlanError] = useState<PlanErrorState | null>(null);
  const [plan, setPlan] = useState<TripPlanResponse | null>(null);
  const [plannedRequest, setPlannedRequest] = useState<TripRequest | null>(null);
  const [selectedOptionId, setSelectedOptionId] = useState("");
  const [showAllOptions, setShowAllOptions] = useState(false);

  const [saveDialogOpen, setSaveDialogOpen] = useState(false);
  const [saveTitle, setSaveTitle] = useState("");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getLocations(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return;
        setLocations(data);
      })
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === "AbortError") return;
        setLocationsError(
          reason instanceof Error
            ? reason.message
            : "Unable to load destinations right now.",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLocationsLoading(false);
      });
    return () => controller.abort();
  }, [locationsReloadToken]);

  useEffect(() => {
    return () => {
      planAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    if (!saveDialogOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving) setSaveDialogOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [saveDialogOpen, saving]);

  const resumeSave = searchParams.get("resumeSave") === "1";

  useEffect(() => {
    if (!resumeSave || auth.loading || restoredPendingRef.current) return;
    if (!auth.configured || !auth.user) return;
    const timer = window.setTimeout(() => {
      if (restoredPendingRef.current) return;
      restoredPendingRef.current = true;

      try {
        const raw = window.sessionStorage.getItem(PENDING_TRIP_KEY);
        if (raw) {
          const parsed = JSON.parse(raw) as Partial<PendingTripPayload>;
          if (
            parsed.request &&
            parsed.plan &&
            Array.isArray(parsed.request.destinations) &&
            Array.isArray(parsed.plan.options)
          ) {
            const request = parsed.request;
            const restoredPlan = parsed.plan;
            const preferredOption =
              restoredPlan.options.find(
                (option) => option.id === parsed.selectedOptionId,
              ) ??
              restoredPlan.options.find(
                (option) => option.id === restoredPlan.recommended_option_id,
              ) ??
              restoredPlan.options[0];
            setSource(request.source);
            setDestinations(request.destinations);
            setDaysInput(String(request.days));
            setBudgetInput(String(request.budget));
            setPreference(request.preference || "any");
            setModes(
              Array.isArray(request.travel_modes) ? request.travel_modes : [],
            );
            setReturnToSource(Boolean(request.return_to_source));
            setStartDate(parsed.startDate || "");
            setPlan(restoredPlan);
            setPlannedRequest(request);
            setSelectedOptionId(preferredOption?.id ?? "");
            setShowAllOptions(false);
            setPlanError(null);
            setSaveTitle(buildTripTitle(request.source, request.destinations));
            setSaveError(null);
            setSaveDialogOpen(true);
          }
        }
        window.sessionStorage.removeItem(PENDING_TRIP_KEY);
      } catch {
        window.sessionStorage.removeItem(PENDING_TRIP_KEY);
      }
      router.replace("/plan", { scroll: false });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [resumeSave, auth.loading, auth.configured, auth.user, router]);

  useEffect(() => {
    if (sourceParamHandledRef.current || locations.length === 0) return;
    const requested = searchParams.get("source");
    if (!requested) return;
    const match = locations.find(
      (location) => location.name.toLowerCase() === requested.toLowerCase(),
    );
    if (!match) return;
    sourceParamHandledRef.current = true;
    const timer = window.setTimeout(() => {
      setSource(match.name);
      setDestinations((previous) =>
        previous.filter((destination) => destination !== match.name),
      );
    }, 0);
    return () => window.clearTimeout(timer);
  }, [locations, searchParams]);

  const parsedDays = Number.parseInt(daysInput, 10);
  const parsedBudget = Number(budgetInput);
  const sliderBudget = clampBudget(parsedBudget);

  const searchResults = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return locations.slice(0, 7);
    return locations
      .filter(
        (location) =>
          location.name.toLowerCase().includes(query) ||
          (location.state ?? "").toLowerCase().includes(query),
      )
      .slice(0, 7);
  }, [locations, searchQuery]);

  const selectedOption = useMemo(() => {
    if (!plan) return null;
    return (
      plan.options.find((option) => option.id === selectedOptionId) ??
      plan.options[0] ??
      null
    );
  }, [plan, selectedOptionId]);

  const selectedLegs = selectedOption?.travel_route.legs ?? EMPTY_LEGS;

  const legendModes = useMemo(() => {
    const seen: TransportMode[] = [];
    for (const leg of selectedLegs) {
      if (!seen.includes(leg.mode)) seen.push(leg.mode);
    }
    return seen;
  }, [selectedLegs]);

  const currentFormKey = JSON.stringify({
    source: source.trim(),
    destinations,
    days: Number.isFinite(parsedDays) ? parsedDays : null,
    budget: Number.isFinite(parsedBudget) ? parsedBudget : null,
    preference,
    travel_modes: modes,
    return_to_source: returnToSource,
  });
  const plannedFormKey = plannedRequest
    ? JSON.stringify({
        source: plannedRequest.source,
        destinations: plannedRequest.destinations,
        days: plannedRequest.days,
        budget: plannedRequest.budget,
        preference: plannedRequest.preference,
        travel_modes: plannedRequest.travel_modes,
        return_to_source: plannedRequest.return_to_source,
      })
    : null;
  const isPlanStale = Boolean(plan && plannedRequest && currentFormKey !== plannedFormKey);

  const openPlace = useCallback((name: string) => {
    setSelectedPlace(name);
  }, []);

  const closePlace = useCallback(() => {
    setSelectedPlace(null);
  }, []);

  const handlePlanFrom = useCallback((name: string) => {
    setSource(name);
    setDestinations((previous) =>
      previous.filter((destination) => destination !== name),
    );
    setSelectedPlace(null);
    setPlanError(null);
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(max-width: 1023px)").matches
    ) {
      window.setTimeout(() => {
        formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 80);
    }
  }, []);

  const handleAddStop = useCallback(
    (name: string) => {
      if (name === source) return;
      setDestinations((previous) => {
        if (previous.includes(name) || previous.length >= MAX_DESTINATIONS) {
          return previous;
        }
        return [...previous, name];
      });
    },
    [source],
  );

  const handleSourceChange = (value: string) => {
    setSource(value);
    const exactMatch = locations.find((location) => location.name === value);
    if (exactMatch) {
      setDestinations((previous) =>
        previous.filter((destination) => destination !== exactMatch.name),
      );
    }
  };

  const handleAddDestination = (name: string) => {
    if (name === source || destinations.includes(name)) return;
    if (destinations.length >= MAX_DESTINATIONS) {
      setToast(`You can add up to ${MAX_DESTINATIONS} stops.`);
      return;
    }
    setDestinations((previous) => [...previous, name]);
  };

  const handleUseLocation = () => {
    if (locations.length === 0) {
      setGeoStatus({
        tone: "error",
        text: "The destination catalogue is still loading. Pick a starting city manually.",
      });
      return;
    }
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setGeoStatus({
        tone: "error",
        text: "Geolocation isn’t available in this browser. Pick a starting city manually.",
      });
      return;
    }
    setGeoBusy(true);
    setGeoStatus(null);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setGeoBusy(false);
        const nearest = findNearestLocation(
          locations,
          position.coords.latitude,
          position.coords.longitude,
        );
        if (!nearest || nearest.lat === null || nearest.lon === null) {
          setGeoStatus({
            tone: "error",
            text: "We couldn’t match your location to a catalogue city. Pick a starting city manually.",
          });
          return;
        }
        setSource(nearest.name);
        setDestinations((previous) =>
          previous.filter((destination) => destination !== nearest.name),
        );
        const distance = haversineKm(
          position.coords.latitude,
          position.coords.longitude,
          nearest.lat,
          nearest.lon,
        );
        setGeoStatus({
          tone: "success",
          text: `Closest catalogue hub: ${nearest.name}${
            distance >= 1 ? ` (about ${Math.round(distance)} km away)` : ""
          }.`,
        });
      },
      (error) => {
        setGeoBusy(false);
        const text =
          error.code === 1
            ? "Location permission was denied. Pick your starting city manually."
            : error.code === 3
              ? "Location lookup timed out. Pick your starting city manually."
              : "We couldn’t read your location. Pick your starting city manually.";
        setGeoStatus({ tone: "error", text });
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  };

  const toggleMode = (mode: TransportMode) => {
    setModes((previous) =>
      previous.includes(mode)
        ? previous.filter((item) => item !== mode)
        : [...previous, mode],
    );
  };

  const applyQuickRoute = (preset: QuickRoute) => {
    setSource(preset.source);
    setDestinations(preset.destinations);
    setDaysInput(String(preset.days));
    setBudgetInput(String(preset.budget));
    setPreference("any");
    setModes([]);
    setReturnToSource(true);
    setStopDraft("");
    setSelectedPlace(null);
    setPlanError(null);
    setGeoStatus(null);
    setPlan(null);
    setPlannedRequest(null);
    setSelectedOptionId("");
    setShowAllOptions(false);
    setToast(`${preset.label} loaded — adjust anything and press Find my smart route.`);
  };

  const submitPlan = async (budgetOverride?: number) => {
    if (planning) return;
    setPlanError(null);

    if (locationsError && locations.length === 0) {
      setPlanError({
        message:
          "The destination catalogue isn’t loaded yet. Retry loading it before planning.",
      });
      return;
    }
    const matchedSource = locations.find(
      (location) =>
        location.name.toLowerCase() === source.trim().toLowerCase(),
    );
    if (!source.trim()) {
      setPlanError({ message: "Choose a starting city first." });
      return;
    }
    if (!matchedSource) {
      setPlanError({
        message:
          "Pick a starting city from the suggestions so we can match it to the catalogue.",
      });
      return;
    }
    if (destinations.length === 0) {
      setPlanError({ message: "Add at least one destination to plan a route." });
      return;
    }
    if (destinations.includes(matchedSource.name)) {
      setPlanError({
        message:
          "Your starting city can’t also be a destination. Remove it from your stops or pick another start.",
      });
      return;
    }
    if (!Number.isFinite(parsedDays) || String(parsedDays) !== daysInput.trim()) {
      setPlanError({ message: "Enter the number of days as a whole number." });
      return;
    }
    if (parsedDays < 1 || parsedDays > MAX_DAYS) {
      setPlanError({
        message: `Choose a trip length between 1 and ${MAX_DAYS} days.`,
      });
      return;
    }
    if (parsedDays < destinations.length) {
      setPlanError({
        message: `You need at least ${destinations.length} days for ${destinations.length} stops, or remove a stop.`,
      });
      return;
    }

    const budget = budgetOverride ?? parsedBudget;
    if (!Number.isFinite(budget) || budget <= 0) {
      setPlanError({ message: "Enter a total budget above zero." });
      return;
    }
    if (budget > 1_000_000_000) {
      setPlanError({ message: "That budget is too large for the planner." });
      return;
    }
    if (budgetOverride !== undefined) {
      setBudgetInput(String(budgetOverride));
    }

    const request: TripRequest = {
      source: matchedSource.name,
      destinations,
      days: parsedDays,
      budget,
      preference,
      travel_modes: modes,
      return_to_source: returnToSource,
    };
    setSource(matchedSource.name);

    planAbortRef.current?.abort();
    const controller = new AbortController();
    planAbortRef.current = controller;
    setPlanning(true);
    try {
      const result = await planTrip(request, controller.signal);
      if (controller.signal.aborted) return;
      setPlan(result);
      setPlannedRequest(request);
      const recommended =
        result.options.find(
          (option) => option.id === result.recommended_option_id,
        ) ??
        result.options.find((option) => option.recommended) ??
        result.options[0];
      setSelectedOptionId(recommended?.id ?? "");
      setShowAllOptions(false);
      setPlanError(null);
      window.setTimeout(() => {
        resultsRef.current?.scrollIntoView({
          behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
            ? "auto"
            : "smooth",
          block: "start",
        });
      }, 140);
    } catch (reason: unknown) {
      if (reason instanceof DOMException && reason.name === "AbortError") return;
      if (reason instanceof ApiError) {
        setPlanError({
          message: reason.message,
          code: reason.code,
          minimumBudget: reason.minimumBudget,
        });
      } else {
        setPlanError({
          message: "Something went wrong while planning your route. Please try again.",
        });
      }
    } finally {
      if (!controller.signal.aborted) setPlanning(false);
    }
  };

  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitPlan();
  };

  const handleExport = () => {
    if (!plan || !plannedRequest) return;
    downloadTripJson({
      title: buildTripTitle(plannedRequest.source, plannedRequest.destinations),
      request: plannedRequest,
      plan,
      selectedOptionId: selectedOption?.id,
      startDate: startDate || null,
    });
    setToast("Itinerary JSON downloaded.");
  };

  const handleSaveRequest = () => {
    if (!plan || !plannedRequest) return;
    if (!auth.user) {
      if (!auth.configured) {
        setToast(
          "Saving needs Supabase sign-in on this deployment. You can export the JSON instead.",
        );
        return;
      }
      const pending: PendingTripPayload = {
        request: plannedRequest,
        plan,
        selectedOptionId: selectedOption?.id ?? selectedOptionId,
        startDate,
      };
      try {
        window.sessionStorage.setItem(PENDING_TRIP_KEY, JSON.stringify(pending));
      } catch {
        setToast("We couldn’t keep your plan in this browser. Sign in and plan again to save.");
        return;
      }
      router.push(
        `/login?next=${encodeURIComponent("/plan?resumeSave=1")}`,
      );
      return;
    }
    setSaveTitle(buildTripTitle(plannedRequest.source, plannedRequest.destinations));
    setSaveError(null);
    setSaveDialogOpen(true);
  };

  const handleConfirmSave = async () => {
    if (saving) return;
    if (!plan || !plannedRequest || !auth.user) {
      setSaveError("Your session ended. Sign in again and retry.");
      return;
    }
    const title = saveTitle.trim();
    if (title.length < 1 || title.length > 120) {
      setSaveError("Give your trip a title between 1 and 120 characters.");
      return;
    }
    const client = getSupabaseBrowserClient();
    if (!client) {
      setSaveError("Saving isn’t configured on this deployment yet.");
      return;
    }
    setSaving(true);
    setSaveError(null);
    try {
      const { data, error } = await client
        .from("saved_trips")
        .insert({
          user_id: auth.user.id,
          title,
          request: plannedRequest,
          plan,
          selected_option_id: selectedOption?.id ?? selectedOptionId,
          start_date: startDate || null,
        })
        .select("id")
        .single();
      if (error) {
        setSaveError(
          error.code === "42501"
            ? "Your session doesn’t have permission to save this trip. Sign out and in again."
            : "We couldn’t save this trip. Check your connection and try again.",
        );
        return;
      }
      const savedId = (data as { id?: string } | null)?.id;
      if (!savedId) {
        setSaveError("The trip was saved, but we didn’t receive its link. Check My trips.");
        return;
      }
      setSaveDialogOpen(false);
      router.push(`/trips/${savedId}`);
    } catch {
      setSaveError("We couldn’t reach the save service. Check your connection and try again.");
    } finally {
      setSaving(false);
    }
  };

  const selectSearchResult = (name: string) => {
    openPlace(name);
    setSearchQuery("");
    setSearchFocused(false);
  };

  const selectedIsSource = Boolean(
    selectedPlace &&
      source.trim().toLowerCase() === selectedPlace.toLowerCase(),
  );
  const selectedIsDestination = Boolean(
    selectedPlace && destinations.includes(selectedPlace),
  );

  const retryLocations = () => {
    setLocationsLoading(true);
    setLocationsError(null);
    setLocationsReloadToken((token) => token + 1);
  };

  return (
    <main className="mx-auto flex w-full max-w-[1600px] flex-col lg:h-[calc(100vh-4rem)] lg:flex-row lg:overflow-hidden">
      <section
        ref={formRef}
        aria-label="Trip planner"
        className="scroll-slim order-2 w-full shrink-0 border-b border-line px-4 py-5 scroll-mt-20 sm:px-5 lg:order-1 lg:h-full lg:w-[480px] lg:overflow-y-auto lg:border-b-0 lg:border-r xl:w-[520px]"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <Eyebrow>Plan a route</Eyebrow>
            <h1 className="mt-1.5 font-display text-3xl font-semibold leading-none tracking-tight sm:text-4xl">
              Where to next?
            </h1>
            <p className="mt-2 max-w-sm text-xs leading-relaxed text-muted">
              Build a multi-city loop within your budget. We’ll weigh flights,
              trains, ferries, buses and roads for you.
            </p>
          </div>
          <span className="hidden h-11 w-11 shrink-0 place-items-center rounded-2xl bg-sage-soft text-sage sm:grid">
            <Compass className="h-5 w-5" aria-hidden="true" />
          </span>
        </div>

        <div className="mt-5 rounded-2xl border border-line bg-surface/70 p-3">
          <p className="flex items-center gap-1.5 font-mono text-[9px] font-bold uppercase tracking-[0.16em] text-muted">
            <Sparkles className="h-3 w-3 text-accent" aria-hidden="true" />
            Try an example route
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {QUICK_ROUTES.map((preset) => (
              <button
                key={preset.id}
                type="button"
                onClick={() => applyQuickRoute(preset)}
                title={preset.hint}
                className="rounded-full border border-line bg-surface px-3 py-1.5 text-[11px] font-semibold transition-colors hover:border-accent/50 hover:bg-accent/10"
              >
                {preset.label}
                <span className="ml-1.5 hidden font-normal text-muted sm:inline">
                  {preset.hint}
                </span>
              </button>
            ))}
          </div>
        </div>

        {locationsError ? (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2.5 rounded-2xl border border-danger/25 bg-danger-soft p-3.5 text-xs text-danger"
          >
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Destinations couldn’t load.</p>
              <p className="mt-1 leading-relaxed">{locationsError}</p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                className="mt-2"
                onClick={retryLocations}
              >
                Retry catalogue
              </Button>
            </div>
          </div>
        ) : null}

        <form onSubmit={handleFormSubmit} className="mt-5 space-y-6" noValidate>
          <div className="space-y-4">
            <div>
              <div className="mb-1.5 flex items-center justify-between gap-3">
                <span className="text-xs font-semibold text-muted">
                  Starting city
                </span>
                <button
                  type="button"
                  onClick={handleUseLocation}
                  disabled={geoBusy || locationsLoading}
                  className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-sage underline-offset-4 hover:underline disabled:opacity-50"
                >
                  {geoBusy ? (
                    <LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <LocateFixed className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {geoBusy ? "Finding you…" : "Use my location"}
                </button>
              </div>
              <LocationPicker
                locations={locations}
                value={source}
                onChange={handleSourceChange}
                placeholder="Search from the catalogue…"
                ariaLabel="Starting city"
              />
              {geoStatus ? (
                <p
                  role="status"
                  className={cn(
                    "mt-1.5 text-[11px] leading-relaxed",
                    geoStatus.tone === "error" ? "text-danger" : "text-sage",
                  )}
                >
                  {geoStatus.text}
                </p>
              ) : null}
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between gap-3">
                <span className="text-xs font-semibold text-muted">
                  Destinations
                </span>
                <span className="font-mono text-[10px] text-muted">
                  {destinations.length} / {MAX_DESTINATIONS}
                </span>
              </div>

              {destinations.length > 0 ? (
                <ul className="mb-2.5 space-y-1.5" aria-label="Selected destinations">
                  {destinations.map((destination, index) => (
                    <li
                      key={destination}
                      className="flex items-center gap-2.5 rounded-xl border border-line bg-surface px-3 py-2"
                    >
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-sage-soft font-mono text-[10px] font-bold text-sage">
                        {index + 1}
                      </span>
                      <span className="flex-1 truncate text-sm font-semibold">
                        {destination}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setDestinations((previous) =>
                            previous.filter((item) => item !== destination),
                          )
                        }
                        aria-label={`Remove ${destination}`}
                        className="grid h-7 w-7 place-items-center rounded-full text-muted transition-colors hover:bg-danger-soft hover:text-danger"
                      >
                        <X className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mb-2.5 rounded-xl border border-dashed border-line px-3 py-2.5 text-[11px] leading-relaxed text-muted">
                  No stops yet. Add places from the map or start typing below.
                  The planner reorders stops for the best route.
                </p>
              )}

              <LocationPicker
                locations={locations}
                value={stopDraft}
                onChange={setStopDraft}
                onSelect={(name) => {
                  handleAddDestination(name);
                  setStopDraft("");
                }}
                exclude={[source, ...destinations]}
                disabled={destinations.length >= MAX_DESTINATIONS}
                placeholder={
                  destinations.length >= MAX_DESTINATIONS
                    ? `${MAX_DESTINATIONS} stops is the maximum`
                    : "Add a destination…"
                }
                ariaLabel="Add a destination"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="start-date"
                className="mb-1.5 flex items-center justify-between text-xs font-semibold text-muted"
              >
                Start date
                <span className="font-mono text-[9px] font-normal uppercase tracking-[0.1em]">
                  optional
                </span>
              </label>
              <div className="relative">
                <CalendarDays
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
                  aria-hidden="true"
                />
                <input
                  id="start-date"
                  type="date"
                  value={startDate}
                  onChange={(event) => setStartDate(event.target.value)}
                  className="field-input !pl-9"
                />
              </div>
            </div>
            <div>
              <label
                htmlFor="trip-days"
                className="mb-1.5 block text-xs font-semibold text-muted"
              >
                Days
              </label>
              <input
                id="trip-days"
                type="number"
                inputMode="numeric"
                min={1}
                max={MAX_DAYS}
                step={1}
                value={daysInput}
                onChange={(event) => setDaysInput(event.target.value)}
                className="field-input font-mono"
              />
            </div>
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between gap-3">
              <label
                htmlFor="trip-budget"
                className="flex items-center gap-1.5 text-xs font-semibold text-muted"
              >
                <Wallet className="h-3.5 w-3.5" aria-hidden="true" />
                Total budget
              </label>
              <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                strict cap
              </span>
            </div>
            <div className="relative">
              <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-sm font-semibold text-muted">
                ₹
              </span>
              <input
                id="trip-budget"
                type="number"
                inputMode="numeric"
                min={1}
                step={1000}
                value={budgetInput}
                onChange={(event) => setBudgetInput(event.target.value)}
                className="field-input !pl-8 font-mono font-semibold"
              />
            </div>
            <input
              type="range"
              aria-label="Budget slider"
              min={MIN_BUDGET}
              max={MAX_BUDGET}
              step={1000}
              value={sliderBudget}
              onChange={(event) => setBudgetInput(event.target.value)}
              className="mt-3 w-full accent-[var(--accent)]"
            />
            <div className="mt-1 flex justify-between font-mono text-[9px] uppercase tracking-[0.08em] text-muted">
              <span>{formatINR(MIN_BUDGET)}</span>
              <span>{formatINR(MAX_BUDGET)}+</span>
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {BUDGET_PRESETS.map((amount) => (
                <button
                  key={amount}
                  type="button"
                  onClick={() => setBudgetInput(String(amount))}
                  className={cn(
                    "rounded-full border px-2.5 py-1 text-[10px] font-semibold transition-colors",
                    parsedBudget === amount
                      ? "border-accent bg-accent/10 text-accent"
                      : "border-line bg-surface text-muted hover:text-foreground",
                  )}
                >
                  {formatINR(amount)}
                </button>
              ))}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-muted">
              We never return a plan above this number. If the trip doesn’t fit,
              we’ll tell you the minimum budget instead.
            </p>
          </div>

          <div>
            <label
              htmlFor="trip-preference"
              className="mb-1.5 block text-xs font-semibold text-muted"
            >
              Travel style
            </label>
            <div className="relative">
              <select
                id="trip-preference"
                value={preference}
                onChange={(event) => setPreference(event.target.value)}
                className="field-input appearance-none pr-10"
              >
                {PREFERENCES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <ChevronDown
                className="pointer-events-none absolute right-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted"
                aria-hidden="true"
              />
            </div>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between gap-3">
              <span className="text-xs font-semibold text-muted">
                Ways to travel
              </span>
              {modes.length > 0 ? (
                <button
                  type="button"
                  onClick={() => setModes([])}
                  className="text-[11px] font-semibold text-accent underline-offset-4 hover:underline"
                >
                  Allow all modes
                </button>
              ) : (
                <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
                  all five open
                </span>
              )}
            </div>
            <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
              {TRANSPORT_MODES.map((mode) => {
                const active = modes.includes(mode.value);
                return (
                  <button
                    key={mode.value}
                    type="button"
                    data-active={active}
                    aria-pressed={active}
                    onClick={() => toggleMode(mode.value)}
                    title={mode.blurb}
                    className="mode-pill flex items-center gap-1.5 rounded-xl px-2.5 py-2 text-xs font-semibold"
                  >
                    <span
                      className="h-2 w-2 shrink-0 rounded-full"
                      style={{ background: mode.color }}
                    />
                    <ModeIcon mode={mode.value} className="h-3.5 w-3.5 shrink-0" />
                    {mode.label}
                  </button>
                );
              })}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-muted">
              {modes.length === 0
                ? "We’ll compare all five modes, including ferries and roads."
                : "Only the selected modes may be used in your route."}
            </p>
          </div>

          <div className="flex items-center justify-between gap-4 rounded-2xl border border-line bg-surface p-3.5">
            <div>
              <span id="return-to-source-label" className="text-sm font-semibold">
                Return to starting city
              </span>
              <p className="mt-0.5 text-[11px] leading-relaxed text-muted">
                Close the loop instead of ending at the last stop.
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={returnToSource}
              aria-labelledby="return-to-source-label"
              onClick={() => setReturnToSource((value) => !value)}
              className={cn(
                "relative h-7 w-12 shrink-0 rounded-full border border-line transition-colors",
                returnToSource ? "bg-accent" : "bg-surface-2",
              )}
            >
              <span
                className={cn(
                  "absolute top-1/2 block h-5 w-5 -translate-y-1/2 rounded-full bg-white shadow transition-all duration-200",
                  returnToSource ? "left-6" : "left-1",
                )}
              />
            </button>
          </div>

          {planError ? (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-2xl border border-danger/30 bg-danger-soft p-4 text-xs text-danger"
            >
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold leading-relaxed">{planError.message}</p>
                {planError.minimumBudget ? (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    className="mt-2.5"
                    loading={planning}
                    onClick={() => void submitPlan(planError.minimumBudget)}
                  >
                    Set budget to {formatINR(planError.minimumBudget)} and retry
                  </Button>
                ) : null}
              </div>
            </div>
          ) : null}

          <Button
            type="submit"
            size="lg"
            className="w-full"
            loading={planning}
            disabled={planning}
          >
            {planning ? (
              "Comparing routes…"
            ) : (
              <>
                <Route className="h-4 w-4" aria-hidden="true" />
                Find my smart route
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </>
            )}
          </Button>
        </form>

        {plan && plannedRequest ? (
          <div ref={resultsRef} className="mt-8 scroll-mt-20 border-t border-line pt-7">
            {isPlanStale ? (
              <div className="mb-4 flex items-start gap-2 rounded-2xl border border-gold/30 bg-gold-soft/70 px-3.5 py-3 text-[11px] leading-relaxed text-foreground">
                <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold" aria-hidden="true" />
                <p>
                  Your plan below reflects the previous inputs. Press{" "}
                  <span className="font-semibold">Find my smart route</span> to
                  refresh it with your latest changes.
                </p>
              </div>
            ) : null}
            <TripResults
              plan={plan}
              request={plannedRequest}
              selectedOptionId={selectedOptionId}
              onSelectOption={setSelectedOptionId}
              showAllOptions={showAllOptions}
              onToggleOptions={() => setShowAllOptions((value) => !value)}
              onSave={handleSaveRequest}
              onExport={handleExport}
            />
          </div>
        ) : (
          <div className="mt-8 rounded-2xl border border-dashed border-line p-5 text-center">
            <span className="mx-auto grid h-10 w-10 place-items-center rounded-full bg-sage-soft text-sage">
              <MapPinned className="h-4 w-4" aria-hidden="true" />
            </span>
            <p className="mt-3 text-sm font-semibold">Your route will land here.</p>
            <p className="mx-auto mt-1 max-w-xs text-[11px] leading-relaxed text-muted">
              Compare transport options, see the line-by-line budget, choose a
              route and save it to reopen later on any device.
            </p>
          </div>
        )}
      </section>

      <section
        aria-label="Interactive destination map"
        className="relative order-1 h-[52vh] min-h-[380px] w-full shrink-0 overflow-hidden lg:order-2 lg:h-full lg:min-h-0 lg:w-auto lg:min-w-0 lg:flex-1 lg:shrink"
      >
        <TripMap
          locations={locations}
          selectedPlace={selectedPlace}
          onSelectPlace={openPlace}
          legs={selectedLegs}
        />

        <div className="absolute left-3 top-3 z-[500] w-[min(340px,calc(100%-1.5rem))]">
          <div
            className="relative"
            onBlur={(event) => {
              if (
                !event.currentTarget.contains(event.relatedTarget as Node | null)
              ) {
                setSearchFocused(false);
              }
            }}
          >
            <form
              onSubmit={(event) => {
                event.preventDefault();
                if (searchResults[0]) selectSearchResult(searchResults[0].name);
              }}
            >
              <Search
                className="pointer-events-none absolute left-3.5 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-muted"
                aria-hidden="true"
              />
              <input
                type="search"
                value={searchQuery}
                onChange={(event) => {
                  setSearchQuery(event.target.value);
                  setSearchFocused(true);
                }}
                onFocus={() => setSearchFocused(true)}
                onKeyDown={(event) => {
                  if (event.key === "Escape") setSearchFocused(false);
                }}
                placeholder="Search 20 destinations…"
                aria-label="Search destinations on the map"
                autoComplete="off"
                className="field-input !bg-surface/95 !py-2.5 !pl-10 !pr-9 shadow-[0_10px_28px_-16px_rgb(var(--shadow-color)/0.45)] backdrop-blur"
              />
              {searchQuery ? (
                <button
                  type="button"
                  aria-label="Clear destination search"
                  onClick={() => setSearchQuery("")}
                  className="absolute right-2.5 top-1/2 z-10 grid h-7 w-7 -translate-y-1/2 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-foreground"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              ) : null}
            </form>

            {searchFocused ? (
              <div
                role="listbox"
                aria-label="Destination search results"
                className="mt-2 overflow-hidden rounded-2xl border border-line bg-surface p-1.5 shadow-[0_24px_50px_-18px_rgb(var(--shadow-color)/0.45)]"
              >
                <p className="px-3 pb-1.5 pt-1 font-mono text-[9px] font-bold uppercase tracking-[0.16em] text-muted">
                  {searchQuery.trim() ? "Matching destinations" : "Explore destinations"}
                </p>
                {locationsLoading ? (
                  <div className="px-3 py-3">
                    <Spinner label="Loading destinations…" />
                  </div>
                ) : searchResults.length > 0 ? (
                  searchResults.map((location) => (
                    <button
                      key={location.slug}
                      type="button"
                      role="option"
                      aria-selected={selectedPlace === location.name}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => selectSearchResult(location.name)}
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
                        </span>
                      </span>
                      <span className="shrink-0 font-mono text-[9px] uppercase tracking-[0.1em] text-sage">
                        View
                      </span>
                    </button>
                  ))
                ) : (
                  <p className="px-3 py-3 text-xs leading-relaxed text-muted">
                    No destination matches “{searchQuery.trim()}”. Clear the search
                    to browse the map.
                  </p>
                )}
              </div>
            ) : null}
          </div>
        </div>

        {legendModes.length > 0 ? (
          <div className="pointer-events-none absolute bottom-3 left-3 z-[450] hidden rounded-2xl border border-line bg-surface/90 p-3 shadow-sm backdrop-blur sm:block">
            <p className="font-mono text-[9px] font-bold uppercase tracking-[0.16em] text-muted">
              Route key
            </p>
            <div className="mt-2 space-y-1.5">
              {legendModes.map((mode) => {
                const meta = MODE_META[mode];
                return (
                  <div key={mode} className="flex items-center gap-2 text-[11px] font-semibold">
                    <svg width="26" height="6" aria-hidden="true" className="shrink-0">
                      <line
                        x1="1"
                        y1="3"
                        x2="25"
                        y2="3"
                        stroke={meta.color}
                        strokeWidth="3"
                        strokeDasharray={meta.dashArray}
                        strokeLinecap="round"
                      />
                    </svg>
                    {meta.label}
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="pointer-events-none absolute bottom-3 left-3 z-[450] hidden items-center gap-1.5 rounded-full border border-line bg-surface/90 px-3 py-1.5 text-[11px] font-semibold text-muted shadow-sm backdrop-blur sm:inline-flex">
            <MapPinned className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
            Tap a marker to explore a destination
          </div>
        )}

        {locationsError && locations.length === 0 ? (
          <div className="absolute inset-0 z-[600] flex items-center justify-center bg-background/65 p-4 backdrop-blur-sm">
            <div className="max-w-sm rounded-3xl border border-line bg-surface p-5 text-center shadow-xl">
              <CircleAlert className="mx-auto h-7 w-7 text-danger" aria-hidden="true" />
              <p className="mt-2 font-display text-2xl font-semibold tracking-tight">
                The map needs its destinations.
              </p>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">
                {locationsError}
              </p>
              <Button
                type="button"
                className="mt-4"
                onClick={retryLocations}
              >
                Retry
              </Button>
            </div>
          </div>
        ) : null}

        <AnimatePresence>
          {selectedPlace ? (
            <DestinationPanel
              key={selectedPlace}
              placeName={selectedPlace}
              onClose={closePlace}
              onPlanFrom={handlePlanFrom}
              onAddStop={handleAddStop}
              isSource={selectedIsSource}
              isDestination={selectedIsDestination}
              canAddStop={destinations.length < MAX_DESTINATIONS}
            />
          ) : null}
        </AnimatePresence>
      </section>

      <AnimatePresence>
        {saveDialogOpen ? (
          <motion.div
            key="save-dialog"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-[1300] flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget && !saving) {
                setSaveDialogOpen(false);
              }
            }}
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-labelledby="save-dialog-title"
              initial={{ opacity: 0, y: 12, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.98 }}
              transition={{ duration: 0.2, ease: "easeOut" }}
              className="w-full max-w-md rounded-3xl border border-line bg-surface p-5 shadow-2xl sm:p-6"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <Eyebrow>Save this route</Eyebrow>
                  <h2
                    id="save-dialog-title"
                    className="mt-1.5 font-display text-3xl font-semibold tracking-tight"
                  >
                    Name your trip.
                  </h2>
                </div>
                <button
                  type="button"
                  aria-label="Close save dialog"
                  disabled={saving}
                  onClick={() => setSaveDialogOpen(false)}
                  className="grid h-8 w-8 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-foreground disabled:opacity-40"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <p className="mt-2 text-xs leading-relaxed text-muted">
                Saved privately to your account. You can make a read-only share
                link later from the trip page.
              </p>

              <div className="mt-4">
                <label
                  htmlFor="saved-trip-title"
                  className="mb-1.5 block text-xs font-semibold text-muted"
                >
                  Trip title
                </label>
                <input
                  id="saved-trip-title"
                  type="text"
                  autoFocus
                  maxLength={120}
                  value={saveTitle}
                  onChange={(event) => setSaveTitle(event.target.value)}
                  placeholder="e.g. Winter in Tamil Nadu"
                  className="field-input"
                  disabled={saving}
                />
              </div>

              {plannedRequest && selectedOption ? (
                <div className="mt-3 flex items-center justify-between gap-3 rounded-2xl bg-surface-2/70 px-3.5 py-3 text-xs">
                  <span className="truncate font-semibold">
                    {plannedRequest.source} → {plannedRequest.destinations.join(" → ")}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-muted">
                    {formatINR(selectedOption.total_cost)}
                  </span>
                </div>
              ) : null}

              {saveError ? (
                <p
                  role="alert"
                  className="mt-3 rounded-xl border border-danger/25 bg-danger-soft px-3.5 py-2.5 text-xs leading-relaxed text-danger"
                >
                  {saveError}
                </p>
              ) : null}

              <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                <Button
                  type="button"
                  variant="secondary"
                  disabled={saving}
                  onClick={() => setSaveDialogOpen(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  loading={saving}
                  disabled={saving}
                  onClick={() => void handleConfirmSave()}
                >
                  {saving ? (
                    "Saving trip…"
                  ) : (
                    <>
                      <BookmarkPlus className="h-4 w-4" aria-hidden="true" />
                      Save trip
                    </>
                  )}
                </Button>
              </div>
            </motion.div>
          </motion.div>
        ) : null}
      </AnimatePresence>

      <AnimatePresence>
        {toast ? (
          <motion.div
            key="toast"
            role="status"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            className="fixed bottom-5 left-1/2 z-[1400] max-w-[calc(100vw-2rem)] -translate-x-1/2 rounded-full border border-line bg-foreground px-4 py-2.5 text-center text-xs font-semibold text-background shadow-xl"
          >
            {toast}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </main>
  );
}
