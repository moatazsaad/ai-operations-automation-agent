# Chapter 12 — The Frontend

**Study time:** ~3 hours
**Prerequisites:** Chapters 6 (API contracts), 11 (cookie auth); React basics

---

## 1. Purpose

The dashboard answers the six questions a procurement manager asks most, at a
glance, without typing. The agent panel handles everything else.

Its job is narrow: **fetch, derive, display.** It contains no business rules
that aren't already in the backend — the insight and action text is a port of
backend-equivalent logic, and every number comes from the API.

---

## 2. The constraint that shapes everything

```ts
// frontend/next.config.ts
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
  agentRules: false,
};
```

`output: "export"` produces a folder of static HTML/CSS/JS. **No Node server
at runtime.** Consequences, all of which appear elsewhere in this guide:

| Consequence | Where it bites |
|---|---|
| No API routes, no SSR, no server-side secrets | Forces cookie auth (chapter 11) |
| Every `NEXT_PUBLIC_*` is inlined at build time | Why the old API key was public |
| Can't proxy requests server-side | Browser talks to FastAPI directly |
| `<iframe src>` can't be authenticated | Blob-URL PDF rendering (§6) |
| Nginx serves it directly | No frontend process to run or monitor |

`images: { unoptimized: true }` because image optimisation needs a server.
`trailingSlash: true` makes routes export as `folder/index.html`, which Nginx
serves cleanly. `agentRules: false` stops `next dev` generating
extra instruction files in this folder.

---

## 3. Structure

```
frontend/src/
├── app/
│   ├── layout.tsx                 html shell + Providers (Geist, Geist Mono)
│   ├── providers.tsx              QueryClient + ThemeProvider + MotionConfig
│   ├── page.tsx                   AuthGate → AgentProvider → ViewProvider → AppShell + active view
│   └── globals.css                design tokens (light + dark), @utility classes
├── components/
│   ├── agent/
│   │   ├── agent-context.tsx      AgentProvider / useAgent: the thread + panel open state
│   │   ├── agent-console.tsx      suggestions, answers (with elapsed time), composer
│   │   ├── agent-panel.tsx        docked side panel ≥1360px, modal sheet below
│   │   ├── agent-mark.tsx         the agent's glyph (indigo is reserved for AI)
│   │   └── referenced-records.tsx suppliers/items/POs an answer names, matched to loaded data
│   ├── auth/
│   │   ├── auth-gate.tsx          login screen or dashboard
│   │   ├── login-screen.tsx       pipeline story + the form
│   │   └── session-bar.tsx        who's signed in + sign out (sidebar and phone forms)
│   ├── brand/logo-mark.tsx        the radar mark
│   ├── shell/
│   │   ├── app-shell.tsx          sidebar / phone top bar, skip link, "/" shortcut
│   │   ├── nav-items.ts           the five views
│   │   ├── view-header.tsx        h1#view-title that receives focus on view change
│   │   └── command-menu.tsx       Cmd/Ctrl+K: views, actions, risk search, ask the agent
│   ├── views/
│   │   ├── today-view.tsx         computed headline, risk spectrum, ask bar, KPIs, top risks
│   │   └── types.ts
│   ├── dashboard/
│   │   ├── kpi-panel.tsx          5 headline figures
│   │   ├── briefing.tsx           rule-derived briefing + recommended actions
│   │   ├── today-panels.tsx       how it works, decision callout, ask bar, top risks
│   │   ├── data-quality-notice.tsx
│   │   ├── procurement-analytics.tsx  risk map + watch list, scorecard, delays, stock
│   │   ├── charts/
│   │   │   ├── chart-kit.tsx      shared axis, tooltip, legend key, empty state
│   │   │   ├── supplier-risk-map.tsx  on-time rate vs spend scatter
│   │   │   ├── supplier-scorecard.tsx sortable spend / on-time / delayed table
│   │   │   ├── delay-dumbbell.tsx     average vs max days late
│   │   │   └── stock-position.tsx     bullet bars against reorder point
│   │   ├── detailed-data-tabs.tsx 6 tabs of tables
│   │   ├── data-table.tsx         search, sort, CSV export
│   │   ├── generate-report-button.tsx  the Reports view
│   │   └── animated-counter.tsx
│   ├── risk/                      Phase 2 — the Risks view
│   │   ├── risk-review-section.tsx  stages + tabs: register / AI review / audit trail
│   │   ├── risk-register-list.tsx   deterministic register, server order
│   │   ├── risk-spectrum.tsx        one tick per risk, keyboard-navigable
│   │   ├── action-card.tsx          one proposed action + approve/reject dialog
│   │   ├── audit-trail.tsx          append-only event timeline
│   │   └── risk-badges.tsx          severity, stockout, action status
│   └── ui/                        shadcn-style primitives + kit.tsx (Panel, Notice, …)
├── hooks/
│   ├── use-metrics.ts             parallel queries + 2 mutations, retryFailed
│   ├── use-risk-review.ts         register, runs, audit + start/decide mutations
│   ├── use-session.ts             session query + login/logout
│   ├── use-view.tsx               hash-based views (#today, #risks, …)
│   └── use-media-query.ts
└── lib/
    ├── api.ts                     typed client, error classes
    ├── types.ts                   mirrors the Pydantic models
    ├── derive-dashboard-text.ts   KPIs, briefing, grouped actions
    ├── markdown.tsx               safe Markdown subset for agent answers
    ├── data-mode.ts               NEXT_PUBLIC_DATA_MODE → "Synthetic data" label
    ├── format.ts, clean-column-name.ts, utils.ts
```

