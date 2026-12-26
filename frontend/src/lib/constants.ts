import type { MapBounds, TransportMode } from "@/lib/types";

export const INDIA_MAP_BOUNDS: MapBounds = {
  min_lat: 5.5,
  max_lat: 37.5,
  min_lon: 67.5,
  max_lon: 98.5,
};

export interface ModeMeta {
  value: TransportMode;
  label: string;
  color: string;
  dashArray?: string;
  blurb: string;
}

export const TRANSPORT_MODES: ModeMeta[] = [
  {
    value: "FLIGHT",
    label: "Flight",
    color: "#e2603a",
    dashArray: "10 10",
    blurb: "Fastest for long hops",
  },
  {
    value: "TRAIN",
    label: "Train",
    color: "#2f7d6a",
    blurb: "Scenic and steady",
  },
  {
    value: "FERRY",
    label: "Ferry",
    color: "#2f6fdb",
    dashArray: "2 11",
    blurb: "Island crossings",
  },
  {
    value: "BUS",
    label: "Bus",
    color: "#d99a2b",
    dashArray: "12 5 2 5",
    blurb: "Flexible regional links",
  },
  {
    value: "ROAD",
    label: "Road",
    color: "#8b5cf6",
    dashArray: "5 6",
    blurb: "Door-to-door by car",
  },
];

export const MODE_META: Record<TransportMode, ModeMeta> = Object.fromEntries(
  TRANSPORT_MODES.map((mode) => [mode.value, mode]),
) as Record<TransportMode, ModeMeta>;

export const PREFERENCES = [
  { value: "any", label: "Any interest" },
  { value: "historical", label: "History & monuments" },
  { value: "culture", label: "Culture & crafts" },
  { value: "nature", label: "Nature" },
  { value: "scenery", label: "Scenery" },
  { value: "adventure", label: "Adventure" },
  { value: "relaxation", label: "Relaxation" },
  { value: "food", label: "Food" },
  { value: "water", label: "Water & coast" },
  { value: "art", label: "Art" },
] as const;

export const MAX_DESTINATIONS = 8;
export const MAX_DAYS = 60;
export const MIN_BUDGET = 1000;
export const MAX_BUDGET = 500000;
export const DEFAULT_BUDGET = 80000;
export const PENDING_TRIP_KEY = "stp-pending-trip";
export const THEME_STORAGE_KEY = "stp-theme";
