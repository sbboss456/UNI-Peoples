export type DegreeLevel = "Bachelor's" | "Master's" | "PhD";

export type StudentStatus =
  | "Official Ambassador"
  | "Current Student"
  | "Recent Alumni"
  | "Community Poster"
  | "Unknown";

export type VerificationStatus = "Verified" | "Partially Verified" | "Unverified";

export type OutreachStatus =
  | "Not Contacted"
  | "Reviewed"
  | "Ready to Contact"
  | "Contacted"
  | "Replied"
  | "No Response"
  | "Not Interested"
  | "Archived";

export const OUTREACH_STATUSES: OutreachStatus[] = [
  "Not Contacted",
  "Reviewed",
  "Ready to Contact",
  "Contacted",
  "Replied",
  "No Response",
  "Not Interested",
  "Archived",
];

export interface University {
  id: string;
  name: string;
  country: string;
  aliases: string[];
  official_domain: string;
  ambassador_urls: string[];
  subreddits: string[];
  created_at: string;
  updated_at: string;
}

export interface Program {
  id: string;
  name: string;
  degree_level: DegreeLevel | string;
  department_keywords: string[];
  created_at: string;
}

export interface ResearchConfig {
  id: string;
  name: string;
  target_country: string;
  university_ids: string[];
  program_ids: string[];
  degree_level: DegreeLevel;
  undergrad_field: string;
  home_country: string;
  research_interests: string;
  application_year: string;
  max_results_per_university: number;
  min_match_score: number;
  enabled_platforms: string[];
  created_at: string;
  updated_at: string;
}

export interface ResearchJob {
  id: string;
  project_name: string;
  config_id: string | null;
  config_snapshot: Record<string, unknown>;
  status: "queued" | "running" | "paused" | "completed" | "cancelled" | "failed" | "interrupted";
  current_stage: string;
  current_message: string;
  total_queries: number;
  completed_queries: number;
  failed_queries: number;
  raw_results_count: number;
  verified_count: number;
  leads_created_count: number;
  error_summary: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SearchTask {
  id: string;
  job_id: string;
  university_id: string;
  university_name: string;
  program_name: string;
  platform: string;
  provider_name: string;
  query_text: string;
  intent_label: string;
  priority: number;
  status: "pending" | "running" | "completed" | "failed" | "skipped";
  result_count: number;
  error_message: string;
  executed_at: string | null;
}

export interface JobLog {
  id: number;
  job_id: string;
  level: "info" | "warning" | "error";
  stage: string;
  message: string;
  created_at: string;
}

export interface LeadSource {
  id: string;
  lead_id: string;
  platform: string;
  provider_name: string;
  source_url: string;
  search_query: string;
  evidence_snippet: string;
  publication_date: string;
  discovered_at: string;
}

export interface Lead {
  id: string;
  lead_code: string;
  job_id: string;
  name_or_username: string;
  university: string;
  program_degree: string;
  status: StudentStatus | string;
  platform: string;
  profile_url: string;
  public_context_snippet: string;
  verification_status: VerificationStatus | string;
  verification_details: {
    mentions_target_university?: boolean;
    program_identifiable?: boolean;
    current_or_recent_student?: boolean;
    reasonably_recent?: boolean;
    provides_prospective_info?: boolean;
    sufficient_connection_evidence?: boolean;
    notes?: string;
  };
  match_score: number;
  score_breakdown: {
    university_match?: number;
    program_match?: number;
    status_match?: number;
    activity_match?: number;
    prospective_info_match?: number;
  };
  match_reason: string;
  drafted_outreach_message: string;
  outreach_needs_review: boolean;
  outreach_status: OutreachStatus | string;
  possible_duplicate_of: string | null;
  duplicate_confidence: string;
  discovered_at: string;
  publication_date: string;
  updated_at: string;
  sources: LeadSource[];
}

export interface DashboardOverview {
  total_leads: number;
  verified_leads: number;
  partially_verified_leads: number;
  unverified_leads: number;
  official_ambassadors: number;
  current_students: number;
  recent_alumni: number;
  community_posters: number;
  average_match_score: number;
  leads_not_contacted: number;
  messages_drafted: number;
  total_projects: number;
  active_jobs: number;
  possible_duplicates: number;
}

export interface SearchProviderStatus {
  name: string;
  display_name: string;
  category: string;
  configured: boolean;
  requires_credentials: boolean;
  missing_credentials: string[];
  capabilities: string[];
  setup_instructions: string;
}

export interface IntegrationKeyInfo {
  env_key: string;
  configured: boolean;
  is_secret: boolean;
  masked_value: string;
  value_preview: string | null;
}

export interface IntegrationsOverview {
  web_search_ready: boolean;
  llm_ready: boolean;
  llm_status: {
    configured: boolean;
    active_provider: string | null;
    providers: Record<string, { configured: boolean; model?: string; base_url?: string }>;
  };
  search_providers: SearchProviderStatus[];
  keys: IntegrationKeyInfo[];
  unavailable_features: string[];
}

export interface PrivacyStatus {
  data_retention_days: number;
  total_leads: number;
  expired_leads_count: number;
  gdpr_reviews_count: number;
  legal_review_recommended: boolean;
  guardrails: string[];
}

export interface GdprReview {
  id: string;
  purpose: string;
  lawful_basis: string;
  balancing_test_notes: string;
  legal_review_completed: boolean;
  reviewer_name: string;
  created_at: string;
}
