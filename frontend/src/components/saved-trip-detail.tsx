"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Check,
  CircleAlert,
  Copy,
  Download,
  Link2,
  Lock,
  Share2,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { TripViewer } from "@/components/trip-viewer";
import { Button, Eyebrow, Spinner } from "@/components/ui";
import { copyText, downloadTripJson } from "@/lib/export";
import { getSupabaseBrowserClient } from "@/lib/supabase";
import type { SavedTripRow } from "@/lib/types";
import { formatDate, formatINR } from "@/lib/utils";

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const TRIP_COLUMNS =
  "id,title,request,plan,selected_option_id,start_date,is_public,share_token,created_at,updated_at";

export function SavedTripDetail() {
  const params = useParams<{ id: string }>();
  const rawId = params?.id;
  const tripId = Array.isArray(rawId) ? rawId[0] : (rawId ?? "");
  const router = useRouter();
  const { user, loading: authLoading, configured } = useAuth();
  const invalidId = !UUID_PATTERN.test(tripId);

  const [trip, setTrip] = useState<SavedTripRow | null>(null);
  const signedInRef = useRef(false);
  const [loading, setLoading] = useState(configured && !invalidId);
  const [notFound, setNotFound] = useState(invalidId);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadToken, setReloadToken] = useState(0);

  const [selectedOptionId, setSelectedOptionId] = useState<string>("");
  const [updatingShare, setUpdatingShare] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!authLoading && user) {
      signedInRef.current = true;
    } else if (!authLoading && configured && !user) {
      // Signing out returns home instead of opening the sign-in gate.
      if (signedInRef.current) {
        router.replace("/");
      } else {
        router.replace(`/login?next=${encodeURIComponent(`/trips/${tripId}`)}`);
      }
    }
  }, [authLoading, configured, user, router, tripId]);

  useEffect(() => {
    if (!user || invalidId) return;
    const client = getSupabaseBrowserClient();
    if (!client) return;
    let active = true;
    client
      .from("saved_trips")
      .select(TRIP_COLUMNS)
      .eq("id", tripId)
      .maybeSingle()
      .then(({ data, error: queryError }) => {
        if (!active) return;
        if (queryError) {
          setLoadError("We couldn’t load this trip. Please try again.");
        } else if (!data) {
          setNotFound(true);
        } else {
          const row = data as unknown as SavedTripRow;
          setTrip(row);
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
          setLoadError(null);
        }
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tripId, user, invalidId, reloadToken]);

  const handleToggleShare = async () => {
    if (!trip || updatingShare) return;
    const client = getSupabaseBrowserClient();
    if (!client) return;
    setUpdatingShare(true);
    setActionError(null);
    const next = !trip.is_public;
    const { data, error: updateError } = await client
      .from("saved_trips")
      .update({ is_public: next, updated_at: new Date().toISOString() })
      .eq("id", trip.id)
      .select("is_public,updated_at,share_token")
      .single();
    setUpdatingShare(false);
    if (updateError || !data) {
      setActionError("We couldn’t update sharing for this trip. Please try again.");
      return;
    }
    const updated = data as {
      is_public: boolean;
      updated_at: string;
      share_token: string;
    };
    setTrip((previous) =>
      previous
        ? {
            ...previous,
            is_public: updated.is_public,
            updated_at: updated.updated_at,
            share_token: updated.share_token,
          }
        : previous,
    );
    if (!updated.is_public) setCopied(false);
  };

  const handleCopyShareLink = async () => {
    if (!shareUrl) return;
    const success = await copyText(shareUrl);
    if (success) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    } else {
      setActionError("Copying failed. Select the link and copy it manually.");
    }
  };

  const handleSelectOption = (optionId: string) => {
    setSelectedOptionId(optionId);
    if (!trip) return;
    setTrip((previous) =>
      previous ? { ...previous, selected_option_id: optionId } : previous,
    );
    const client = getSupabaseBrowserClient();
    if (!client) return;
    void client
      .from("saved_trips")
      .update({ selected_option_id: optionId })
      .eq("id", trip.id)
      .then(({ error: updateError }) => {
        if (updateError) {
          setActionError(
            "We couldn’t remember that option choice, but your current view and export still work.",
          );
        }
      });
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

  const handleDelete = async () => {
    if (!trip || deleting) return;
    const client = getSupabaseBrowserClient();
    if (!client) return;
    setDeleting(true);
    setActionError(null);
    const { error: deleteError } = await client
      .from("saved_trips")
      .delete()
      .eq("id", trip.id);
    setDeleting(false);
    if (deleteError) {
      setActionError("We couldn’t delete this trip. Please try again.");
      return;
    }
    router.push("/trips");
  };

  if (!configured) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 sm:px-6">
        <div className="rounded-[2rem] border border-line bg-surface p-7 sm:p-9">
          <Eyebrow>Saved trip</Eyebrow>
          <h1 className="mt-2 font-display text-4xl font-semibold tracking-tight">
            This trip is behind sign-in.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-muted">
            Supabase Auth is not configured on this deployment yet, so saved
            trips can’t be opened here. You can still plan and export as a guest.
          </p>
          <Link
            href="/plan"
            className="mt-6 inline-flex h-11 items-center rounded-xl bg-accent px-5 text-sm font-bold text-accent-foreground"
          >
            Open the planner
          </Link>
        </div>
      </main>
    );
  }

  if (authLoading || (!user && !notFound)) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-5xl items-center justify-center px-4">
        <Spinner label="Opening your trip…" />
      </main>
    );
  }

  if (notFound) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-2xl flex-col items-center justify-center px-4 text-center">
        <span className="grid h-14 w-14 place-items-center rounded-2xl bg-gold-soft text-gold">
          <Lock className="h-6 w-6" aria-hidden="true" />
        </span>
        <h1 className="mt-5 font-display text-5xl font-semibold tracking-tight">
          Trip not found.
        </h1>
        <p className="mt-3 max-w-md text-sm leading-relaxed text-muted">
          This saved trip doesn’t exist, was deleted, or belongs to another
          account. Saved trips stay private to their owner.
        </p>
        <div className="mt-6 flex gap-2.5">
          <Link
            href="/trips"
            className="inline-flex h-11 items-center rounded-xl bg-foreground px-5 text-sm font-bold text-background"
          >
            My saved trips
          </Link>
          <Link
            href="/plan"
            className="inline-flex h-11 items-center rounded-xl border border-line px-5 text-sm font-semibold hover:bg-surface-2"
          >
            Plan a trip
          </Link>
        </div>
      </main>
    );
  }

  if (!user) return null;

  if (loading) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
        <Spinner label="Opening your saved trip…" />
        <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div
              key={index}
              className="h-28 animate-pulse rounded-2xl border border-line bg-surface"
            />
          ))}
        </div>
        <div className="mt-5 h-96 animate-pulse rounded-3xl border border-line bg-surface" />
      </main>
    );
  }

  if (loadError || !trip) {
    return (
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-xl flex-col items-center justify-center px-4 text-center">
        <CircleAlert className="h-9 w-9 text-danger" aria-hidden="true" />
        <h1 className="mt-4 font-display text-4xl font-semibold tracking-tight">
          We couldn’t open this trip.
        </h1>
        <p className="mt-2 text-sm text-muted">
          {loadError ?? "Please try again."}
        </p>
        <div className="mt-5 flex gap-2.5">
          <Button
            type="button"
            onClick={() => {
              setLoading(true);
              setLoadError(null);
              setNotFound(false);
              setReloadToken((token) => token + 1);
            }}
          >
            Try again
          </Button>
          <Link
            href="/trips"
            className="inline-flex h-10 items-center rounded-xl border border-line px-4 text-sm font-semibold hover:bg-surface-2"
          >
            All saved trips
          </Link>
        </div>
      </main>
    );
  }

  const selectedOption =
    trip.plan.options.find((option) => option.id === selectedOptionId) ??
    trip.plan.options[0];
  const shareUrl =
    typeof window !== "undefined" && trip.share_token
      ? `${window.location.origin}/shared/${trip.share_token}`
      : "";

  return (
    <main className="mx-auto max-w-6xl px-4 py-7 sm:px-6 sm:py-10">
      <Link
        href="/trips"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-muted transition-colors hover:text-foreground"
      >
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
        All saved trips
      </Link>

      <div className="mt-4 flex flex-col justify-between gap-5 lg:flex-row lg:items-start">
        <div className="min-w-0">
          <Eyebrow>Saved trip</Eyebrow>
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
            <span>Saved {formatDate(trip.updated_at)}</span>
            {selectedOption ? (
              <>
                <span aria-hidden="true">·</span>
                <span>{formatINR(selectedOption.total_cost)} estimate</span>
              </>
            ) : null}
          </p>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <Button
            type="button"
            variant={trip.is_public ? "sage" : "secondary"}
            loading={updatingShare}
            onClick={() => void handleToggleShare()}
          >
            {trip.is_public ? (
              <Lock className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Share2 className="h-4 w-4" aria-hidden="true" />
            )}
            {trip.is_public ? "Make private" : "Share trip"}
          </Button>
          {trip.is_public ? (
            <Button
              type="button"
              variant="secondary"
              onClick={() => void handleCopyShareLink()}
            >
              {copied ? (
                <Check className="h-4 w-4 text-sage" aria-hidden="true" />
              ) : (
                <Copy className="h-4 w-4" aria-hidden="true" />
              )}
              {copied ? "Copied" : "Copy link"}
            </Button>
          ) : null}
          <Button type="button" variant="secondary" onClick={handleExport}>
            <Download className="h-4 w-4" aria-hidden="true" />
            Export JSON
          </Button>
          {confirmDelete ? (
            <div className="flex items-center gap-1.5 rounded-xl border border-danger/25 bg-danger-soft p-1.5">
              <span className="px-1.5 text-[11px] font-semibold text-danger">
                Delete forever?
              </span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={deleting}
                onClick={() => setConfirmDelete(false)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                loading={deleting}
                onClick={() => void handleDelete()}
              >
                Delete
              </Button>
            </div>
          ) : (
            <Button
              type="button"
              variant="ghost"
              onClick={() => setConfirmDelete(true)}
              aria-label="Delete saved trip"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </Button>
          )}
        </div>
      </div>

      {actionError ? (
        <div
          role="alert"
          className="mt-5 flex items-start gap-2.5 rounded-2xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs leading-relaxed text-danger"
        >
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          {actionError}
        </div>
      ) : null}

      {trip.is_public ? (
        <section
          aria-label="Share link"
          className="mt-5 rounded-2xl border border-sage/30 bg-sage-soft/50 p-4"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex min-w-0 flex-1 items-center gap-2.5">
              <Link2 className="h-4 w-4 shrink-0 text-sage" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <label
                  htmlFor="share-link"
                  className="block text-xs font-bold text-foreground"
                >
                  Read-only share link
                </label>
                <input
                  id="share-link"
                  readOnly
                  value={shareUrl}
                  onFocus={(event) => event.currentTarget.select()}
                  className="mt-1 w-full truncate bg-transparent font-mono text-[11px] text-sage outline-none"
                  aria-label="Public share link"
                />
              </div>
            </div>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              className="shrink-0 self-start sm:self-auto"
              onClick={() => void handleCopyShareLink()}
            >
              {copied ? "Copied!" : "Copy link"}
            </Button>
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-muted">
            Anyone with this link can view the itinerary, but not edit it. Set the
            trip private again to revoke access immediately.
          </p>
        </section>
      ) : (
        <p className="mt-4 flex items-center gap-1.5 text-[11px] text-muted">
          <Lock className="h-3 w-3" aria-hidden="true" />
          Private to your account. Use “Share trip” to publish a read-only link.
        </p>
      )}

      <div className="mt-6">
        <TripViewer
          plan={trip.plan}
          request={trip.request}
          initialOptionId={selectedOptionId}
          onOptionChange={handleSelectOption}
        />
      </div>
    </main>
  );
}
