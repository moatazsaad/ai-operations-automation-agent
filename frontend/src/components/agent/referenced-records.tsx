// "Referenced records": the suppliers, items and purchase orders an agent
// answer mentions, matched against the data this dashboard has already
// loaded. It is plain string matching on the answer text - nothing is
// inferred, and a name that isn't in the data isn't shown - so each chip is
// a real record you can open, the way a search answer lists its sources.
"use client";

import { useMemo } from "react";
import { Boxes, Building2, ReceiptText } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useDashboardMetrics } from "@/hooks/use-metrics";
import { useRiskRegister } from "@/hooks/use-risk-review";
import { useView } from "@/hooks/use-view";
import { AGENT_DOCK_QUERY, useMediaQuery } from "@/hooks/use-media-query";
import { SEVERITY_DOT } from "@/components/risk/risk-badges";
import { useAgent } from "./agent-context";
import { cn } from "@/lib/utils";
import type { Risk } from "@/lib/types";

type Kind = "supplier" | "item" | "po";

interface Reference {
  kind: Kind;
  label: string;
  at: number;
  risk?: { risk: Risk; rank: number };
}

const KIND: Record<Kind, { icon: LucideIcon; noun: string }> = {
  supplier: { icon: Building2, noun: "Supplier" },
  item: { icon: Boxes, noun: "Item" },
  po: { icon: ReceiptText, noun: "Purchase order" },
};

const MAX_SHOWN = 8;

function escapeRegExp(text: string) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function ReferencedRecords({ text }: { text: string }) {
  const metrics = useDashboardMetrics();
  const register = useRiskRegister();
  const { navigate } = useView();
  const { closeAgent } = useAgent();
  const docked = useMediaQuery(AGENT_DOCK_QUERY);

  const references = useMemo(() => {
    const risks = register.data ?? [];
    const ranked = risks.map((risk, i) => ({ risk, rank: i + 1 }));
    const found: Reference[] = [];

    const suppliers = new Set([
      ...metrics.supplierPerformance.map((s) => s.supplier_name),
      ...metrics.spendBySupplier.map((s) => s.supplier_name),
    ]);
    const items = new Set([
      ...metrics.lowStockItems.map((i) => i.item_name),
      ...metrics.reorderRecommendations.map((i) => i.item_name),
      ...risks.flatMap((r) => (r.item_name ? [r.item_name] : [])),
    ]);

    // Longer names first, so "Pump Motors" is matched before "Pump".
    const byLength = (a: string, b: string) => b.length - a.length;
    const claimed: [number, number][] = [];
    const overlaps = (start: number, end: number) => claimed.some(([s, e]) => start < e && end > s);

    function scan(names: Set<string>, kind: Kind, findRisk: (name: string) => Reference["risk"]) {
      for (const name of [...names].sort(byLength)) {
        if (name.length < 3) continue;
        const match = new RegExp(`(^|[^\\p{L}\\p{N}])${escapeRegExp(name)}(?=$|[^\\p{L}\\p{N}])`, "iu").exec(text);
        if (!match) continue;
        const start = match.index + match[1].length;
        if (overlaps(start, start + name.length)) continue;
        claimed.push([start, start + name.length]);
        found.push({ kind, label: name, at: start, risk: findRisk(name) });
      }
    }

    scan(suppliers, "supplier", (name) => ranked.find(({ risk }) => risk.supplier_names.includes(name)));
    scan(items, "item", (name) => ranked.find(({ risk }) => risk.item_name === name));

    const seenPo = new Set<number>();
    for (const match of text.matchAll(/\bPO\s*#?\s*(\d{1,7})\b/gi)) {
      const id = Number(match[1]);
      if (seenPo.has(id)) continue;
      seenPo.add(id);
      const risk = ranked.find(({ risk }) => risk.purchase_order_ids.includes(id));
      const known = risk || metrics.delayedPurchaseOrders.some((po) => po.purchase_order_id === id);
      if (known) found.push({ kind: "po", label: `PO #${id}`, at: match.index ?? 0, risk });
    }

    return found.sort((a, b) => a.at - b.at);
  }, [text, register.data, metrics.supplierPerformance, metrics.spendBySupplier, metrics.lowStockItems, metrics.reorderRecommendations, metrics.delayedPurchaseOrders]);

  if (references.length === 0) return null;
  const shown = references.slice(0, MAX_SHOWN);

  function open(ref: Reference) {
    if (ref.risk) navigate("risks", { riskTab: "register", riskKey: ref.risk.risk.risk_key });
    else navigate(ref.kind === "supplier" ? "analytics" : "data");
    if (!docked) closeAgent();
  }

  return (
    <section aria-label="Referenced records" className="mt-4 border-t border-hairline pt-3">
      <p className="mb-2 text-[0.6875rem] font-medium text-muted-foreground">
        Referenced records <span className="font-normal">· matched against the loaded data</span>
      </p>
      <ul className="flex flex-wrap gap-1.5">
        {shown.map((ref) => {
          const { icon: Icon, noun } = KIND[ref.kind];
          const target = ref.risk
            ? `Open risk #${ref.risk.rank}: ${ref.risk.risk.title}`
            : `Open ${ref.kind === "supplier" ? "Analytics" : "Data"}`;
          return (
            <li key={`${ref.kind}-${ref.label}`}>
              <button
                type="button"
                onClick={() => open(ref)}
                title={target}
                aria-label={`${noun} ${ref.label}. ${target}`}
                className="group flex h-7 max-w-[15rem] items-center gap-1.5 rounded-md border border-hairline bg-surface px-2 text-xs transition-colors hover:border-agent/40 hover:bg-agent/[0.05]"
              >
                <Icon aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground group-hover:text-agent-ink" />
                <span className="truncate">{ref.label}</span>
                {ref.risk && (
                  <span className="flex shrink-0 items-center gap-1 text-muted-foreground">
                    <span className={cn("size-1.5 rounded-full", SEVERITY_DOT[ref.risk.risk.severity])} aria-hidden="true" />
                    <span className="figure text-[0.6875rem]">#{ref.risk.rank}</span>
                  </span>
                )}
              </button>
            </li>
          );
        })}
        {references.length > MAX_SHOWN && (
          <li className="flex h-7 items-center px-1 text-xs text-muted-foreground">+{references.length - MAX_SHOWN} more</li>
        )}
      </ul>
    </section>
  );
}
