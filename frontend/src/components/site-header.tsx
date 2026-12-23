"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut } from "lucide-react";

import { useAuth } from "@/components/auth-provider";
import { BrandLink } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { cn, getInitials } from "@/lib/utils";

export function SiteHeader({ className }: { className?: string }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, signOut } = useAuth();

  const navItems = [
    { href: "/plan", label: "Plan" },
    { href: "/trips", label: "Trips" },
  ];

  const handleSignOut = async () => {
    await signOut();
    router.push("/");
    router.refresh();
  };

  return (
    <header
      className={cn(
        "sticky top-0 z-[1200] border-b border-line bg-background/80 backdrop-blur-xl",
        className,
      )}
    >
      <div className="mx-auto flex h-16 max-w-[1600px] items-center justify-between gap-2 px-3 sm:gap-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-2 sm:gap-4 lg:gap-7">
          <Link href="/" className="shrink-0 rounded-xl" aria-label="Smart Trip Planner home">
            <BrandLink />
          </Link>
          <nav aria-label="Primary" className="flex items-center gap-0.5 sm:gap-1">
            {navItems.map((item) => {
              const active =
                pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "rounded-full px-2.5 py-1.5 text-xs font-semibold transition-colors sm:px-3.5 sm:text-sm",
                    active
                      ? "bg-foreground text-background"
                      : "text-muted hover:bg-surface-2 hover:text-foreground",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2.5">
          <ThemeToggle />
          {loading ? (
            <span
              aria-label="Checking session"
              className="h-9 w-9 animate-pulse rounded-full bg-surface-2"
            />
          ) : user ? (
            <div className="flex items-center gap-1.5">
              <span
                title={user.email ?? "Signed in"}
                className="grid h-9 w-9 place-items-center rounded-full border border-line bg-sage-soft font-mono text-[11px] font-bold text-sage"
              >
                {getInitials(user.email)}
              </span>
              <button
                type="button"
                onClick={handleSignOut}
                className="grid h-9 w-9 place-items-center rounded-full text-muted transition-colors hover:bg-surface-2 hover:text-foreground"
                aria-label="Sign out"
                title="Sign out"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="inline-flex h-9 items-center rounded-full border border-line bg-surface px-3.5 text-xs font-semibold transition-colors hover:bg-surface-2 sm:px-4 sm:text-sm"
            >
              Sign in
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
