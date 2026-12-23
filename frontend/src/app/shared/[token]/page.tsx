import type { Metadata } from "next";

import { SharedTripView } from "@/components/shared-trip-view";
import { SiteHeader } from "@/components/site-header";

export const metadata: Metadata = {
  title: "Shared trip",
  description:
    "View a read-only itinerary shared with you from Smart Trip Planner.",
};

export default function SharedTripPage() {
  return (
    <div className="min-h-screen">
      <SiteHeader />
      <SharedTripView />
    </div>
  );
}
