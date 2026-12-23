import type { Metadata } from "next";

import { SavedTripsList } from "@/components/saved-trips-list";
import { SiteHeader } from "@/components/site-header";

export const metadata: Metadata = {
  title: "Saved trips",
  description: "Reopen, share or delete your saved Smart Trip Planner routes.",
};

export default function TripsPage() {
  return (
    <div className="min-h-screen">
      <SiteHeader />
      <SavedTripsList />
    </div>
  );
}
