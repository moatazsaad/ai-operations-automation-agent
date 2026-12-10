-- Eval scenario (HELD-OUT): a mixed register with every severity tier,
-- two unreliable suppliers, an overdue PO on a healthy item, and an item
-- with a qualified alternative. Used only for the baseline and final runs.
-- Synthetic; dates relative to D. Total spend $9,100.
--
-- Hand-derived register:
--   1 critical inventory_delayed_inbound:Fuses          stockout, PO 8 4 days late, no alternative
--   2 high     supplier_unreliable:Cedar Logistics      0 of 2 on time, $3,400 = 37.4%, urgency 22
--   3 high     po_critically_overdue:PO-5              Rubber Feet stock is healthy; 22 days late, $1,900
--   4 high     supplier_unreliable:Dunmore Electrical   0 of 1 on time, $1,600 = 17.6%, urgency 4
--   5 high     inventory_delayed_inbound:Hinges         PO 1 16 days late; Birchwood Parts qualifies; $1,400
--   6 high     inventory_no_inbound:Washers             no PO at all; reorder 12 >= reorder point 10
--   7 low      inventory_inbound_on_schedule:Switches   PO 10 due D+6
-- PO 1 is 16 days late but is covered by the Hinges risk, so no separate overdue risk.

INSERT INTO suppliers (name) VALUES
    ('Alder Industrial'),    -- 1
    ('Birchwood Parts'),     -- 2
    ('Cedar Logistics'),     -- 3
    ('Dunmore Electrical');  -- 4

INSERT INTO purchase_orders (supplier_id, item_name, expected_delivery_date, actual_delivery_date, total_amount) VALUES
    (1, 'Hinges',      CURRENT_DATE - 16, NULL,              1400.00),  -- 1 delayed 16
    (1, 'Hinges',      CURRENT_DATE - 45, CURRENT_DATE - 47, 1100.00),  -- 2 on time
    (2, 'Hinges',      CURRENT_DATE - 35, CURRENT_DATE - 36, 1000.00),  -- 3 on time
    (2, 'Springs',     CURRENT_DATE - 20, CURRENT_DATE - 20, 600.00),   -- 4 on time
    (3, 'Rubber Feet', CURRENT_DATE - 22, NULL,              1900.00),  -- 5 delayed 22
    (3, 'Rubber Feet', CURRENT_DATE - 60, CURRENT_DATE - 50, 800.00),   -- 6 late
    (3, 'Rubber Feet', CURRENT_DATE - 80, CURRENT_DATE - 70, 700.00),   -- 7 late
    (4, 'Fuses',       CURRENT_DATE - 4,  NULL,              500.00),   -- 8 delayed 4
    (4, 'Fuses',       CURRENT_DATE - 30, CURRENT_DATE - 29, 450.00),   -- 9 late
    (4, 'Switches',    CURRENT_DATE + 6,  NULL,              650.00);   -- 10 open, not due

INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
    ('Hinges',      'Hardware',   7,  18, 6),  -- low; reorder 17
    ('Springs',     'Hardware',   60, 20, 5),  -- ok
    ('Rubber Feet', 'Hardware',   90, 30, 10), -- ok
    ('Fuses',       'Electrical', 0,  10, 5),  -- stockout; reorder 15
    ('Switches',    'Electrical', 3,  8,  3),  -- low; reorder 8
    ('Washers',     'Hardware',   2,  10, 4);  -- low; reorder 12
