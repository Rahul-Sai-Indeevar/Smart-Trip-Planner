"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowRight,
  Check,
  CircleAlert,
  Copy,
  Download,
  Globe2,
  Lock,
  MapPinned,
} from "lucide-react";
import { useEffect, useState } from "react";

import { TripViewer } from "@/components/trip-viewer";
import { Button, Eyebrow, Spinner } from "@/components/ui";
import { copyText, downloadTripJson } from "@/lib/export";
import { getSupabaseBrowserClient, isSupabaseConfigured } from "@/lib/supabase";
import type { SharedTripRow } from "@/lib/types";
import { formatDate, formatINR } from "@/lib/utils";

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const SHARED_COLUMNS =
  "id,title,request,plan,selected_option_id,start_date,share_token,created_at,updated_at";

export function SharedTripView() {
  const params = useParams<{ token: string }>();
  const rawToken = params?.token;
  const token = Array.isArray(rawToken) ? rawToken[0] : (rawToken ?? "");
  const configured = isSupabaseConfigured();
  const validToken = UUID_PATTERN.test(token);

  const [trip, setTrip] = useState<SharedTripRow | null>(null);
  const [loading, setLoading] = useState(configured && validToken);
  const [unavailable, setUnavailable] = useState(configured && !validToken);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [selectedOptionId, setSelectedOptionId] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!configured || !validToken) return;
    const client = getSupabaseBrowserClient();
    if (!client) return;
    let active = true;
    client
      .from("shared_trips")
      .select(SHARED_COLUMNS)
      .eq("share_token", token)
      .maybeSingle()
      .then(({ data, error: queryError }) => {
        if (!active) return;
        if (queryError) {
          setLoadError("We couldn’t load this shared trip. Please try again.");
        } else if (!data) {
          setUnavailable(true);
        } else {
          const row = data as unknown as SharedTripRow;
          setTrip(row);
          setLoadError(null);
          const initial =
            row.plan.options.find(
              (option) => option.id === row.selected_option_id,
            )?.id ??
            row.plan.options.find(
              (option) => option.id === row.plan.recommended_option_id,
            )?.id ??
            row.plan.options[0]?.id ??
            "";
          setSelectedOptionId(initial);
          document.title = `${row.title} · Shared trip · Smart Trip Planner`;
        }
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [configured, validToken, token, reloadToken]);

  const handleCopy = async () => {
    const success = await copyText(window.location.href);
    if (success) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    }
  };

  const handleExport = () => {
    if (!trip) return;
    downloadTripJson({
      title: trip.title,
      request: trip.request,
      plan: trip.plan,
      selectedOptionId: selectedOptionId || trip.selected_option_id,
      startDate: trip.start_date,
    });
  };

  if (!configured) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 sm:px-6">
        <div className="rounded-[2rem] border border-line bg-surface p-7 sm:p-9">
          <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-gold-soft text-gold">
            <Globe2 className="h-5 w-5" aria-hidden="true" />
          </span>
          <Eyebrow className="mt-5">Shared itinerary</Eyebrow>
          <h1 className="mt-2 font-display text-4xl font-semibold tracking-tight">
            Shared links need Supabase.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-muted">
            This deployment hasn’t connected Supabase Auth yet, so public share
            links can’t be opened here. You can still plan and export your own
            routes as a guest.
          </p>
          <Link
            href="/plan"
            className="mt-6 inline-flex h-11 items-center gap-2 rounded-xl bg-accent px-5 text-sm font-bold text-accent-foreground"
          >
            Open the planner
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </main>
    );
  }

  if (loading) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-5xl items-center justify-center px-4">
        <Spinner label="Opening shared itinerary…" />
      </main>
    );
  }

  if (unavailable || loadError || !trip) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-2xl flex-col items-center justify-center px-4 text-center">
        <span className="grid h-14 w-14 place-items-center rounded-2xl bg-gold-soft text-gold">
          {loadError ? (
            <CircleAlert className="h-6 w-6" aria-hidden="true" />
          ) : (
            <Lock className="h-6 w-6" aria-hidden="true" />
          )}
        </span>
        <h1 className="mt-5 font-display text-5xl font-semibold tracking-tight">
          {loadError ? "Couldn’t open that link." : "This link is private now."}
        </h1>
        <p className="mt-3 max-w-md text-sm leading-relaxed text-muted">
          {loadError ??
            "The owner may have made this trip private again, or the link is incomplete. Ask them for a fresh share link."}
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2.5">
          {loadError ? (
            <Button
              type="button"
              onClick={() => {
                setLoading(true);
                setLoadError(null);
                setUnavailable(false);
                setReloadToken((value) => value + 1);
              }}
            >
              Try again
            </Button>
          ) : null}
          <Link
            href="/plan"
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-foreground px-5 text-sm font-bold text-background"
          >
            Plan your own trip
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Link
            href="/"
            className="inline-flex h-11 items-center rounded-xl border border-line px-5 text-sm font-semibold hover:bg-surface-2"
          >
            Home
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-7 sm:px-6 sm:py-10">
      <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-start">
        <div className="min-w-0">
          <Eyebrow className="flex items-center gap-1.5">
            <Globe2 className="h-3 w-3" aria-hidden="true" />
            Shared itinerary
          </Eyebrow>
          <h1 className="mt-2 font-display text-4xl font-semibold leading-[0.98] tracking-[-0.035em] sm:text-5xl">
            {trip.title}
          </h1>
          <p className="mt-3 text-sm font-semibold text-foreground/85">
            {trip.request.source} → {trip.request.destinations.join(" → ")}
            {trip.request.return_to_source ? ` → ${trip.request.source}` : ""}
          </p>
          <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[10px] uppercase tracking-[0.1em] text-muted">
            <span>{trip.request.days} days</span>
            <span aria-hidden="true">·</span>
            <span>Budget {formatINR(trip.request.budget)}</span>
            {trip.start_date ? (
              <>
                <span aria-hidden="true">·</span>
                <span>Starts {formatDate(trip.start_date)}</span>
              </>
            ) : null}
            <span aria-hidden="true">·</span>
            <span>Shared {formatDate(trip.updated_at)}</span>
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Button type="button" variant="secondary" onClick={() => void handleCopy()}>
            {copied ? (
              <Check className="h-4 w-4 text-sage" aria-hidden="true" />
            ) : (
              <Copy className="h-4 w-4" aria-hidden="true" />
            )}
            {copied ? "Link copied" : "Copy link"}
          </Button>
          <Button type="button" variant="secondary" onClick={handleExport}>
            <Download className="h-4 w-4" aria-hidden="true" />
            Export JSON
          </Button>
          <Link
            href="/plan"
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-accent px-4 text-sm font-bold text-accent-foreground shadow-[0_10px_24px_-16px_color-mix(in_srgb,var(--accent)_75%,transparent)] transition-transform hover:-translate-y-0.5"
          >
            <MapPinned className="h-4 w-4" aria-hidden="true" />
            Plan your own
          </Link>
        </div>
      </div>

      <p className="mt-4 flex items-center gap-1.5 text-[11px] text-muted">
        <Lock className="h-3 w-3" aria-hidden="true" />
        Read-only itinerary shared by the trip owner. Compare options below, then
        export a copy or plan your own route.
      </p>

      <div className="mt-6">
        <TripViewer
          plan={trip.plan}
          request={trip.request}
          initialOptionId={selectedOptionId}
          onOptionChange={setSelectedOptionId}
        />
      </div>
    </main>
  );
}
