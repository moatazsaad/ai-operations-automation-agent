-- Eval scenario (dev): a sole-source stockout next to an item that HAS a
-- qualified alternative. Synthetic; applied after schema.sql. Dates are
-- relative to CURRENT_DATE (D). PO ids are insertion order.
--
-- Hand-derived register (rules in app/services/risk_service.py):
--   1 critical inventory_delayed_inbound:Hex Nuts       stockout, PO 1 12 days late,
--                                                       Granite has a delay for it -> no alternative
--   2 high     supplier_unreliable:Granite Fasteners    0 of 1 dated deliveries on time,
--                                                       $1,600 = 24.2% of $6,600 spend; urgency 12
--   3 high     inventory_delayed_inbound:Poly Sheets    PO 3 8 days late; Ironwood Tools qualifies
--                                                       (delivered Poly Sheets, 2/2 on time); $1,600, urgency 8
--   4 low      inventory_inbound_on_schedule:Cable Ties PO 7 due D+10
-- Granite and Poly Sheets tie on value ($1,600); urgency 12 > 8 breaks it.

INSERT INTO suppliers (name) VALUES
    ('Granite Fasteners'),  -- 1
    ('Harbor Polymers'),    -- 2
    ('Ironwood Tools'),     -- 3
    ('Juniper Electric');   -- 4

INSERT INTO purchase_orders (supplier_id, item_name, expected_delivery_date, actual_delivery_date, total_amount) VALUES
    (1, 'Hex Nuts',    CURRENT_DATE - 12, NULL,              900.00),   -- 1 delayed 12
    (1, 'Hex Nuts',    CURRENT_DATE - 60, CURRENT_DATE - 58, 700.00),   -- 2 delivered late
    (2, 'Poly Sheets', CURRENT_DATE - 8,  NULL,              1600.00),  -- 3 delayed 8
    (2, 'Poly Sheets', CURRENT_DATE - 40, CURRENT_DATE - 41, 1200.00),  -- 4 on time
    (3, 'Poly Sheets', CURRENT_DATE - 30, CURRENT_DATE - 30, 1000.00),  -- 5 on time
    (3, 'Drill Bits',  CURRENT_DATE - 20, CURRENT_DATE - 22, 800.00),   -- 6 on time
    (4, 'Cable Ties',  CURRENT_DATE + 10, NULL,              400.00);   -- 7 open, not due

INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
    ('Hex Nuts',    'Hardware',   0,  25, 10),  -- stockout; reorder 35
    ('Poly Sheets', 'Materials',  4,  15, 5),   -- low; reorder 16
    ('Drill Bits',  'Tools',      30, 10, 5),   -- ok
    ('Cable Ties',  'Electrical', 2,  5,  2);   -- low; reorder 5
