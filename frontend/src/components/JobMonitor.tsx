import { Loader2, XCircle, RotateCcw } from "lucide-react";
import { useAppContext } from "@/hooks/useAppContext";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import { Button, Progress } from "@/components/ui/primitives";
import { humanizeStatus } from "@/utils/format";

export function JobMonitor() {
  const { activeJobs, refreshJobs } = useAppContext();
  const { notify } = useToast();

  const visible = activeJobs.filter(
    (j) =>
      j.job_status === "RUNNING" ||
      j.job_status === "QUEUED" ||
      (j.job_status === "FAILED" && j.error_message),
  );
  if (visible.length === 0) return null;

  const job = visible[0];
  const isActive = job.job_status === "RUNNING" || job.job_status === "QUEUED";

  const handleCancel = async () => {
    try {
      await api.cancelJob(job.id);
      notify("info", "Cancellation requested", `Job #${job.id} will stop safely.`);
      refreshJobs();
    } catch (err) {
      notify("error", "Cancel failed", err instanceof Error ? err.message : "Could not cancel job.");
    }
  };

  const handleRetry = async () => {
    try {
      await api.retryJob(job.id);
      notify("info", "Job requeued", `Retrying ${humanizeStatus(job.job_type)}.`);
      refreshJobs();
    } catch (err) {
      notify("error", "Retry failed", err instanceof Error ? err.message : "Could not retry job.");
    }
  };

  return (
    <div className="border-b bg-card px-6 py-2.5 flex items-center gap-4">
      <div className="flex items-center gap-2 min-w-0 flex-1">
        {isActive ? (
          <Loader2 className="h-4 w-4 text-primary animate-spin shrink-0" />
        ) : (
          <XCircle className="h-4 w-4 text-red-500 shrink-0" />
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-medium truncate">
              {humanizeStatus(job.job_type)} — {humanizeStatus(job.job_status)}
              {job.total_items > 0 ? ` (${job.processed_items}/${job.total_items})` : ""}
            </span>
            <span className="text-muted-foreground tabular-nums">{job.progress}%</span>
          </div>
          {isActive ? (
            <Progress value={job.progress} className="mt-1 h-1.5" />
          ) : (
            <p className="text-[11px] text-red-600 dark:text-red-400 truncate mt-0.5">{job.error_message}</p>
          )}
        </div>
      </div>
      {isActive ? (
        <Button size="sm" variant="outline" onClick={handleCancel}>
          Cancel
        </Button>
      ) : (
        <Button size="sm" variant="outline" onClick={handleRetry}>
          <RotateCcw className="h-3.5 w-3.5" /> Retry
        </Button>
      )}
    </div>
  );
}
