// Phone-width layout check for the static build (appendix B 7.6, 7.7).
//
// Serves out/ locally, answers every /auth and /api request with the
// synthetic fixtures below (no backend, no database, no credentials), and
// fails if the page scrolls horizontally at phone widths - on every view
// (Today, Risks, Analytics, Data, Reports), every Data tab, and with the
// agent sheet and command menu open. The fixtures are deliberately awkward:
// long names, missing values, data-quality notes.
//
// Not part of CI or package.json: it needs Playwright and a Chromium
// download, which this project doesn't otherwise depend on. Run it with a
// global install:
//   npm run build
//   NODE_PATH="$(npm root -g)" node scripts/check-mobile-layout.cjs

const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const OUT = path.resolve(__dirname, "..", "out");
const WIDTHS = [360, 390];
const LONG = "Industrial Hydraulic Hose Assembly 3/4in Reinforced";

const reorder = [
  { item_name: LONG, category: "Equipment", current_stock: 2, reorder_point: 10, safety_stock: null,
    recommended_order_quantity: null, data_quality_issues: ["Safety stock is missing, so the order quantity can't be computed."] },
  { item_name: "Steel Brackets", category: null, current_stock: 5, reorder_point: 20, safety_stock: 10,
    recommended_order_quantity: 25, data_quality_issues: [] },
];
const risk = {
  risk_key: `inventory_no_inbound:${LONG}`, risk_type: "inventory_no_inbound", severity: "high",
  title: `Low stock: ${LONG} - no inbound purchase order`,
  summary: `${LONG} (Equipment): 2 on hand, reorder point 10, safety stock missing; recommended order quantity unknown.`,
  item_name: LONG, inventory_status: "low_stock", current_stock: 2, reorder_point: 10, safety_stock: null,
  recommended_order_quantity: null, supplier_names: [], purchase_order_ids: [], qualified_suppliers: [],
  value_at_risk: 0, value_at_risk_basis: "No open purchase order to value.", urgency_days: 0,
  supplier_on_time_rate: null, supplier_spend_share: null,
  data_quality_issues: [`Safety stock is missing for ${LONG}, so the recommended order quantity can't be computed.`],
};
const FIXTURES = {
  "/auth/session": { authenticated: true, username: "layout-check-operator-with-a-long-name", role: "operator" },
  "/api/metrics/low-stock-items": reorder.map(({ item_name, category, current_stock, reorder_point }) => ({ item_name, category, current_stock, reorder_point })),
  "/api/metrics/delayed-purchase-orders": [
    { purchase_order_id: 1, supplier_name: "Acme Robotics International Holdings", item_name: LONG, expected_delivery_date: "2026-11-01", status: "automatically_detected_delay" },
  ],
  "/api/metrics/supplier-performance": [
    { supplier_name: "Acme Robotics International Holdings", total_purchase_orders: 12, delayed_purchase_orders: 3, delivered_purchase_orders: 9,
      on_time_deliveries: 4, total_spend: 123456.78, on_time_delivery_rate: 50, deliveries_without_due_date: 1 },
  ],
  "/api/metrics/spend-by-supplier": [{ supplier_name: "Acme Robotics International Holdings", total_spend: 123456.78 }],
  "/api/metrics/reorder-recommendations": reorder,
  "/api/metrics/top-delayed-suppliers": [
    { supplier_name: "Acme Robotics International Holdings", delayed_po_count: 3, average_days_delayed: 12.5, max_days_delayed: 25 },
  ],
  "/api/metrics/data-quality": [
    { issue: "missing_safety_stock", reference: LONG, impact: "No recommended order quantity; a reorder requisition can't be raised." },
    { issue: "missing_expected_delivery_date", reference: `PO #2 (${LONG})`, impact: "Open: can't be judged late or on schedule." },
  ],
  "/api/metrics/risk-register": [risk],
  "/api/risk-review/runs": [],
  "/api/risk-review/audit": [],
};

