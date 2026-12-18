"use client";

import React, { useEffect, useState } from "react";
import { Building2, GraduationCap, Pencil, Plus, Save, Trash2, X } from "lucide-react";
import { api } from "@/lib/api";
import { DegreeLevel, Program, University } from "@/lib/types";

export default function UniversitiesPage() {
  const [universities, setUniversities] = useState<University[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [error, setError] = useState("");

  // Add/Edit University
  const [editingUniId, setEditingUniId] = useState<string | null>(null);
  const [uniName, setUniName] = useState("");
  const [uniCountry, setUniCountry] = useState("Germany");
  const [uniAliases, setUniAliases] = useState("");
  const [uniDomain, setUniDomain] = useState("");
  const [uniAmbUrls, setUniAmbUrls] = useState("");
  const [uniSubs, setUniSubs] = useState("masters_germany, studying_in_germany");

  // Add Program
  const [progName, setProgName] = useState("");
  const [progLevel, setProgLevel] = useState<DegreeLevel>("Master's");
  const [progKeywords, setProgKeywords] = useState("");

  const loadAll = async () => {
    const [u, p] = await Promise.all([api.listUniversities(), api.listPrograms()]);
    setUniversities(u);
    setPrograms(p);
  };

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.listUniversities(), api.listPrograms()])
      .then(([u, p]) => {
        if (cancelled) return;
        setUniversities(u);
        setPrograms(p);
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : "Failed to load catalog");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const resetUniForm = () => {
    setEditingUniId(null);
    setUniName("");
    setUniCountry("Germany");
    setUniAliases("");
    setUniDomain("");
    setUniAmbUrls("");
    setUniSubs("masters_germany, studying_in_germany");
  };

  const startEditUni = (u: University) => {
    setEditingUniId(u.id);
    setUniName(u.name);
    setUniCountry(u.country);
    setUniAliases(u.aliases.join(", "));
    setUniDomain(u.official_domain);
    setUniAmbUrls(u.ambassador_urls.join(", "));
    setUniSubs(u.subreddits.join(", "));
  };

  const handleSaveUni = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const payload = {
      name: uniName.trim(),
      country: uniCountry.trim() || "Germany",
      aliases: uniAliases
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      official_domain: uniDomain.trim(),
      ambassador_urls: uniAmbUrls
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      subreddits: uniSubs
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };
    try {
      if (editingUniId) {
        await api.updateUniversity(editingUniId, payload);
      } else {
        await api.createUniversity(payload);
      }
      resetUniForm();
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save university.");
    }
  };

  const handleCreateProg = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await api.createProgram({
        name: progName.trim(),
        degree_level: progLevel,
        department_keywords: progKeywords
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setProgName("");
      setProgKeywords("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save program.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold tracking-tight">Universities &amp; Programs Catalog</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Add, edit, or remove German universities, aliases, official domains, ambassador URLs, and degree programs dynamically without restarting.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 p-3 text-xs text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Universities Manager */}
        <section className="space-y-4">
          <form
            onSubmit={handleSaveUni}
            className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <Building2 className="h-4 w-4 text-indigo-600" />
                {editingUniId ? "Edit University" : "Add German University"}
              </h3>
              {editingUniId && (
                <button type="button" onClick={resetUniForm} className="text-xs text-slate-500 flex items-center gap-1">
                  <X className="h-3.5 w-3.5" /> Cancel
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <input
                type="text"
                placeholder="University Name *"
                value={uniName}
                onChange={(e) => setUniName(e.target.value)}
                required
                className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
              />
              <input
                type="text"
                placeholder="Official Domain (e.g. tum.de)"
                value={uniDomain}
                onChange={(e) => setUniDomain(e.target.value)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
              />
            </div>

            <input
              type="text"
              placeholder="Aliases / Abbreviations (comma-separated, e.g. TUM, TU München)"
              value={uniAliases}
              onChange={(e) => setUniAliases(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />
            <input
              type="text"
              placeholder="Official Ambassador Page URLs (optional, comma-separated)"
              value={uniAmbUrls}
              onChange={(e) => setUniAmbUrls(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />
            <input
              type="text"
              placeholder="Subreddits (comma-separated, e.g. tum, masters_germany)"
              value={uniSubs}
              onChange={(e) => setUniSubs(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />

            <button
              type="submit"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
            >
              {editingUniId ? <Save className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
              {editingUniId ? "Save Changes" : "Add University"}
            </button>
          </form>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] divide-y divide-slate-200 dark:divide-slate-800">
            {universities.map((u) => (
              <div key={u.id} className="p-4 flex items-start justify-between gap-3">
                <div className="space-y-1 text-xs min-w-0">
                  <div className="font-semibold text-sm">{u.name}</div>
                  <div className="text-slate-500">
                    Domain: <span className="font-mono">{u.official_domain || "—"}</span> · Country: {u.country}
                  </div>
                  <div className="text-slate-500 truncate">Aliases: {u.aliases.join(", ")}</div>
                  {u.ambassador_urls.length > 0 && (
                    <div className="text-indigo-600 dark:text-indigo-400 truncate">
                      Ambassador URLs: {u.ambassador_urls.join(", ")}
                    </div>
                  )}
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    onClick={() => startEditUni(u)}
                    className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                    aria-label={`Edit ${u.name}`}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={async () => {
                      await api.deleteUniversity(u.id);
                      await loadAll();
                    }}
                    className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                    aria-label={`Delete ${u.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Programs Manager */}
        <section className="space-y-4">
          <form
            onSubmit={handleCreateProg}
            className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-3"
          >
            <h3 className="text-sm font-semibold flex items-center gap-2">
              <GraduationCap className="h-4 w-4 text-indigo-600" />
              Add Target Degree / Program
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <input
                type="text"
                placeholder="Program Name (e.g. M.Sc. Informatics) *"
                value={progName}
                onChange={(e) => setProgName(e.target.value)}
                required
                className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
              />
              <select
                value={progLevel}
                onChange={(e) => setProgLevel(e.target.value as DegreeLevel)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
              >
                <option value="Bachelor's">Bachelor&apos;s</option>
                <option value="Master's">Master&apos;s</option>
                <option value="PhD">PhD</option>
              </select>
            </div>
            <input
              type="text"
              placeholder="Department Keywords (comma-separated, e.g. Informatik, Computer Science)"
              value={progKeywords}
              onChange={(e) => setProgKeywords(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Program
            </button>
          </form>

          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] divide-y divide-slate-200 dark:divide-slate-800">
            {programs.map((p) => (
              <div key={p.id} className="p-4 flex items-start justify-between gap-3">
                <div className="space-y-1 text-xs">
                  <div className="font-semibold text-sm">{p.name}</div>
                  <div className="text-slate-500">Level: {p.degree_level}</div>
                  <div className="text-slate-500">Keywords: {p.department_keywords.join(", ")}</div>
                </div>
                <button
                  onClick={async () => {
                    await api.deleteProgram(p.id);
                    await loadAll();
                  }}
                  className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                  aria-label={`Delete ${p.name}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
