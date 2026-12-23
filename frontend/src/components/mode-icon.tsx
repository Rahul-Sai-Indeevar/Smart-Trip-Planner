import { Bus, CarFront, Plane, Ship, TrainFront, type LucideProps } from "lucide-react";

import type { TransportMode } from "@/lib/types";
import { cn } from "@/lib/utils";

const MODE_ICONS = {
  FLIGHT: Plane,
  TRAIN: TrainFront,
  FERRY: Ship,
  BUS: Bus,
  ROAD: CarFront,
} as const;

export function ModeIcon({
  mode,
  className,
  ...props
}: { mode: TransportMode } & LucideProps) {
  const Icon = MODE_ICONS[mode];
  return <Icon aria-hidden="true" className={cn("h-3.5 w-3.5", className)} {...props} />;
}
