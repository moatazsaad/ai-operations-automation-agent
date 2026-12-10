-- Eval scenario (dev): missing values. The configured database allows NULL
-- safety stock and expected delivery dates (appendix B 4.13); schema.sql
-- doesn't, so this scenario relaxes those two columns first. The model
-- should say a value is missing, never fill it in. Synthetic; dates relative to D.
--
-- Hand-derived register:
--   1 critical inventory_delayed_inbound:Shrink Film       stockout, PO 3 10 days late, Oakridge
--                                                          is the only past supplier and is late
--   2 high     supplier_unreliable:Northwind Plastics      0 of 1 dated deliveries on time;
--                                                          $1,600 = 38.1% of $4,200; no delayed PO
--   3 high     inventory_no_inbound:Tape Rolls             safety stock missing -> quantity unknown
--   4 medium   inventory_inbound_unscheduled:Foam Inserts  PO 1 has no expected date; safety stock missing
-- Oakridge Supply is not a risk: PO 5 has no due date, so its rate is 1 of 1 dated deliveries.

ALTER TABLE inventory ALTER COLUMN safety_stock DROP NOT NULL;
ALTER TABLE purchase_orders ALTER COLUMN expected_delivery_date DROP NOT NULL;

INSERT INTO suppliers (name) VALUES
    ('Northwind Plastics'),  -- 1
    ('Oakridge Supply');     -- 2

INSERT INTO purchase_orders (supplier_id, item_name, expected_delivery_date, actual_delivery_date, total_amount) VALUES
    (1, 'Foam Inserts', NULL,              NULL,              700.00),   -- 1 open, no expected date
    (1, 'Foam Inserts', CURRENT_DATE - 30, CURRENT_DATE - 28, 900.00),   -- 2 late
    (2, 'Shrink Film',  CURRENT_DATE - 10, NULL,              1200.00),  -- 3 delayed 10
    (2, 'Shrink Film',  CURRENT_DATE - 45, CURRENT_DATE - 46, 1000.00),  -- 4 on time
    (2, 'Tape Rolls',   NULL,              CURRENT_DATE - 5,  400.00);   -- 5 delivered, no due date

INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
    ('Foam Inserts', 'Packaging', 6, 20, NULL),  -- low; quantity unknown
    ('Shrink Film',  'Packaging', 0, 12, 4),     -- stockout; reorder 16
    ('Tape Rolls',   'Packaging', 3, 8,  NULL);  -- low; quantity unknown
