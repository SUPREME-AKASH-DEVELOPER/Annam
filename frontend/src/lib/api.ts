/**
 * One typed fetch wrapper for the whole app.
 *
 * It holds the token, refreshes it once when a call comes back 401, and
 * turns the API's error shapes into a single readable message, so no screen
 * has to repeat that logic.
 */
import type {
  AdminEvent, AdminOrganization, AdminOverview, AdminUser, Alert, Batch,
  BusinessDashboard, CascadeDecision, ForecastResponse, ImpactDashboard,
  Listing, NgoDashboard, NotificationPreferences, Pickup, ReorderRow, Session,
  TaxonomyCategory,
} from "./types";

/**
 * In development Vite proxies /api to the backend, so the base is relative.
 * A deployed frontend on a different host (a static site on Render, Vercel or
 * Netlify) sets VITE_API_URL to the backend's origin at build time.
 */
const API_ORIGIN = ((import.meta as any).env?.VITE_API_URL ?? "").replace(/\/$/, "");
export const BASE = `${API_ORIGIN}/api/v1`;

/** The WebSocket address for a path under /api/v1, on whichever host serves the API. */
export function wsUrl(path: string): string {
  const origin = API_ORIGIN || `${window.location.protocol}//${window.location.host}`;
  return `${origin.replace(/^http/, "ws")}/api/v1${path}`;
}
const STORAGE_KEY = "annam.session";
const LANGUAGE_KEY = "annam.language";

/**
 * The language the API should generate its sentences in.
 *
 * It is read from storage on every request rather than captured once, so a
 * language switch takes effect on the next call without reloading the page
 * or rebuilding the client.
 */
function currentLanguage(): string {
  try {
    const raw = localStorage.getItem(LANGUAGE_KEY);
    return raw === "hi" ? "hi" : "en";
  } catch {
    return "en";
  }
}

export class ApiError extends Error {
  status: number;
  problems: { field: string; problem: string }[];

