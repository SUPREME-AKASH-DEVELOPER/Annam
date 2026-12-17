/** Shapes returned by the Annam API. */

export type OrgKind = "business" | "ngo" | "recovery";
export type RiskBand = "low" | "medium" | "high" | "critical";
export type Tier = "human" | "animal" | "compost" | "biogas" | "landfill";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
  phone?: string | null;
  avatar?: string | null;
  organization_id: number | null;
  last_login_at?: string | null;
}

export interface Organization {
  id: number;
  name: string;
  kind: OrgKind;
  subtype?: string | null;
  city?: string | null;
  address?: string | null;
  phone?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  daily_capacity_meals: number;
  has_cold_storage: boolean;
  has_own_transport?: boolean;
  reliability_score: number;
  service_radius_km: number;
  is_verified?: boolean;
}

export interface Session {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user: User;
  organization: Organization | null;
}

export interface Risk {
  score: number;
  band: RiskBand;
  days_to_expiry: number;
  projected_surplus: number;
  forecast_demand: number;
  explanation: string;
  recommended_action: string;
  components: Record<string, number>;
}

export interface Batch {
  id: number;
  product_id: number;
  product_name: string;
  category: string;
  quantity: number;
  unit: string;
  received_on: string;
  best_before: string;
  days_to_expiry: number;
  storage_location?: string | null;
  source: string;
  status: string;
  weight_kg: number;
  unit_price: number;
  risk: Risk | null;
}

export interface Match {
  recipient_org_id: number;
  recipient_name: string;
  latitude?: number | null;
  longitude?: number | null;
  score: number;
  distance_km: number;
  explanation: string;
  status: string;
  components: Record<string, number>;
}

export interface Listing {
  id: number;
  organization_id: number;
  donor_name: string | null;
  title: string;
  description?: string | null;
  category: string;
  quantity: number;
  unit: string;
  weight_kg: number;
  best_before: string;
  pickup_start: string;
  pickup_end: string;
  pickup_address: string;
  latitude: number | null;
  longitude: number | null;
  requires_cold_chain: boolean;
  is_cooked: boolean;
  status: string;
  distance_km: number | null;
  meals: number | null;
  matches: Match[];
}

export interface Pickup {
  id: number;
  listing_id: number;
  listing_title: string | null;
  pickup_address?: string | null;
  donor_org_id: number;
  donor_name: string | null;
  recipient_org_id: number;
  recipient_name: string | null;
  scheduled_start: string;
  scheduled_end: string;
  status: string;
  collected_weight_kg: number | null;
  distance_km: number | null;
}

export interface WeeklyPoint {
  week_start: string;
  label: string;
  rescued_kg: number;
  wasted_kg: number;
  meals: number;
  co2e_avoided_kg: number;
}

export interface RiskRow {
  batch_id: number;
  product: string;
  unit: string;
  quantity: number;
  days_to_expiry: number;
  score: number;
  band: RiskBand;
  explanation: string;
  projected_surplus: number;
  recommended_action: string;
}

export interface BusinessDashboard {
  organization: { id: number; name: string; kind: string; city: string | null };
  kpis: {
    at_high_risk: number;
    expiring_today: number;
    expiring_within_2_days: number;
    surplus_kg_projected: number;
    donated_kg: number;
    meals: number;
    co2e_avoided_kg: number;
    money_saved_inr: number;
    live_listings: number;
    pickups_today: number;
  };
  risk_table: RiskRow[];
  weekly: WeeklyPoint[];
  by_category: { category: string; label: string; weight_kg: number }[];
  by_tier: { tier: Tier; weight_kg: number }[];
}

export interface NgoDashboard {
  organization: { id: number; name: string; daily_capacity_meals: number; reliability_score: number };
  kpis: {
    meals_served: number;
    food_received_kg: number;
    co2e_avoided_kg: number;
    pickups_completed: number;
    pickups_upcoming: number;
    listings_available_now: number;
  };
  upcoming_pickups: {
    id: number; listing_id: number; scheduled_start: string; scheduled_end: string;
    status: string; donor: string | null; title: string | null;
  }[];
  weekly: WeeklyPoint[];
  by_category: { category: string; label: string; weight_kg: number }[];
}

