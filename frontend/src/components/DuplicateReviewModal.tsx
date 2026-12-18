"use client";

import React, { useState } from "react";
import { GitMerge, X } from "lucide-react";
import { api } from "@/lib/api";
import { Lead } from "@/lib/types";
import { MatchScoreBadge, VerificationBadge } from "./StatusBadges";

interface DuplicateReviewModalProps {
  lead: Lead | null;
  candidateTarget: Lead | null;
  onClose: () => void;
  onResolved: () => void;
}

export function DuplicateReviewModal({
  lead,
  candidateTarget,
  onClose,
  onResolved,
}: DuplicateReviewModalProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!lead) return null;

  const handleMerge = async () => {
    if (!candidateTarget) return;
    setBusy(true);
    setError("");
    try {
      await api.mergeDuplicate(lead.id, candidateTarget.id);
      onResolved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to merge leads.");
    } finally {
      setBusy(false);
    }
  };

  const handleDismiss = async () => {
    setBusy(true);
    setError("");
    try {
      await api.dismissDuplicate(lead.id);
      onResolved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to dismiss duplicate flag.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-950/60" onClick={onClose} />
      <div className="relative w-full max-w-3xl rounded-2xl bg-white dark:bg-[#0f1623] border border-slate-200 dark:border-slate-800 shadow-2xl p-6 space-y-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-base font-semibold">Possible Duplicate Review</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Same name and university were detected across different URLs. Records are kept separate until you confirm they are the same person.
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[
            { title: `Flagged Lead (${lead.lead_code})`, item: lead },
            { title: `Existing Match (${lead.possible_duplicate_of})`, item: candidateTarget },
          ].map(({ title, item }) => (
            <div key={title} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2 bg-slate-50/70 dark:bg-slate-900/50">
              <div className="text-xs font-semibold text-indigo-600 dark:text-indigo-400">{title}</div>
              {item ? (
                <>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-sm">{item.name_or_username}</span>
                    <VerificationBadge status={item.verification_status} />
                    <MatchScoreBadge score={item.match_score} />
                  </div>
                  <div className="text-xs text-slate-600 dark:text-slate-400">
                    {item.university} · {item.program_degree} · {item.platform}
                  </div>
                  <a
                    href={item.profile_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block text-[11px] font-mono text-indigo-600 dark:text-indigo-400 truncate hover:underline"
                  >
                    {item.profile_url}
                  </a>
                  <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">{item.public_context_snippet}</p>
                </>
              ) : (
                <p className="text-xs text-slate-500">Original lead ({lead.possible_duplicate_of}) is no longer in the current table view.</p>
              )}
            </div>
          ))}
        </div>

        {error && (
          <div className="rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
            {error}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-slate-200 dark:border-slate-800">
          <button
            onClick={handleDismiss}
            disabled={busy}
            className="px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Keep Separate (Different People)
          </button>
          {candidateTarget && (
            <button
              onClick={handleMerge}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
            >
              <GitMerge className="h-3.5 w-3.5" />
              <span>Merge Into {candidateTarget.lead_code} (Preserve Sources)</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