Views are switched by the URL hash, not routes: the app is one static page,
and `/reports/` is already a backend path that Nginx proxies. Old anchors
still work — `#overview` opens Today, `#agent` opens Today with the agent
panel, `#risk` opens Risks.

---

## 4. The API client

`lib/api.ts` is the only file that talks to the backend.

```ts
const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const CREDENTIALS: RequestCredentials = "include";
```

`credentials: "include"` is what makes the browser attach the session cookie
on **cross-origin** requests — needed in development (`localhost:3000` →
`localhost:8000`). In production both share one origin, where it's a no-op.

The file header states the rule it enforces:

```ts
// This is a static export, so every NEXT_PUBLIC_ var is baked into the
// public JS bundle at build time. No credential may live here: the session
// is an HttpOnly cookie the server sets at login, which the browser sends
// automatically and this code can never read. See app/security.py.
```

### Typed errors mapped from status codes

```ts
export class UnauthorizedError extends Error { /* 401 */ }
export class ForbiddenError extends Error { /* 403 */ }

async function handleFailure(method: string, path: string, res: Response): Promise<never> {
  if (res.status === 401) throw new UnauthorizedError();
  if (res.status === 403) {
    const detail = await res.json()
      .then((body) => (typeof body?.detail === "string" ? body.detail : undefined))
      .catch(() => undefined);
    throw new ForbiddenError(detail);
  }
  if (res.status === 429) {
    throw new Error(`${method} ${path} was rate limited - too many requests, please wait a moment and try again.`);
  }
  throw new Error(`${method} ${path} failed with status ${res.status}`);
}
```

Three deliberate choices:

1. **401 and 403 get distinct classes** so UI can react differently — expired
   session versus insufficient role.
2. **403 prefers the server's `detail`** so the demo user sees "This action is
   not available to the read-only demo account" rather than generic text. The
   `.catch(() => undefined)` means a 403 without a JSON body still yields a
   usable error.
3. **429 gets human phrasing** instead of a bare status.
4. **A 401 from `/auth/login` is not an expired session.** It's a wrong
   password, so the login form shows the server's `detail` ("Invalid
   username or password") instead of raising `UnauthorizedError`.
5. **Network failures get words.** `fetch` rejects with a bare
   `TypeError: Failed to fetch` when the server can't be reached; the `send()`
   wrapper turns that into "Can't reach the server. Check your connection and
   try again."

`fetch` only rejects on network failure, so `res.ok` must be checked
explicitly — a 500 is a *resolved* promise. That's why every wrapper checks it.

---

## 5. Data fetching with TanStack Query

### Seven requests in parallel

```ts
export function useDashboardMetrics() {
  const results = useQueries({
    queries: [
      { queryKey: ["low-stock-items"], queryFn: api.getLowStockItems },
      { queryKey: ["delayed-purchase-orders"], queryFn: api.getDelayedPurchaseOrders },
      { queryKey: ["supplier-performance"], queryFn: api.getSupplierPerformance },
      { queryKey: ["spend-by-supplier"], queryFn: api.getSpendBySupplier },
      { queryKey: ["reorder-recommendations"], queryFn: api.getReorderRecommendations },
      { queryKey: ["top-delayed-suppliers"], queryFn: api.getTopDelayedSuppliers },
      { queryKey: ["data-quality"], queryFn: api.getDataQuality },
    ],
  });

  const [lowStockItems, delayedPurchaseOrders, supplierPerformance,
         spendBySupplier, reorderRecommendations, topDelayedSuppliers, dataQuality] = results;

  return {
    lowStockItems: lowStockItems.data ?? [],
    // ... six more
    isLoading: results.some((r) => r.isLoading),
    isError: results.some((r) => r.isError),
  };
}
```

*(Abridged: the destructuring is one name per line in the file.)*

