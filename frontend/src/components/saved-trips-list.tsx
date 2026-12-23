"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Bookmark,
  CircleAlert,
  Clock,
  Lock,
  MapPinned,
  Plus,
  Share2,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { ModeIcon } from "@/components/mode-icon";
import { Button, Eyebrow, Spinner } from "@/components/ui";
import { getSupabaseBrowserClient } from "@/lib/supabase";
import type { SavedTripRow } from "@/lib/types";
import { formatDate, formatDuration, formatINR } from "@/lib/utils";

export function SavedTripsList() {
  const router = useRouter();
  const { user, loading, configured } = useAuth();
  const [trips, setTrips] = useState<SavedTripRow[]>([]);
  const [fetching, setFetching] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const signedInRef = useRef(false);

  useEffect(() => {
    if (!loading && user) {
      signedInRef.current = true;
    } else if (!loading && configured && !user) {
      // Signing out from the header should return home, not bounce straight
      // into a login prompt; unauthenticated visits still go to sign-in.
      if (signedInRef.current) {
        router.replace("/");
      } else {
        router.replace(`/login?next=${encodeURIComponent("/trips")}`);
      }
    }
  }, [loading, configured, user, router]);

  useEffect(() => {
    if (!user) return;
    const client = getSupabaseBrowserClient();
    if (!client) return;
    let active = true;
    client
      .from("saved_trips")
      .select(
        "id,title,request,plan,selected_option_id,start_date,is_public,share_token,created_at,updated_at",
      )
      .order("created_at", { ascending: false })
      .then(({ data, error: queryError }) => {
        if (!active) return;
        if (queryError) {
          setLoadError(
            "We couldn’t load your saved trips. Refresh to try again.",
          );
        } else {
          setTrips((data ?? []) as unknown as SavedTripRow[]);
          setLoadError(null);
        }
        setFetching(false);
      });
    return () => {
      active = false;
    };
  }, [user, reloadToken]);

  const handleDelete = async (id: string) => {
    const client = getSupabaseBrowserClient();
    if (!client) return;
    setDeletingId(id);
    setActionError(null);
    const { error: deleteError } = await client
      .from("saved_trips")
      .delete()
      .eq("id", id);
    setDeletingId(null);
    if (deleteError) {
      setActionError("We couldn’t delete that trip. Please try again.");
      return;
    }
    setConfirmId(null);
    setTrips((previous) => previous.filter((trip) => trip.id !== id));
  };

  if (!configured) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 sm:px-6">
        <div className="rounded-[2rem] border border-line bg-surface p-7 sm:p-9">
          <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-gold-soft text-gold">
            <Lock className="h-5 w-5" aria-hidden="true" />
          </span>
          <Eyebrow className="mt-5">Saved trips</Eyebrow>
          <h1 className="mt-2 font-display text-4xl font-semibold tracking-tight">
            Accounts need one more connection.
          </h1>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted">
            Supabase Auth is not configured on this deployment yet. Once the
            project URL and public anon key are added, saved trips unlock here.
            Guests can still plan, compare routes and export itineraries.
          </p>
          <div className="mt-6 flex flex-wrap gap-2.5">
            <Link
              href="/plan"
              className="inline-flex h-11 items-center gap-2 rounded-xl bg-accent px-5 text-sm font-bold text-accent-foreground"
            >
              Open the planner
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              href="/"
              className="inline-flex h-11 items-center rounded-xl border border-line px-5 text-sm font-semibold transition-colors hover:bg-surface-2"
            >
              Back home
            </Link>
          </div>
        </div>
      </main>
    );
  }

  if (loading || !user) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-5xl items-center justify-center px-4">
        <Spinner label="Taking you to sign in…" />
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <Eyebrow>Your library</Eyebrow>
          <h1 className="mt-2 font-display text-5xl font-semibold leading-none tracking-[-0.04em] sm:text-6xl">
            Saved trips.
          </h1>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-muted">
            Private to <span className="font-semibold text-foreground">{user.email}</span>{" "}
            unless you publish a read-only share link. Reopen a route to compare
            options, export it or change sharing.
          </p>
        </div>
        <Link
          href="/plan"
          className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-accent px-5 text-sm font-bold text-accent-foreground shadow-[0_12px_28px_-16px_color-mix(in_srgb,var(--accent)_75%,transparent)] transition-transform hover:-translate-y-0.5"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          Plan a new trip
        </Link>
      </div>

      {actionError ? (
        <div
          role="alert"
          className="mt-6 flex items-start gap-2.5 rounded-2xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs leading-relaxed text-danger"
        >
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          {actionError}
        </div>
      ) : null}

      {fetching ? (
        <div className="mt-9 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }).map((_, index) => (
            <div
              key={index}
              className="h-64 animate-pulse rounded-3xl border border-line bg-surface"
            />
          ))}
        </div>
      ) : loadError ? (
        <div
          role="alert"
          className="mt-9 rounded-3xl border border-danger/25 bg-surface p-7 text-center"
        >
          <CircleAlert className="mx-auto h-8 w-8 text-danger" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold">{loadError}</p>
          <Button
            type="button"
            variant="secondary"
            className="mt-4"
            onClick={() => {
              setFetching(true);
              setLoadError(null);
              setReloadToken((token) => token + 1);
            }}
          >
            Try again
          </Button>
        </div>
      ) : trips.length === 0 ? (
        <div className="mt-9 rounded-[2rem] border border-dashed border-line bg-surface/55 px-6 py-16 text-center">
          <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-sage-soft text-sage">
            <MapPinned className="h-6 w-6" aria-hidden="true" />
          </span>
          <h2 className="mt-5 font-display text-3xl font-semibold tracking-tight">
            No saved routes yet.
          </h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-muted">
            Plan a trip on the map, compare the transport options and save the
            one you like. It will appear here on every device you sign in from.
          </p>
          <Link
            href="/plan"
            className="mt-6 inline-flex h-11 items-center gap-2 rounded-xl bg-foreground px-5 text-sm font-bold text-background"
          >
            Start planning
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      ) : (
        <div className="mt-9 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {trips.map((trip) => {
            const selected =
              trip.plan.options.find(
                (option) => option.id === trip.selected_option_id,
              ) ?? trip.plan.options[0];
            const totalCost = selected?.total_cost ?? trip.plan.total_cost;
            const totalTime = selected?.total_time_mins ?? 0;
            const modes = selected?.modes ?? [];
            const confirming = confirmId === trip.id;
            const deleting = deletingId === trip.id;
            return (
              <article
                key={trip.id}
                className="flex flex-col rounded-3xl border border-line bg-surface p-5 shadow-[0_22px_48px_-38px_rgb(var(--shadow-color)/0.55)] transition-transform hover:-translate-y-0.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[9px] font-bold uppercase tracking-[0.1em] ${
                      trip.is_public
                        ? "bg-sage-soft text-sage"
                        : "bg-surface-2 text-muted"
                    }`}
                  >
                    {trip.is_public ? (
                      <Share2 className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <Lock className="h-3 w-3" aria-hidden="true" />
                    )}
                    {trip.is_public ? "Shared link" : "Private"}
                  </span>
                  <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
                    {formatDate(trip.created_at)}
                  </span>
                </div>

                <h2 className="mt-4 font-display text-2xl font-semibold leading-tight tracking-tight">
                  <Link
                    href={`/trips/${trip.id}`}
                    className="transition-colors hover:text-accent"
                  >
                    {trip.title}
                  </Link>
                </h2>
                <p className="mt-2 line-clamp-2 text-xs font-semibold leading-relaxed text-foreground/80">
                  {trip.request.source} → {trip.request.destinations.join(" → ")}
                  {trip.request.return_to_source ? ` → ${trip.request.source}` : ""}
                </p>

                <div className="mt-4 flex flex-wrap gap-1.5">
                  {modes.map((mode) => (
                    <span
                      key={mode}
                      className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-[0.05em] text-muted"
                    >
                      <ModeIcon mode={mode} className="h-3 w-3" />
                      {mode}
                    </span>
                  ))}
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2 rounded-2xl bg-background/55 p-3 text-xs">
                  <div>
                    <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
                      Total
                    </p>
                    <p className="mt-0.5 font-display text-xl font-semibold leading-none">
                      {formatINR(totalCost)}
                    </p>
                  </div>
                  <div>
                    <p className="flex items-center gap-1 font-mono text-[9px] uppercase tracking-[0.1em] text-muted">
                      <Clock className="h-2.5 w-2.5" aria-hidden="true" />
                      Travel
                    </p>
                    <p className="mt-0.5 font-display text-xl font-semibold leading-none">
                      {formatDuration(totalTime)}
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between gap-2 border-t border-line pt-4">
                  <Link
                    href={`/trips/${trip.id}`}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-foreground px-3.5 text-xs font-bold text-background transition-transform hover:-translate-y-0.5"
                  >
                    <Bookmark className="h-3.5 w-3.5" aria-hidden="true" />
                    Open trip
                  </Link>
                  {confirming ? (
                    <div className="flex items-center gap-1.5">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={deleting}
                        onClick={() => setConfirmId(null)}
                      >
                        Cancel
                      </Button>
                      <Button
                        type="button"
                        variant="danger"
                        size="sm"
                        loading={deleting}
                        onClick={() => void handleDelete(trip.id)}
                      >
                        Delete
                      </Button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      aria-label={`Delete ${trip.title}`}
                      onClick={() => setConfirmId(trip.id)}
                      className="grid h-9 w-9 place-items-center rounded-full text-muted transition-colors hover:bg-danger-soft hover:text-danger"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </main>
  );
}
