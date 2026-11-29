# Chapter 4 — Report Generation

**Study time:** ~2 hours
**Prerequisites:** Chapters 2–3 (the fetchers these builders consume)

---

## 1. Purpose

Everything before this chapter *reads*. Report generation is the first thing
the system **does** — it produces an artefact that outlives the request,
lands on disk, and gets published to humans in Slack.

That shift matters more than it looks:

| Reads | Report generation |
|---|---|
| Idempotent | Creates a new timestamped file each call |
| No side effects | Writes to the filesystem |
| Safe for any role | **Operator-only** (`require_operator`) |
| Safe for the demo agent | **Blocked** at the MCP tool level |
| Cheap | Four queries + PDF render, synchronous |

This is why report generation is the dividing line in the authorization model
(chapter 11) and the one thing the human-approval gate protects (chapter 10).

---

## 2. Prerequisite knowledge

- Chapter 3's procurement and sales fetchers
- `pathlib.Path`, `datetime.strftime`
- Basic Markdown
- Enough ReportLab to know it builds documents from a list of flowables

---

## 3. Concepts

### Two output formats, one source

Each builder produces **both** Markdown and PDF from a single generated
string:

```
fetch data (4 queries)
   └─► build line blocks (Python f-strings)
        └─► one Markdown string
             ├─► write .md file
             └─► parse line-by-line → ReportLab flowables → .pdf
```

