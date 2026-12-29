export type TransportMode = "FLIGHT" | "TRAIN" | "FERRY" | "BUS" | "ROAD";

export interface LocationImage {
  file_title: string;
  url: string;
  thumb_url: string | null;
  width: number | null;
  height: number | null;
  alt_text: string;
  caption: string | null;
  author: string;
  license_name: string;
  license_url: string | null;
  source_page_url: string;
  attribution: string;
  is_primary: boolean;
  sort_order: number;
}

export interface PublicTripStop {
  city: string;
  days: number;
  highlights: string[];
}

export interface PublicTrip {
  slug: string;
  title: string;
  author_name: string;
  summary: string;
  days: number;
  budget_inr: number;
  travel_modes: TransportMode[];
  is_demo: boolean;
  stops: PublicTripStop[];
}

export interface LocationCard {
  name: string;
  slug: string;
  state: string | null;
  lat: number | null;
  lon: number | null;
  description: string | null;
  currency: string;
  price_checked_at: string | null;
  primary_image: LocationImage | null;
  public_trip_count: number;
  region?: string | null;
  themes?: string[];
  coverage_level?: string;
  best_season?: string | null;
  ideal_days?: number | null;
  budget_tier?: string | null;
  avg_food_cost_per_day?: number | null;
  last_verified_at?: string | null;
}

/** Lightweight list/map/suggestion item; panel details load separately. */
export interface LocationSummary {
  name: string;
  slug: string;
  state: string | null;
  lat: number | null;
  lon: number | null;
  region: string | null;
  themes: string[];
  coverage_level: string;
  best_season: string | null;
  ideal_days: number | null;
  budget_tier: string | null;
  avg_food_cost_per_day?: number | null;
  source_url: string | null;
  last_verified_at: string | null;
}

/** A nearby or similar destination with the reason it was recommended. */
export interface RecommendedLocation extends LocationSummary {
  distance_km: number | null;
  shared_themes: string[];
  shared_activity_tags: string[];
}

export interface CatalogueRecommendations {
  location: LocationSummary;
  nearby: RecommendedLocation[];
  similar: RecommendedLocation[];
}

export interface MapBounds {
  min_lat: number;
  max_lat: number;
  min_lon: number;
  max_lon: number;
}

export type BudgetTier = "budget" | "midrange" | "premium";

export interface CatalogueFacets {
  total: number;
  regions: string[];
  themes: string[];
  seasons: string[];
  budget_tiers: string[];
}

export interface CatalogueQuery {
  q?: string;
  region?: string;
  theme?: string;
  season?: string;
  budget_tier?: BudgetTier | "";
  max_days?: number;
  page?: number;
  page_size?: number;
}