`useQueries` fires all seven concurrently rather than sequentially — seven
round trips in the time of the slowest, not the sum. This is the reason the
metrics read limit is 120/min: one page load is seven metric requests, plus
the risk register and the review list.

`?? []` means components never handle `undefined`, so they can map over arrays
unconditionally.

**Aggregating `isLoading`/`isError` with `some()`** is a simplification worth
naming: one failed query makes the whole dashboard show an error banner even
though five sections have good data. Per-section error states would be
friendlier; the trade is simplicity, and a single shared failure cause (the
API being down or the session expiring) is the common case.

### Session state

Two settings matter here. `retryOnMount: false`: after a failed check, a component that mounts later must not refetch by itself, or the gate (spinner, then login screen, then spinner) fetches on every swap and never stops. And every API call uses `cache: "no-store"`, while the API sends `Cache-Control: no-store`, so a browser never answers a session check from its cache (appendix B 7.12). If the check fails outright, the gate shows "Can't reach the control tower right now" with a Try again button instead of a login form that couldn't work either.

```ts
export function useSession() {
  const query = useQuery<SessionResponse>({
    queryKey: SESSION_QUERY_KEY,
    queryFn: api.getSession,
    refetchOnWindowFocus: true,
    retry: false,
  });

  return {
    isLoading: query.isLoading,
    isAuthenticated: query.data?.authenticated === true,
    username: query.data?.username ?? null,
    role: query.data?.role ?? null,
    isOperator: query.data?.role === "operator",
    isError: query.isError,
  };
}
```

- `refetchOnWindowFocus: true` — the cookie can expire while a tab sits open;
  re-checking on focus shows the login screen instead of letting every request
  fail.
- `retry: false` — retrying a session probe is pointless.
- `authenticated === true` — a strict check, so a network failure or malformed
  response reads as "not authenticated" rather than accidentally truthy.

### Logout clears the cache

```ts
onSuccess: (session) => {
  queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== SESSION_QUERY_KEY[0] });
  queryClient.setQueryData(SESSION_QUERY_KEY, {
    authenticated: false, username: null, role: null,
    guest_available: session.guest_available === true,
  });
},
```

Removing every other query is a **security-relevant** line: without it, the
previous user's procurement data would sit in the in-memory cache and flash
on screen for the next person who logs in on the same browser.

It used to be `queryClient.clear()`. That also removed the session query,
which detached it from the components watching it: they kept showing the
old session, so the dashboard stayed on screen after signing out. Keeping
the session query and overwriting it fixes that.

---

## 6. The auth gate and role-aware UI

```tsx
// app/page.tsx
export default function DashboardPage() {
  return (
    <AuthGate>
      <Dashboard />
    </AuthGate>
  );
}
```

```tsx
// components/auth/auth-gate.tsx
export function AuthGate({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated } = useSession();

  if (isLoading) return <spinner/>;
  if (!isAuthenticated) return <LoginScreen />;
  return <>{children}</>;
}
```

**The gate is UX, not security.** The comment in `page.tsx` says so:

```tsx
// The dashboard only renders for an authenticated session; AuthGate shows
// the login screen otherwise. The server enforces this independently - the
// gate just avoids rendering a page whose every request would 401.
```

That distinction matters. Anyone can edit client state to render the
dashboard — and they'd see an empty shell, because every API call returns 401.
Client-side gating prevents a broken-looking page; it does not protect data.

### The public demo skips the login screen

When the server runs with `PUBLIC_DEMO=true`, `/auth/session` answers a
signed-out browser with `guest_available: true`, and the gate calls
`POST /auth/guest` instead of showing the login screen. The visitor lands on
the dashboard as **Guest**, read-only. The session bar's button then reads
"Operator sign in": it signs the guest out and sets a per-tab
`sessionStorage` flag, so the gate shows the login screen instead of starting
another guest session. The login screen offers "Back to the public demo".
With the flag off on the server, none of this appears.

### Role-aware report button

The server says who may generate the report (`can_generate_reports` in the
session response): operators always, and the guest of a public demo.

```tsx
const { canGenerateReports } = useSession();

if (!canGenerateReports) {
  return (
    <p className="...">
      <Lock className="h-4 w-4 shrink-0" />
      Report generation is an operator action and is disabled for the read-only demo
      account. Previously generated reports remain viewable.
    </p>
  );
}
```

Same principle: the backend returns 403 regardless. Hiding the button explains
the restriction instead of letting the user click and get an error — and the
message is precise about what *is* still allowed.

### The AI Risk Review section (Phase 2)

Mounted in `page.tsx` between "Recommended Actions" and "Procurement
Analytics". Three tabs:

