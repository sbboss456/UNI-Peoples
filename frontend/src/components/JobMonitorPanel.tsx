"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Pause,
  Play,
  RotateCcw,
  Square,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { JobLog, ResearchJob, SearchTask } from "@/lib/types";
import { JobStatusBadge } from "./StatusBadges";

interface JobMonitorPanelProps {
  jobId: string;
  onJobUpdated?: (job: ResearchJob) => void;
}

export function JobMonitorPanel({ jobId, onJobUpdated }: JobMonitorPanelProps) {
  const [job, setJob] = useState<ResearchJob | null>(null);
  const [tasks, setTasks] = useState<SearchTask[]>([]);
  const [logs, setLogs] = useState<JobLog[]>([]);
  const [tab, setTab] = useState<"logs" | "completed" | "failed" | "pending">("logs");
  const [busy, setBusy] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [j, t, l] = await Promise.all([
        api.getJob(jobId),
        api.getJobTasks(jobId),
        api.getJobLogs(jobId, 80),
      ]);
      setJob(j);
      setTasks(t);
      setLogs(l);
      onJobUpdated?.(j);
    } catch {
      // ignore transient polling error
    }
  }, [jobId, onJobUpdated]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.getJob(jobId), api.getJobTasks(jobId), api.getJobLogs(jobId, 80)])
      .then(([j, t, l]) => {
        if (cancelled) return;
        setJob(j);
        setTasks(t);
        setLogs(l);
        onJobUpdated?.(j);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [jobId, onJobUpdated]);

  useEffect(() => {
    if (!job || (job.status !== "running" && job.status !== "queued")) return;
    const timer = setInterval(loadData, 1600);
    return () => clearInterval(timer);
  }, [job, loadData]);

  if (!job) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-6 text-sm text-slate-500">
        Loading research execution monitor...
      </div>
    );
  }

  const pct =
    job.total_queries > 0
      ? Math.min(100, Math.round(((job.completed_queries + job.failed_queries) / job.total_queries) * 100))
      : 0;

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      await loadData();
    } finally {
      setBusy(false);
    }
  };

  const completedTasks = tasks.filter((t) => t.status === "completed" || t.status === "skipped");
  const failedTasks = tasks.filter((t) => t.status === "failed");
  const pendingTasks = tasks.filter((t) => t.status === "pending" || t.status === "running");

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-6 space-y-5">
      {/* Header + Controls */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2.5">
            <h3 className="text-base font-semibold">{job.project_name}</h3>
            <JobStatusBadge status={job.status} />
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Stage: <span className="font-semibold capitalize text-slate-800 dark:text-slate-200">{job.current_stage}</span>
            {" · "}
            {job.current_message}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(job.status === "running" || job.status === "queued") && (
            <button
              onClick={() => act(() => api.pauseJob(job.id))}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-950/40 text-xs font-medium"
            >
              <Pause className="h-3.5 w-3.5" />
              Pause
            </button>
          )}
          {(job.status === "paused" || job.status === "interrupted" || job.status === "failed") && (
            <button
              onClick={() => act(() => api.resumeJob(job.id))}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
            >
              <Play className="h-3.5 w-3.5" />
              Resume
            </button>
          )}
          {failedTasks.length > 0 && (
            <button
              onClick={() => act(() => api.retryFailed(job.id))}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Retry Failed ({failedTasks.length})
            </button>
          )}
          {(job.status === "running" || job.status === "queued" || job.status === "paused") && (
            <button
              onClick={() => act(() => api.cancelJob(job.id))}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-200 dark:border-rose-800 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-xs font-medium"
            >
              <Square className="h-3.5 w-3.5" />
              Cancel
            </button>
          )}
          <Link
            href={`/leads?job_id=${job.id}`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium"
          >
            <Users className="h-3.5 w-3.5" />
            View Leads ({job.leads_created_count})
          </Link>
        </div>
      </div>

      {/* Progress Bar & Counters */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-slate-600 dark:text-slate-400">
          <span>
            Queries: {job.completed_queries + job.failed_queries} / {job.total_queries} ({pct}%)
          </span>
          <span>
            Raw Results: <strong>{job.raw_results_count}</strong> · Verified:{" "}
            <strong>{job.verified_count}</strong> · Qualified Leads:{" "}
            <strong>{job.leads_created_count}</strong>
          </span>
        </div>
        <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-300 ${
              job.status === "failed" ? "bg-rose-500" : "bg-indigo-600"
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {job.error_summary && (
        <div className="rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 p-3.5 flex items-start gap-2.5 text-xs text-rose-800 dark:text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <div className="font-semibold">Search Provider Notice</div>
            <p>{job.error_summary}</p>
            <Link href="/integrations" className="underline font-medium inline-block">
              Open API Integrations to configure Search APIs →
            </Link>
          </div>
        </div>
      )}

      {/* Tabs: Logs / Completed / Failed / Pending */}
      <div>
        <div className="flex items-center gap-1 border-b border-slate-200 dark:border-slate-800 text-xs">
          {[
            { id: "logs", label: `Activity Log (${logs.length})` },
            { id: "completed", label: `Completed Searches (${completedTasks.length})` },
            { id: "failed", label: `Search Errors (${failedTasks.length})` },
            { id: "pending", label: `Pending Queue (${pendingTasks.length})` },
          ].map((item) => (
            <button
              key={item.id}
              onClick={() => setTab(item.id as typeof tab)}
              className={`px-3 py-2 font-medium border-b-2 transition-colors ${
                tab === item.id
                  ? "border-indigo-600 text-indigo-600 dark:text-indigo-400"
                  : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="mt-3 max-h-64 overflow-y-auto space-y-1.5 text-xs">
          {tab === "logs" &&
            (logs.length === 0 ? (
              <div className="text-slate-500 py-4 text-center">No log events yet.</div>
            ) : (
              logs.map((log) => (
                <div
                  key={log.id}
                  className="flex items-start gap-2 px-2.5 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-900/50"
                >
                  <span
                    className={`uppercase text-[10px] font-bold px-1.5 py-0.5 rounded shrink-0 ${
                      log.level === "error"
                        ? "bg-rose-100 text-rose-700 dark:bg-rose-900/50 dark:text-rose-300"
                        : log.level === "warning"
                        ? "bg-amber-100 text-amber-700 dark:bg-amber-900/50 dark:text-amber-300"
                        : "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                    }`}
                  >
                    {log.stage}
                  </span>
                  <span className="text-slate-700 dark:text-slate-300 flex-1">{log.message}</span>
                  <span className="text-[10px] text-slate-400 font-mono shrink-0">
                    {log.created_at.slice(11, 19)}
                  </span>
                </div>
              ))
            ))}

          {(tab === "completed" || tab === "failed" || tab === "pending") && (
            <>
              {(tab === "completed" ? completedTasks : tab === "failed" ? failedTasks : pendingTasks).length ===
              0 ? (
                <div className="text-slate-500 py-4 text-center">No queries in this bucket.</div>
              ) : (
                (tab === "completed" ? completedTasks : tab === "failed" ? failedTasks : pendingTasks).map((t) => (
                  <div
                    key={t.id}
                    className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/40 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-800 dark:text-slate-200">
                        {t.university_name} · {t.platform} ({t.provider_name})
                      </span>
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium">
                        {t.status === "completed" && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />}
                        {t.result_count} result(s)
                      </span>
                    </div>
                    <div className="font-mono text-[11px] text-slate-500 dark:text-slate-400 break-all">
                      {t.query_text}
                    </div>
                    {t.error_message && (
                      <div className="text-rose-600 dark:text-rose-400 text-[11px]">{t.error_message}</div>
                    )}
                  </div>
                ))
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