export interface CataloguePage {
  items: LocationSummary[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface CatalogueMapPage {
  items: LocationSummary[];
  total: number;
  limit: number;
  truncated: boolean;
}

export interface HotelDetail {
  name: string;
  type: string | null;
  cost_per_night: number | null;
  area: string | null;
  amenities: string[];
  booking_note: string | null;
  source_url: string | null;
  last_verified_at: string | null;
  license_name?: string | null;
  license_url?: string | null;
}

export interface ActivityDetail {
  name: string;
  cost: number | null;
  tags: string[];
  duration_hours: number | null;
  description: string | null;
  category: string | null;
  opening_hours: string | null;
  closed_days: string[];
  booking_note: string | null;
  source_url: string | null;
  last_verified_at: string | null;
  license_name?: string | null;
  license_url?: string | null;
}

export interface NearbyExcursion {
  slug: string;
  name: string;
  description: string | null;
  themes: string[];
  distance_km: number | null;
  travel_time_mins: number | null;
  ideal_duration_hours: number | null;
  best_season: string | null;
  source_url: string;
  last_verified_at: string | null;
  license_name?: string | null;
  license_url?: string | null;
}

export interface LocationHighlight {
  name: string;
  description: string;
  category?: string | null;
  source_url: string;
}

export interface LocationInfo {
  name: string;
  slug: string;
  state: string | null;
  description: string;
  source_url: string | null;
  currency: string;
  price_checked_at: string | null;
  region?: string | null;
  themes?: string[];
  coverage_level?: string;
  details_limited?: boolean;
  coverage_note?: string | null;
  highlights?: LocationHighlight[];
  best_season?: string | null;
  ideal_days?: number | null;
  budget_tier?: string | null;
  avg_food_cost_per_day?: number | null;
  last_verified_at?: string | null;
  license_name?: string | null;
  license_url?: string | null;
  images: LocationImage[];
  image_url: string | null;
  ai_pitch: string | null;
  ai_notice?: string | null;
  public_trips: PublicTrip[];
  hotels?: HotelDetail[];
  activities?: ActivityDetail[];
  nearby_excursions?: NearbyExcursion[];
  pricing_note: string;
}

export interface Hotel {
  name: string;
  type: string | null;
  cost: number;
}

export interface Activity {
  name: string;
  cost: number;
  tags: string[];
}

export interface ItineraryStop {
  city: string;
  days: number;
  nights: number;
  accommodation: Hotel;
  activities: Activity[];
  city_cost: number;
}

export interface ServicePattern {
  from_city: string;
  to_city: string;
  mode: TransportMode;
  pattern_key: string;
  service_name: string;
  frequency_minutes: number | null;
  departures_per_day: number | null;
  first_departure: string | null;
  last_departure: string | null;
  operating_days: string[];
  notes: string | null;
  source_url: string;
  last_verified_at: string;
}

export interface Leg {
  from: string;
  from_lat: number | null;
  from_lon: number | null;
  to: string;
  to_lat: number | null;
  to_lon: number | null;
  mode: TransportMode;
  cost: number;
  time_mins: number;
  service_patterns?: ServicePattern[];
}

export interface TravelRoute {
  legs: Leg[];
  travel_cost: number;
  travel_time_mins: number;
}

export interface BudgetBreakdown {
  requested: number;
  transport: number;
  accommodation: number;
  food: number;
  activities: number;
  contingency: number;
  total: number;
  remaining: number;
  minimum_required: number;
}

export interface TripOption {
  id: string;
  label: string;
  recommended: boolean;
  modes: TransportMode[];
  total_cost: number;
  total_time_mins: number;
  budget: BudgetBreakdown;
  travel_route: TravelRoute;
  itinerary: ItineraryStop[];
}

export interface BudgetGuidance {
  requested: number;
  recommended: number;
  surplus: number;
  note: string | null;
}

export interface NearbyPlaceSuggestion {
  name: string;
  slug: string | null;
  state: string | null;
  distance_km: number | null;
  ideal_days: number | null;
  nearest_to: string | null;
}

export interface TimeGuidance {
  requested_days: number;
  ideal_days: number | null;
  extra_days: number | null;
  note: string | null;
  nearby_places: NearbyPlaceSuggestion[];
}

export interface TripGuidance {
  budget: BudgetGuidance;
  time: TimeGuidance;
}

export interface TripPlanResponse {
  message: string;
  total_cost: number;
  budget: BudgetBreakdown;
  travel_route: TravelRoute;
  itinerary: ItineraryStop[];
  recommended_option_id: string;
  options: TripOption[];
  guidance?: TripGuidance;
}

export interface TripRequest {
  source: string;
  destinations: string[];
  days: number;
  budget: number;
  preference: string;
  travel_modes: TransportMode[];
  return_to_source: boolean;
}

export interface AiSource {
  city: string;
  label: string;
  url: string;
}

export interface AiDay {
  day: number;
  city: string;
  title: string;
  summary: string;
  activities: string[];
  tip: string | null;
  accommodation: string;
}

export interface AiItineraryResponse {
  option_id: string;
  option_label: string;
  source_city: string;
  headline: string;
  overview: string;
  days: AiDay[];
  sources: AiSource[];
  generated_by: "gemini" | "planner_fallback";
  cached: boolean;
  notice: string | null;
  pricing_note: string;
}

export interface SavedTripRow {
  id: string;
  title: string;
  request: TripRequest;
  plan: TripPlanResponse;
  selected_option_id: string | null;
  start_date: string | null;
  is_public: boolean;
  share_token: string;
  created_at: string;
  updated_at: string;
}

export interface SharedTripRow {
  id: string;
  title: string;
  request: TripRequest;
  plan: TripPlanResponse;
  selected_option_id: string | null;
  start_date: string | null;
  share_token: string;
  created_at: string;
  updated_at: string;
}
