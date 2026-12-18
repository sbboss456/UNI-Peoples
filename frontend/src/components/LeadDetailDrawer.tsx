"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  GitMerge,
  RefreshCw,
  Save,
  Trash2,
  X,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import { Lead, OUTREACH_STATUSES, OutreachStatus } from "@/lib/types";
import {
  MatchScoreBadge,
  OutreachStatusBadge,
  StudentStatusBadge,
  VerificationBadge,
} from "./StatusBadges";

interface LeadDetailDrawerProps {
  lead: Lead | null;
  onClose: () => void;
  onUpdated: (updated: Lead) => void;
  onDeleted: (leadId: string) => void;
  onInspectDuplicate?: (lead: Lead) => void;
}

function LeadDetailDrawerBody({
  lead,
  onClose,
  onUpdated,
  onDeleted,
  onInspectDuplicate,
}: {
  lead: Lead;
  onClose: () => void;
  onUpdated: (updated: Lead) => void;
  onDeleted: (leadId: string) => void;
  onInspectDuplicate?: (lead: Lead) => void;
}) {
  const [draft, setDraft] = useState(lead.drafted_outreach_message || "");
  const [outreachStatus, setOutreachStatus] = useState<OutreachStatus>(
    (lead.outreach_status as OutreachStatus) || "Not Contacted"
  );
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  const isLinkedIn = lead.platform === "LinkedIn";
  const charCount = draft.length;
  const overLinkedInLimit = isLinkedIn && charCount > 280;

  const handleSave = async (markReviewed = false) => {
    if (overLinkedInLimit) {
      setError("LinkedIn connection note cannot exceed 280 characters.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const nextStatus: OutreachStatus =
        markReviewed && outreachStatus === "Not Contacted" ? "Reviewed" : outreachStatus;
      const updated = await api.updateLead(lead.id, {
        drafted_outreach_message: draft,
        outreach_status: nextStatus,
        outreach_needs_review: markReviewed ? false : lead.outreach_needs_review,
      });
      setOutreachStatus(updated.outreach_status as OutreachStatus);
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save changes.");
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerate = async () => {
    setRegenerating(true);
    setError("");
    try {
      const updated = await api.regenerateOutreach(lead.id);
      setDraft(updated.drafted_outreach_message);
      onUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to regenerate outreach message.");
    } finally {
      setRegenerating(false);
    }
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(draft);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDelete = async () => {
    if (!window.confirm(`Delete lead ${lead.lead_code} (${lead.name_or_username})?`)) return;
    await api.deleteLead(lead.id);
    onDeleted(lead.id);
    onClose();
  };

  const breakdown = [
    { label: "University Match", val: lead.score_breakdown?.university_match ?? 0, max: 2 },
    { label: "Academic Program Match", val: lead.score_breakdown?.program_match ?? 0, max: 3 },
    { label: "Student / Alumni / Ambassador Status", val: lead.score_breakdown?.status_match ?? 0, max: 2 },
    { label: "Relevant Public Activity", val: lead.score_breakdown?.activity_match ?? 0, max: 2 },
    { label: "Prospective-Student Info", val: lead.score_breakdown?.prospective_info_match ?? 0, max: 1 },
  ];

  const checks = [
    { key: "mentions_target_university", label: "Mentions target university publicly" },
    { key: "program_identifiable", label: "Academic program identifiable" },
    { key: "current_or_recent_student", label: "Current student, recent alumni, or ambassador" },
    { key: "reasonably_recent", label: "Reasonably recent evidence" },
    { key: "provides_prospective_info", label: "Useful prospective-student context" },
    { key: "sufficient_connection_evidence", label: "Sufficient evidence connecting profile & university" },
  ] as const;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-slate-950/50 backdrop-blur-[1px]" onClick={onClose} />
      <div className="relative w-full max-w-2xl bg-white dark:bg-[#0f1623] h-full shadow-2xl border-l border-slate-200 dark:border-slate-800 flex flex-col overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                {lead.lead_code}
              </span>
              <VerificationBadge status={lead.verification_status} />
              <StudentStatusBadge status={lead.status} />
              <MatchScoreBadge score={lead.match_score} />
            </div>
            <h2 className="mt-2 text-lg font-semibold text-slate-900 dark:text-slate-100 truncate">
              {lead.name_or_username}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {lead.university} · {lead.program_degree} · {lead.platform}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
            aria-label="Close lead detail"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {lead.possible_duplicate_of && (
            <div className="rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/40 p-4 flex items-start justify-between gap-3">
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <div className="text-xs">
                  <div className="font-semibold text-amber-900 dark:text-amber-200">
                    Possible Duplicate of {lead.possible_duplicate_of}
                  </div>
                  <p className="text-amber-800 dark:text-amber-300/90 mt-0.5">{lead.duplicate_confidence}</p>
                </div>
              </div>
              {onInspectDuplicate && (
                <button
                  onClick={() => onInspectDuplicate(lead)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium shrink-0"
                >
                  <GitMerge className="h-3.5 w-3.5" />
                  Review
                </button>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5">
            <div className="text-xs text-slate-600 dark:text-slate-400 space-y-0.5">
              <div>
                Discovered: <span className="font-medium text-slate-800 dark:text-slate-200">{lead.discovered_at.slice(0, 10)}</span>
                {" · "}
                Publication Date: <span className="font-medium text-slate-800 dark:text-slate-200">{lead.publication_date}</span>
              </div>
              <div className="truncate max-w-md font-mono text-[11px]">{lead.profile_url}</div>
            </div>
            <a
              href={lead.profile_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-700 text-white text-xs font-medium"
            >
              <span>Open Public Source</span>
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </div>

          <section className="space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Match Score Breakdown &amp; Reason
            </h3>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3 bg-white dark:bg-slate-900/40">
              <p className="text-sm text-slate-700 dark:text-slate-200 leading-relaxed">{lead.match_reason}</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 border-t border-slate-100 dark:border-slate-800">
                {breakdown.map((item) => (
                  <div key={item.label} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-600 dark:text-slate-400">{item.label}</span>
                      <span className="font-mono font-medium">
                        {item.val}/{item.max}
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-indigo-600 rounded-full"
                        style={{ width: `${(item.val / item.max) * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Verification Evidence Checklist
            </h3>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2 bg-white dark:bg-slate-900/40">
              {checks.map((c) => {
                const passed = Boolean(lead.verification_details?.[c.key]);
                return (
                  <div key={c.key} className="flex items-center gap-2 text-xs">
                    {passed ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                    ) : (
                      <XCircle className="h-4 w-4 text-slate-400 shrink-0" />
                    )}
                    <span className={passed ? "text-slate-800 dark:text-slate-200" : "text-slate-500 dark:text-slate-400"}>
                      {c.label}
                    </span>
                  </div>
                );
              })}
              {lead.verification_details?.notes && (
                <p className="text-[11px] text-slate-500 dark:text-slate-400 pt-2 border-t border-slate-100 dark:border-slate-800">
                  Notes: {lead.verification_details.notes}
                </p>
              )}
            </div>
          </section>

          <section className="space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Traceable Public Sources ({lead.sources.length || 1})
            </h3>
            <div className="space-y-2.5">
              {(lead.sources.length > 0
                ? lead.sources
                : [
                    {
                      id: "primary",
                      lead_id: lead.id,
                      platform: lead.platform,
                      provider_name: "search",
                      source_url: lead.profile_url,
                      search_query: "",
                      evidence_snippet: lead.public_context_snippet,
                      publication_date: lead.publication_date,
                      discovered_at: lead.discovered_at,
                    },
                  ]
              ).map((src) => (
                <div
                  key={src.id}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-1.5 bg-slate-50/70 dark:bg-slate-900/40"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-800 dark:text-slate-200">
                      {src.platform} ({src.provider_name})
                    </span>
                    <a
                      href={src.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-indigo-600 dark:text-indigo-400 hover:underline inline-flex items-center gap-1"
                    >
                      Source Link <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                  <p className="text-slate-700 dark:text-slate-300 leading-relaxed">{src.evidence_snippet}</p>
                  {src.search_query && (
                    <div className="text-[11px] font-mono text-slate-500 dark:text-slate-400 truncate">
                      Query: {src.search_query}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Personalized Outreach Draft (Human-Reviewed Only)
              </h3>
              <OutreachStatusBadge status={outreachStatus} />
            </div>

            {lead.outreach_needs_review && (
              <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">
                Flagged for human review: verify context before copying or sending manually.
              </div>
            )}

            <div className="space-y-2">
              <textarea
                rows={4}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                className={`w-full rounded-xl border p-3 text-sm bg-white dark:bg-slate-950 focus:outline-none focus:ring-2 ${
                  overLinkedInLimit
                    ? "border-rose-400 focus:ring-rose-500"
                    : "border-slate-300 dark:border-slate-700 focus:ring-indigo-500"
                }`}
              />
              <div className="flex items-center justify-between text-xs">
                <span className={overLinkedInLimit ? "text-rose-600 font-semibold" : "text-slate-500 dark:text-slate-400"}>
                  {charCount}
                  {isLinkedIn ? " / 280 characters (LinkedIn strict limit)" : " characters"}
                </span>
                <span className="text-[11px] text-slate-400">No automatic sending — copy and send manually.</span>
              </div>
            </div>

            {error && (
              <div className="rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 px-3 py-2 text-xs text-rose-700 dark:text-rose-300">
                {error}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
              >
                {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copied ? "Copied!" : "Copy Message"}</span>
              </button>

              <button
                onClick={handleRegenerate}
                disabled={regenerating}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${regenerating ? "animate-spin" : ""}`} />
                <span>Regenerate</span>
              </button>

              <select
                value={outreachStatus}
                onChange={(e) => setOutreachStatus(e.target.value as OutreachStatus)}
                className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-2 text-xs font-medium"
                aria-label="Outreach Status"
              >
                {OUTREACH_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>

              <button
                onClick={() => handleSave(false)}
                disabled={saving || overLinkedInLimit}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                <span>{saving ? "Saving..." : "Save"}</span>
              </button>

              <button
                onClick={() => handleSave(true)}
                disabled={saving || overLinkedInLimit}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Mark Reviewed</span>
              </button>
            </div>
          </section>
        </div>

        <div className="px-6 py-3 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900/50">
          <button
            onClick={handleDelete}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-rose-600 hover:text-rose-700"
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>Delete Lead</span>
          </button>
          <button
            onClick={onClose}
            className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

export function LeadDetailDrawer(props: LeadDetailDrawerProps) {
  if (!props.lead) return null;
  return <LeadDetailDrawerBody key={`${props.lead.id}:${props.lead.updated_at}`} {...props} lead={props.lead} />;
}