| Tab | Data | Model involved? |
|---|---|---|
| Risk register | `GET /api/metrics/risk-register` | **No** — loads for everyone, always |
| AI review #N | `GET /api/risk-review/runs/{id}` — the latest run | Its analyses, yes |
| Audit trail | `GET /api/risk-review/audit?run_id=` | No |

**What an analysis shows (Phase 3).** The root cause and evidence. The
model's own confidence is no longer rendered: the eval found it said
"high" for wrong analyses as readily as for right ones (ch 18 §8.2). In
its place, `EvidenceCheckNote` in `risk-review-section.tsx` renders a
code-computed `evidence_check`:

- an `EvidenceBadge` reading "Conflicts with data", "Partly checked" or
  "Figures checked";
- the reasons;
- a "Check before approving" list of flagged statements.

The field is optional (`Finding.evidence_check: EvidenceCheck | null` in
`types.ts`, mirroring `risk_models.EvidenceCheck`). **The backend doesn't
fill it yet** (stage 6, ch 18 §13), so today nothing renders in that
place. Model text in the list is plain React text, so it is escaped. The
action card labels an escalation draft "written by the AI model" unless
its params carry the stage 6 `request` field, which only system-written
drafts will have.

Role handling follows the report button's pattern, extended to actions:

- **"Run AI risk review"** renders only for the operator; demo sees
  *"Starting a review is an operator action."*
- **Approve / Reject** render only for the operator, only on `proposed`
  actions. Demo sees *"Awaiting operator approval. The demo account can view
  but not decide."* The server returns 403 either way.
- **Approval goes through a confirm dialog** that states what executing the
  action actually does — "Writes a requisition document for the ERP. No
  purchase order is created." — and takes an optional note for the audit
  trail. The operator should know nothing irreversible happens *before*
  clicking.
- **Buttons disable while a decision is in flight**, so a double-click
  doesn't even produce the 409. The server's exactly-once claim is the real
  control; this just avoids a pointless error.
- **`useDecideAction` refetches in `onSettled`, not `onSuccess`.** A 409 means
  someone else already decided, so the card should show the real state either
  way. `api.ts` maps 409 to an `Error` carrying the server's detail
  ("Action is already executed").
- **`useStartRiskReview` caches the response** with `setQueryData` — the POST
  already returns the full run, so there's nothing to refetch.

Three display rules carried over from the backend's guarantees:

1. **The register is never re-sorted client-side.** It's rendered in server
   order, so the dashboard and the agent always agree on what comes first.
2. **Stockout and low stock get different badges** (`risk-badges.tsx`), and
   severity is spelled out in text, not conveyed by color alone.
3. **Degraded reviews say so.** When `reasoning_status` isn't `complete`, a
   banner explains that the model was unavailable for some or all risks and
   that the register doesn't depend on it.

Agent-written text (root cause, evidence, rationale, draft bodies) is
rendered as plain React text — escaped — exactly like the chat panel.

### The blob-URL PDF — where the static-export constraint surfaces

`GET /reports/{filename}` now requires authentication, and an `<iframe src>`
cannot carry credentials cross-origin. So the bytes are fetched and handed to
the iframe as an object URL:

```ts
fetchReportPdfUrl: async (serverPath: string): Promise<string> => {
  const filename = serverPath.split("/").pop();
  const res = await fetch(`${API_BASE_URL}/reports/${filename}`, { credentials: CREDENTIALS });
  if (!res.ok) await handleFailure("GET", path, res);
  return URL.createObjectURL(await res.blob());
}
```

```tsx
const { data: pdfUrl, isError: isPdfError, error: pdfError } = useQuery({
  queryKey: ["report-pdf", pdfPath],
  queryFn: () => api.fetchReportPdfUrl(pdfPath as string),
  enabled: Boolean(pdfPath),
  staleTime: Infinity,   // the blob is in memory; refetching leaks another
  retry: false,
});

useEffect(() => {
  if (!pdfUrl) return;
  return () => URL.revokeObjectURL(pdfUrl);
}, [pdfUrl]);
```

Two things to learn here.

**`URL.createObjectURL` must be paired with `revokeObjectURL`.** Each call
pins a copy of the PDF in memory until revoked. Generate ten reports without
revoking and ten PDFs are retained. The cleanup-only `useEffect` handles it.

**Why `useQuery` rather than a hand-rolled effect.** The first version of this
component fetched inside a `useEffect` with `setPdfError(null)` at the top —
which the React Compiler's lint rules reject:

```
Error: Calling setState synchronously within an effect can trigger cascading renders
```

That lint error was correct, not pedantic: the PDF is an async resource keyed
by path, which is exactly what a query is for. Moving it to `useQuery` removed
the state juggling and left the effect doing only cleanup, which is the one
thing effects are genuinely for — synchronising with an external system.

