"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { CircleAlert } from "lucide-react";
import { Suspense, useEffect, useRef, useState } from "react";

import { SiteHeader } from "@/components/site-header";
import { Spinner } from "@/components/ui";
import { getSupabaseBrowserClient } from "@/lib/supabase";
import { safeNextPath } from "@/lib/utils";

function CallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const handled = useRef(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;

    const client = getSupabaseBrowserClient();
    const next = safeNextPath(searchParams.get("next"));
    if (!client) {
      window.setTimeout(
        () => setError("Sign-in is not configured on this deployment yet."),
        0,
      );
      return;
    }

    const finish = async () => {
      try {
        const code = searchParams.get("code");
        if (code) {
          const { error: exchangeError } =
            await client.auth.exchangeCodeForSession(code);
          if (exchangeError) throw exchangeError;
        }
        const { data, error: sessionError } = await client.auth.getSession();
        if (sessionError) throw sessionError;
        if (!data.session) {
          throw new Error("No session was created.");
        }
        router.replace(next);
        router.refresh();
      } catch {
        setError(
          "That sign-in link is invalid or has expired. Request a fresh link and try again.",
        );
      }
    };

    void finish();
  }, [router, searchParams]);

  return (
    <div className="min-h-screen">
      <SiteHeader />
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-md flex-col items-center justify-center px-4 py-16 text-center">
        {error ? (
          <div role="alert" className="w-full rounded-3xl border border-danger/25 bg-surface p-7">
            <CircleAlert className="mx-auto h-9 w-9 text-danger" aria-hidden="true" />
            <h1 className="mt-4 font-display text-3xl font-semibold tracking-tight">
              Sign-in link didn’t work.
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-muted">{error}</p>
            <Link
              href="/login"
              className="mt-6 inline-flex h-11 items-center justify-center rounded-xl bg-foreground px-5 text-sm font-semibold text-background"
            >
              Back to sign in
            </Link>
          </div>
        ) : (
          <div className="rounded-3xl border border-line bg-surface px-8 py-10">
            <Spinner label="Finishing sign in…" />
            <p className="mt-3 text-xs text-muted">
              We’re checking your one-time link and opening the planner.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="grid min-h-screen place-items-center">
          <Spinner label="Finishing sign in…" />
        </div>
      }
    >
      <CallbackContent />
    </Suspense>
  );
}
