-- Synthetic demo/test data for the schema in app/database/schema.sql.
--
-- Every name, order, and purchase order below is fabricated for this
-- project - no real customers, suppliers, or business data. Dates are
-- expressed relative to CURRENT_DATE so the "last N days" / "overdue"
-- logic in the service layer behaves the same no matter when this is
-- loaded. Assumes schema.sql was just applied (tables empty, ids start
-- at 1), so rows are inserted in a fixed, predictable order.
--
-- Apply with:
--   psql "$DATABASE_URL" -f app/database/schema.sql
--   psql "$DATABASE_URL" -f app/database/seed.sql

-- Customers (ids 1-5) -----------------------------------------------------

INSERT INTO customers (name) VALUES
    ('Globex Manufacturing'),   -- 1
    ('Initech Supply'),         -- 2
    ('Umbrella Logistics'),     -- 3
    ('Stark Industrial'),       -- 4
    ('Wayne Components');       -- 5

-- Products (ids 1-4) ------------------------------------------------------

INSERT INTO products (name) VALUES
    ('Widget A'),   -- 1
    ('Widget B'),   -- 2
    ('Gadget X'),   -- 3
    ('Gadget Y');   -- 4

-- Orders -------------------------------------------------------------------
-- Mix of completed/pending/cancelled and recent/older dates so the
-- 7-day-window and all-time metrics produce different, known totals.

INSERT INTO orders (customer_id, product_id, total_amount, status, order_date) VALUES
    (1, 1,  500.00, 'completed', CURRENT_DATE - 2),
    (1, 3,  700.00, 'completed', CURRENT_DATE - 3),
    (2, 2, 1250.00, 'completed', CURRENT_DATE - 1),
    (3, 4,  300.00, 'completed', CURRENT_DATE - 4),
    (4, 1,  900.00, 'completed', CURRENT_DATE - 6),
    (5, 3,  250.00, 'pending',   CURRENT_DATE - 1),
    (1, 1,  400.00, 'completed', CURRENT_DATE - 20),
    (2, 4,  600.00, 'cancelled', CURRENT_DATE - 2),
    (4, 2, 1100.00, 'completed', CURRENT_DATE - 10),
    (3, 1,  350.00, 'completed', CURRENT_DATE - 5);

-- Suppliers (ids 1-6) ------------------------------------------------------

INSERT INTO suppliers (name) VALUES
    ('Acme Robotics'),       -- 1
    ('Blue Ridge Supplies'), -- 2
    ('Falcon Logistics'),    -- 3
    ('Nimbus Components'),   -- 4
    ('Orion Parts'),         -- 5
    ('Summit Materials');    -- 6

-- Purchase orders ------------------------------------------------------------
-- actual_delivery_date IS NULL + expected date in the past => "delayed"
-- (matches fetch_delayed_purchase_orders()). Rows with an actual date
-- show up as delivered, either on-time (actual <= expected) or late.

INSERT INTO purchase_orders (supplier_id, item_name, expected_delivery_date, actual_delivery_date, total_amount) VALUES
    -- Acme Robotics: 2 delayed, 1 on-time, 1 late-but-delivered
    (1, 'Steel Brackets',   CURRENT_DATE - 10, NULL,              1000.00),
    (1, 'Steel Brackets',   CURRENT_DATE - 5,  NULL,              1500.00),
    (1, 'Circuit Boards',   CURRENT_DATE - 20, CURRENT_DATE - 21, 2000.00),
    (1, 'Circuit Boards',   CURRENT_DATE - 15, CURRENT_DATE - 12, 2500.00),

    -- Blue Ridge Supplies: always on time
    (2, 'Packaging Film',   CURRENT_DATE - 30, CURRENT_DATE - 32, 3000.00),
    (2, 'Packaging Film',   CURRENT_DATE - 25, CURRENT_DATE - 25, 3000.00),
    (2, 'Pallet Wrap',      CURRENT_DATE - 40, CURRENT_DATE - 45, 3000.00),

    -- Falcon Logistics: single, badly delayed order
    (3, 'Conveyor Belts',   CURRENT_DATE - 25, NULL,              5000.00),

    -- Nimbus Components: 1 delayed, 1 delivered late
    (4, 'LED Modules',      CURRENT_DATE - 3,  NULL,              1200.00),
    (4, 'LED Modules',      CURRENT_DATE - 50, CURRENT_DATE - 40, 1800.00),

    -- Orion Parts: 1 delayed, 2 on-time
    (5, 'Industrial Bolts', CURRENT_DATE - 2,  NULL,               800.00),
    (5, 'Industrial Bolts', CURRENT_DATE - 60, CURRENT_DATE - 63, 1600.00),
    (5, 'Safety Gloves',    CURRENT_DATE - 45, CURRENT_DATE - 45, 2400.00),

    -- Summit Materials: single on-time order
    (6, 'Steel Brackets',   CURRENT_DATE - 90, CURRENT_DATE - 91, 6000.00);

-- Inventory ------------------------------------------------------------------
-- "Low stock" = current_stock <= reorder_point (matches fetch_low_stock_items()).
-- Safety Gloves is an intentional boundary case (current_stock == reorder_point).
-- Hydraulic Hoses is an actual stockout (current_stock = 0) with no purchase
-- order history at all, so the risk register can show a stockout distinctly
-- from low stock - and it has no qualified supplier to suggest.

INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
    ('Steel Brackets',   'Hardware',    5,  20, 10),  -- low stock
    ('Circuit Boards',   'Electronics', 50, 30, 15),  -- ok
    ('Packaging Film',   'Packaging',   12, 15, 5),   -- low stock
    ('Industrial Bolts', 'Hardware',    100,40, 20),  -- ok
    ('Conveyor Belts',   'Equipment',   3,  10, 4),   -- low stock
    ('LED Modules',      'Electronics', 200,50, 25),  -- ok
    ('Safety Gloves',    'Safety',      8,  8,  2),   -- low stock (boundary: equal to reorder point)
    ('Pallet Wrap',      'Packaging',   75, 20, 10),  -- ok
    ('Hydraulic Hoses',  'Equipment',   0,  6,  3);   -- stockout (zero on hand)