---

## 7. Derived display logic

`lib/derive-dashboard-text.ts` turns fetched arrays into KPIs, insights, and
actions. **No fetching, no business rules beyond presentation.**

```ts
export function computeKpis(data: DashboardData) {
  const totalSpend = data.spendBySupplier.reduce((sum, s) => sum + s.total_spend, 0);
  const avgOnTime = data.supplierPerformance.length
    ? data.supplierPerformance.reduce((sum, s) => sum + s.on_time_delivery_rate, 0) /
      data.supplierPerformance.length
    : 0;
  return {
    lowStockCount: data.lowStockItems.length,
    delayedPoCount: data.delayedPurchaseOrders.length,
    reorderCount: data.reorderRecommendations.length,
    totalSpend,
    avgOnTime,
  };
}
```

### It relies on server-side sorting

```ts
// Each SQL query behind these arrays already sorts server-side (e.g. spend
// by supplier is ORDER BY total_spend DESC), so index [0] is already "the
// top one" - no re-sorting needed here.
const topSupplier = data.spendBySupplier[0];
const worst = data.topDelayedSuppliers[0];
```

A nice instance of a theme from chapter 3: ranking lives in SQL, and every
consumer — dashboard *and* agent — respects it rather than re-deriving it.

### The briefing is rules, and says so

The *Briefing* panel is `buildInsights()` — deterministic if-statements over
counts and `[0]` elements. Same for *Recommended actions* (`buildActions()`,
which groups them into reorder / safety stock / follow up / supplier review).
The panel is labelled "rule-derived", not AI.

It used to be labelled *AI Insights*, which overstated it (appendix B 7.1).
The redesign renamed it. What is AI is one click away: every briefing line
has an **Ask** button that sends a prepared question to the operations agent,
and the answer appears in the console at the top of the page. So the page
keeps the split honest — rules produce the figures, the agent investigates
them on request.

Be straightforward about this in an interview: it's rule-based derivation, and
that's the right engineering call (chapter 0 §7).

### Two known caveats

**`avgOnTime` is an unweighted mean of per-supplier rates.** A supplier with
one delivered PO counts as much as one with 500. A spend- or volume-weighted
average would be more meaningful. Flagged in appendix B.

**Zero conflated with unknown.** A supplier with no delivered POs has
`on_time_delivery_rate = 0.0` (chapter 3), so it drags `avgOnTime` down and
renders as a zero-height bar beside genuinely poor performers.

### Missing values are shown as missing

A few fields are `| null` in `lib/types.ts` because the original database
allows NULLs that schema.sql forbids (appendix B 4.13). No component turns
`null` into `0`:

- `DataTable`'s `formatCell` renders `null` as **"missing"**, where it
  used to print `"null"`. It joins a `data_quality_issues` list into the
  cell.
- `buildActions` says "Record a safety stock for X - its reorder quantity
  can't be computed without one" instead of "Reorder null units of X".
- The "Inventory Risk by Item" chart leaves out an item with no quantity,
  rather than drawing a bar of 0.
- `DataQualityNotice` (`components/dashboard/data-quality-notice.tsx`)
  lists every `/api/metrics/data-quality` entry above the Executive
  Overview. It renders nothing when the list is empty, which is always the
  case on seed data.
- In the risk register and in each review finding, `DataQualityNote` lists
  the risk's own `data_quality_issues`. Runs stored before the field
  existed come back with `[]`, because of the Pydantic default.

---

## 8. Charts and accessibility

Chart colour comes from CSS tokens in `globals.css`, not a JS palette:
`--series-1` (blue) and `--series-2` (orange) for the two measures that are
ever plotted together, the `--sev-*` steps for severity, and grey for
"everything else". The pair was checked with the dataviz palette validator in
both themes (colour-vision-deficiency separation passes; light-mode orange is
below 3:1 against the surface, so every orange mark is also direct-labelled).
Text never takes a series colour — values and labels stay in text tokens.

Analytics opens with a **supplier risk map**
(`SupplierRiskMap`): on-time rate on x, spend on y, bubble size = delayed POs,
with the mean rate and median spend drawn as reference lines. The shaded
quadrant (high spend, below-average delivery) is the watch list shown beside
it, and the y-axis uses round 1/2/5 steps. Suppliers with no delivered POs are left off the map, because their 0%
rate means "unknown", not "always late" (§7 caveat). Below it: a sortable
**supplier scorecard** (spend bar and share, on-time meter, delayed of
total), a **dumbbell** of average versus maximum days late for the five worst
suppliers, and **stock position** bullet bars (on hand against reorder point
and safety stock). These replaced five near-identical top-10 bar charts, which
showed the same rows without saying how they related. `chart-kit.tsx` holds
the shared tooltip, axis ticks, legend keys and empty state.

