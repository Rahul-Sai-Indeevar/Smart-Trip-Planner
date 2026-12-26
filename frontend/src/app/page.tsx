"use client";

import Image from "next/image";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  ArrowUpRight,
  Compass,
  MapPinned,
  Route,
  Share2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";

import { AuthForm } from "@/components/auth-form";
import { useAuth } from "@/components/auth-provider";
import { RouteConstellation } from "@/components/route-constellation";
import { SiteHeader } from "@/components/site-header";
import { Eyebrow } from "@/components/ui";
import { getLocationInfo } from "@/lib/api";
import type { LocationImage } from "@/lib/types";
import { safeHttpUrl } from "@/lib/utils";

const MARQUEE_CITIES = [
  "Hyderabad",
  "Chennai",
  "Rameshwaram",
  "Madurai",
  "Ooty",
  "Kochi",
  "Goa",
  "Port Blair",
  "Havelock Island",
  "Jaipur",
  "Agra",
  "Delhi",
  "Mumbai",
  "Mysuru",
  "Puducherry",
  "Bengaluru",
  "Munnar",
  "Kanyakumari",
  "Thanjavur",
  "Coimbatore",
  "Hampi",
  "Karaikudi",
  "Orchha",
  "Bhubaneswar",
  "Guwahati",
  "Amritsar",
  "Chandigarh",
  "Shimla",
  "Manali",
  "Dharamshala",
  "Srinagar",
  "Leh",
  "Rishikesh",
  "Haridwar",
  "Dehradun",
  "Nainital",
  "Lucknow",
  "Varanasi",
  "Ayodhya",
  "Jodhpur",
  "Udaipur",
  "Jaisalmer",
  "Pushkar",
  "Ahmedabad",
  "Surat",
  "Vadodara",
  "Pune",
  "Nashik",
  "Shirdi",
  "Mahabaleshwar",
  "Kolhapur",
  "Dwarka",
  "Aurangabad",
  "Bhopal",
  "Indore",
  "Ujjain",
  "Gwalior",
  "Khajuraho",
  "Nagpur",
  "Raipur",
  "Kolkata",
  "Darjeeling",
  "Puri",
  "Konark",
  "Patna",
  "Bodh Gaya",
  "Ranchi",
  "Gangtok",
  "Shillong",
  "Imphal",
  "Tirupati",
  "Visakhapatnam",
  "Vijayawada",
  "Tiruchirappalli",
  "Kodaikanal",
  "Thiruvananthapuram",
  "Kozhikode",
  "Alappuzha",
  "Mangaluru",
  "Udupi",
  "Gokarna",
  "Badami",
  "Madikeri",
];

const FEATURED_ORDER = [
  "Hyderabad",
  "Chennai",
  "Jaipur",
  "Kochi",
  "Ooty",
  "Port Blair",
];

const STEPS = [
  {
    number: "01",
    title: "Pick your places",
    body: "Search the map, tap a marker, read the story and add stops. Start from your city or let the planner find the nearest catalogue hub.",
    Icon: MapPinned,
    tone: "bg-sage-soft text-sage",
  },
  {
    number: "02",
    title: "Compare the route",
    body: "Flights, trains, ferries, buses and roads compete for the same budget. See the cheapest loop, the fastest run and what including a ferry changes.",
    Icon: Route,
    tone: "bg-accent/12 text-accent",
  },
  {
    number: "03",
    title: "Save, share, export",
    body: "Plan as a guest for as long as you like. Sign in only when you want to save a trip, make a private share link or download the full JSON.",
    Icon: Share2,
    tone: "bg-gold-soft text-gold",
  },
];

interface FeaturedCard {
  name: string;
  state: string | null;
  description: string;
  image: LocationImage | null;
  publicTripCount: number;
}

