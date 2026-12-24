// Renders any array of flat objects as a searchable, sortable table,
// deriving columns from the keys of the first row - so each tab just passes
// its array, no per-tab column list to keep in sync by hand. Search, sort
// and CSV export work on the rows already fetched; nothing is re-queried.
"use client";

import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Download, SearchX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, SearchField } from "@/components/ui/kit";
import { cleanColumnName } from "@/lib/clean-column-name";
import { formatMoney } from "@/lib/format";

type Row = Record<string, unknown>;
type SortState = { column: string; direction: "asc" | "desc" } | null;

// null is a value missing from the source data (appendix B 4.13): say so
// instead of printing "null". Lists (data_quality_issues) join into one cell.
function formatCell(column: string, value: unknown): string {
  if (value === null || value === undefined) return "missing";
  if (Array.isArray(value)) return value.length ? value.join(" ") : "-";
  if (typeof value === "number") {
    if (/spend|value/.test(column)) return formatMoney(value);
    if (/rate/.test(column)) return `${value.toFixed(2)}%`;
    if (/_id$/.test(column)) return String(value);
    return value.toLocaleString("en-US");
  }
  // Status codes read as words on screen ("automatically_detected_delay" ->
  // "Automatically detected delay"); the CSV export keeps the raw value.
  if (column === "status" && typeof value === "string") {
    const words = value.replace(/_/g, " ");
    return words.charAt(0).toUpperCase() + words.slice(1);
  }
  return String(value);
}

function compare(a: unknown, b: unknown): number {
  // Missing values always sort last, whichever the direction.
  if (a === null || a === undefined) return 1;
  if (b === null || b === undefined) return -1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true });
}

function toCsv(columns: string[], rows: Row[]): string {
  const escape = (v: unknown) => {
    const s = v === null || v === undefined ? "" : Array.isArray(v) ? v.join(" ") : String(v);
    // Quote everything that could break a cell, and defuse leading formula
    // characters so a spreadsheet never evaluates a cell as a formula.
    const safe = /^[=+\-@]/.test(s) ? `'${s}` : s;
    return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  };
  return [columns.join(","), ...rows.map((r) => columns.map((c) => escape(r[c])).join(","))].join("\n");
}

export function DataTable<T extends object>({
  rows,
  emptyMessage,
  exportName,
}: {
  rows: T[];
  emptyMessage: string;
  exportName: string;
}) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortState>(null);

  // Cast to a plain string-keyed record just for reading field values below -
  // the object shape itself is still whatever T is, this only affects how we
  // index into it since T has no index signature of its own.
  const records = rows as Row[];
  const columns = records.length ? Object.keys(records[0]) : [];

  const numeric = useMemo(
    () => Object.fromEntries(columns.map((c) => [c, records.some((r) => typeof r[c] === "number")])),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [records]
  );

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? records.filter((r) => columns.some((c) => formatCell(c, r[c]).toLowerCase().includes(q)))
      : records;
    if (!sort) return filtered;
    const sorted = [...filtered].sort((a, b) => compare(a[sort.column], b[sort.column]));
    if (sort.direction === "desc") {
      // Reverse only the present values so "missing" stays at the bottom.
      const present = sorted.filter((r) => r[sort.column] !== null && r[sort.column] !== undefined).reverse();
      const missing = sorted.filter((r) => r[sort.column] === null || r[sort.column] === undefined);
      return [...present, ...missing];
    }
    return sorted;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [records, query, sort]);

  if (records.length === 0) {
    return (
      <div className="panel">
        <EmptyState title={emptyMessage} />
      </div>
    );
  }

  function toggleSort(column: string) {
    setSort((s) =>
      !s || s.column !== column
        ? { column, direction: numeric[column] ? "desc" : "asc" }
        : s.direction === (numeric[column] ? "desc" : "asc")
          ? { column, direction: numeric[column] ? "asc" : "desc" }
          : null
    );
  }

  function exportCsv() {
    const blob = new Blob([toCsv(columns, visible)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${exportName}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <SearchField value={query} onChange={setQuery} label="Search this table" placeholder="Search rows" className="w-full sm:w-72" />
        <p className="tabular text-xs text-muted-foreground" aria-live="polite">
          {visible.length === records.length ? `${records.length} rows` : `${visible.length} of ${records.length} rows`}
        </p>
        <Button variant="outline" size="sm" className="ml-auto" onClick={exportCsv} disabled={visible.length === 0}>
          <Download /> Export CSV
        </Button>
      </div>

      <div className="panel scrollbar-thin max-h-[600px] overflow-auto">
        <table className="w-full text-[0.8125rem]">
          <thead className="sticky top-0 z-10 bg-sunken/95 backdrop-blur">
            <tr className="border-b border-hairline">
              {columns.map((col) => {
                const active = sort?.column === col;
                const Icon = !active ? ArrowUpDown : sort.direction === "asc" ? ArrowUp : ArrowDown;
                return (
                  <th
                    key={col}
                    scope="col"
                    aria-sort={active ? (sort.direction === "asc" ? "ascending" : "descending") : "none"}
                    className={`p-0 text-left font-medium whitespace-nowrap text-muted-foreground ${numeric[col] ? "text-right" : ""}`}
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(col)}
                      className={`group inline-flex w-full items-center gap-1 px-3.5 py-2.5 text-xs transition-colors hover:text-foreground focus-visible:-outline-offset-2 ${
                        numeric[col] ? "justify-end" : ""
                      } ${active ? "text-foreground" : ""}`}
                    >
                      {cleanColumnName(col)}
                      <Icon aria-hidden="true" className={`size-3 ${active ? "opacity-100" : "opacity-0 group-hover:opacity-60 group-focus-visible:opacity-60"}`} />
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {visible.length === 0 ? (
              <tr>
                <td colSpan={columns.length}>
                  <EmptyState
                    icon={SearchX}
                    title={`No rows match \u201c${query}\u201d`}
                    action={
                      <Button variant="outline" size="sm" onClick={() => setQuery("")}>
                        Clear search
                      </Button>
                    }
                  />
                </td>
              </tr>
            ) : (
              visible.map((row, i) => (
                <tr key={i} className="transition-colors hover:bg-sunken/70">
                  {columns.map((col) => {
                    const missing = row[col] === null || row[col] === undefined;
                    return (
                      <td
                        key={col}
                        className={`px-3.5 py-2 ${numeric[col] ? "tabular text-right whitespace-nowrap" : ""} ${
                          /_id$/.test(col) ? "figure text-muted-foreground" : ""
                        } ${missing ? "text-sev-medium-ink italic" : ""}`}
                      >
                        {formatCell(col, row[col])}
                      </td>
                    );
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
