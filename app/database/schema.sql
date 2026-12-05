-- Schema for the AI Operations Automation Agent.
-- All data in this project is synthetic: see app/database/seed_synthetic.py.

DROP TABLE IF EXISTS purchase_orders, inventory, suppliers, orders, products, customers CASCADE;

-- Sales side (used by the sales KPI tools)
CREATE TABLE customers (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL
);

CREATE TABLE products (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL
);

CREATE TABLE orders (
    id            SERIAL PRIMARY KEY,
    customer_id   INTEGER NOT NULL REFERENCES customers(id),
    product_id    INTEGER NOT NULL REFERENCES products(id),
    order_date    DATE NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('completed', 'pending', 'cancelled')),
    total_amount  NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0)
);

-- Procurement side (used by the procurement and inventory tools)
CREATE TABLE suppliers (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

CREATE TABLE purchase_orders (
    id                      SERIAL PRIMARY KEY,
    supplier_id             INTEGER NOT NULL REFERENCES suppliers(id),
    item_name               TEXT NOT NULL,
    order_date              DATE NOT NULL,
    expected_delivery_date  DATE NOT NULL,
    actual_delivery_date    DATE,            -- NULL = not delivered yet
    status                  TEXT NOT NULL,
    total_amount            NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0)
);

CREATE TABLE inventory (
    id              SERIAL PRIMARY KEY,
    item_name       TEXT NOT NULL,
    category        TEXT NOT NULL,
    current_stock   INTEGER NOT NULL CHECK (current_stock >= 0),
    reorder_point   INTEGER NOT NULL CHECK (reorder_point >= 0),
    safety_stock    INTEGER NOT NULL CHECK (safety_stock >= 0)
);
