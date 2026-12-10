// One typed function per FastAPI endpoint. Every function fetches JSON and
// throws if the request failed, so TanStack Query can turn that into an
// error state the UI can show - nothing here should ever return silently
// broken data.
import type {
  LowStockItem,
  DelayedPurchaseOrder,
  SupplierPerformance,
  SupplierSpend,
  ReorderRecommendation,
  TopDelayedSupplier,
  DataQualityIssue,
  RunAgentResponse,
  GenerateReportResponse,
  SessionResponse,
  Risk,
  RiskReviewSummary,
  RiskReviewDetail,
  RiskAction,
  AuditEvent,
} from "./types";

// This is a static export, so every NEXT_PUBLIC_ var is baked into the
// public JS bundle at build time. No credential may live here: the session
// is an HttpOnly cookie the server sets at login, which the browser sends
// automatically and this code can never read. See app/security.py.
const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

// "include" is what makes the browser attach the session cookie on
// cross-origin dev requests (localhost:3000 -> localhost:8000). In
// production both share one origin, where it's a no-op.
const CREDENTIALS: RequestCredentials = "include";

/** Thrown when the server rejects the session, so the UI can show the login screen. */
export class UnauthorizedError extends Error {
  constructor() {
    super("Your session has expired. Please sign in again.");
    this.name = "UnauthorizedError";
  }
}

/** Thrown when the signed-in role isn't allowed to perform an action. */
export class ForbiddenError extends Error {
  constructor(message = "This action is not available to the read-only demo account.") {
    super(message);
    this.name = "ForbiddenError";
  }
}

// fetch() rejects with a bare TypeError ("Failed to fetch") when the server
// can't be reached at all; say that in words a person can act on.
async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    // no-store: API answers are per-user and live. It also skips any copy a
    // browser cached before the server said not to.
    return await fetch(`${API_BASE_URL}${path}`, { credentials: CREDENTIALS, cache: "no-store", ...init });
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.");
  }
}

async function handleFailure(method: string, path: string, res: Response): Promise<never> {
  if (res.status === 401 && path === "/auth/login") {
    // A failed sign-in is not an expired session: show the server's reason.
    const detail = await res
      .json()
      .then((body) => (typeof body?.detail === "string" ? body.detail : undefined))
      .catch(() => undefined);
    throw new Error(detail ?? "Invalid username or password.");
  }
  if (res.status === 401) {
    throw new UnauthorizedError();
  }
  if (res.status === 403) {
    // The API explains the role restriction in `detail`; prefer that wording.
    const detail = await res
      .json()
      .then((body) => (typeof body?.detail === "string" ? body.detail : undefined))
      .catch(() => undefined);
    throw new ForbiddenError(detail);
  }
  if (res.status === 409) {
    // The action was already decided - a double-click or a second tab. The
    // server executed nothing; its detail says what state the action is in.
    const detail = await res
      .json()
      .then((body) => (typeof body?.detail === "string" ? body.detail : undefined))
      .catch(() => undefined);
    throw new Error(detail ?? "This action has already been decided.");
  }
  if (res.status === 429) {
    throw new Error(
      `${method} ${path} was rate limited - too many requests, please wait a moment and try again.`
    );
  }
  throw new Error(`${method} ${path} failed with status ${res.status}`);
}

async function getJSON<T>(path: string): Promise<T> {
  const res = await send(path, {});
  if (!res.ok) {
    await handleFailure("GET", path, res);
  }
  return res.json() as Promise<T>;
}

async function postJSON<T>(path: string, body?: unknown): Promise<T> {
  const res = await send(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    await handleFailure("POST", path, res);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // --- Auth ---
  // getSession answers 200 either way, so "not logged in" isn't an error.
  getSession: () => getJSON<SessionResponse>("/auth/session"),
  login: (username: string, password: string) =>
    postJSON<SessionResponse>("/auth/login", { username, password }),
  logout: () => postJSON<SessionResponse>("/auth/logout"),
  // Only exists while the server runs with PUBLIC_DEMO=true.
  startGuestSession: () => postJSON<SessionResponse>("/auth/guest"),

  // --- Metrics ---
  getLowStockItems: () => getJSON<LowStockItem[]>("/api/metrics/low-stock-items"),
  getDelayedPurchaseOrders: () =>
    getJSON<DelayedPurchaseOrder[]>("/api/metrics/delayed-purchase-orders"),
  getSupplierPerformance: () =>
    getJSON<SupplierPerformance[]>("/api/metrics/supplier-performance"),
  getSpendBySupplier: () => getJSON<SupplierSpend[]>("/api/metrics/spend-by-supplier"),
  getReorderRecommendations: () =>
    getJSON<ReorderRecommendation[]>("/api/metrics/reorder-recommendations"),
  getTopDelayedSuppliers: () =>
    getJSON<TopDelayedSupplier[]>("/api/metrics/top-delayed-suppliers"),
  getDataQuality: () => getJSON<DataQualityIssue[]>("/api/metrics/data-quality"),
  // Already in priority order - never re-sort it client-side.
  getRiskRegister: () => getJSON<Risk[]>("/api/metrics/risk-register"),

  // --- Risk review (reads: any role; start/approve/reject: operator) ---
  listRiskReviews: () => getJSON<RiskReviewSummary[]>("/api/risk-review/runs?limit=10"),
  getRiskReview: (runId: number) => getJSON<RiskReviewDetail>(`/api/risk-review/runs/${runId}`),
  startRiskReview: () => postJSON<RiskReviewDetail>("/api/risk-review/runs"),
  approveAction: (actionId: number, note?: string) =>
    postJSON<RiskAction>(`/api/risk-review/actions/${actionId}/approve`, { note: note || null }),
  rejectAction: (actionId: number, note?: string) =>
    postJSON<RiskAction>(`/api/risk-review/actions/${actionId}/reject`, { note: note || null }),
  getAuditEvents: (runId: number) =>
    getJSON<AuditEvent[]>(`/api/risk-review/audit?run_id=${runId}&limit=200`),

  // --- Actions ---
  runAgent: (prompt: string) => postJSON<RunAgentResponse>("/run-agent", { prompt }),
  generateOperationsReport: () =>
    postJSON<GenerateReportResponse>("/generate-operations-report"),

  // Fetches the generated PDF as a blob. GET /reports/{filename} requires a
  // session, and a plain <iframe src> can't be authenticated cross-origin,
  // so the bytes are fetched with credentials and handed to the iframe as an
  // object URL instead. Callers must revoke the URL when done.
  fetchReportPdfUrl: async (serverPath: string): Promise<string> => {
    const filename = serverPath.split("/").pop();
    const path = `/reports/${filename}`;
    const res = await send(path, {});
    if (!res.ok) {
      await handleFailure("GET", path, res);
    }
    return URL.createObjectURL(await res.blob());
  },
};
