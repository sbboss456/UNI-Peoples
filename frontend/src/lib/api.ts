import type {
  DashboardOverview,
  DegreeLevel,
  GdprReview,
  IntegrationsOverview,
  JobLog,
  Lead,
  OutreachStatus,
  PrivacyStatus,
  Program,
  ResearchConfig,
  ResearchJob,
  SearchTask,
  University,
  VerificationStatus,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errData = await res.json();
      if (typeof errData?.detail === "string") {
        detail = errData.detail;
      } else if (Array.isArray(errData?.detail)) {
        detail = errData.detail.map((e: { msg?: string }) => e.msg || JSON.stringify(e)).join("; ");
      }
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export interface LeadFilters {
  search?: string;
  job_id?: string;
  university?: string;
  program?: string;
  platform?: string;
  student_status?: string;
  verification_status?: string;
  outreach_status?: string;
  min_score?: number;
  max_score?: number;
  duplicates_only?: boolean;
  sort_by?: string;
  sort_dir?: "asc" | "desc";
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "" && v !== false) {
      sp.set(k, String(v));
    }
  }
  const q = sp.toString();
  return q ? `?${q}` : "";
}

export const api = {
  getOverview: (jobId?: string) =>
    request<DashboardOverview>(`/api/dashboard/overview${buildQuery({ job_id: jobId })}`),

  // Universities & Programs
  listUniversities: () => request<University[]>("/api/universities"),
  createUniversity: (payload: {
    name: string;
    country: string;
    aliases: string[];
    official_domain: string;
    ambassador_urls: string[];
    subreddits: string[];
  }) => request<University>("/api/universities", { method: "POST", body: JSON.stringify(payload) }),
  updateUniversity: (
    id: string,
    payload: Partial<{
      name: string;
      country: string;
      aliases: string[];
      official_domain: string;
      ambassador_urls: string[];
      subreddits: string[];
    }>
  ) => request<University>(`/api/universities/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteUniversity: (id: string) => request<void>(`/api/universities/${id}`, { method: "DELETE" }),

  listPrograms: () => request<Program[]>("/api/programs"),
  createProgram: (payload: { name: string; degree_level: DegreeLevel; department_keywords: string[] }) =>
    request<Program>("/api/programs", { method: "POST", body: JSON.stringify(payload) }),
  updateProgram: (
    id: string,
    payload: Partial<{ name: string; degree_level: DegreeLevel; department_keywords: string[] }>
  ) => request<Program>(`/api/programs/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteProgram: (id: string) => request<void>(`/api/programs/${id}`, { method: "DELETE" }),

  // Configs
  listConfigs: () => request<ResearchConfig[]>("/api/configs"),
  createConfig: (payload: Record<string, unknown>) =>
    request<ResearchConfig>("/api/configs", { method: "POST", body: JSON.stringify(payload) }),
  deleteConfig: (id: string) => request<void>(`/api/configs/${id}`, { method: "DELETE" }),

  // Research execution
  listJobs: () => request<ResearchJob[]>("/api/research/jobs"),
  getJob: (id: string) => request<ResearchJob>(`/api/research/jobs/${id}`),
  getJobTasks: (id: string, status?: string) =>
    request<SearchTask[]>(`/api/research/jobs/${id}/tasks${buildQuery({ status })}`),
  getJobLogs: (id: string, limit = 100) =>
    request<JobLog[]>(`/api/research/jobs/${id}/logs${buildQuery({ limit })}`),
  startResearch: (payload: Record<string, unknown>) =>
    request<ResearchJob>("/api/research/start", { method: "POST", body: JSON.stringify(payload) }),
  pauseJob: (id: string) => request<ResearchJob>(`/api/research/jobs/${id}/pause`, { method: "POST" }),
  resumeJob: (id: string) => request<ResearchJob>(`/api/research/jobs/${id}/resume`, { method: "POST" }),
  cancelJob: (id: string) => request<ResearchJob>(`/api/research/jobs/${id}/cancel`, { method: "POST" }),
  retryFailed: (id: string) =>
    request<{ requeued: number; job: ResearchJob }>(`/api/research/jobs/${id}/retry-failed`, { method: "POST" }),
  deleteJob: (id: string) => request<void>(`/api/research/jobs/${id}`, { method: "DELETE" }),

  // Leads
  listLeads: (filters: LeadFilters = {}) =>
    request<Lead[]>(`/api/leads${buildQuery(filters as Record<string, string | number | boolean | undefined>)}`),
  getLead: (id: string) => request<Lead>(`/api/leads/${id}`),
  updateLead: (
    id: string,
    payload: Partial<{
      drafted_outreach_message: string;
      outreach_status: OutreachStatus;
      outreach_needs_review: boolean;
      verification_status: VerificationStatus;
    }>
  ) => request<Lead>(`/api/leads/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  regenerateOutreach: (id: string) =>
    request<Lead>(`/api/leads/${id}/regenerate-outreach`, { method: "POST" }),
  mergeDuplicate: (id: string, targetLeadId: string) =>
    request<{ merged_from: string; into: string }>(`/api/leads/${id}/merge-duplicate`, {
      method: "POST",
      body: JSON.stringify({ target_lead_id: targetLeadId }),
    }),
  dismissDuplicate: (id: string) =>
    request<Lead>(`/api/leads/${id}/dismiss-duplicate`, { method: "POST" }),
  deleteLead: (id: string) => request<void>(`/api/leads/${id}`, { method: "DELETE" }),

  exportUrl: (format: "csv" | "xlsx", filters: LeadFilters = {}) =>
    `${API_BASE}/api/exports/${format}${buildQuery(filters as Record<string, string | number | boolean | undefined>)}`,

  // Integrations
  getIntegrations: () => request<IntegrationsOverview>("/api/integrations"),
  saveIntegrations: (updates: Record<string, string>) =>
    request<IntegrationsOverview>("/api/integrations", {
      method: "PUT",
      body: JSON.stringify({ updates }),
    }),
  testIntegration: (kind: "search" | "llm", name: string) =>
    request<{ ok: boolean; provider: string; detail: string; sample?: string }>("/api/integrations/test", {
      method: "POST",
      body: JSON.stringify({ kind, name }),
    }),

  // Privacy & GDPR
  getPrivacyStatus: () => request<PrivacyStatus>("/api/privacy/status"),
  updateRetention: (dataRetentionDays: number) =>
    request<{ data_retention_days: number }>("/api/privacy/retention", {
      method: "PUT",
      body: JSON.stringify({ data_retention_days: dataRetentionDays }),
    }),
  purgeExpired: () =>
    request<{ deleted_leads: number; deleted_raw_results: number }>("/api/privacy/purge", { method: "POST" }),
  listGdprReviews: () => request<GdprReview[]>("/api/privacy/reviews"),
  createGdprReview: (payload: {
    purpose: string;
    lawful_basis: string;
    balancing_test_notes: string;
    legal_review_completed: boolean;
    reviewer_name: string;
  }) => request<GdprReview>("/api/privacy/reviews", { method: "POST", body: JSON.stringify(payload) }),
};