function FeaturedDestinations() {
  const [locations, setLocations] = useState<FeaturedCard[]>([]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled(
      FEATURED_ORDER.map((name) =>
        getLocationInfo(name, { includeAi: false }, controller.signal),
      ),
    )
      .then((results) => {
        if (controller.signal.aborted) return;
        const loaded = results.flatMap((result) =>
          result.status === "fulfilled"
            ? [
                {
                  name: result.value.name,
                  state: result.value.state,
                  description: result.value.description,
                  image: result.value.images[0] ?? null,
                  publicTripCount: result.value.public_trips.length,
                },
              ]
            : [],
        );
        if (loaded.length === 0) setFailed(true);
        setLocations(loaded);
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        setFailed(true);
      });
    return () => controller.abort();
  }, []);

  const featured = locations;

  if (failed) return null;

  return (
    <section id="destinations" className="relative border-t border-line py-20 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
          <div>
            <Eyebrow>From the catalogue</Eyebrow>
            <h2 className="mt-3 max-w-xl font-display text-4xl font-semibold leading-[1.02] tracking-[-0.03em] sm:text-5xl">
              Start with somewhere real.
            </h2>
          </div>
          <p className="max-w-sm text-sm leading-relaxed text-muted">
            Handpicked Indian destinations with attributed photos,
            real travel links and enough detail to plan a route — not just a
            wishlist.
          </p>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {featured.length === 0
            ? Array.from({ length: 6 }).map((_, index) => (
                <div
                  key={index}
                  className="h-72 animate-pulse rounded-[1.6rem] border border-line bg-surface-2"
                />
              ))
            : featured.map((location, index) => {
                const image = location.image;
                const src = safeHttpUrl(image?.thumb_url) ?? safeHttpUrl(image?.url);
                return (
                  <motion.article
                    key={location.name}
                    initial={{ opacity: 0, y: 18 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true, margin: "-60px" }}
                    transition={{ duration: 0.45, delay: index * 0.05 }}
                    className="group relative isolate flex min-h-[19rem] flex-col justify-end overflow-hidden rounded-[1.6rem] border border-line bg-surface shadow-[0_20px_40px_-32px_rgb(var(--shadow-color)/0.45)]"
                  >
                    {src ? (
                      <Image
                        src={src}
                        alt={image?.alt_text || `View of ${location.name}`}
                        fill
                        sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                        className="object-cover transition-transform duration-700 group-hover:scale-[1.04]"
                      />
                    ) : (
                      <div className="absolute inset-0 bg-gradient-to-br from-sage-soft via-surface-2 to-gold-soft" />
                    )}
                    <div className="absolute inset-0 bg-gradient-to-t from-[#07110d]/90 via-[#07110d]/35 to-transparent" />

                    <div className="absolute left-4 top-4 flex items-center gap-2">
                      {location.publicTripCount > 0 ? (
                        <span className="rounded-full border border-white/20 bg-black/35 px-2.5 py-1 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-white/90 backdrop-blur">
                          {location.publicTripCount} demo route
                          {location.publicTripCount === 1 ? "" : "s"}
                        </span>
                      ) : null}
                    </div>

                    <div className="relative z-10 p-5 text-white">
                      <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-white/70">
                        {location.state ?? "India"}
                      </p>
                      <div className="mt-1.5 flex items-end justify-between gap-3">
                        <h3 className="font-display text-3xl font-semibold leading-none tracking-tight">
                          {location.name}
                        </h3>
                        <Link
                          href={`/plan?source=${encodeURIComponent(location.name)}`}
                          className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-white px-3.5 py-2 text-xs font-bold text-[#15231e] transition-transform hover:-translate-y-0.5"
                        >
                          Plan here
                          <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Link>
                      </div>
                      <p className="mt-2.5 line-clamp-2 text-xs leading-relaxed text-white/75">
                        {location.description}
                      </p>
                    </div>
                  </motion.article>
                );
              })}
        </div>
      </div>
    </section>
  );
}