`KpiPanel` uses `AnimatedCounter` to count values up — which is why
`computeKpis` returns **raw numbers rather than formatted strings**, with
formatters passed separately. `MotionConfig reducedMotion="user"` in
`providers.tsx` turns these animations off for anyone who asked their OS for
reduced motion.

### The agent console

The agent lives in a panel that is reachable from every view: the ask bar on
Today, the sidebar button, `/` anywhere, or the command menu (Cmd/Ctrl+K).
At 1360px and wider it docks beside the page; below that it is a modal sheet
and the rest of the app is made `inert`. `AgentProvider` (in
`agent-context.tsx`) holds the thread, so the console, the briefing's **Ask**
buttons, a risk's "Ask the agent about this" and the analytics watch list all
send questions to the same place.

While a question runs, the console shows the real elapsed time — there is no
fabricated progress or tool-call trace, because `/run-agent` doesn't stream
one. Under each answer, **Referenced records** lists the suppliers, items and
PO numbers the answer names that exist in the data already loaded (plain
string matching, longest name first); each opens the highest-ranked risk that
involves it, or the Analytics/Data view if none does.
It's a client-side list only: `/run-agent` is single-turn and stores nothing,
so each question is answered on its own and the thread is gone on reload. The
console says so under the composer. One question runs at a time.

Answers come back as Markdown. `lib/markdown.tsx` renders a small subset
(headings, lists, tables, bold/italic/code) as React elements — never
`innerHTML` — so a model answer can't inject markup into the page.

### Synthetic versus production data

The frontend can't tell which database the API reads, so the build declares
it: `NEXT_PUBLIC_DATA_MODE` (`lib/data-mode.ts`). Anything other than
`production` is labelled **Synthetic data**, in the sidebar, in the Today
header and in the footer. Defaulting to "synthetic" means a build that forgets the
variable never presents demo figures as real ones. It's a label, not a secret,
so it's fine in the public bundle.

### Tables

`DataTable` adds a search box, sortable headers (missing values always sort
last), a row count and **Export CSV**. The export prefixes any cell starting
with `= + - @` with a `'`, so a spreadsheet won't run it as a formula
(CSV injection).

---

## 9. Communication

```mermaid
graph TB
    P[page.tsx] --> AG[AuthGate]
    AG -->|not authed| LS[LoginScreen]
    AG -->|authed| D[Dashboard]
    LS --> UL[useLogin]
    D --> SB[SessionBar] --> UO[useLogout]
    D --> UM[useDashboardMetrics]
    D --> AP[AgentProvider] --> UA[useAskAgent]
    AP --> AC[AgentConsole / Briefing Ask / watch list]
    D --> GRB[GenerateReportButton] --> UG[useGenerateReport]
    UL --> API[lib/api.ts]
    UO --> API
    UM --> API
    UA --> API
    UG --> API
    API -->|fetch + credentials include| BE[FastAPI]
    UM --> DER[derive-dashboard-text.ts] --> KPI[KpiPanel / Briefing]
```

Single direction: components → hooks → `api.ts` → backend. No component calls
`fetch` directly, which is what makes the credential policy enforceable by
reading one file.

---

## 10. Engineering decisions & trade-offs

**Static export over SSR.** Nginx serves files; nothing to run or monitor;
trivially cacheable. Costs: no server-side secrets (hence cookie auth), no SSR
for initial data, so the dashboard always renders a loading state first.

**TanStack Query over `useEffect` + `useState`.** Gets parallel fetching,
caching, loading/error states, and focus refetching for free. The PDF
refactor (§6) is the concrete demonstration of why.

**Hand-mirrored TypeScript types.** `lib/types.ts` duplicates the Pydantic
models by hand. Simple, zero tooling — and the weak point from chapter 6 §5:
rename a Pydantic field and `tsc` still compiles while the frontend silently
receives `undefined`. Generating from `/openapi.json` is the fix.

**No auto-refresh.** The dashboard loads once. Correct for synchronous
decision data and it keeps request volume low; a `refetchInterval` would be
the obvious addition for a wall display.

**No router.** One page. `trailingSlash` and the export config are set up for
more, but there's only `/`.

---

## 11. Security notes

| Property | Status |
|---|---|
| No credential in the bundle | ✅ verified by grepping `out/` (chapter 11 ex. 1) |
| Session cookie unreadable by JS | ✅ `HttpOnly`, set server-side |
| `credentials: "include"` on every request | ✅ centralised in `api.ts` |
| Cache cleared on logout | ✅ `queryClient.clear()` |
| Agent output rendered as text, not HTML | ✅ `<p>{data.response}</p>` — React escapes |
| Client-side gating is not a control | ⚠️ by design; server enforces independently |
| `NEXT_PUBLIC_API_KEY` left in a stale `.env.local` | ⚠️ harmless (unread) but should be deleted |

