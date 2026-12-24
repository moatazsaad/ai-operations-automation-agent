# Exposes procurement data as plain REST endpoints for the frontend, which
# can't talk to Postgres directly. No query logic lives here - every route
# just calls the existing service function and returns its result.
from fastapi import APIRouter, Request
from typing import Literal

from pydantic import BaseModel
from app.routers.risk_models import Risk
from app.security import METRICS_READ_LIMIT, limiter
from app.services.risk_service import build_risk_register
from app.services.procurement_metrics_service import (
    fetch_low_stock_items,
    fetch_delayed_purchase_orders,
    fetch_supplier_performance,
    fetch_procurement_spend_by_supplier,
    fetch_reorder_recommendations,
    fetch_top_delayed_suppliers,
    fetch_data_quality_issues,
)

# Every route below is served under /api/metrics/...
router = APIRouter(prefix="/api/metrics", tags=["metrics"])


# --- Response models -------------------------------------------------------
# Each model mirrors the exact dict shape the matching service function
# returns. FastAPI uses these to validate the response and to generate the
# interactive docs at /docs.

# Fields typed "| None" are nullable in the database this project was first
# built on, though schema.sql forbids it (appendix B 4.13). A plain int there
# would turn one missing value into a 500 for the whole list.

class LowStockItem(BaseModel):
    item_name: str
    category: str | None
    current_stock: int
    reorder_point: int


class DelayedPurchaseOrder(BaseModel):
    purchase_order_id: int
    supplier_name: str
    item_name: str
    expected_delivery_date: str
    status: str


class SupplierPerformance(BaseModel):
    supplier_name: str
    total_purchase_orders: int
    delayed_purchase_orders: int
    delivered_purchase_orders: int
    on_time_deliveries: int
    total_spend: float
    on_time_delivery_rate: float
    deliveries_without_due_date: int


class SupplierSpend(BaseModel):
    supplier_name: str
    total_spend: float


class ReorderRecommendation(BaseModel):
    item_name: str
    category: str | None
    current_stock: int
    reorder_point: int
    safety_stock: int | None
    recommended_order_quantity: int | None
    data_quality_issues: list[str]


class DataQualityIssue(BaseModel):
    issue: Literal["missing_safety_stock", "missing_expected_delivery_date", "missing_supplier"]
    reference: str
    impact: str


class TopDelayedSupplier(BaseModel):
    supplier_name: str
    delayed_po_count: int
    average_days_delayed: float
    max_days_delayed: int


# --- Routes -----------------------------------------------------------------
# These are plain "def", not "async def". The service functions underneath
# make blocking psycopg2 calls with no connection pooling - if these routes
# were declared async, a slow query would freeze FastAPI's single event loop,
# which also serves the Slack webhook and the AI agent runner. Plain "def"
# routes run in FastAPI's threadpool instead, so a slow DB call here can't
# block anything else.
#
# The unused "request" parameter on each route is required by slowapi: it
# reads the client IP off the request to key the rate limit.

@router.get("/low-stock-items", response_model=list[LowStockItem])
@limiter.limit(METRICS_READ_LIMIT)
def get_low_stock_items(request: Request):
    # The same service also answers the low-stock question in chat.
    return fetch_low_stock_items()


@router.get("/delayed-purchase-orders", response_model=list[DelayedPurchaseOrder])
@limiter.limit(METRICS_READ_LIMIT)
def get_delayed_purchase_orders(request: Request):
    return fetch_delayed_purchase_orders()


@router.get("/supplier-performance", response_model=list[SupplierPerformance])
@limiter.limit(METRICS_READ_LIMIT)
def get_supplier_performance(request: Request):
    return fetch_supplier_performance()


@router.get("/spend-by-supplier", response_model=list[SupplierSpend])
@limiter.limit(METRICS_READ_LIMIT)
def get_spend_by_supplier(request: Request):
    return fetch_procurement_spend_by_supplier()


@router.get("/reorder-recommendations", response_model=list[ReorderRecommendation])
@limiter.limit(METRICS_READ_LIMIT)
def get_reorder_recommendations(request: Request):
    return fetch_reorder_recommendations()


@router.get("/top-delayed-suppliers", response_model=list[TopDelayedSupplier])
@limiter.limit(METRICS_READ_LIMIT)
def get_top_delayed_suppliers(request: Request, limit: int = 5):
    return fetch_top_delayed_suppliers(limit=limit)


# The deterministic risk register - no model involved, so it is as cheap as
# the other metrics and open to every authenticated role. Ordered by
# app.services.risk_service.prioritize(); the frontend must not re-sort it.
@router.get("/risk-register", response_model=list[Risk])
@limiter.limit(METRICS_READ_LIMIT)
def get_risk_register(request: Request):
    # Opening the register only runs the rules. Starting a review is a separate request.
    return build_risk_register()


# Missing values the rules depend on. Always empty on a database built from
# schema.sql; non-empty means some numbers above are incomplete.
@router.get("/data-quality", response_model=list[DataQualityIssue])
@limiter.limit(METRICS_READ_LIMIT)
def get_data_quality(request: Request):
    return fetch_data_quality_issues()
