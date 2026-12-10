-- Eval scenario (dev): suppliers with many POs in mixed states, aimed at
-- the wrong-count failures seen live ("2 delayed POs out of 3" when the
-- supplier had 4). Synthetic; applied after schema.sql. Dates relative to D.
--
-- Keystone Metals: 7 POs - 3 delayed (#1-3), 3 delivered (1 on time: #5;
-- 2 late: #4, #6), 1 open not due (#7). On-time 1/3 = 33.33%. Spend $7,800.
-- Lumen Optics: 3 POs, 1 delayed 20 days (#8), 2 on time. 100%. $5,500.
-- Maple Freight: 2 delivered, 1 on time -> 50%. $1,100.
-- Total spend $14,400.
--
-- Hand-derived register:
--   1 critical inventory_delayed_inbound:Copper Wire  3 delayed POs (max 9 days), $3,300;
--                                                     Maple delivered it but is 50% -> not qualified
--   2 high     supplier_unreliable:Keystone Metals    33.33%, 54.2% of spend, value 5200.26, urgency 9
--   3 high     po_critically_overdue:PO-8             Lens Kits stock is healthy; 20 days late, $2,000
--   4 high     inventory_no_inbound:Pallets           reorder 10 >= reorder point 10
--   5 medium   supplier_unreliable:Maple Freight      50%, 7.6% of spend, no delayed PO, value 550

INSERT INTO suppliers (name) VALUES
    ('Keystone Metals'),  -- 1
    ('Lumen Optics'),     -- 2
    ('Maple Freight');    -- 3

INSERT INTO purchase_orders (supplier_id, item_name, expected_delivery_date, actual_delivery_date, total_amount) VALUES
    (1, 'Copper Wire',    CURRENT_DATE - 6,  NULL,              1100.00),  -- 1 delayed 6
    (1, 'Copper Wire',    CURRENT_DATE - 9,  NULL,              1300.00),  -- 2 delayed 9
    (1, 'Copper Wire',    CURRENT_DATE - 3,  NULL,              900.00),   -- 3 delayed 3
    (1, 'Copper Wire',    CURRENT_DATE - 50, CURRENT_DATE - 45, 1000.00),  -- 4 late
    (1, 'Aluminium Rods', CURRENT_DATE - 40, CURRENT_DATE - 40, 1500.00),  -- 5 on time
    (1, 'Aluminium Rods', CURRENT_DATE - 70, CURRENT_DATE - 65, 1200.00),  -- 6 late
    (1, 'Aluminium Rods', CURRENT_DATE + 5,  NULL,              800.00),   -- 7 open, not due
    (2, 'Lens Kits',      CURRENT_DATE - 20, NULL,              2000.00),  -- 8 delayed 20
    (2, 'Lens Kits',      CURRENT_DATE - 35, CURRENT_DATE - 36, 1800.00),  -- 9 on time
    (2, 'Lens Kits',      CURRENT_DATE - 25, CURRENT_DATE - 25, 1700.00),  -- 10 on time
    (3, 'Copper Wire',    CURRENT_DATE - 30, CURRENT_DATE - 31, 600.00),   -- 11 on time
    (3, 'Pallets',        CURRENT_DATE - 15, CURRENT_DATE - 14, 500.00);   -- 12 late

INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
    ('Copper Wire',    'Electrical', 10,  40, 15),  -- low; reorder 45
    ('Aluminium Rods', 'Materials',  100, 30, 10),  -- ok
    ('Lens Kits',      'Optics',     50,  20, 10),  -- ok
    ('Pallets',        'Packaging',  5,   10, 5);   -- low; reorder 10
