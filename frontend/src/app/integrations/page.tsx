"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, KeyRound, Play, Save, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import { IntegrationsOverview } from "@/lib/types";

export default function IntegrationsPage() {
  const [data, setData] = useState<IntegrationsOverview | null>(null);
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; detail: string }>>({});
  const [testingKey, setTestingKey] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadData = async () => {
    const res = await api.getIntegrations();
    setData(res);
    const nonSecretDefaults: Record<string, string> = {};
    for (const k of res.keys) {
      if (!k.is_secret && k.value_preview !== null) {
        nonSecretDefaults[k.env_key] = k.value_preview;
      }
    }
    setFormValues(nonSecretDefaults);
  };

  useEffect(() => {
    loadData().catch((e) => setError(e instanceof Error ? e.message : "Failed to load integrations"));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage("");
    setError("");
    try {
      const updates: Record<string, string> = {};
      for (const [k, v] of Object.entries(formValues)) {
        // Only send non-empty inputs for secret keys so existing keys aren't wiped accidentally
        const keyInfo = data?.keys.find((item) => item.env_key === k);
        if (keyInfo?.is_secret) {
          if (v.trim() !== "") updates[k] = v.trim();
        } else {
          updates[k] = v.trim();
        }
      }
      const updated = await api.saveIntegrations(updates);
      setData(updated);
      setMessage("Credentials saved securely to backend environment configuration.");
      // Clear secret inputs after save
      setFormValues((prev) => {
        const next = { ...prev };
        for (const k of updated.keys) {
          if (k.is_secret) delete next[k.env_key];
        }
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save credentials.");
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (kind: "search" | "llm", name: string) => {
    setTestingKey(`${kind}:${name}`);
    try {
      const res = await api.testIntegration(kind, name);
      setTestResults((prev) => ({ ...prev, [`${kind}:${name}`]: { ok: res.ok, detail: res.detail } }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [`${kind}:${name}`]: { ok: false, detail: err instanceof Error ? err.message : "Test failed" },
      }));
    } finally {
      setTestingKey(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold tracking-tight">API Integrations &amp; Credentials</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Configure modular search providers and AI LLM keys. Secret credentials are stored strictly on the backend and are never exposed to client code.
        </p>
      </div>

      {data && data.unavailable_features.length > 0 && (
        <div className="rounded-2xl border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 p-4 space-y-2 text-xs">
          <div className="flex items-center gap-2 font-semibold text-sm text-amber-900 dark:text-amber-200">
            <ShieldAlert className="h-4 w-4" />
            Currently Unavailable Functionality
          </div>
          <ul className="list-disc pl-5 space-y-1 text-amber-800 dark:text-amber-300">
            {data.unavailable_features.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {message && (
        <div className="rounded-xl border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 p-3 text-xs text-emerald-800 dark:text-emerald-200">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/40 p-3 text-xs text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* Provider Status Cards */}
      {data && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Search Providers */}
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-4">
            <h3 className="text-sm font-semibold">Modular Public Search Adapters</h3>
            <div className="space-y-3">
              {data.search_providers.map((sp) => {
                const test = testResults[`search:${sp.name}`];
                return (
                  <div
                    key={sp.name}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 space-y-2 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 font-semibold">
                        {sp.configured ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                        ) : (
                          <AlertCircle className="h-4 w-4 text-amber-500 shrink-0" />
                        )}
                        <span>{sp.display_name}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleTest("search", sp.name)}
                        disabled={testingKey === `search:${sp.name}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-[11px] font-medium"
                      >
                        <Play className="h-3 w-3" />
                        {testingKey === `search:${sp.name}` ? "Testing..." : "Test"}
                      </button>
                    </div>
                    <p className="text-slate-500 dark:text-slate-400">{sp.setup_instructions}</p>
                    {sp.missing_credentials.length > 0 && (
                      <div className="text-[11px] font-mono text-amber-700 dark:text-amber-300">
                        Needs: {sp.missing_credentials.join(", ")}
                      </div>
                    )}
                    {test && (
                      <div
                        className={`text-[11px] rounded px-2 py-1 ${
                          test.ok
                            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300"
                            : "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300"
                        }`}
                      >
                        {test.detail}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* LLM Providers + Credential Form */}
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-3">
              <h3 className="text-sm font-semibold">AI / LLM Reasoning Providers</h3>
              {(["gemini", "openai", "anthropic"] as const).map((llmName) => {
                const info = data.llm_status.providers[llmName];
                const test = testResults[`llm:${llmName}`];
                return (
                  <div
                    key={llmName}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 flex flex-col gap-1.5 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 font-semibold capitalize">
                        {info?.configured ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        ) : (
                          <AlertCircle className="h-4 w-4 text-slate-400" />
                        )}
                        <span>{llmName}</span>
                        <span className="font-mono text-[11px] font-normal text-slate-500">({info?.model})</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleTest("llm", llmName)}
                        disabled={testingKey === `llm:${llmName}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-[11px] font-medium"
                      >
                        <Play className="h-3 w-3" />
                        {testingKey === `llm:${llmName}` ? "Testing..." : "Test"}
                      </button>
                    </div>
                    {test && (
                      <div
                        className={`text-[11px] rounded px-2 py-1 ${
                          test.ok
                            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300"
                            : "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300"
                        }`}
                      >
                        {test.detail}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <form
              onSubmit={handleSave}
              className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-3"
            >
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-indigo-600" />
                Update Backend Environment Keys
              </h3>
              <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
                {data.keys
                  .filter((k) => k.env_key !== "DATA_RETENTION_DAYS")
                  .map((k) => (
                    <div key={k.env_key} className="space-y-1 text-xs">
                      <div className="flex items-center justify-between">
                        <label className="font-mono font-medium text-slate-700 dark:text-slate-300">
                          {k.env_key}
                        </label>
                        {k.configured ? (
                          <span className="text-[11px] text-emerald-600 dark:text-emerald-400">
                            {k.is_secret ? `Configured (${k.masked_value})` : "Set"}
                          </span>
                        ) : (
                          <span className="text-[11px] text-slate-400">Not set</span>
                        )}
                      </div>
                      <input
                        type={k.is_secret ? "password" : "text"}
                        placeholder={k.is_secret ? "Enter new key to update (leave blank to keep)" : ""}
                        value={formValues[k.env_key] ?? ""}
                        onChange={(e) => setFormValues((prev) => ({ ...prev, [k.env_key]: e.target.value }))}
                        className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs font-mono"
                      />
                    </div>
                  ))}
              </div>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {saving ? "Saving..." : "Save Credentials"}
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