The PDF is derived from the Markdown, not generated independently. One
template, no drift between formats. The cost is that the "parser" is a
four-branch `if/elif` chain over line prefixes — a toy Markdown subset, not a
real parser. See [§7](#7-engineering-decisions--trade-offs).

### Timestamped filenames as the contract

```python
timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
markdown_path = reports_dir / f"weekly_operations_report_{timestamp}.md"
pdf_path = markdown_path.with_suffix(".pdf")
```

The filename is the coordination mechanism across the whole system:

- The builder returns `{"markdown_path": ..., "pdf_path": ...}`.
- `/generate-operations-report` passes those paths to the browser.
- The frontend extracts the basename and requests `GET /reports/{filename}`.
- `routers/reports.py` validates the name against a strict regex and serves it.
- The Slack flow stashes the same dict until a human approves.

Second-resolution timestamps mean two generations within the same second
collide and the second overwrites the first. Rate limiting (6/min) makes this
unlikely rather than impossible.

### `with_suffix` on a dotted name — a real trap

`markdown_path.with_suffix(".pdf")` replaces the last suffix. The filename
contains dots only in… actually it doesn't — the timestamp uses `-` and `_`
precisely so `with_suffix` behaves. Had the format been `%Y.%m.%d`,
`with_suffix` would have mangled it. Worth noticing as a quiet design
decision.

---

## 4. `operations_report_service.build_operations_report()`

The report the dashboard button and the weekly cron both produce.

### Step 1 — gather

```python
low_stock_items     = fetch_low_stock_items()
delayed_orders      = fetch_delayed_purchase_orders()
supplier_performance = fetch_supplier_performance()
spend_by_supplier   = fetch_procurement_spend_by_supplier()
```

Four sequential queries, each opening and closing its own connection
(chapter 2). Not a transaction — so in principle the four snapshots could
straddle a concurrent write and be mutually inconsistent. For a weekly
management report that's immaterial; worth knowing you'd wrap them in one
transaction if the report needed point-in-time consistency.

### Step 2 — build line blocks, with truncation

```python
low_stock_lines = "\n".join(
    [
        f"- {item['item_name']} ({item['category']}): "
        f"{item['current_stock']} in stock, reorder point {item['reorder_point']}"
        for item in low_stock_items[:10]
    ]
) if low_stock_items else "- No low stock items"

if len(low_stock_items) > 10:
    low_stock_lines += f"\n- ... and {len(low_stock_items) - 10} more low-stock items. See the dashboard for the full list."
```

Two things done right here:

1. **Explicit empty-state text.** `"- No low stock items"` rather than a blank
   section. A report with a silently empty section is indistinguishable from a
   broken report.
2. **Truncation that announces itself.** Capped at 10 with an explicit "and N
   more" line. Silent truncation is the failure mode to avoid — a manager
   reading ten items would otherwise reasonably assume there were ten.

`supplier_lines` and `spend_lines` are **not** truncated, so supplier counts
drive report length unbounded. Inconsistent; fine while supplier counts are
small.

### Step 3 — the template and the indentation fix

```python
report_text = f"""
    # Weekly Operations Report

    ## Executive Summary
    This report summarizes procurement, inventory, supplier performance, and purchasing spend.
    Current risk areas include {len(low_stock_items)} low-stock items and {len(delayed_orders)} delayed purchase orders.

    ## Inventory Risks
    {low_stock_lines}
    ...
    """

# Strip each line since the joined lists don't carry the template's indentation, so dedent can't clean it up
report_text = "\n".join(line.strip() for line in report_text.split("\n")).strip()
```

This deserves attention because it's a genuinely subtle bug that was fixed.

The triple-quoted string is indented to match the surrounding code. But
`low_stock_lines` is a pre-joined multi-line string whose 2nd..Nth lines carry
**no** indentation. So the result is ragged:

```
    # Weekly Operations Report          ← 4 spaces (from the template)
    ## Inventory Risks                  ← 4 spaces
    - Steel Brackets (Hardware): ...    ← 4 spaces (first interpolated line)
- Packaging Film (Packaging): ...       ← 0 spaces (subsequent lines)
```

`textwrap.dedent()` cannot fix this — it strips only the *common* leading
whitespace, and the common prefix here is zero. Hence stripping **every**
line individually. The comment in the code says exactly this.

The consequence: Markdown is produced flush-left, which is what Markdown
requires (four leading spaces would render as a code block). The alternative —
building the report as a list of lines and `"\n".join()`ing at the end — would
avoid the problem entirely and is the cleaner design.

### Step 4 — Markdown → PDF

```python
doc = SimpleDocTemplate(str(pdf_path))
styles = getSampleStyleSheet()
elements = []

for line in report_text.split("\n"):
    line = line.strip()
    if not line:
        elements.append(Spacer(1, 10))
        continue
    if line.startswith("# "):
        elements.append(Paragraph(line[2:], styles["Heading1"]))
    elif line.startswith("## "):
        elements.append(Paragraph(line[3:], styles["Heading2"]))
    elif line.startswith("- "):
        elements.append(Paragraph("• " + line[2:], styles["Normal"]))
    else:
        elements.append(Paragraph(line, styles["Normal"]))
    elements.append(Spacer(1, 10))

doc.build(elements)
```

ReportLab's **Platypus** flowable model: build a list of layout objects, let
`doc.build()` paginate. You never position anything manually; flowables flow.

The "parser" handles exactly four cases: H1, H2, bullet, paragraph. Everything
else falls through to `Normal`. So `**bold**`, tables, links, and nested lists
appear as literal source text in the PDF. That's acceptable because the
template only ever emits those four constructs — but it's a coupling: add a
Markdown table to the template and the PDF silently renders the pipes.

**One real escaping hazard.** ReportLab's `Paragraph` accepts a small HTML-like
markup, so `<`, `>`, and `&` in data are interpreted, not escaped. A supplier
named `Smith & Co <Ltd>` could break the render or mangle output. Nothing
sanitises it. Low severity (supplier names are internal data), but it's a real
injection-shaped bug — flagged in appendix B.

### Step 5 — return

```python
return {"markdown_path": str(markdown_path), "pdf_path": str(pdf_path)}
```

`str`, not `Path`, because this dict is JSON-serialised into HTTP responses
and MCP tool results.

---

## 5. `report_service.build_sales_report()`

Same architecture over the sales domain, with one additional idea.

### Derived narrative

```python
top_customer = customers[0]["customer_name"] if customers else "N/A"
top_customer_spent = customers[0]["total_spent"] if customers else 0
top_customer_share = (top_customer_spent / revenue * 100) if revenue else 0
```

…feeding an executive summary that states a *finding*, not just numbers:

```
This week, revenue was concentrated: {top_customer} accounted for
{top_customer_share:.1f}% of total revenue.
```

This is concentration risk — a genuine business insight computed in four lines
of Python with no LLM involved. A good concrete example of the principle from
chapter 0: use arithmetic where arithmetic suffices.

Guards on both divisions (`if customers`, `if revenue`) handle an empty
database.

### Fixed 7-day window

```python
revenue = fetch_total_revenue(days=7)
customers = fetch_top_customers(limit=3, days=7)
```

Hard-coded. `build_sales_report()` takes no parameters, so "weekly" is baked
in — you cannot generate a monthly version without editing the function. A
`days: int = 7` parameter would be a trivial, obvious improvement.

Note `build_operations_report()` has **no** time window at all: delayed POs
and low stock are current-state questions, so there's nothing to window. The
asymmetry is correct, not an oversight.

---

## 6. How report generation communicates

```mermaid
graph TB
    subgraph Triggers
        T1[POST /generate-operations-report<br/>operator only]
        T2[MCP tool generate_operations_report<br/>blocked for demo]
        T3[Slack: generate weekly ops report]
        T4[cron: run_weekly_operations_report.py]
    end

    B[build_operations_report]
    F[fetchers x4]
    D[(PostgreSQL)]
    FS[reports/*.md + *.pdf]

    T1 --> B
    T2 --> B
    T3 --> B
    T4 --> B
    B --> F --> D
    B --> FS

    FS -->|GET /reports/filename| BR[browser blob iframe]
    FS -->|files_upload_v2| SL[Slack channel]
```

**Four triggers, one implementation.** Each enforces its own authorization:

| Trigger | Who may use it | Approval gate |
|---|---|---|
| REST endpoint | operator cookie or service key | none |
| MCP tool | operator-scoped agent only | none |
| Slack mention | any workspace member who can mention the bot | **yes** — reply `approve` |
| Cron | the server itself | none |

That table is worth sitting with. The Slack path is the *only* one with a
human gate, and the cron path — which publishes to the same channel — has
none. Chapter 10 examines whether that asymmetry is defensible.

### Delivery to the browser

The report PDF is served by `routers/reports.py`, which now requires
authentication. Because an `<iframe src>` cannot carry credentials
cross-origin, the frontend fetches the bytes and renders a blob:

```ts
// frontend/src/lib/api.ts
fetchReportPdfUrl: async (serverPath: string): Promise<string> => {
  const filename = serverPath.split("/").pop();
  const res = await fetch(`${API_BASE_URL}/reports/${filename}`, { credentials: "include" });
  if (!res.ok) await handleFailure("GET", path, res);
  return URL.createObjectURL(await res.blob());
}
```

and revokes the object URL on cleanup, or every generated report leaks a copy
of the PDF in browser memory (chapter 12).

---

## 7. Engineering decisions & trade-offs

### Markdown as the single source, PDF derived

**Why:** one template to maintain; the `.md` is diffable, greppable, and
readable in a terminal; the PDF is what executives actually open.

**Cost:** the line-prefix "parser" supports four constructs. Any richer
Markdown silently renders as literal text in the PDF.

**Alternative:** a real Markdown library plus `weasyprint`/`wkhtmltopdf`.
Gives full fidelity, costs a system dependency (a headless browser or Cairo
stack) — a meaningful burden on a single EC2 box. ReportLab is pure Python.
For a four-construct report, the current choice is right.

### Synchronous generation inside the request

`build_operations_report()` runs four queries and renders a PDF **while the
HTTP request is open**. It's also called from an `async def` route, so it
blocks the event loop for its duration (chapter 1).

**Why acceptable:** sub-second at this data volume, and rate-limited to 6/min.

**When it breaks:** at report sizes where rendering takes seconds, the whole
API stalls. The fix is a background task queue — return `202 Accepted` with a
job id, render in a worker, notify on completion. That's the right design at
scale and clear over-engineering today. Being able to name the threshold is
the point.

### Files on local disk

**Why:** simplest thing; Nginx and FastAPI are on the same box; the
`reports/` directory is gitignored.

**Costs:** doesn't survive instance replacement; won't work with two
instances (instance A can't serve a report instance B generated); grows
without bound — nothing prunes `reports/`.

**Fix when needed:** S3 with pre-signed URLs, which also removes the auth
problem for the `<iframe>`.

### `str` paths in the return value

Returning `{"markdown_path": "reports/weekly_..._.md"}` leaks a **server-side
relative path** into an HTTP response. Harmless here — the path is relative,
predictable, and the serving endpoint ignores the directory component — but it
is mild internal-structure disclosure. Returning just the filename, or an
opaque report id, would be tighter.

---

## 8. Security

**Path traversal — defended twice.** `routers/reports.py`:

```python
FILENAME_PATTERN = re.compile(r"^[\w\-]+\.(pdf|md)$")

if not FILENAME_PATTERN.match(filename):
    raise HTTPException(status_code=400, detail="Invalid report filename")

file_path = (REPORTS_DIR / filename).resolve()
if not file_path.is_relative_to(REPORTS_DIR) or not file_path.is_file():
    raise HTTPException(status_code=404, detail="Report not found")
```

The regex allows only word characters and hyphens plus a `.pdf`/`.md`
extension — no slashes, no dots in the stem, so `../` can't appear. Then,
belt-and-braces, the resolved path must still live inside `REPORTS_DIR`. Four
tests in `tests/test_reports_router.py` cover `..pdf`, a `.txt` extension, a
traversal segment, and a missing file.

**Authorization.** Report *generation* is operator-only. Report *viewing* is
open to any authenticated role, including `demo` — a deliberate choice so the
demo account can show a previously generated report without being able to
create one. `tests/test_reports_router.py::test_demo_role_can_still_view_an_existing_report`
pins it.

**Filename enumeration.** Names are second-resolution timestamps, so they're
guessable in principle. Authentication is the real control; the regex only
stops traversal.

**ReportLab markup injection.** Unescaped `<`, `>`, `&` from data reach
`Paragraph`. Low severity, real bug.

---

## 9. Testing

Report generation has **no dedicated tests** — the honest state of things.

What exists:
- `tests/test_reports_router.py` tests *serving* files (regex, traversal,
  404, role access) using temp files via `monkeypatch.setattr(reports_module, "REPORTS_DIR", tmp_path)`.
- `tests/test_auth.py` asserts the generation endpoints are correctly gated
  (401 unauthenticated, 403 for demo).

What's missing:
- No test that `build_operations_report()` produces a valid file pair.
- No test of the empty-state branches (`"- No low stock items"`).
- No test of the >10 truncation message.
- No test that the PDF is non-trivial or parseable.

A good first test is exercise 2 below. The reason these are missing is that
the builders write to the real `reports/` directory with a `datetime.now()`
filename, which makes them awkward to test without parameterising the output
directory — itself a sign the function does slightly too much.

---

## 10. Exercises

1. **Generate both formats and compare.**
   ```bash
   python -c "from app.services.operations_report_service import build_operations_report as b; print(b())"
   ```
   Open the `.md` and the `.pdf`. Confirm the PDF's headings and bullets match
   the Markdown, then find something in the Markdown the PDF renders
   differently.

2. **Write the missing test.** Add `tests/test_operations_report.py` that
   calls `build_operations_report()`, asserts both files exist, asserts the
   Markdown contains `"# Weekly Operations Report"` and
   `"## Inventory Risks"`, and asserts the PDF starts with the bytes `%PDF`.
   Clean up the files afterwards. Then refactor the builder to accept
   `reports_dir: Path = Path("reports")` so the test can use `tmp_path` — and
   note how much easier that makes it.

3. **Prove the truncation.** Insert 15 low-stock rows into `inventory` in your
   test database, generate the report, and confirm the "... and 5 more
   low-stock items" line appears. Then check whether the supplier section
   truncates — explain the inconsistency.

4. **Exercise the ReportLab hazard.** Rename a supplier to
   `Acme <b>Robotics</b> & Co` in the test DB and generate a report. What does
   the PDF show? Write the one-line fix using `xml.sax.saxutils.escape`.

5. **Trace a filename.** Generate a report through the dashboard with DevTools
   open. Follow the `pdf_path` from the JSON response through
   `fetchReportPdfUrl` to the `GET /reports/...` request, and explain why the
   leading `reports/` directory component is discarded client-side.

6. **Parameterise the window.** Add `days: int = 7` to
   `build_sales_report()` and thread it through the five fetch calls. Which
   callers need updating? (MCP tool, Slack handler, cron script.)

---

## 11. Interview questions

**Q: Why generate Markdown and PDF rather than just PDF?**

A: Markdown is the source of truth and the PDF is derived from it, so there's
one template and the two can't drift. Markdown is also diffable and readable
in a terminal, which matters for debugging what a report actually contained.
The cost is that my Markdown-to-PDF step is a four-case line-prefix parser —
H1, H2, bullet, paragraph — so any richer Markdown would render as literal
text. That's acceptable because the template only emits those four, but it's a
coupling I'd document rather than hide.

**Q: Report generation blocks the request. When does that become a problem?**

A: It runs four queries and renders a PDF synchronously, and because the route
is `async def`, it blocks the event loop for that duration. At current volume
that's sub-second and rate-limited to six a minute, so it's fine. It breaks
when the render reaches seconds — at that point every concurrent request
stalls, including the Slack webhook. The fix is to return `202 Accepted` with
a job id and render in a background worker, notifying on completion. I'd also
move the call off the event loop with `run_in_threadpool` as a cheap
intermediate step.

**Q: You store reports on local disk. What's wrong with that?**

A: Three things. It doesn't survive instance replacement, so reports vanish on
redeploy. It breaks horizontal scaling, because one instance can't serve a
file another generated. And nothing prunes the directory, so it grows without
bound. S3 with pre-signed URLs fixes all three and, as a bonus, removes the
authenticated-iframe problem entirely because the signed URL carries its own
authorization.

**Q: How do you stop someone requesting `/reports/../../etc/passwd`?**

A: Two independent checks. A regex that only permits word characters and
hyphens followed by `.pdf` or `.md`, which makes a path separator or `..`
unrepresentable. Then, after resolving the path, an assertion that it still
lies inside the reports directory — so even if the regex were loosened, a
traversal wouldn't escape. Both are tested. In practice the route also
requires authentication now, so it isn't reachable anonymously at all.

**Q: Why is the demo role allowed to view reports but not generate them?**

A: Generation is an operational action — it writes files, runs four queries,
and in the Slack flow publishes to a channel. Viewing an existing report is a
read. The demo account exists to show what the system does, and a previously
generated report demonstrates that without granting write capability. It's
enforced in two places: the endpoint uses `require_operator`, and the demo
agent's MCP connection doesn't list the report tools at all.

---

## 12. Checklist

- [ ] I can explain why the PDF is derived from the Markdown, and the cost
- [ ] I can explain the per-line `strip()` and why `dedent()` wouldn't work
- [ ] I can name all four triggers and which one has a human approval gate
- [ ] I can explain why the ops report has no time window but the sales report does
- [ ] I can describe both path-traversal defences in `routers/reports.py`
- [ ] I can explain why the frontend uses a blob URL instead of `<iframe src>`
- [ ] I can name three limitations of local-disk storage
- [ ] I know report generation has no direct tests, and what I'd write first

**Next:** [Chapter 5 — FastAPI Application Structure](05-fastapi-backend.md)
