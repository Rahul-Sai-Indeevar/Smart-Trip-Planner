import Link from "next/link";

import { SiteHeader } from "@/components/site-header";

export default function NotFound() {
  return (
    <div className="min-h-screen">
      <SiteHeader />
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-xl flex-col items-center justify-center px-4 text-center">
        <p className="font-mono text-xs uppercase tracking-[0.24em] text-accent">
          404 · off the route
        </p>
        <h1 className="mt-4 font-display text-6xl font-semibold tracking-tight">
          This stop isn’t on the map.
        </h1>
        <p className="mt-4 text-sm leading-relaxed text-muted">
          The page may have moved, or the link may be incomplete. Head back to the
          planner and pick a real destination.
        </p>
        <div className="mt-7 flex gap-3">
          <Link
            href="/plan"
            className="inline-flex h-11 items-center rounded-xl bg-accent px-5 text-sm font-bold text-accent-foreground"
          >
            Open planner
          </Link>
          <Link
            href="/"
            className="inline-flex h-11 items-center rounded-xl border border-line bg-surface px-5 text-sm font-semibold"
          >
            Home
          </Link>
        </div>
      </main>
    </div>
  );
}
