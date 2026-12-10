// These types mirror the Pydantic response models in
// app/routers/metrics.py exactly, field for field. If a backend field is
// ever renamed, TypeScript will flag every place in the frontend that still
// expects the old name.

// "| null" marks a column the original database allows to be NULL though
// schema.sql forbids it (appendix B 4.13). Render it as missing, never as 0.

export interface LowStockItem {
  item_name: string;
  category: string | null;
  current_stock: number;
  reorder_point: number;
}

export interface DelayedPurchaseOrder {
  purchase_order_id: number;
  supplier_name: string;
  item_name: string;
  expected_delivery_date: string;
  status: string;
}

export interface SupplierPerformance {
  supplier_name: string;
  total_purchase_orders: number;
  delayed_purchase_orders: number;
  delivered_purchase_orders: number;
  on_time_deliveries: number;
  total_spend: number;
  on_time_delivery_rate: number;
  // Delivered with no expected date: left out of on_time_delivery_rate.
  deliveries_without_due_date: number;
}

export interface SupplierSpend {
  supplier_name: string;
  total_spend: number;
}

export interface ReorderRecommendation {
  item_name: string;
  category: string | null;
  current_stock: number;
  reorder_point: number;
  safety_stock: number | null;
  // null when safety stock is missing - the quantity can't be computed.
  recommended_order_quantity: number | null;
  data_quality_issues: string[];
}

export interface DataQualityIssue {
  issue: "missing_safety_stock" | "missing_expected_delivery_date" | "missing_supplier";
  reference: string;
  impact: string;
}

export interface TopDelayedSupplier {
  supplier_name: string;
  delayed_po_count: number;
  average_days_delayed: number;
  max_days_delayed: number;
}

// Shape of the POST /run-agent response (app/main.py's AgentRequest/response).
export interface RunAgentResponse {
  response: string;
}

// Shape of the POST /generate-operations-report response.
export interface GenerateReportResponse {
  message: string;
  markdown_path: string;
  pdf_path: string;
}

// Mirrors SessionResponse in app/routers/auth.py. "operator" has full
// access; "demo" is read-only and cannot run operational actions.
export type Role = "operator" | "demo";

export interface SessionResponse {
  authenticated: boolean;
  username: string | null;
  role: Role | null;
  /** The passwordless PUBLIC_DEMO session. */
  guest?: boolean;
  /** Whether this caller may generate the operations report. */
  can_generate_reports?: boolean;
  /** A signed-out browser may start a guest session instead of signing in. */
  guest_available?: boolean;
}

// --- Risk review (Phase 2) ---------------------------------------------------
// Mirror app/routers/risk_models.py field for field. The backend dicts come
// from app/services/risk_service.py, review_run_service.py, action_service.py
// and audit_service.py - change all of them together.

export type Severity = "critical" | "high" | "medium" | "low";
export type InventoryStatus = "stockout" | "low_stock";

export interface Risk {
  risk_key: string;
  risk_type: string;
  severity: Severity;
  title: string;
  summary: string;
  item_name: string | null;
  inventory_status: InventoryStatus | null;
  current_stock: number | null;
  reorder_point: number | null;
  safety_stock: number | null;
  recommended_order_quantity: number | null;
  supplier_names: string[];
  purchase_order_ids: number[];
  qualified_suppliers: string[];
  value_at_risk: number;
  value_at_risk_basis: string;
  urgency_days: number;
  supplier_on_time_rate: number | null;
  supplier_spend_share: number | null;
  data_quality_issues: string[];
}

export interface RiskAnalysis {
  root_cause: string;
  evidence: string[];
  // The model's own rating. Returned for the audit trail and the eval, but
  // not shown: it didn't track correctness (ch 18). EvidenceCheck is shown.
  confidence: "low" | "medium" | "high";
}

export type EvidenceLevel = "conflicting" | "limited" | "checked";

export interface FlaggedStatement {
  where: string;
  text: string;
  status: string;
  sentence: string;
}

export interface EvidenceCheck {
  level: EvidenceLevel;
  reasons: string[];
  figures_checked: number;
  flagged: FlaggedStatement[];
  flagged_total: number;
}

export type AnalysisStatus = "analyzed" | "failed" | "skipped" | "not_selected";

export interface Finding {
  rank: number;
  risk: Risk;
  analysis_status: AnalysisStatus;
  analysis: RiskAnalysis | null;
  analysis_error: string | null;
  proposed_action_ids: number[];
  // null for reviews stored before the check existed.
  evidence_check: EvidenceCheck | null;
}

export type RunStatus = "running" | "completed" | "failed";
export type ReasoningStatus = "pending" | "complete" | "partial" | "unavailable";

export interface RiskReviewSummary {
  id: number;
  status: RunStatus;
  reasoning_status: ReasoningStatus;
  triggered_by: string;
  started_at: string;
  finished_at: string | null;
  risk_count: number;
  analyzed_count: number;
  llm_calls: number;
  error_code: string | null;
}

export type ActionStatus = "proposed" | "approved" | "executed" | "failed" | "rejected";

export interface RiskAction {
  id: number;
  run_id: number;
  risk_key: string;
  action_type: string;
  title: string;
  rationale: string;
  // Shape depends on action_type (see ACTION_CATALOG in action_service.py).
  params: Record<string, unknown>;
  status: ActionStatus;
  created_at: string;
  decided_by: string | null;
  decided_role: string | null;
  decided_at: string | null;
  decision_note: string | null;
  executed_at: string | null;
  outcome: Record<string, unknown> | null;
  error_message: string | null;
}

export interface RiskReviewDetail extends RiskReviewSummary {
  findings: Finding[];
  actions: RiskAction[];
}

export interface AuditEvent {
  id: number;
  occurred_at: string;
  run_id: number | null;
  action_id: number | null;
  event_type: string;
  actor: string;
  actor_role: string;
  detail: Record<string, unknown>;
}