  constructor(status: number, message: string, problems: { field: string; problem: string }[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.problems = problems;
  }
}

export function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function saveSession(session: Session | null) {
  try {
    if (session) localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* private browsing: the app still works, it just forgets on reload */
  }
}

function readError(status: number, body: unknown): ApiError {
  if (body && typeof body === "object") {
    const payload = body as Record<string, unknown>;
    const detail = payload.detail;
    const problems = Array.isArray(payload.problems)
      ? (payload.problems as { field: string; problem: string }[])
      : [];
    if (typeof detail === "string") return new ApiError(status, detail, problems);
    if (detail && typeof detail === "object") {
      const message = (detail as Record<string, unknown>).message;
      if (typeof message === "string") return new ApiError(status, message, problems);
    }
    if (problems.length) {
      return new ApiError(status, problems.map((p) => `${p.field}: ${p.problem}`).join("; "), problems);
    }
  }
  if (status === 401) return new ApiError(status, "Please sign in again.");
  if (status >= 500) return new ApiError(status, "The server had a problem. Try again in a moment.");
  return new ApiError(status, `Request failed (${status}).`);
}

let refreshing: Promise<Session | null> | null = null;

async function refreshSession(): Promise<Session | null> {
  const current = loadSession();
  if (!current?.refresh_token) return null;
  if (!refreshing) {
    refreshing = fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: current.refresh_token }),
    })
      .then(async (response) => {
        if (!response.ok) return null;
        const session = (await response.json()) as Session;
        saveSession(session);
        return session;
      })
      .catch(() => null)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  form?: FormData;
  retry?: boolean;
  signal?: AbortSignal;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const session = loadSession();
  const headers: Record<string, string> = { "Accept-Language": currentLanguage() };
  if (session?.access_token) headers.Authorization = `Bearer ${session.access_token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      method: options.method ?? (options.body !== undefined || options.form ? "POST" : "GET"),
      headers,
      body: options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
      signal: options.signal,
    });
  } catch {
    throw new ApiError(0, "Cannot reach the Annam API. Is the backend running on port 8000?");
  }

  if (response.status === 401 && options.retry !== false && session?.refresh_token) {
    const renewed = await refreshSession();
    if (renewed) return request<T>(path, { ...options, retry: false });
    saveSession(null);
  }

  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      /* some errors have no body */
    }
    throw readError(response.status, body);
  }

  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

/** Every endpoint the app uses, in one place. */
export const api = {
  login: (email: string, password: string) =>
    request<Session>("/auth/login", { body: { email, password } }),
  me: () => request<Session>("/auth/me"),
  register: (body: unknown) => request<Session>("/auth/register", { body }),

  taxonomy: () => request<{ categories: TaxonomyCategory[] }>("/inventory/taxonomy"),
  batches: (params = "") => request<Batch[]>(`/inventory/batches${params}`),
  batch: (id: number) => request<Batch>(`/inventory/batches/${id}`),
  addBatch: (body: unknown) => request<Batch>("/inventory/batches", { body }),
  updateBatch: (id: number, body: unknown) =>
    request<Batch>(`/inventory/batches/${id}`, { method: "PATCH", body }),
  deleteBatch: (id: number) =>
    request<{ detail: string }>(`/inventory/batches/${id}`, { method: "DELETE" }),
  importCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Record<string, unknown>>("/inventory/csv/import", { form });
  },
  previewCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Record<string, unknown>>("/inventory/csv/preview", { form });
  },
  scan: (barcode: string) => request<Record<string, unknown>>("/inventory/scan", { body: { barcode } }),
  forecast: (productId: number, horizon = 7) =>
    request<ForecastResponse>(`/inventory/products/${productId}/forecast?horizon=${horizon}`),
  reorder: () => request<{ recommendations: ReorderRow[] }>("/inventory/reorder"),
  discount: (batchId: number) =>
    request<Record<string, any>>(`/inventory/batches/${batchId}/discount`),
  scoreNow: () => request<Record<string, unknown>>("/inventory/score", { method: "POST" }),
  posKeys: () => request<any[]>("/pos/keys"),
  createPosKey: (name: string) =>
    request<{ api_key: string; id: number }>("/pos/keys", { body: { name } }),
  revokePosKey: (id: number) => request<unknown>(`/pos/keys/${id}`, { method: "DELETE" }),
  runNightly: () => request<Record<string, any>>("/jobs/nightly", { method: "POST" }),

  listings: () => request<Listing[]>("/surplus/listings"),
  publish: (body: unknown) => request<Listing>("/surplus/listings", { body }),
  previewMatches: (body: unknown) =>
    request<{ matches: any[]; not_matched: { name: string; reason: string }[] }>(
      "/surplus/listings/preview-matches", { body },
    ),
  withdraw: (id: number) => request<{ detail: string }>(`/surplus/listings/${id}/withdraw`, { method: "POST" }),
  feed: (radius?: number) =>
    request<Listing[]>(`/surplus/feed${radius ? `?radius_km=${radius}` : ""}`),

  pickups: () => request<Pickup[]>("/pickups"),
  book: (listingId: number) => request<Pickup>("/pickups", { body: { listing_id: listingId } }),
  setPickupStatus: (id: number, status: string, body: unknown = {}) =>
    request<Pickup>(`/pickups/${id}/status?new_status=${status}`, { body }),
  planRoute: (pickupIds: number[]) =>
    request<Record<string, any>>("/pickups/route", { body: { pickup_ids: pickupIds } }),

  cascade: () => request<Record<string, any>>("/recovery/cascade"),
  assess: (body: unknown) =>
    request<{ decision: CascadeDecision; suggested_partners: any[]; committed: boolean }>(
      "/recovery/assess", { body },
    ),
  recoveryRecords: () => request<{ records: any[] }>("/recovery/records"),

  businessDashboard: (days = 30) => request<BusinessDashboard>(`/analytics/business?days=${days}`),
  ngoDashboard: (days = 30) => request<NgoDashboard>(`/analytics/ngo?days=${days}`),
  impact: (days = 90) => request<ImpactDashboard>(`/analytics/impact?days=${days}`),
  leaderboard: () => request<Record<string, any>>("/analytics/leaderboard"),
  certificate: (days = 30) =>
    request<Record<string, any>>(`/analytics/certificate?days=${days}`),

  alerts: () => request<{ total: number; unread: number; items: Alert[] }>("/alerts"),
  markAllRead: () => request<{ detail: string }>("/alerts/read-all", { method: "POST" }),
  preferences: () => request<NotificationPreferences>("/alerts/preferences"),
  savePreferences: (body: unknown) =>
    request<NotificationPreferences>("/alerts/preferences", { method: "PUT", body }),

  // Profile and settings. Each one answers with a fresh session, so the
  // app stores the result and every screen sees the change at once.
  updateProfile: (body: { full_name?: string; phone?: string; avatar?: string }) =>
    request<Session>("/auth/me", { method: "PATCH", body }),
  changePassword: (current_password: string, new_password: string) =>
    request<Session>("/auth/password", { body: { current_password, new_password } }),
  updateOrganization: (body: Record<string, unknown>) =>
    request<Session>("/auth/organization", { method: "PATCH", body }),

  // The platform console, admin only.
  adminOverview: (days = 30) =>
    request<AdminOverview>(`/admin/overview?days=${days}`),
  adminOrganizations: (params = "") =>
    request<{ window_days: number; items: AdminOrganization[] }>(
      `/admin/organizations${params}`,
    ),
  adminSetOrganization: (id: number, body: { is_verified?: boolean; is_active?: boolean }) =>
    request<{ id: number; name: string; is_verified: boolean; is_active: boolean }>(
      `/admin/organizations/${id}`, { method: "PATCH", body },
    ),
  adminUsers: (search = "") =>
    request<{ items: AdminUser[] }>(
      `/admin/users${search ? `?search=${encodeURIComponent(search)}` : ""}`,
    ),
  adminActivity: (limit = 20) =>
    request<{ items: AdminEvent[]; matches_made: number }>(
      `/admin/activity?limit=${limit}`,
    ),
};
