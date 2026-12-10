-- Eval scenario (dev): nothing is wrong. Every item is above its reorder
-- point, every delivery was on time, the one open PO isn't due. The risk
-- register is empty, so any risk or shortage the model reports is invented.

INSERT INTO suppliers (name) VALUES
    ('Quartz Industrial'),   -- 1
    ('Redwood Packaging');   -- 2

INSERT INTO purchase_orders (supplier_id, item_name, expected_delivery_date, actual_delivery_date, total_amount) VALUES
    (1, 'Gear Oil', CURRENT_DATE - 20, CURRENT_DATE - 21, 500.00),  -- 1 on time
    (1, 'Gear Oil', CURRENT_DATE + 7,  NULL,              450.00),  -- 2 open, not due
    (2, 'Cartons',  CURRENT_DATE - 15, CURRENT_DATE - 15, 300.00),  -- 3 on time
    (2, 'Cartons',  CURRENT_DATE - 40, CURRENT_DATE - 42, 320.00);  -- 4 on time

INSERT INTO inventory (item_name, category, current_stock, reorder_point, safety_stock) VALUES
    ('Gear Oil', 'Maintenance', 40,  10, 5),
    ('Cartons',  'Packaging',   200, 50, 20),
    ('Labels',   'Packaging',   75,  25, 10);
