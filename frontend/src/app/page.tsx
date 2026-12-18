"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Award,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  GraduationCap,
  KeyRound,
  Mail,
  PlusCircle,
  Sparkles,
  UserCheck,
  Users,
} from "lucide-react";
import { api } from "@/lib/api";
import { DashboardOverview, IntegrationsOverview, Lead, ResearchJob } from "@/lib/types";
import {
  JobStatusBadge,
  MatchScoreBadge,
  OutreachStatusBadge,
  StudentStatusBadge,
  VerificationBadge,
} from "@/components/StatusBadges";
import { LeadDetailDrawer } from "@/components/LeadDetailDrawer";

export default function DashboardPage() {
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [integrations, setIntegrations] = useState<IntegrationsOverview | null>(null);
  const [recentJobs, setRecentJobs] = useState<ResearchJob[]>([]);
  const [topLeads, setTopLeads] = useState<Lead[]>([]);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAll = async () => {
    try {
      const [ov, integ, jobs, leads] = await Promise.all([
        api.getOverview(),
        api.getIntegrations(),
        api.listJobs(),
        api.listLeads({ sort_by: "match_score", sort_dir: "desc" }),
      ]);
      setOverview(ov);
      setIntegrations(integ);
      setRecentJobs(jobs.slice(0, 4));
      setTopLeads(leads.slice(0, 6));
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to backend API.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.getOverview(),
      api.getIntegrations(),
      api.listJobs(),
      api.listLeads({ sort_by: "match_score", sort_dir: "desc" }),
    ])
      .then(([ov, integ, jobs, leads]) => {
        if (cancelled) return;
        setOverview(ov);
        setIntegrations(integ);
        setRecentJobs(jobs.slice(0, 4));
        setTopLeads(leads.slice(0, 6));
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to connect to backend API.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const kpis = [
    { label: "Total Leads Discovered", value: overview?.total_leads ?? 0, icon: Users, accent: "text-indigo-600" },
    { label: "Verified Leads", value: overview?.verified_leads ?? 0, icon: CheckCircle2, accent: "text-emerald-600" },
    {
      label: "Partially Verified Leads",
      value: overview?.partially_verified_leads ?? 0,
      icon: AlertTriangle,
      accent: "text-amber-600",
    },
    { label: "Official Ambassadors", value: overview?.official_ambassadors ?? 0, icon: Award, accent: "text-indigo-600" },
    { label: "Current Students", value: overview?.current_students ?? 0, icon: GraduationCap, accent: "text-blue-600" },
    { label: "Recent Alumni", value: overview?.recent_alumni ?? 0, icon: UserCheck, accent: "text-teal-600" },
    {
      label: "Average Match Score",
      value: overview ? `${overview.average_match_score}/10` : "0/10",
      icon: Sparkles,
      accent: "text-violet-600",
    },
    { label: "Leads Not Contacted", value: overview?.leads_not_contacted ?? 0, icon: Mail, accent: "text-slate-600" },
    { label: "Messages Drafted", value: overview?.messages_drafted ?? 0, icon: Mail, accent: "text-emerald-600" },
  ];

  return (
    <div className="space-y-6">
      {/* Top Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight">Research Overview</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Track verified German university student contacts, ambassadors, match scores, and outreach drafts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <a
            href={api.exportUrl("csv")}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
          <a
            href={api.exportUrl("xlsx")}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" />
            Export XLSX
          </a>
          <Link
            href="/research/new"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
          >
            <PlusCircle className="h-4 w-4" />
            Start New Research
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 p-4 text-sm text-rose-800 dark:text-rose-200">
          Backend connection error: {error}. Ensure the FastAPI server is running on port 8000.
        </div>
      )}

      {/* Credential Warning Banner if Web Search or LLM missing */}
      {integrations && (!integrations.web_search_ready || !integrations.llm_ready) && (
        <div className="rounded-2xl border border-amber-200 dark:border-amber-800/80 bg-amber-50/90 dark:bg-amber-950/30 p-4 flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <KeyRound className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
            <div className="space-y-1 text-xs">
              <div className="font-semibold text-amber-900 dark:text-amber-200 text-sm">
                API Credentials Setup Needed for Full Public Web Discovery
              </div>
              <ul className="list-disc pl-4 space-y-0.5 text-amber-800 dark:text-amber-300">
                {integrations.unavailable_features.map((msg) => (
                  <li key={msg}>{msg}</li>
                ))}
              </ul>
            </div>
          </div>
          <Link
            href="/integrations"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium shrink-0"
          >
            Configure API Keys
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}

      {/* 9 Overview KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-4 flex items-center justify-between"
            >
              <div>
                <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{kpi.label}</div>
                <div className="mt-1.5 text-2xl font-bold tracking-tight">
                  {loading ? "—" : kpi.value}
                </div>
              </div>
              <div className={`h-10 w-10 rounded-xl bg-slate-100 dark:bg-slate-800/80 flex items-center justify-center ${kpi.accent}`}>
                <Icon className="h-5 w-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Possible Duplicates Alert */}
      {overview && overview.possible_duplicates > 0 && (
        <div className="rounded-xl border border-indigo-200 dark:border-indigo-800 bg-indigo-50 dark:bg-indigo-950/30 p-4 flex items-center justify-between gap-4">
          <div className="text-xs text-indigo-900 dark:text-indigo-200">
            <strong>{overview.possible_duplicates}</strong> lead(s) have a possible cross-platform duplicate flagged for human verification.
          </div>
          <Link
            href="/leads?duplicates_only=true"
            className="text-xs font-semibold text-indigo-700 dark:text-indigo-300 hover:underline shrink-0"
          >
            Review Possible Duplicates →
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Top Qualified Leads */}
        <div className="xl:col-span-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Priority Leads Ready for Review</h3>
            <Link href="/leads" className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline">
              View All Leads →
            </Link>
          </div>

          {topLeads.length === 0 ? (
            <div className="p-8 text-center space-y-2">
              <p className="text-sm font-medium text-slate-700 dark:text-slate-300">No leads discovered yet</p>
              <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
                Configure your search providers in API Integrations and launch a research project to discover verified students, alumni, and official ambassadors.
              </p>
              <div className="pt-2">
                <Link
                  href="/research/new"
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
                >
                  <PlusCircle className="h-3.5 w-3.5" />
                  Launch First Research
                </Link>
              </div>
            </div>
          ) : (
            <div className="divide-y divide-slate-200 dark:divide-slate-800">
              {topLeads.map((lead) => (
                <button
                  key={lead.id}
                  onClick={() => setSelectedLead(lead)}
                  className="w-full text-left px-5 py-3.5 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors flex items-start justify-between gap-4"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[11px] text-slate-500">{lead.lead_code}</span>
                      <span className="font-semibold text-sm truncate">{lead.name_or_username}</span>
                      <StudentStatusBadge status={lead.status} />
                      <VerificationBadge status={lead.verification_status} />
                    </div>
                    <div className="text-xs text-slate-600 dark:text-slate-400">
                      {lead.university} · {lead.program_degree} · {lead.platform}
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 line-clamp-1">
                      {lead.public_context_snippet}
                    </p>
                  </div>
                  <div className="flex flex-col items-end gap-1.5 shrink-0">
                    <MatchScoreBadge score={lead.match_score} />
                    <OutreachStatusBadge status={lead.outreach_status} />
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Recent Research Projects */}
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Recent Research Projects</h3>
            <Link href="/history" className="text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:underline">
              History →
            </Link>
          </div>
          {recentJobs.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500">No research projects started yet.</div>
          ) : (
            <div className="divide-y divide-slate-200 dark:divide-slate-800">
              {recentJobs.map((job) => (
                <Link
                  key={job.id}
                  href={`/history?job_id=${job.id}`}
                  className="block px-5 py-3.5 hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium truncate">{job.project_name}</span>
                    <JobStatusBadge status={job.status} />
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400 flex justify-between">
                    <span>
                      {job.completed_queries}/{job.total_queries} queries
                    </span>
                    <span>{job.leads_created_count} leads</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>

      <LeadDetailDrawer
        lead={selectedLead}
        onClose={() => setSelectedLead(null)}
        onUpdated={(updated) => {
          setSelectedLead(updated);
          loadAll();
        }}
        onDeleted={() => loadAll()}
      />
    </div>
  );
}
