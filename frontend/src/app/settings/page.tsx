"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Moon, ShieldCheck, Sun, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { GdprReview, PrivacyStatus } from "@/lib/types";
import { useTheme } from "@/components/ThemeProvider";

export default function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const [privacy, setPrivacy] = useState<PrivacyStatus | null>(null);
  const [reviews, setReviews] = useState<GdprReview[]>([]);
  const [retentionDays, setRetentionDays] = useState(90);

  // LIA Review form
  const [purpose, setPurpose] = useState(
    "Prospective international student peer networking research across public German university profiles and official student ambassador directories."
  );
  const [lawfulBasis, setLawfulBasis] = useState("GDPR Art. 6(1)(f) Legitimate Interest (pending legal review)");
  const [balancingNotes, setBalancingNotes] = useState(
    "Strictly minimizes stored data to public academic affiliation and short context snippets; excludes private email/phone/address; enforces human-only outreach."
  );
  const [reviewerName, setReviewerName] = useState("");
  const [legalCompleted, setLegalCompleted] = useState(false);

  const [notice, setNotice] = useState("");

  const loadAll = async () => {
    const [p, r] = await Promise.all([api.getPrivacyStatus(), api.listGdprReviews()]);
    setPrivacy(p);
    setRetentionDays(p.data_retention_days);
    setReviews(r);
  };

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.getPrivacyStatus(), api.listGdprReviews()]).then(([p, r]) => {
      if (cancelled) return;
      setPrivacy(p);
      setRetentionDays(p.data_retention_days);
      setReviews(r);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSaveRetention = async () => {
    const res = await api.updateRetention(retentionDays);
    setNotice(`Data retention window updated to ${res.data_retention_days} days.`);
    await loadAll();
  };

  const handlePurge = async () => {
    if (!window.confirm("Permanently delete all leads and raw results older than the retention policy?")) return;
    const res = await api.purgeExpired();
    setNotice(`Purged ${res.deleted_leads} expired lead(s) and ${res.deleted_raw_results} raw result(s).`);
    await loadAll();
  };

  const handleCreateReview = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createGdprReview({
      purpose,
      lawful_basis: lawfulBasis,
      balancing_test_notes: balancingNotes,
      legal_review_completed: legalCompleted,
      reviewer_name: reviewerName,
    });
    setNotice("GDPR Lawful-Basis & Legitimate Interest Review documented.");
    await loadAll();
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h2 className="text-xl font-bold tracking-tight">Settings, Privacy &amp; GDPR Compliance</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Manage UI theme, data retention policies, expired record deletion, and documented GDPR lawful-basis reviews.
        </p>
      </div>

      {notice && (
        <div className="rounded-xl border border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 p-3 text-xs text-emerald-800 dark:text-emerald-200 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      )}

      {/* Appearance */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-3">
        <h3 className="text-sm font-semibold">Appearance &amp; Theme</h3>
        <div className="flex gap-3">
          <button
            onClick={() => setTheme("light")}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl border text-xs font-medium ${
              theme === "light"
                ? "border-indigo-600 bg-indigo-50 text-indigo-700"
                : "border-slate-200 dark:border-slate-700"
            }`}
          >
            <Sun className="h-4 w-4" /> Light Mode
          </button>
          <button
            onClick={() => setTheme("dark")}
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl border text-xs font-medium ${
              theme === "dark"
                ? "border-indigo-500 bg-indigo-950/60 text-indigo-300"
                : "border-slate-200 dark:border-slate-700"
            }`}
          >
            <Moon className="h-4 w-4" /> Dark Mode
          </button>
        </div>
      </section>

      {/* Data Retention & Privacy Guardrails */}
      {privacy && (
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-4">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-600" />
            <h3 className="text-sm font-semibold">Privacy-by-Design &amp; Data Retention Controls</h3>
          </div>

          <ul className="list-disc pl-5 space-y-1 text-xs text-slate-600 dark:text-slate-400">
            {privacy.guardrails.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>

          <div className="flex flex-wrap items-end gap-4 pt-2 border-t border-slate-200 dark:border-slate-800 text-xs">
            <div className="space-y-1">
              <label className="font-medium">Data Retention Window (Days)</label>
              <input
                type="number"
                min={1}
                max={3650}
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value) || 90)}
                className="block w-36 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5"
              />
            </div>
            <button
              onClick={handleSaveRetention}
              className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-medium"
            >
              Update Policy
            </button>
            <button
              onClick={handlePurge}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-300 dark:border-rose-800 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 font-medium"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Purge Expired Leads ({privacy.expired_leads_count})
            </button>
          </div>
        </section>
      )}

      {/* Documented GDPR Lawful-Basis & LIA Review */}
      <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#0f1623] p-5 space-y-4">
        <div>
          <h3 className="text-sm font-semibold">Documented Lawful-Basis &amp; Legitimate Interest Review (GDPR)</h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Public availability of a profile does not automatically establish a lawful basis under GDPR. Record your Legitimate Interest Assessment (LIA) and complete formal legal review prior to organizational deployment.
          </p>
        </div>

        <form onSubmit={handleCreateReview} className="space-y-3 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="font-medium">Lawful Basis</label>
              <input
                type="text"
                value={lawfulBasis}
                onChange={(e) => setLawfulBasis(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2"
              />
            </div>
            <div className="space-y-1">
              <label className="font-medium">Reviewer / Data Controller Name</label>
              <input
                type="text"
                placeholder="e.g., Compliance Officer / Researcher"
                value={reviewerName}
                onChange={(e) => setReviewerName(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2"
              />
            </div>
          </div>

          <div className="space-y-1">
            <label className="font-medium">Processing Purpose</label>
            <textarea
              rows={2}
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2"
            />
          </div>

          <div className="space-y-1">
            <label className="font-medium">Balancing Test &amp; Data Minimization Notes</label>
            <textarea
              rows={2}
              value={balancingNotes}
              onChange={(e) => setBalancingNotes(e.target.value)}
              required
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2"
            />
          </div>

          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={legalCompleted}
              onChange={(e) => setLegalCompleted(e.target.checked)}
              className="rounded text-indigo-600"
            />
            <span>Formal legal counsel review completed</span>
          </label>

          <div>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-indigo-600 hover:opacity-90 text-white font-medium"
            >
              Record Lawful-Basis Review
            </button>
          </div>
        </form>

        {reviews.length > 0 && (
          <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2.5">
            {reviews.map((rev) => (
              <div
                key={rev.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 text-xs space-y-1 bg-slate-50/70 dark:bg-slate-900/40"
              >
                <div className="flex justify-between font-semibold">
                  <span>{rev.lawful_basis}</span>
                  <span className={rev.legal_review_completed ? "text-emerald-600" : "text-amber-600"}>
                    {rev.legal_review_completed ? "Legal Review Signed Off" : "Pending Legal Counsel Review"}
                  </span>
                </div>
                <p className="text-slate-700 dark:text-slate-300">{rev.purpose}</p>
                <p className="text-slate-500">{rev.balancing_test_notes}</p>
                <div className="text-[11px] text-slate-400">
                  Reviewer: {rev.reviewer_name || "Unspecified"} · {rev.created_at.slice(0, 10)}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
