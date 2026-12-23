import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 40 40"
      className={cn("h-9 w-9", className)}
      fill="none"
    >
      <rect width="40" height="40" rx="13" fill="var(--foreground)" />
      <path
        d="M10.5 27.5c3.5-8.5 7-10 11.5-7.5 4 2.2 6.5 1 8-6"
        stroke="var(--background)"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <circle cx="10.5" cy="27.5" r="3.2" fill="var(--accent)" />
      <circle cx="30" cy="14" r="3.2" fill="var(--gold)" />
    </svg>
  );
}

export function BrandLink({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <LogoMark className="shrink-0" />
      <span className="hidden flex-col leading-none sm:flex">
        <span className="font-display text-[1.05rem] font-semibold tracking-tight">
          Smart Trip Planner
        </span>
        <span className="mt-1 hidden font-mono text-[9px] uppercase tracking-[0.2em] text-muted sm:block">
          route intelligence · India
        </span>
      </span>
    </span>
  );
}