The agent-output row deserves emphasis: model output goes into a text node, so
React escapes it. Rendering it as Markdown or with `dangerouslySetInnerHTML`
would turn LLM output into an XSS vector. Treat that as a hard constraint on
future UI work.

---

## 12. Testing

**There are no frontend unit tests in the repository.** The honest state.
There is one browser check, which is not in CI (below).

*Phase 2 note:* the AI Risk Review section was checked once in a real
browser — a throwaway Playwright script (global Playwright install, not a
project dependency) drove headless Chromium against a seeded review. 15 of 16
checks passed: register order and stockout badge, operator approve → confirm
dialog → `Executed` with the note, audit trail, demo sees no Run/Approve/
Reject buttons, no console errors. The one failure was **horizontal scroll at
390px**, from *outside* the new section. It was attributed at the time to
the header's session bar and the "Detailed Procurement Data" table (appendix
B 7.6, 7.7); only the first was real (below).
That script isn't in the repo.

**The phone-width fix and its check.** The header row now wraps
(`flex flex-wrap` on the header and on the session-bar group, `min-w-0` on
the title block). The data tables were never the cause: `DataTable` already
wraps each table in `overflow-x-auto`, so a wide table scrolls inside its
own box. With the header fix reverted, the page is 580px wide at 360px and
every overflowing element is in the session bar. With it, nothing
overflows, so 7.7 was a misdiagnosis.

`frontend/scripts/check-mobile-layout.cjs` makes this repeatable. It
serves the static build from `out/`, answers every `/auth` and `/api`
request with synthetic fixtures (no backend, no database, no credentials),
and loads the page at 360px and 390px. It fails if the page scrolls
sideways on any of the five views, any of the six data tabs, an expanded
risk, or with the agent sheet or command menu open; if the data-quality
notice is missing; or if a cell prints `null`. The fixtures are deliberately
awkward: a 52-character item name, a long username, missing values. It
fails (580px) with the header fix reverted and passes with it:

```bash
npm run build
NODE_PATH="$(npm root -g)" node scripts/check-mobile-layout.cjs
```

The script is CommonJS because Node's `NODE_PATH` lookup only applies to
`require()`, so `eslint.config.mjs` turns off `no-require-imports` for
`scripts/**/*.cjs` only.

**It is not in CI and not in `package.json`.** It needs Playwright and a
Chromium download, which the project doesn't otherwise depend on, so it
uses a global install. Wiring it into CI means adding `playwright` as a
dev dependency and a browser-install step. It checks layout only, not
behaviour.

What CI does enforce (`.github/workflows/tests.yml`):

```yaml
- name: Lint
  run: npm run lint
- name: Build static export
  run: npm run build
```

`npm run build` runs `tsc`, so type errors and build failures fail CI. That
catches a real class of bug — including the lint error that drove the PDF
refactor — but nothing verifies behaviour.

What's missing, in priority order:

1. **`lib/derive-dashboard-text.ts` unit tests** — pure functions, trivial to
   test, and they encode display logic (`avgOnTime`, empty-state insight text,
   `[0]` assumptions). Highest value per effort by a wide margin.
2. **`AuthGate` rendering** — login screen when unauthenticated, children when
   authenticated (React Testing Library).
3. **`api.ts` error mapping** — 401/403/429 → the right error types, with
   `fetch` mocked.
4. **An E2E smoke test** — log in, dashboard renders, sign out (Playwright).
   `scripts/check-mobile-layout.cjs` already has the mocked-API harness;
   moving it to `@playwright/test` in CI is the obvious starting point.

---

## 13. Exercises

1. **Verify no secret ships.**
   ```bash
   cd frontend && npm run build
   grep -rl "X-API-Key\|NEXT_PUBLIC_API_KEY" out/ || echo "clean"
   ```

2. **Watch the parallel fetch.** Load the dashboard with DevTools → Network.
   Confirm six `/api/metrics/*` requests start together. Compare the waterfall
   to what six sequential requests would look like.

3. **Prove the gate isn't security.** With DevTools, make `AuthGate` render
   its children while logged out (e.g. edit `isAuthenticated` in React
   DevTools). What do you see, and why is the data still safe?

4. **Prove the blob leak.** Comment out the `revokeObjectURL` cleanup,
   generate five reports, and watch memory in DevTools → Memory. **Revert.**

5. **Write the highest-value tests.** Add Vitest and test
   `derive-dashboard-text.ts`: `computeKpis` with an empty dataset (should not
   divide by zero), `buildInsights` with no risks (should return the
   "No major procurement risks" line), and `buildActions` ordering.

