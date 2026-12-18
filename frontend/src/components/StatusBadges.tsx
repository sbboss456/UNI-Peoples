import React from "react";

export function VerificationBadge({ status }: { status: string }) {
  const styles =
    status === "Verified"
      ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800/70"
      : status === "Partially Verified"
      ? "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/70"
      : "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800/70";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${styles}`}>
      {status}
    </span>
  );
}

export function StudentStatusBadge({ status }: { status: string }) {
  const styles =
    status === "Official Ambassador"
      ? "bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/60 dark:text-indigo-300 dark:border-indigo-800"
      : status === "Current Student"
      ? "bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800"
      : status === "Recent Alumni"
      ? "bg-teal-50 text-teal-700 border-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:border-teal-800"
      : status === "Community Poster"
      ? "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700"
      : "bg-zinc-100 text-zinc-600 border-zinc-200 dark:bg-zinc-800 dark:text-zinc-400 dark:border-zinc-700";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium border whitespace-nowrap ${styles}`}>
      {status}
    </span>
  );
}

export function MatchScoreBadge({ score }: { score: number }) {
  const styles =
    score >= 9
      ? "bg-emerald-600 text-white"
      : score >= 7
      ? "bg-blue-600 text-white"
      : score >= 5
      ? "bg-amber-500 text-white"
      : "bg-slate-400 text-white dark:bg-slate-600";
  return (
    <span className={`inline-flex items-center justify-center min-w-[2.5rem] px-2 py-0.5 rounded-md text-xs font-semibold ${styles}`}>
      {score}/10
    </span>
  );
}

export function OutreachStatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    "Not Contacted": "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
    Reviewed: "bg-sky-100 text-sky-800 dark:bg-sky-900/50 dark:text-sky-300",
    "Ready to Contact": "bg-indigo-100 text-indigo-800 dark:bg-indigo-900/50 dark:text-indigo-300",
    Contacted: "bg-violet-100 text-violet-800 dark:bg-violet-900/50 dark:text-violet-300",
    Replied: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300",
    "No Response": "bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-300",
    "Not Interested": "bg-rose-100 text-rose-800 dark:bg-rose-900/50 dark:text-rose-300",
    Archived: "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium whitespace-nowrap ${map[status] || map["Not Contacted"]}`}>
      {status}
    </span>
  );
}

export function JobStatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    queued: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
    running: "bg-blue-100 text-blue-800 dark:bg-blue-900/50 dark:text-blue-300",
    paused: "bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-300",
    completed: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300",
    failed: "bg-rose-100 text-rose-800 dark:bg-rose-900/50 dark:text-rose-300",
    cancelled: "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
    interrupted: "bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-300",
  };
  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${map[status] || map.queued}`}>
      {status === "running" && <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-pulse" />}
      {status}
    </span>
  );
}
