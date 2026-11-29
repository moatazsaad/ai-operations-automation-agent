// "Generate Weekly Operations Report" button. Calls POST
// /generate-operations-report (unchanged backend logic), then shows the
// generated PDF inline.
//
// The PDF is fetched with credentials and rendered from an object URL
// rather than pointed at by <iframe src>: GET /reports/{filename} now
// requires a session, and an iframe can't carry credentials cross-origin.
"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Loader2, CheckCircle2, FileText, Lock } from "lucide-react";
import { useGenerateReport } from "@/hooks/use-metrics";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api";

export function GenerateReportButton() {
  const { isOperator } = useSession();
  const { mutate, data, isPending, isError, error } = useGenerateReport();

  const pdfPath = data?.pdf_path;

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

  if (!isOperator) {
    return (
      <p className="flex items-center gap-2 rounded-lg border bg-muted/40 px-4 py-3 text-sm text-muted-foreground">
        <Lock className="h-4 w-4 shrink-0" />
        Report generation is an operator action and is disabled for the read-only demo
        account. Previously generated reports remain viewable.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <Button onClick={() => mutate()} disabled={isPending}>
        {isPending ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" /> Generating...
          </>
        ) : (
          <>
            <FileText className="h-4 w-4" /> Generate Weekly Operations Report
          </>
        )}
      </Button>

      {isError && (
        <p className="text-sm text-destructive">Failed to generate report: {error.message}</p>
      )}

      {data && (
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-sm font-medium text-[#008300]">
            <CheckCircle2 className="h-4 w-4" />
            {data.message}
          </div>

          {isPdfError && (
            <p className="text-sm text-destructive">
              Could not load the PDF: {pdfError.message}
            </p>
          )}

          {/* Embeds the actual PDF right on the page - no extra click needed */}
          {pdfUrl ? (
            <iframe
              src={pdfUrl}
              title="Weekly Operations Report"
              className="h-[800px] w-full rounded-lg border"
            />
          ) : (
            !isPdfError && (
              <div className="flex h-[800px] w-full items-center justify-center rounded-lg border">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
