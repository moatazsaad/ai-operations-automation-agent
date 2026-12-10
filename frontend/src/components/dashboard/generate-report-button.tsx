// Executive report generation. Calls POST /generate-operations-report
// (unchanged backend logic), then shows the generated PDF inline.
//
// The PDF is fetched with credentials and rendered from an object URL
// rather than pointed at by <iframe src>: GET /reports/{filename} now
// requires a session, and an iframe can't carry credentials cross-origin.
"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Download, ExternalLink, FileText, Loader2, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useGenerateReport } from "@/hooks/use-metrics";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";

// The sections build_operations_report() writes, in order
// (app/services/operations_report_service.py).
const REPORT_SECTIONS = [
  "Executive summary",
  "Inventory risks",
  "Delayed purchase orders",
  "Supplier performance",
  "Procurement spend by supplier",
];

export function GenerateReportButton() {
  const { canGenerateReports } = useSession();
  const { mutate, data, isPending, isError, error } = useGenerateReport();

  const pdfPath = data?.pdf_path;
  const fileName = pdfPath?.split("/").pop();

  // The PDF is just another async resource, so it's fetched the same way
  // as everything else rather than hand-rolled in an effect.
  const {
    data: pdfUrl,
    isError: isPdfError,
    error: pdfError,
  } = useQuery({
    queryKey: ["report-pdf", pdfPath],
    queryFn: () => api.fetchReportPdfUrl(pdfPath as string),
    enabled: Boolean(pdfPath),
    // The blob is already in memory; re-fetching it would only leak another.
    staleTime: Infinity,
    retry: false,
  });

  // Release the object URL when it's replaced or the component unmounts,
  // otherwise every generated report leaves a copy of the PDF in memory.
  useEffect(() => {
    if (!pdfUrl) return;
    return () => URL.revokeObjectURL(pdfUrl);
  }, [pdfUrl]);

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 overflow-hidden rounded-2xl border border-hairline bg-hairline gap-px md:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <div className="bg-surface p-6">
          <p className="eyebrow text-muted-foreground">Weekly operations report · PDF + Markdown</p>
          <ol className="mt-4 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {REPORT_SECTIONS.map((section, i) => (
              <li key={section} className="flex items-baseline gap-3 text-sm">
                <span className="figure text-xs text-muted-foreground">{String(i + 1).padStart(2, "0")}</span>
                {section}
              </li>
            ))}
          </ol>
          <p className="mt-5 text-xs leading-relaxed text-muted-foreground">
            Built by code from the same service functions as this page - no model writes the figures. A weekly job
            also posts it to Slack.
          </p>
        </div>

        <div className="flex flex-col justify-center bg-surface p-6">
          {canGenerateReports ? (
            <>
              <Button onClick={() => mutate()} disabled={isPending} size="lg" className="h-10 w-full">
                {isPending ? <Loader2 className="animate-spin" /> : <FileText />}
                {isPending ? "Generating report..." : "Generate Weekly Operations Report"}
              </Button>
              <p className="mt-3 text-center text-xs text-muted-foreground">
                Writes a new report file on the server each time.
              </p>
            </>
          ) : (
            <p className="flex items-start gap-3 text-sm text-muted-foreground">
              <Lock className="mt-0.5 size-4 shrink-0" />
              <span>
                Report generation is an operator action, so it is disabled for the read-only demo account. Ask the
                agent above for the same figures.
              </span>
            </p>
          )}
        </div>
      </div>

      {isError && (
        <p className="rounded-xl border border-destructive/30 bg-destructive/8 px-4 py-3 text-sm text-destructive">
          Failed to generate report: {error.message}
        </p>
      )}

      {data && (
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="overflow-hidden rounded-2xl border border-hairline bg-surface"
        >
          <div className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3">
            <span className="flex size-7 items-center justify-center rounded-full bg-positive/15 text-positive">
              <FileText className="size-3.5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium">{data.message}</p>
              {fileName && <p className="figure truncate text-xs text-muted-foreground">{fileName}</p>}
            </div>
            {pdfUrl && (
              <div className="flex gap-2">
                <Button variant="outline" size="sm" render={<a href={pdfUrl} target="_blank" rel="noopener noreferrer" />}>
                  <ExternalLink /> Open
                </Button>
                <Button variant="outline" size="sm" render={<a href={pdfUrl} download={fileName} />}>
                  <Download /> Download
                </Button>
              </div>
            )}
          </div>

          {isPdfError && (
            <p className="px-4 py-3 text-sm text-destructive">Could not load the PDF: {pdfError.message}</p>
          )}

          {/* Embeds the actual PDF right on the page - no extra click needed */}
          {pdfUrl ? (
            <iframe src={pdfUrl} title="Weekly Operations Report" className="h-[78vh] max-h-[860px] w-full bg-muted" />
          ) : (
            !isPdfError && (
              <div className="flex h-[60vh] w-full items-center justify-center">
                <Loader2 className="size-5 animate-spin text-muted-foreground" />
              </div>
            )
          )}
        </motion.div>
      )}
    </div>
  );
}