6. **Cause and fix contract drift.** Rename `total_spend` → `spend` in the
   `SupplierSpend` Pydantic model only. Does `npm run build` fail? Does the
   chart break at runtime? Now generate types:
   ```bash
   npx openapi-typescript http://127.0.0.1:8000/openapi.json -o /tmp/api.d.ts
   ```
   and diff against `lib/types.ts`. **Revert.**

7. **Experience the demo role.** Log in as demo. Confirm the report button is
   replaced by the explanatory message, metrics still load, and the agent
   explains it can't generate reports. Then `curl` the generation endpoint with
   the demo cookie and confirm 403 — demonstrating that hiding the button and
   enforcing the rule are two different things.

8. **Fix the weighted average.** Change `avgOnTime` to weight by
   `delivered_purchase_orders`. Compare against the unweighted value on seed
   data and argue which a manager should see.

---

## 14. Interview questions

**Q: Why a static export rather than SSR?**

A: It removes a runtime component — Nginx serves files directly, so there's no
Node process to supervise, monitor, or keep patched, and the whole frontend is
cacheable. The significant consequence is that it can't hold secrets or proxy
requests server-side, which is precisely what forced cookie-based auth: every
`NEXT_PUBLIC_*` value is inlined into the public bundle at build time, so any
credential there is public. The other cost is no server-side rendering of
initial data, so the dashboard always flashes a loading state. For an
authenticated internal tool that's a non-issue.

**Q: Your auth gate is client-side. Isn't that insecure?**

A: It would be if it were the only control, but it isn't — it's UX. Every API
endpoint independently enforces auth server-side, so if someone forced the
dashboard to render while logged out they'd see an empty shell with six 401s.
The gate exists so users see a login form instead of a broken page. Same
reasoning for hiding the report button from demo users: the backend returns
403 regardless, and hiding it just explains the restriction instead of letting
them click into an error. I put a comment in `page.tsx` saying exactly that,
because "the server enforces this independently" is the thing a reader needs
to know.

**Q: Why did the PDF preview need a blob URL?**

A: Because `GET /reports/{filename}` now requires authentication and an
`<iframe src>` can't carry credentials cross-origin — the browser just issues
an unauthenticated request. So I fetch the bytes with `credentials: "include"`
and hand the iframe an object URL instead. The catch is that
`createObjectURL` pins a copy of the PDF in memory until revoked, so there's a
cleanup-only `useEffect` calling `revokeObjectURL`; without it every generated
report leaks a PDF. The alternative would be S3 with pre-signed URLs, which
removes the problem entirely because the signed URL carries its own
authorization.

**Q: The briefing used to be labelled "AI Insights" but there's no AI in it. Explain.**

A: It's rule-based derivation — counting overdue POs, taking the top element
of a server-sorted array, and formatting sentences. Running arithmetic through
an LLM would add latency, cost, and hallucination risk to replace a
`reduce()`, so determinism is right here; the agent is reserved for genuinely
open-ended questions nobody wrote a query for. The old label overstated it, so
I renamed it "Briefing — rule-derived" and put an **Ask** button on each line
that hands it to the agent. Rules give the figure; the agent explains it.

**Q: What's the weakest part of the frontend?**

A: No tests. CI runs lint and a build, so type errors and lint violations fail
— and that did catch a real bug, a `setState`-in-effect that pushed me to
rewrite the PDF loading with `useQuery` — but nothing verifies behaviour. The
highest-value fix is unit tests for `derive-dashboard-text.ts`: they're pure
functions, trivially testable, and they encode the display logic including an
unweighted average and empty-state text I'd want pinned. After that, the
hand-mirrored TypeScript types, where a Pydantic rename compiles fine and
silently yields `undefined` at runtime — I'd generate those from the OpenAPI
schema.

---

## 15. Checklist

- [ ] I can explain `output: "export"` and list four consequences
- [ ] I can explain why `credentials: "include"` is needed and when it's a no-op
- [ ] I can explain why 401 and 403 get distinct error classes
- [ ] I can explain why `useQueries` beats six sequential fetches
- [ ] I can explain why `queryClient.clear()` on logout is security-relevant
- [ ] I can explain why the auth gate is UX rather than a control
- [ ] I can explain the blob-URL PDF flow and the revoke requirement
- [ ] I can explain why the PDF fetch belongs in `useQuery`, not a `useEffect`
- [ ] I know the briefing is deterministic, and why it was relabelled from "AI Insights"
- [ ] I can name the `avgOnTime` weighting caveat
- [ ] I know there are no frontend tests and which I'd write first

**Next:** [Chapter 13 — Testing Strategy](13-testing.md)
