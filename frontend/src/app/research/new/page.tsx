"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  FolderOpen,
  Play,
  Plus,
  Trash2,
} from "lucide-react";
import { api } from "@/lib/api";
import { DegreeLevel, IntegrationsOverview, Program, ResearchConfig, ResearchJob, University } from "@/lib/types";
import { JobMonitorPanel } from "@/components/JobMonitorPanel";

const PLATFORM_OPTIONS = [
  { id: "ambassador", label: "Official University Ambassadors", desc: "Official domain student mentors & buddy programs (Highest priority)" },
  { id: "linkedin", label: "LinkedIn Public X-Ray Search", desc: "Search-engine indexed public profiles (requires Web Search API)" },
  { id: "reddit", label: "Reddit & Student Communities", desc: "r/masters_germany, r/studying_in_germany, r/germany, etc." },
  { id: "youtube_instagram", label: "YouTube & Instagram Public Creators", desc: "Public student vlogs and campus life creators" },
  { id: "github_portfolio", label: "GitHub & Personal Portfolios", desc: "Public GitHub bios and academic portfolio pages" },
];

export default function NewResearchPage() {
  const [universities, setUniversities] = useState<University[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [savedConfigs, setSavedConfigs] = useState<ResearchConfig[]>([]);
  const [integrations, setIntegrations] = useState<IntegrationsOverview | null>(null);

  // Form state
  const [projectName, setProjectName] = useState("Germany – Computer Science Outreach");
  const [targetCountry, setTargetCountry] = useState("Germany");
  const [selectedUniIds, setSelectedUniIds] = useState<string[]>([]);
  const [selectedProgIds, setSelectedProgIds] = useState<string[]>([]);
  const [degreeLevel, setDegreeLevel] = useState<DegreeLevel>("Master's");
  const [undergradField, setUndergradField] = useState("");
  const [homeCountry, setHomeCountry] = useState("");
  const [researchInterests, setResearchInterests] = useState("");
  const [applicationYear, setApplicationYear] = useState("2026");
  const [maxResultsPerUni, setMaxResultsPerUni] = useState(20);
  const [minMatchScore, setMinMatchScore] = useState(5);
  const [enabledPlatforms, setEnabledPlatforms] = useState<string[]>([
    "ambassador",
    "linkedin",
    "reddit",
    "youtube_instagram",
    "github_portfolio",
  ]);
  const [saveConfig, setSaveConfig] = useState(false);

  // Quick inline add university / program
  const [newUniName, setNewUniName] = useState("");
  const [newUniDomain, setNewUniDomain] = useState("");
  const [newProgName, setNewProgName] = useState("");

  const [activeJob, setActiveJob] = useState<ResearchJob | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.listUniversities(),
      api.listPrograms(),
      api.listConfigs(),
      api.getIntegrations(),
    ])
      .then(([unis, progs, cfgs, integ]) => {
        if (cancelled) return;
        setUniversities(unis);
        setPrograms(progs);
        setSavedConfigs(cfgs);
        setIntegrations(integ);
        if (unis.length > 0) setSelectedUniIds(unis.slice(0, 5).map((u) => u.id));
        if (progs.length > 0) setSelectedProgIds(progs.slice(0, 4).map((p) => p.id));
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : "Failed to load catalog");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const toggleId = (id: string, list: string[], setter: (v: string[]) => void) => {
    setter(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  };

  const applySavedConfig = (cfg: ResearchConfig) => {
    setProjectName(cfg.name);
    setTargetCountry(cfg.target_country);
    setSelectedUniIds(cfg.university_ids);
    setSelectedProgIds(cfg.program_ids);
    setDegreeLevel(cfg.degree_level);
    setUndergradField(cfg.undergrad_field);
    setHomeCountry(cfg.home_country);
    setResearchInterests(cfg.research_interests);
    setApplicationYear(cfg.application_year);
    setMaxResultsPerUni(cfg.max_results_per_university);
    setMinMatchScore(cfg.min_match_score);
    setEnabledPlatforms(cfg.enabled_platforms);
  };

  const handleQuickAddUni = async () => {
    if (!newUniName.trim()) return;
    try {
      const created = await api.createUniversity({
        name: newUniName.trim(),
        country: targetCountry || "Germany",
        aliases: [newUniName.trim()],
        official_domain: newUniDomain.trim(),
        ambassador_urls: [],
        subreddits: ["masters_germany", "studying_in_germany"],
      });
      setUniversities((prev) => [...prev, created]);
      setSelectedUniIds((prev) => [...prev, created.id]);
      setNewUniName("");
      setNewUniDomain("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add university");
    }
  };

  const handleQuickAddProg = async () => {
    if (!newProgName.trim()) return;
    try {
      const created = await api.createProgram({
        name: newProgName.trim(),
        degree_level: degreeLevel,
        department_keywords: [newProgName.trim()],
      });
      setPrograms((prev) => [...prev, created]);
      setSelectedProgIds((prev) => [...prev, created.id]);
      setNewProgName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add program");
    }
  };

  const handleStartResearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (selectedUniIds.length === 0 || selectedProgIds.length === 0) {
      setError("Please select at least one university and one academic program.");
      return;
    }
    if (enabledPlatforms.length === 0) {
      setError("Please select at least one public discovery platform.");
      return;
    }
    setSubmitting(true);
    try {
      const job = await api.startResearch({
        project_name: projectName.trim() || `${targetCountry} Research`,
        save_config: saveConfig,
        config: {
          name: projectName.trim() || `${targetCountry} Research`,
          target_country: targetCountry.trim() || "Germany",
          university_ids: selectedUniIds,
          program_ids: selectedProgIds,
          degree_level: degreeLevel,
          undergrad_field: undergradField.trim(),
          home_country: homeCountry.trim(),
          research_interests: researchInterests.trim(),
          application_year: applicationYear.trim(),
          max_results_per_university: maxResultsPerUni,
          min_match_score: minMatchScore,
          enabled_platforms: enabledPlatforms,
        },
      });
      setActiveJob(job);
      if (saveConfig) {
        const cfgs = await api.listConfigs();
        setSavedConfigs(cfgs);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start research job.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight">Configure &amp; Start Research</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Select target German universities, degree programs, applicant context, and discovery channels.
          </p>
        </div>
      </div>

      {/* Saved Config Presets */}
      {savedConfigs.length > 0 && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
            <FolderOpen className="h-4 w-4" />
            Saved Research Configurations
          </div>
          <div className="flex flex-wrap gap-2">
            {savedConfigs.map((cfg) => (
              <div
                key={cfg.id}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-3 py-1.5 text-xs"
              >
                <button
                  type="button"
                  onClick={() => applySavedConfig(cfg)}
                  className="font-medium hover:text-indigo-600 dark:hover:text-indigo-400"
                >
                  {cfg.name} ({cfg.university_ids.length} unis · {cfg.program_ids.length} progs)
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteConfig(cfg.id);
                    setSavedConfigs((p) => p.filter((x) => x.id !== cfg.id));
                  }}
                  className="ml-1 text-slate-400 hover:text-rose-600"
                  aria-label={`Delete preset ${cfg.name}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Provider Diagnostics Banner */}
      {integrations && (
        <div
          className={`rounded-2xl border p-4 text-xs flex flex-wrap items-center justify-between gap-4 ${
            integrations.web_search_ready
              ? "border-emerald-200 dark:border-emerald-800/70 bg-emerald-50/70 dark:bg-emerald-950/20"
              : "border-amber-200 dark:border-amber-800/70 bg-amber-50/80 dark:bg-amber-950/25"
          }`}
        >
          <div className="flex items-start gap-2.5">
            {integrations.web_search_ready ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
            ) : (
              <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            )}
            <div className="space-y-0.5">
              <div className="font-semibold text-sm">
                {integrations.web_search_ready
                  ? "Search Engine & Discovery Adapters Ready"
                  : "Web Search API Not Configured — Limited to Public Community / GitHub APIs"}
              </div>
              <p className="text-slate-600 dark:text-slate-400">
                {integrations.web_search_ready
                  ? `LLM Enrichment: ${integrations.llm_ready ? integrations.llm_status.active_provider : "Deterministic Rule-Based Mode (No LLM Key)"}`
                  : "LinkedIn X-Ray & University domain search require a Google CSE, Brave, Serper, or Bing key. Missing providers report clear errors rather than fake results."}
              </p>
            </div>
          </div>
          <Link
            href="/integrations"
            className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Manage Integrations
          </Link>
        </div>
      )}

      <form onSubmit={handleStartResearch} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Column 1-2: Universities & Programs */}
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="sm:col-span-2 space-y-1">
                <label className="text-xs font-medium text-slate-700 dark:text-slate-300">Project Name</label>
                <input
                  type="text"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                  required
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium text-slate-700 dark:text-slate-300">Target Country</label>
                <input
                  type="text"
                  value={targetCountry}
                  onChange={(e) => setTargetCountry(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
            </div>

            {/* Target Universities */}
            <div className="space-y-2.5 pt-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Target Universities ({selectedUniIds.length} selected)
                </label>
                <div className="flex gap-2 text-xs">
                  <button
                    type="button"
                    onClick={() => setSelectedUniIds(universities.map((u) => u.id))}
                    className="text-indigo-600 dark:text-indigo-400 hover:underline"
                  >
                    Select All
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelectedUniIds([])}
                    className="text-slate-500 hover:underline"
                  >
                    Clear
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {universities.map((u) => {
                  const checked = selectedUniIds.includes(u.id);
                  return (
                    <label
                      key={u.id}
                      className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer text-xs transition-colors ${
                        checked
                          ? "border-indigo-500 bg-indigo-50/70 dark:bg-indigo-950/30"
                          : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-900"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleId(u.id, selectedUniIds, setSelectedUniIds)}
                        className="mt-0.5 rounded text-indigo-600"
                      />
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-900 dark:text-slate-100">{u.name}</div>
                        <div className="text-[11px] text-slate-500 truncate">
                          {u.official_domain || "No domain"} · {u.aliases.slice(0, 3).join(", ")}
                        </div>
                      </div>
                    </label>
                  );
                })}
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <input
                  type="text"
                  placeholder="Add university (e.g., University of Freiburg)"
                  value={newUniName}
                  onChange={(e) => setNewUniName(e.target.value)}
                  className="flex-1 min-w-[200px] rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs"
                />
                <input
                  type="text"
                  placeholder="Official domain (e.g., uni-freiburg.de)"
                  value={newUniDomain}
                  onChange={(e) => setNewUniDomain(e.target.value)}
                  className="w-52 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs"
                />
                <button
                  type="button"
                  onClick={handleQuickAddUni}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
            </div>

            {/* Target Programs */}
            <div className="space-y-2.5 pt-2 border-t border-slate-200 dark:border-slate-800">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Target Programs / Degrees ({selectedProgIds.length} selected)
                </label>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {programs.map((p) => {
                  const checked = selectedProgIds.includes(p.id);
                  return (
                    <label
                      key={p.id}
                      className={`flex items-center gap-2.5 p-2.5 rounded-xl border cursor-pointer text-xs transition-colors ${
                        checked
                          ? "border-indigo-500 bg-indigo-50/70 dark:bg-indigo-950/30"
                          : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-900"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleId(p.id, selectedProgIds, setSelectedProgIds)}
                        className="rounded text-indigo-600"
                      />
                      <span className="font-medium">{p.name}</span>
                    </label>
                  );
                })}
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <input
                  type="text"
                  placeholder="Add custom program (e.g., M.Sc. Robotics, Cognition, Intelligence)"
                  value={newProgName}
                  onChange={(e) => setNewProgName(e.target.value)}
                  className="flex-1 min-w-[220px] rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs"
                />
                <button
                  type="button"
                  onClick={handleQuickAddProg}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Program
                </button>
              </div>
            </div>
          </div>

          {/* Discovery Platforms */}
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-3">
            <label className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Public Discovery Channels
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {PLATFORM_OPTIONS.map((plat) => {
                const checked = enabledPlatforms.includes(plat.id);
                return (
                  <label
                    key={plat.id}
                    className={`flex items-start gap-2.5 p-3 rounded-xl border cursor-pointer text-xs ${
                      checked
                        ? "border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/25"
                        : "border-slate-200 dark:border-slate-800"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleId(plat.id, enabledPlatforms, setEnabledPlatforms)}
                      className="mt-0.5 rounded text-indigo-600"
                    />
                    <div>
                      <div className="font-semibold">{plat.label}</div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">{plat.desc}</div>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>
        </div>

        {/* Column 3: Applicant Context, Thresholds & Launch */}
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Applicant Profile &amp; Filters
            </h3>

            <div className="space-y-1">
              <label className="text-xs font-medium">Degree Level</label>
              <select
                value={degreeLevel}
                onChange={(e) => setDegreeLevel(e.target.value as DegreeLevel)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
              >
                <option value="Bachelor's">Bachelor&apos;s</option>
                <option value="Master's">Master&apos;s</option>
                <option value="PhD">PhD</option>
              </select>
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium">Undergraduate Field (Optional)</label>
              <input
                type="text"
                placeholder="e.g., B.Tech Computer Science"
                value={undergradField}
                onChange={(e) => setUndergradField(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium">Home Country / Region (Optional)</label>
              <input
                type="text"
                placeholder="e.g., India, Brazil, Turkey"
                value={homeCountry}
                onChange={(e) => setHomeCountry(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium">Research Interests (Optional)</label>
              <textarea
                rows={2}
                placeholder="e.g., Computer Graphics, Distributed Systems, Applied AI"
                value={researchInterests}
                onChange={(e) => setResearchInterests(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs font-medium">Application Year</label>
                <input
                  type="text"
                  placeholder="2026"
                  value={applicationYear}
                  onChange={(e) => setApplicationYear(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div className="space-y-1">
                <label className="text-xs font-medium">Max Results / Uni</label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={maxResultsPerUni}
                  onChange={(e) => setMaxResultsPerUni(Number(e.target.value) || 20)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="space-y-1">
              <div className="flex justify-between text-xs font-medium">
                <span>Minimum Match Score</span>
                <span className="font-mono">{minMatchScore}/10</span>
              </div>
              <input
                type="range"
                min={1}
                max={10}
                value={minMatchScore}
                onChange={(e) => setMinMatchScore(Number(e.target.value))}
                className="w-full accent-indigo-600"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 pt-1">
              <input
                type="checkbox"
                checked={saveConfig}
                onChange={(e) => setSaveConfig(e.target.checked)}
                className="rounded text-indigo-600"
              />
              <span>Save this configuration preset for reuse</span>
            </label>

            {error && (
              <div className="rounded-lg bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 p-3 text-xs text-rose-700 dark:text-rose-300">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm transition-colors disabled:opacity-50"
            >
              <Play className="h-4 w-4 fill-current" />
              <span>{submitting ? "Starting Research..." : "START RESEARCH"}</span>
            </button>
          </div>
        </div>
      </form>

      {activeJob && (
        <div className="pt-2">
          <JobMonitorPanel jobId={activeJob.id} />
        </div>
      )}
    </div>
  );
}