function serve() {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    let file = path.join(OUT, url === "/" ? "index.html" : url);
    if (!file.startsWith(OUT) || !fs.existsSync(file)) file = path.join(OUT, "index.html");
    const type = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml" }[path.extname(file)];
    res.writeHead(200, type ? { "Content-Type": type } : {});
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

// Elements sticking out past the viewport that aren't inside a horizontal
// scroll container (a table scrolling inside its own box is fine).
function overflowReport() {
  const width = document.documentElement.clientWidth;
  const offenders = [];
  for (const el of document.querySelectorAll("body *")) {
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 || rect.right <= width + 1) continue;
    let clipped = false;
    for (let p = el.parentElement; p; p = p.parentElement) {
      const overflowX = getComputedStyle(p).overflowX;
      if (overflowX === "auto" || overflowX === "scroll" || overflowX === "hidden") { clipped = true; break; }
    }
    if (!clipped) offenders.push(`${el.tagName.toLowerCase()}.${String(el.className).slice(0, 60)} right=${Math.round(rect.right)}`);
  }
  return { scrollWidth: document.documentElement.scrollWidth, width, offenders: offenders.slice(0, 5) };
}

(async () => {
  if (!fs.existsSync(path.join(OUT, "index.html"))) throw new Error("out/ is missing - run npm run build first");
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch();
  let failures = 0;
  const check = (label, ok, detail = "") => {
    console.log(`${ok ? "PASS" : "FAIL"}  ${label}${detail ? `  ${detail}` : ""}`);
    if (!ok) failures += 1;
  };

  try {
    for (const width of WIDTHS) {
      const page = await browser.newPage({ viewport: { width, height: 800 } });
      await page.route(/\/(auth|api)\//, (route) => {
        const pathname = new URL(route.request().url()).pathname;
        const body = FIXTURES[pathname];
        return body === undefined
          ? route.fulfill({ status: 404, contentType: "application/json", body: '{"detail":"not mocked"}' })
          : route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
      });
      const noSideScroll = async (label) => {
        const report = await page.evaluate(overflowReport);
        check(`${width}px: ${label} does not scroll the page sideways`, report.scrollWidth <= report.width,
          `scrollWidth=${report.scrollWidth} ${report.offenders.join(" | ")}`);
      };
      const openView = async (view) => {
        await page.evaluate((hash) => { window.location.hash = hash; }, view);
        await page.locator("#view-title").waitFor();
        await page.waitForTimeout(400);
      };

      await page.goto(base);
      await page.locator("#view-title").waitFor();
      await page.waitForTimeout(500);
      await noSideScroll("Today");
      check(`${width}px: data-quality notice shown`, await page.getByText("2 data gaps").isVisible());

      for (const view of ["risks", "analytics", "reports", "data"]) {
        await openView(view);
        await noSideScroll(view[0].toUpperCase() + view.slice(1));
      }

      for (const tab of ["Reorder recommendations", "Low stock", "Delayed POs", "Supplier performance", "Spend by supplier", "Top delayed suppliers"]) {
        await page.getByRole("tab", { name: tab }).click();
        await page.waitForTimeout(100);
        await noSideScroll(`"${tab}" tab`);
      }

      await page.getByRole("tab", { name: "Reorder recommendations" }).click();
      const missingCells = await page.locator("td", { hasText: /^missing$/ }).count();
      check(`${width}px: missing values render as "missing", never "null"`,
        missingCells >= 2 && (await page.locator("td", { hasText: /^null$/ }).count()) === 0, `missing cells=${missingCells}`);

      // The risk row expands in place; its detail must fit too.
      await openView("risks");
      await page.locator("[data-risk-key] button[aria-expanded]").first().click();
      await page.waitForTimeout(300);
      await noSideScroll("An expanded risk");

      // Overlays: the agent sheet ("/") and the command menu.
      await page.keyboard.press("/");
      await page.locator("#agent-prompt").waitFor();
      await page.waitForTimeout(500); // let the sheet finish sliding in
      await noSideScroll("The agent sheet");
      await page.keyboard.press("Escape");
      await page.waitForTimeout(500);
      await page.keyboard.press("Control+k");
      await page.getByRole("combobox").waitFor();
      await page.waitForTimeout(300);
      await noSideScroll("The command menu");
      await page.keyboard.press("Escape");
      await page.close();
    }
  } finally {
    await browser.close();
    server.close();
  }
  console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed");
  process.exit(failures ? 1 : 0);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
