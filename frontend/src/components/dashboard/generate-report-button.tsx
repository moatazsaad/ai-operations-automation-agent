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
import { CircleCheck, Download, ExternalLink, FileText, Loader2, Lock, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/kit";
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
    refetch: refetchPdf,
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
      <div className="grid grid-cols-1 gap-6 @4xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        {/* What the report contains, drawn as its own cover page. */}
        <div className="panel relative overflow-hidden p-6 sm:p-8">
          <div aria-hidden="true" className="grid-lattice pointer-events-none absolute inset-0 opacity-70" />
          <div className="relative">
            <p className="eyebrow text-muted-foreground">PDF + Markdown · weekly</p>
            <h2 className="mt-3 text-xl font-semibold tracking-[-0.02em]">Weekly operations report</h2>
            <ol className="mt-6 space-y-0 border-t border-hairline">
              {REPORT_SECTIONS.map((section, i) => (
                <li key={section} className="flex items-baseline gap-4 border-b border-hairline py-2.5 text-sm">
                  <span className="figure text-xs text-muted-foreground">{String(i + 1).padStart(2, "0")}</span>
                  {section}
                </li>
              ))}
            </ol>
            <p className="mt-5 text-[0.8125rem] leading-relaxed text-muted-foreground text-pretty">
              Built by code from the same service functions as this dashboard - no model writes the figures. A weekly
              job also posts it to Slack.
            </p>
          </div>
        </div>

        <div className="panel flex flex-col justify-center p-6 sm:p-8">
          {!canGenerateReports ? (
            <div className="flex items-start gap-3 text-sm text-muted-foreground">
              <Lock aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <p>
                Report generation is an operator action, so it&apos;s disabled for this read-only account. The agent can
                answer from the same figures.
              </p>
            </div>
          ) : data && !isPending ? (
            <div role="status">
              <span className="flex size-10 items-center justify-center rounded-full bg-positive/14 text-positive-ink">
                <CircleCheck className="size-5" aria-hidden="true" />
              </span>
              <p className="mt-4 text-base font-semibold">{data.message}</p>
              {fileName && <p className="figure mt-1 text-xs break-all text-muted-foreground">{fileName}</p>}
              <div className="mt-5 flex flex-wrap gap-2">
                {pdfUrl && (
                  <>
                    <Button nativeButton={false} render={<a href={pdfUrl} download={fileName} />}>
                      <Download /> Download PDF
                    </Button>
                    <Button variant="outline" nativeButton={false} render={<a href={pdfUrl} target="_blank" rel="noopener noreferrer" />}>
                      <ExternalLink /> Open in a new tab
                    </Button>
                  </>
                )}
                <Button variant="ghost" onClick={() => mutate()}>
                  <RotateCw /> Generate again
                </Button>
              </div>
            </div>
          ) : (
            <div>
              <span className="flex size-10 items-center justify-center rounded-xl border border-hairline bg-sunken">
                <FileText className="size-5" aria-hidden="true" />
              </span>
              <p className="mt-4 text-base font-semibold">Generate this week&apos;s report</p>
              <p className="mt-1 text-[0.8125rem] text-muted-foreground">
                Writes a new PDF and Markdown file on the server from the current figures.
              </p>
              <Button onClick={() => mutate()} disabled={isPending} size="lg" className="mt-5 w-full sm:w-auto">
                {isPending ? <Loader2 className="animate-spin" /> : <FileText />}
                {isPending ? "Generating report…" : "Generate report"}
              </Button>
              {isPending && (
                <p className="mt-3 text-xs text-muted-foreground" role="status">
                  Querying the figures and rendering the PDF. This takes a few seconds.
                </p>
              )}
            </div>
          )}
        </div>
      </div>

      {isError && (
        <Notice
          tone="error"
          title="The report wasn't generated"
          action={
            <Button variant="outline" size="sm" onClick={() => mutate()}>
              <RotateCw /> Retry
            </Button>
          }
        >
          {error.message}
        </Notice>
      )}

      {data && (
        <motion.section
          aria-label="Report preview"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
          className="panel overflow-hidden"
        >
          <div className="flex items-center gap-2 border-b border-hairline px-4 py-2.5 text-xs text-muted-foreground">
            <FileText aria-hidden="true" className="size-3.5" />
            <span className="figure truncate">{fileName}</span>
          </div>
          {isPdfError ? (
            <div className="p-4">
              <Notice
                tone="error"
                title="Couldn't load the PDF"
                action={
                  <Button variant="outline" size="sm" onClick={() => refetchPdf()}>
                    <RotateCw /> Retry
                  </Button>
                }
              >
                {pdfError.message}
              </Notice>
            </div>
          ) : pdfUrl ? (
            /* Embeds the actual PDF right on the page - no extra click needed */
            <iframe src={pdfUrl} title="Weekly operations report" className="h-[78vh] max-h-[880px] w-full bg-muted" />
          ) : (
            <div className="flex h-[50vh] w-full items-center justify-center" role="status" aria-label="Loading the PDF">
              <Loader2 className="size-5 animate-spin text-muted-foreground" />
            </div>
          )}
        </motion.section>
      )}
    </div>
  );
}