export default function LandingPage() {
  const reduceMotion = useReducedMotion();
  const { user, loading, signOut } = useAuth();
  const entrance = (delay: number) => ({
    initial: { opacity: 0, y: reduceMotion ? 0 : 22 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: reduceMotion ? 0.01 : 0.65, delay: reduceMotion ? 0 : delay, ease: "easeOut" as const },
  });

  return (
    <div className="min-h-screen overflow-x-clip">
      <SiteHeader />

      <main>
        <section className="relative isolate overflow-hidden">
          <div className="hero-grid pointer-events-none absolute inset-0 -z-10 opacity-70" />
          <div className="pointer-events-none absolute -left-40 top-10 -z-10 h-[28rem] w-[28rem] rounded-full bg-accent/12 blur-3xl" />
          <div className="pointer-events-none absolute right-[-8rem] top-32 -z-10 h-[30rem] w-[30rem] rounded-full bg-sage/16 blur-3xl" />

          <svg
            aria-hidden="true"
            viewBox="0 0 1440 700"
            className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-full w-full opacity-50"
            preserveAspectRatio="none"
          >
            <path
              d="M-80 560 C 190 350, 360 680, 630 400 S 1040 580, 1520 180"
              fill="none"
              stroke="var(--accent)"
              strokeOpacity="0.28"
              strokeWidth="1.5"
              strokeDasharray="7 12"
            />
            <path
              d="M-50 220 C 320 420, 660 100, 960 280 S 1280 520, 1480 330"
              fill="none"
              stroke="var(--sage)"
              strokeOpacity="0.22"
              strokeWidth="1.5"
            />
          </svg>

          <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 pb-16 pt-12 sm:px-6 sm:pb-20 sm:pt-16 lg:grid-cols-[1.08fr_0.92fr] lg:gap-10 lg:pb-24 lg:pt-20 xl:gap-16">
            <div>
              <motion.div {...entrance(0.05)} className="inline-flex items-center gap-2 rounded-full border border-line bg-surface/80 px-3 py-1.5 backdrop-blur">
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent opacity-60" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-accent" />
                </span>
                <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-muted">
                  Route-first travel planning for India
                </span>
              </motion.div>

              <motion.h1
                {...entrance(0.12)}
                className="mt-7 font-display text-[3.4rem] font-semibold leading-[0.88] tracking-[-0.045em] sm:text-7xl lg:text-[5.4rem] xl:text-[6.5rem]"
              >
                Go further.
                <span className="mt-2 block italic text-accent">
                  Spend smarter.
                </span>
              </motion.h1>

              <motion.p
                {...entrance(0.2)}
                className="mt-7 max-w-xl text-base leading-relaxed text-muted sm:text-lg"
              >
                Tell us where you’re starting, the places you can’t miss and what
                you want to spend. We weave transport, stays and activities into
                one realistic loop — then show what changing course costs.
              </motion.p>

              <motion.div
                {...entrance(0.28)}
                className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center"
              >
                <Link
                  href="/plan"
                  className="inline-flex h-12 items-center justify-center gap-2 rounded-2xl bg-accent px-6 text-sm font-bold text-accent-foreground shadow-[0_16px_34px_-16px_color-mix(in_srgb,var(--accent)_75%,transparent)] transition-transform hover:-translate-y-0.5"
                >
                  <Compass className="h-4 w-4" aria-hidden="true" />
                  Plan a trip without an account
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
                <Link
                  href="#how-it-works"
                  className="inline-flex h-12 items-center justify-center gap-2 rounded-2xl border border-line bg-surface/80 px-5 text-sm font-semibold backdrop-blur transition-colors hover:bg-surface-2"
                >
                  How it works
                </Link>
              </motion.div>

              <motion.div
                {...entrance(0.36)}
                className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted"
              >
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                  Indicative INR prices with a clear review date
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
                  Optional Gemini notes, grounded in stored facts
                </span>
              </motion.div>

              <motion.dl
                {...entrance(0.44)}
                className="mt-10 grid max-w-lg grid-cols-3 divide-x divide-line rounded-2xl border border-line bg-surface/70 backdrop-blur"
              >
                {[
                  { value: "83", label: "Indian destinations" },
                  { value: "5", label: "Transport modes" },
                  { value: "1", label: "Budget you set" },
                ].map((stat) => (
                  <div key={stat.label} className="px-4 py-4 sm:px-5">
                    <dt className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
                      {stat.label}
                    </dt>
                    <dd className="mt-1 font-display text-3xl font-semibold leading-none">
                      {stat.value}
                    </dd>
                  </div>
                ))}
              </motion.dl>
            </div>

            <motion.div
              initial={{ opacity: 0, y: reduceMotion ? 0 : 28, scale: reduceMotion ? 1 : 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: reduceMotion ? 0.01 : 0.7, delay: reduceMotion ? 0 : 0.18, ease: "easeOut" }}
              className="relative mx-auto w-full max-w-md lg:max-w-none"
            >
              <div className="absolute -inset-4 -z-10 rounded-[2.4rem] bg-gradient-to-br from-accent/18 via-transparent to-sage/20 blur-2xl" />
              <div className="rounded-[2rem] border border-line bg-surface/90 p-4 shadow-[0_32px_70px_-42px_rgb(var(--shadow-color)/0.55)] backdrop-blur-xl sm:p-6">
                <RouteConstellation className="mb-5 h-40 sm:h-44" />

                {loading ? (
                  <div className="space-y-3 py-4">
                    <div className="h-5 w-2/3 animate-pulse rounded-full bg-surface-2" />
                    <div className="h-10 w-full animate-pulse rounded-xl bg-surface-2" />
                    <div className="h-10 w-full animate-pulse rounded-xl bg-surface-2" />
                  </div>
                ) : user ? (
                  <div className="py-2">
                    <Eyebrow>Signed in</Eyebrow>
                    <h2 className="mt-2 font-display text-3xl font-semibold tracking-tight">
                      Welcome back.
                    </h2>
                    <p className="mt-2 text-sm leading-relaxed text-muted">
                      You’re signed in as{" "}
                      <span className="font-semibold text-foreground">
                        {user.email}
                      </span>
                      . Your saved trips are private unless you choose to share
                      them.
                    </p>
                    <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
                      <Link
                        href="/plan"
                        className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-accent px-4 text-sm font-bold text-accent-foreground"
                      >
                        Open planner
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                      <Link
                        href="/trips"
                        className="inline-flex h-11 items-center justify-center rounded-xl border border-line bg-surface px-4 text-sm font-semibold transition-colors hover:bg-surface-2"
                      >
                        My saved trips
                      </Link>
                    </div>
                    <button
                      type="button"
                      onClick={() => void signOut()}
                      className="mt-3 text-xs font-semibold text-muted underline underline-offset-4 hover:text-foreground"
                    >
                      Sign out on this device
                    </button>
                  </div>
                ) : (
                  <div>
                    <Eyebrow>Save it for later</Eyebrow>
                    <h2 className="mt-1.5 font-display text-3xl font-semibold tracking-tight">
                      Keep your best routes close.
                    </h2>
                    <p className="mb-5 mt-2 text-sm leading-relaxed text-muted">
                      Sign in to save plans and share a private link. Guests can
                      plan and export without an account.
                    </p>
                    <AuthForm showGuestLink={false} />
                  </div>
                )}
              </div>
            </motion.div>
          </div>

          <div className="border-y border-line bg-surface/45 py-3 backdrop-blur">
            <div className="flex overflow-hidden">
              <div className="flex min-w-max animate-marquee items-center gap-8 px-4 font-mono text-[10px] font-semibold uppercase tracking-[0.2em] text-muted">
                {[...MARQUEE_CITIES, ...MARQUEE_CITIES].map((city, index) => (
                  <span key={`${city}-${index}`} className="inline-flex items-center gap-2">
                    <span className="h-1 w-1 rounded-full bg-accent" />
                    {city}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section id="how-it-works" className="relative py-20 sm:py-24">
          <div className="mx-auto max-w-7xl px-4 sm:px-6">
            <div className="max-w-2xl">
              <Eyebrow>How it works</Eyebrow>
              <h2 className="mt-3 font-display text-4xl font-semibold leading-[1.02] tracking-[-0.03em] sm:text-5xl">
                A travel agent’s loop,
                <span className="italic text-sage"> minus the guesswork.</span>
              </h2>
            </div>

            <div className="mt-10 grid gap-5 md:grid-cols-3">
              {STEPS.map(({ number, title, body, Icon, tone }, index) => (
                <motion.article
                  key={number}
                  initial={{ opacity: 0, y: 18 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, margin: "-60px" }}
                  transition={{ duration: 0.45, delay: index * 0.08 }}
                  className="relative overflow-hidden rounded-[1.6rem] border border-line bg-surface p-6 sm:p-7"
                >
                  <span className="pointer-events-none absolute -right-2 -top-5 font-display text-[6.5rem] font-semibold leading-none text-foreground/[0.045]">
                    {number}
                  </span>
                  <span className={`inline-flex h-11 w-11 items-center justify-center rounded-2xl ${tone}`}>
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <h3 className="mt-6 font-display text-2xl font-semibold tracking-tight">
                    {title}
                  </h3>
                  <p className="mt-3 text-sm leading-relaxed text-muted">{body}</p>
                </motion.article>
              ))}
            </div>

            <div className="mt-8 flex flex-col items-start justify-between gap-4 rounded-[1.5rem] border border-line bg-gradient-to-r from-sage-soft via-surface to-gold-soft p-5 sm:flex-row sm:items-center sm:p-6">
              <div>
                <p className="font-display text-xl font-semibold tracking-tight">
                  Try the Tamil Nadu loop or compare flights and ferries to Port Blair.
                </p>
                <p className="mt-1 text-sm text-muted">
                  Budgets are strict: a plan is never returned above the number
                  you set.
                </p>
              </div>
              <Link
                href="/plan"
                className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl bg-foreground px-5 text-sm font-bold text-background transition-transform hover:-translate-y-0.5"
              >
                Open the planner
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </section>

        <FeaturedDestinations />
      </main>

      <footer className="border-t border-line bg-surface/50">
        <div className="mx-auto flex max-w-7xl flex-col gap-5 px-4 py-8 text-xs text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div>
            <p className="font-display text-lg font-semibold text-foreground">
              Smart Trip Planner
            </p>
            <p className="mt-1 max-w-xl leading-relaxed">
              All prices are indicative INR estimates reviewed on 23 December 2026,
              not live quotes. Photos are attributed via Wikimedia Commons. Demo
              itineraries are editorial examples.
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-4">
            <Link href="/plan" className="font-semibold text-foreground hover:text-accent">
              Plan
            </Link>
            <Link href="/trips" className="font-semibold text-foreground hover:text-accent">
              Saved trips
            </Link>
            <span className="font-mono text-[10px] uppercase tracking-[0.14em]">
              ₹ India-first
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
