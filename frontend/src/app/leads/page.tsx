"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  FileSpreadsheet,
  GitMerge,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { api, LeadFilters } from "@/lib/api";
import { Lead, OUTREACH_STATUSES, OutreachStatus, ResearchJob, University } from "@/lib/types";
import {
  MatchScoreBadge,
  OutreachStatusBadge,
  StudentStatusBadge,
  VerificationBadge,
} from "@/components/StatusBadges";
import { LeadDetailDrawer } from "@/components/LeadDetailDrawer";
import { DuplicateReviewModal } from "@/components/DuplicateReviewModal";

function AllLeadsContent() {
  const searchParams = useSearchParams();
  const initialJobId = searchParams.get("job_id") || "";
  const initialDupOnly = searchParams.get("duplicates_only") === "true";

  const [leads, setLeads] = useState<Lead[]>([]);
  const [universities, setUniversities] = useState<University[]>([]);
  const [jobs, setJobs] = useState<ResearchJob[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState("");
  const [jobId, setJobId] = useState(initialJobId);
  const [university, setUniversity] = useState("");
  const [program, setProgram] = useState("");
  const [platform, setPlatform] = useState("");
  const [studentStatus, setStudentStatus] = useState("");
  const [verificationStatus, setVerificationStatus] = useState("");
  const [outreachStatus, setOutreachStatus] = useState("");
  const [minScore, setMinScore] = useState<number>(1);
  const [duplicatesOnly, setDuplicatesOnly] = useState(initialDupOnly);
  const [sortBy, setSortBy] = useState("match_score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [dupLead, setDupLead] = useState<Lead | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const filters: LeadFilters = useMemo(
    () => ({
      search: search || undefined,
      job_id: jobId || undefined,
      university: university || undefined,
      program: program || undefined,
      platform: platform || undefined,
      student_status: studentStatus || undefined,
      verification_status: verificationStatus || undefined,
      outreach_status: outreachStatus || undefined,
      min_score: minScore > 1 ? minScore : undefined,
      duplicates_only: duplicatesOnly,
      sort_by: sortBy,
      sort_dir: sortDir,
    }),
    [
      search,
      jobId,
      university,
      program,
      platform,
      studentStatus,
      verificationStatus,
      outreachStatus,
      minScore,
      duplicatesOnly,
      sortBy,
      sortDir,
    ]
  );

  const loadLeads = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listLeads(filters);
      setLeads(data);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    Promise.all([api.listUniversities(), api.listJobs()]).then(([u, j]) => {
      setUniversities(u);
      setJobs(j);
    });
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      loadLeads();
    }, 150);
    return () => clearTimeout(t);
  }, [loadLeads]);

  const handleQuickStatusChange = async (leadId: string, nextStatus: OutreachStatus) => {
    const updated = await api.updateLead(leadId, { outreach_status: nextStatus });
    setLeads((prev) => prev.map((l) => (l.id === leadId ? updated : l)));
  };

  const handleCopyDraft = async (e: React.MouseEvent, lead: Lead) => {
    e.stopPropagation();
    await navigator.clipboard.writeText(lead.drafted_outreach_message || "");
    setCopiedId(lead.id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const duplicateTarget = useMemo(() => {
    if (!dupLead?.possible_duplicate_of) return null;
    return leads.find((l) => l.lead_code === dupLead.possible_duplicate_of) || null;
  }, [dupLead, leads]);

  return (
    <div className="space-y-5">
      {/* Header + Export Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight">Lead Database</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Exact 11-column schema with evidence verification, match scores, and human-reviewed outreach drafts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.exportUrl("csv", filters)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" />
            Export Filtered CSV
          </a>
          <a
            href={api.exportUrl("xlsx", filters)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            Export Filtered XLSX
          </a>
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search Lead ID, name, university, degree, bio snippet, or URL..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
          </div>

          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>Sort:</span>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
            >
              <option value="match_score">Match Score</option>
              <option value="discovered_at">Discovery Date</option>
              <option value="lead_code">Lead ID</option>
              <option value="name_or_username">Name</option>
              <option value="university">University</option>
            </select>
            <button
              onClick={() => setSortDir((d) => (d === "desc" ? "asc" : "desc"))}
              className="px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium"
            >
              {sortDir === "desc" ? "Desc ↓" : "Asc ↑"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5 text-xs">
          <select
            value={jobId}
            onChange={(e) => setJobId(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Projects</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.project_name}
              </option>
            ))}
          </select>

          <select
            value={university}
            onChange={(e) => setUniversity(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Universities</option>
            {universities.map((u) => (
              <option key={u.id} value={u.name}>
                {u.name}
              </option>
            ))}
          </select>

          <input
            type="text"
            placeholder="Degree filter..."
            value={program}
            onChange={(e) => setProgram(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          />

          <select
            value={platform}
            onChange={(e) => setPlatform(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Platforms</option>
            {["LinkedIn", "University Website", "Reddit", "YouTube", "Instagram", "GitHub", "Personal Website"].map(
              (p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              )
            )}
          </select>

          <select
            value={studentStatus}
            onChange={(e) => setStudentStatus(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Student Roles</option>
            {["Official Ambassador", "Current Student", "Recent Alumni", "Community Poster", "Unknown"].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            value={verificationStatus}
            onChange={(e) => setVerificationStatus(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Verification</option>
            {["Verified", "Partially Verified", "Unverified"].map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>

          <select
            value={outreachStatus}
            onChange={(e) => setOutreachStatus(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Outreach Status</option>
            {OUTREACH_STATUSES.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>

          <select
            value={minScore}
            onChange={(e) => setMinScore(Number(e.target.value))}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-2.5 py-1.5"
          >
            {[1, 3, 5, 6, 7, 8, 9].map((sc) => (
              <option key={sc} value={sc}>
                Min Score: {sc}+
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs pt-1">
          <label className="inline-flex items-center gap-2 cursor-pointer text-slate-600 dark:text-slate-400">
            <input
              type="checkbox"
              checked={duplicatesOnly}
              onChange={(e) => setDuplicatesOnly(e.target.checked)}
              className="rounded text-indigo-600"
            />
            <span>Show possible duplicates only</span>
          </label>
          <span className="text-slate-500">
            Showing <strong>{leads.length}</strong> lead(s)
          </span>
        </div>
      </div>

      {/* Exact 11-Column Lead Table */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/70 text-slate-600 dark:text-slate-300 font-semibold">
                <th className="py-3 px-3 whitespace-nowrap">Lead ID</th>
                <th className="py-3 px-3 whitespace-nowrap">Name / Username</th>
                <th className="py-3 px-3 whitespace-nowrap">University</th>
                <th className="py-3 px-3 whitespace-nowrap">Program / Degree</th>
                <th className="py-3 px-3 whitespace-nowrap">Status</th>
                <th className="py-3 px-3 whitespace-nowrap">Platform</th>
                <th className="py-3 px-3 whitespace-nowrap">Public Profile or Post URL</th>
                <th className="py-3 px-3 min-w-[230px]">Public Context / Bio Snippet</th>
                <th className="py-3 px-3 whitespace-nowrap">Match Score (1-10)</th>
                <th className="py-3 px-3 min-w-[240px]">Drafted Outreach Message</th>
                <th className="py-3 px-3 whitespace-nowrap">Outreach Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {loading ? (
                <tr>
                  <td colSpan={11} className="py-10 text-center text-slate-500">
                    Loading lead database...
                  </td>
                </tr>
              ) : leads.length === 0 ? (
                <tr>
                  <td colSpan={11} className="py-10 text-center text-slate-500">
                    No leads match the current filters.
                  </td>
                </tr>
              ) : (
                leads.map((lead) => (
                  <tr
                    key={lead.id}
                    onClick={() => setSelectedLead(lead)}
                    className="hover:bg-indigo-50/40 dark:hover:bg-slate-800/40 cursor-pointer align-top transition-colors"
                  >
                    {/* 1. Lead ID + Verification sub-pill */}
                    <td className="py-3 px-3 whitespace-nowrap">
                      <div className="font-mono font-semibold text-slate-800 dark:text-slate-200">
                        {lead.lead_code}
                      </div>
                      <div className="mt-1">
                        <VerificationBadge status={lead.verification_status} />
                      </div>
                      {lead.possible_duplicate_of && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setDupLead(lead);
                          }}
                          className="mt-1 inline-flex items-center gap-1 text-[10px] font-semibold text-amber-700 dark:text-amber-300 hover:underline"
                        >
                          <GitMerge className="h-3 w-3" /> Dup? {lead.possible_duplicate_of}
                        </button>
                      )}
                    </td>

                    {/* 2. Name / Username */}
                    <td className="py-3 px-3 font-medium text-slate-900 dark:text-slate-100 whitespace-nowrap">
                      {lead.name_or_username}
                    </td>

                    {/* 3. University */}
                    <td className="py-3 px-3 text-slate-700 dark:text-slate-300 max-w-[180px]">
                      {lead.university}
                    </td>

                    {/* 4. Program / Degree */}
                    <td className="py-3 px-3 text-slate-700 dark:text-slate-300 max-w-[160px]">
                      {lead.program_degree}
                    </td>

                    {/* 5. Status */}
                    <td className="py-3 px-3">
                      <StudentStatusBadge status={lead.status} />
                    </td>

                    {/* 6. Platform */}
                    <td className="py-3 px-3 whitespace-nowrap font-medium text-slate-700 dark:text-slate-300">
                      {lead.platform}
                    </td>

                    {/* 7. Public Profile or Post URL */}
                    <td className="py-3 px-3 max-w-[180px]" onClick={(e) => e.stopPropagation()}>
                      <a
                        href={lead.profile_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline truncate max-w-[170px]"
                        title={lead.profile_url}
                      >
                        <span className="truncate">{lead.profile_url.replace(/^https?:\/\/(www\.)?/, "")}</span>
                        <ExternalLink className="h-3 w-3 shrink-0" />
                      </a>
                    </td>

                    {/* 8. Public Context / Bio Snippet */}
                    <td className="py-3 px-3 text-slate-600 dark:text-slate-300">
                      <p className="line-clamp-3 leading-relaxed">{lead.public_context_snippet}</p>
                    </td>

                    {/* 9. Match Score (1-10) */}
                    <td className="py-3 px-3 whitespace-nowrap">
                      <MatchScoreBadge score={lead.match_score} />
                    </td>

                    {/* 10. Drafted Outreach Message */}
                    <td className="py-3 px-3 text-slate-700 dark:text-slate-300">
                      <p className="line-clamp-3 leading-relaxed">{lead.drafted_outreach_message}</p>
                      <button
                        onClick={(e) => handleCopyDraft(e, lead)}
                        className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                      >
                        {copiedId === lead.id ? (
                          <>
                            <Check className="h-3 w-3 text-emerald-600" /> Copied
                          </>
                        ) : (
                          <>
                            <Copy className="h-3 w-3" /> Copy Draft
                          </>
                        )}
                      </button>
                    </td>

                    {/* 11. Outreach Status */}
                    <td className="py-3 px-3 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                      <div className="space-y-1">
                        <OutreachStatusBadge status={lead.outreach_status} />
                        <select
                          value={lead.outreach_status}
                          onChange={(e) => handleQuickStatusChange(lead.id, e.target.value as OutreachStatus)}
                          className="block w-full rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-1.5 py-1 text-[11px]"
                          aria-label={`Change outreach status for ${lead.lead_code}`}
                        >
                          {OUTREACH_STATUSES.map((s) => (
                            <option key={s} value={s}>
                              {s}
                            </option>
                          ))}
                        </select>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <LeadDetailDrawer
        lead={selectedLead}
        onClose={() => setSelectedLead(null)}
        onUpdated={(updated) => {
          setSelectedLead(updated);
          setLeads((prev) => prev.map((l) => (l.id === updated.id ? updated : l)));
        }}
        onDeleted={(id) => {
          setLeads((prev) => prev.filter((l) => l.id !== id));
        }}
        onInspectDuplicate={(lead) => setDupLead(lead)}
      />

      <DuplicateReviewModal
        lead={dupLead}
        candidateTarget={duplicateTarget}
        onClose={() => setDupLead(null)}
        onResolved={loadLeads}
      />
    </div>
  );
}

export default function AllLeadsPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-slate-500">Loading leads...</div>}>
      <AllLeadsContent />
    </Suspense>
  );
}
