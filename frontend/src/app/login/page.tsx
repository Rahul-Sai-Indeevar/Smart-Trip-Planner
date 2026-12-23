"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, ShieldCheck, Sparkles } from "lucide-react";
import { Suspense } from "react";

import { AuthForm } from "@/components/auth-form";
import { useAuth } from "@/components/auth-provider";
import { RouteConstellation } from "@/components/route-constellation";
import { SiteHeader } from "@/components/site-header";
import { Eyebrow, Spinner } from "@/components/ui";

function LoginContent() {
  const searchParams = useSearchParams();
  const next = searchParams.get("next");
  const { user, loading } = useAuth();

  return (
    <div className="min-h-screen">
      <SiteHeader />
      <main className="relative mx-auto grid min-h-[calc(100vh-4rem)] max-w-7xl items-center gap-10 px-4 py-10 sm:px-6 lg:grid-cols-[0.95fr_1.05fr] lg:py-14">
        <div className="pointer-events-none absolute -left-32 top-20 -z-10 h-96 w-96 rounded-full bg-accent/10 blur-3xl" />
        <div className="pointer-events-none absolute bottom-0 right-0 -z-10 h-96 w-96 rounded-full bg-sage/15 blur-3xl" />

        <section className="order-2 hidden lg:order-1 lg:block">
          <Eyebrow>Welcome back</Eyebrow>
          <h1 className="mt-4 max-w-lg font-display text-6xl font-semibold leading-[0.92] tracking-[-0.04em] xl:text-7xl">
            Your next route is
            <span className="block italic text-accent">already waiting.</span>
          </h1>
          <p className="mt-5 max-w-md text-sm leading-relaxed text-muted">
            Sign in to reopen saved itineraries, publish a private share link or
            pick up a plan you started as a guest.
          </p>
          <div className="mt-8 max-w-xl">
            <RouteConstellation className="h-56" />
          </div>
          <div className="mt-6 flex flex-wrap gap-4 text-xs text-muted">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
              Row-level security on every saved trip
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
              Private until you choose to share
            </span>
          </div>
        </section>

        <section className="order-1 mx-auto w-full max-w-md lg:order-2">
          <Link
            href="/"
            className="mb-5 inline-flex items-center gap-1.5 text-xs font-semibold text-muted hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to the map
          </Link>

          <div className="rounded-[2rem] border border-line bg-surface p-5 shadow-[0_32px_70px_-42px_rgb(var(--shadow-color)/0.55)] sm:p-7">
            {loading ? (
              <div className="flex min-h-52 items-center justify-center">
                <Spinner label="Checking your session…" />
              </div>
            ) : user ? (
              <div>
                <Eyebrow>You’re signed in</Eyebrow>
                <h2 className="mt-2 font-display text-3xl font-semibold tracking-tight">
                  Good to see you again.
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-muted">
                  Currently signed in as{" "}
                  <span className="font-semibold text-foreground">{user.email}</span>.
                </p>
                <div className="mt-6 flex flex-col gap-2.5 sm:flex-row">
                  <Link
                    href={next && next.startsWith("/") ? next : "/plan"}
                    className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-xl bg-accent px-4 text-sm font-bold text-accent-foreground"
                  >
                    Continue
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                  <Link
                    href="/trips"
                    className="inline-flex h-11 items-center justify-center rounded-xl border border-line px-4 text-sm font-semibold transition-colors hover:bg-surface-2"
                  >
                    Saved trips
                  </Link>
                </div>
              </div>
            ) : (
              <>
                <Eyebrow>Member sign in</Eyebrow>
                <h2 className="mb-1.5 mt-1.5 font-display text-3xl font-semibold tracking-tight">
                  Sign in or create an account.
                </h2>
                <p className="mb-5 text-sm leading-relaxed text-muted">
                  Guests never need an account to plan. Sign in when you want to
                  save, share or reopen a trip.
                </p>
                <AuthForm next={next} />
              </>
            )}
          </div>

          <div className="mt-4 flex justify-center">
            <Link href="/plan" className="text-xs font-semibold text-muted underline underline-offset-4 hover:text-foreground">
              Or continue planning as a guest
            </Link>
          </div>
        </section>
      </main>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="grid min-h-screen place-items-center">
          <Spinner label="Loading sign in…" />
        </div>
      }
    >
      <LoginContent />
    </Suspense>
  );
}
