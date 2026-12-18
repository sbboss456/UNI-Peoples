"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { History, PlusCircle, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { ResearchJob } from "@/lib/types";
import { JobStatusBadge } from "@/components/StatusBadges";
import { JobMonitorPanel } from "@/components/JobMonitorPanel";

function HistoryContent() {
  const searchParams = useSearchParams();
  const initialJobId = searchParams.get("job_id") || "";

  const [jobs, setJobs] = useState<ResearchJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobId);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    api
      .listJobs()
      .then((data) => {
        if (cancelled) return;
        setJobs(data);
        if (!initialJobId && data.length > 0) {
          setSelectedJobId(data[0].id);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [initialJobId]);

  const handleDeleteProject = async (e: React.MouseEvent, job: ResearchJob) => {
    e.stopPropagation();
    if (!window.confirm(`Delete research project "${job.project_name}" and all its associated leads?`)) return;
    await api.deleteJob(job.id);
    const next = jobs.filter((j) => j.id !== job.id);
    setJobs(next);
    if (selectedJobId === job.id) {
      setSelectedJobId(next[0]?.id || "");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight">Research History &amp; Execution Monitor</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Reopen past research projects, monitor running queries, pause/resume, retry failed searches, or delete entire projects.
          </p>
        </div>
        <Link
          href="/research/new"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
        >
          <PlusCircle className="h-3.5 w-3.5" />
          New Research Project
        </Link>
      </div>

      {loading ? (
        <div className="p-8 text-center text-sm text-slate-500">Loading research projects...</div>
      ) : jobs.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-10 text-center space-y-2">
          <History className="h-8 w-8 text-slate-400 mx-auto" />
          <div className="text-sm font-semibold">No research projects found</div>
          <p className="text-xs text-slate-500">Start a new research project to see live progress and history here.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Project List */}
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] divide-y divide-slate-200 dark:divide-slate-800 h-fit">
            {jobs.map((job) => {
              const active = selectedJobId === job.id;
              return (
                <div
                  key={job.id}
                  onClick={() => setSelectedJobId(job.id)}
                  className={`p-4 cursor-pointer transition-colors space-y-1.5 ${
                    active ? "bg-indigo-50/70 dark:bg-indigo-950/30" : "hover:bg-slate-50 dark:hover:bg-slate-800/40"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-semibold text-sm leading-snug">{job.project_name}</div>
                    <JobStatusBadge status={job.status} />
                  </div>
                  <div className="text-xs text-slate-500 flex items-center justify-between">
                    <span>
                      {job.leads_created_count} leads · {job.completed_queries}/{job.total_queries} queries
                    </span>
                    <button
                      onClick={(e) => handleDeleteProject(e, job)}
                      className="p-1 text-slate-400 hover:text-rose-600 rounded"
                      aria-label={`Delete project ${job.project_name}`}
                      title="Delete project & all leads"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="text-[11px] text-slate-400 font-mono">{job.created_at.slice(0, 16).replace("T", " ")}</div>
                </div>
              );
            })}
          </div>

          {/* Monitor Detail */}
          <div className="lg:col-span-2">
            {selectedJobId && (
              <JobMonitorPanel
                key={selectedJobId}
                jobId={selectedJobId}
                onJobUpdated={(updated) =>
                  setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)))
                }
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ResearchHistoryPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-500">Loading history...</div>}>
      <HistoryContent />
    </Suspense>
  );
}
