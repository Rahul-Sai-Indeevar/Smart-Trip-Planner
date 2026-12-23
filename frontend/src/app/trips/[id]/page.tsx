import type { Metadata } from "next";

import { SavedTripDetail } from "@/components/saved-trip-detail";
import { SiteHeader } from "@/components/site-header";

export const metadata: Metadata = {
  title: "Saved trip",
  description:
    "Reopen a saved itinerary, compare route options, share a read-only link or export the plan.",
};

export default function TripDetailPage() {
  return (
    <div className="min-h-screen">
      <SiteHeader />
      <SavedTripDetail />
    </div>
  );
}