export interface ImpactDashboard {
  scope: string;
  totals: {
    weight_kg: number; meals: number; co2e_avoided_kg: number;
    water_litres_saved: number; value_inr: number; entries: number;
    by_tier: Record<string, number>; by_category: Record<string, number>;
  };
  equivalents: {
    meals: number; car_km_equivalent: number;
    households_water_days: number; trees_year_equivalent: number;
  };
  weekly: WeeklyPoint[];
  by_tier: { tier: Tier; weight_kg: number }[];
  by_category: { category: string; label: string; weight_kg: number }[];
  recovery: { records: number; compost_kg: number; biogas_m3: number; energy_kwh: number };
  zero_waste_streak_days: number;
  badges: { key: string; label: string; description: string; earned: boolean }[];
  assumptions: { kg_per_meal: number; note: string };
}

export interface ForecastResponse {
  product_id: number;
  product_name: string;
  unit: string;
  history: { date: string; quantity: number }[];
  forecast: {
    backend: string;
    model_version: string;
    history_days: number;
    mae: number | null;
    mape: number | null;
    smape: number | null;
    total: number;
    notes: string[];
    points: { target_date: string; predicted: number; lower: number; upper: number }[];
  };
}

export interface ReorderRow {
  product_id: number;
  product_name: string;
  unit: string;
  recommended_quantity: number;
  current_stock: number;
  forecast_demand: number;
  previous_order_quantity: number;
  expected_saving_inr: number;
  rationale: string;
}

export interface CascadeDecision {
  tier: Tier;
  partner_kind: string | null;
  reason: string;
  rejected_tiers: { tier: string; reason: string }[];
  compost_kg: number;
  biogas_m3: number;
  energy_kwh: number;
  electrical_kwh: number;
  co2e_avoided_kg: number;
  meals: number;
}

export interface Alert {
  id: number;
  kind: string;
  severity: "info" | "warning" | "critical";
  title: string;
  body: string;
  action_url: string | null;
  read: boolean;
  created_at: string;
}

export interface TaxonomyCategory {
  key: string;
  label: string;
  perishability: string;
  default_shelf_life_days: number;
  requires_cold_chain: boolean;
  animal_feed_safe: boolean;
  co2e_per_kg: number;
}

/* ------------------------------------------------- the platform console */

export interface AdminOverview {
  generated_at: string;
  window_days: number;
  kpis: {
    businesses: number;
    ngos: number;
    recovery_partners: number;
    organizations: number;
    pending_verification: number;
    users: number;
    listings_live: number;
    listings_window: number;
    pickups_completed: number;
    pickups_upcoming: number;
    pickups_missed: number;
    fulfilment_rate: number;
    batches_at_risk: number;
    weight_kg: number;
    meals: number;
    co2e_avoided_kg: number;
    value_inr: number;
  };
  pickups_by_status: Record<string, number>;
  trend: { date: string; weight_kg: number; meals: number }[];
}

export interface AdminOrganization {
  id: number;
  name: string;
  kind: OrgKind;
  subtype?: string | null;
  city?: string | null;
  address?: string | null;
  phone?: string | null;
  contact_email?: string | null;
  is_active: boolean;
  is_verified: boolean;
  reliability_score: number;
  daily_capacity_meals: number;
  users: number;
  listings: number;
  pickups_donated: number;
  pickups_collected: number;
  meals: number;
  joined_on?: string | null;
}

export interface AdminUser {
  id: number;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  organization_id: number | null;
  organization_name?: string | null;
  organization_kind?: string | null;
  last_login_at?: string | null;
}

export interface AdminEvent {
  kind: "listing" | "pickup";
  at: string;
  title: string;
  status: string;
  donor?: string | null;
  recipient?: string | null;
  quantity: number;
  unit: string;
}

export interface NotificationPreferences {
  preferences: { email: boolean; web_push: boolean; telegram: boolean };
  telegram_chat_id?: string | null;
  telegram_linked: boolean;
  web_push_linked: boolean;
  note: string;
}
