import type { Metadata } from "next";
import { Suspense } from "react";

import { PlannerWorkspace } from "@/components/planner-workspace";
import { SiteHeader } from "@/components/site-header";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = {
  title: "Plan a trip",
  description:
    "Explore destinations on an interactive map, add stops, set a strict budget and compare transport-aware routes across India.",
};

export default function PlanPage() {
  return (
    <div className="min-h-screen">
      <SiteHeader />
      <Suspense
        fallback={
          <div className="flex min-h-[calc(100vh-4rem)] items-center justify-center">
            <Spinner label="Opening the planner…" />
          </div>
        }
      >
        <PlannerWorkspace />
      </Suspense>
    </div>
  );
}
