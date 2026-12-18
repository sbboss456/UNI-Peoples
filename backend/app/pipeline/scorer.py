"""Evidence-based Relevance Scoring Engine (1-10 weighted rubric + explanation)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.ai.llm_client import LLMClient
from app.ai.prompt_loader import load_prompt
from app.db.models import StudentStatus, VerificationStatus
from app.pipeline.verifier import VerifiedProfile
from app.privacy.sanitizer import sanitize_text


@dataclass
class RelevanceScoreResult:
    match_score: int
    score_breakdown: dict[str, int]
    match_reason: str


class RelevanceScorer:
    """Computes explainable 1-10 match scores using the 5-part rubric."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def score(
        self,
        profile: VerifiedProfile,
        *,
        target_university_name: str,
        target_program_name: str,
        use_llm: bool = True,
    ) -> RelevanceScoreResult:
        det = self._deterministic_score(profile, target_university_name, target_program_name)

        if not (use_llm and self.llm.is_configured()):
            return det

        try:
            prompt = load_prompt(
                "relevance_scoring",
                target_university=target_university_name,
                target_program=target_program_name,
                verification_status=profile.verification_status,
                profile_json=json.dumps(
                    {
                        "name_or_username": profile.name_or_username,
                        "university": profile.university,
                        "program_degree": profile.program_degree,
                        "student_status": profile.student_status,
                        "checks": profile.verification_details,
                    },
                    ensure_ascii=False,
                ),
                evidence_snippet=profile.evidence_summary,
            )
            ai_data = await self.llm.generate_json(prompt, temperature=0.1, timeout=25.0)
            if not isinstance(ai_data, dict):
                return det
            return self._constrain_ai_score(ai_data, profile, det)
        except Exception:
            return det

    def _deterministic_score(
        self,
        profile: VerifiedProfile,
        target_university_name: str,
        target_program_name: str,
    ) -> RelevanceScoreResult:
        checks = profile.verification_details

        # 1. University match (0-2)
        uni_pts = 2 if checks.get("mentions_target_university") and profile.university != "Unknown" else 0

        # 2. Academic program match (0-3)
        if checks.get("program_identifiable") and profile.program_degree != "Unknown":
            prog_pts = 3 if target_program_name.lower() in profile.program_degree.lower() else 2
        elif profile.student_status == StudentStatus.OFFICIAL_AMBASSADOR.value and uni_pts == 2:
            prog_pts = 2
        else:
            prog_pts = 0

        # 3. Current student / recent graduate / official ambassador status (0-2)
        if profile.student_status in {
            StudentStatus.OFFICIAL_AMBASSADOR.value,
            StudentStatus.CURRENT_STUDENT.value,
            StudentStatus.RECENT_ALUMNI.value,
        }:
            status_pts = 2
        elif profile.student_status == StudentStatus.COMMUNITY_POSTER.value and checks.get("current_or_recent_student"):
            status_pts = 1
        else:
            status_pts = 0

        # 4. Relevant public discussions or activity (0-2)
        if checks.get("sufficient_connection_evidence") and len(profile.evidence_summary) >= 60:
            activity_pts = 2
        elif checks.get("mentions_target_university") and len(profile.evidence_summary) >= 30:
            activity_pts = 1
        else:
            activity_pts = 0

        # 5. Useful prospective-student information (0-1)
        prospective_pts = 1 if checks.get("provides_prospective_info") else 0

        total = uni_pts + prog_pts + status_pts + activity_pts + prospective_pts

        # Strict anti-assumption guardrails
        if profile.verification_status == VerificationStatus.UNVERIFIED.value:
            total = min(total, 4)
        if uni_pts == 0:
            total = min(total, 3)

        final_score = max(1, min(10, total))

        reason = self._build_reason(
            final_score,
            profile=profile,
            target_university=target_university_name,
            uni_pts=uni_pts,
            prog_pts=prog_pts,
            status_pts=status_pts,
        )

        return RelevanceScoreResult(
            match_score=final_score,
            score_breakdown={
                "university_match": uni_pts,
                "program_match": prog_pts,
                "status_match": status_pts,
                "activity_match": activity_pts,
                "prospective_info_match": prospective_pts,
            },
            match_reason=reason,
        )

    def _constrain_ai_score(
        self,
        ai_data: dict[str, Any],
        profile: VerifiedProfile,
        det: RelevanceScoreResult,
    ) -> RelevanceScoreResult:
        def clamp(val: Any, hi: int, fallback: int) -> int:
            try:
                return max(0, min(hi, int(val)))
            except (TypeError, ValueError):
                return fallback

        uni_pts = clamp(ai_data.get("university_match"), 2, det.score_breakdown["university_match"])
        # Never allow AI to award university match if university is Unknown
        if profile.university == "Unknown":
            uni_pts = 0

        prog_pts = clamp(ai_data.get("program_match"), 3, det.score_breakdown["program_match"])
        if profile.program_degree == "Unknown" and profile.student_status != StudentStatus.OFFICIAL_AMBASSADOR.value:
            prog_pts = min(prog_pts, 1)

        status_pts = clamp(ai_data.get("status_match"), 2, det.score_breakdown["status_match"])
        activity_pts = clamp(ai_data.get("activity_match"), 2, det.score_breakdown["activity_match"])
        prospective_pts = clamp(ai_data.get("prospective_info_match"), 1, det.score_breakdown["prospective_info_match"])

        total = uni_pts + prog_pts + status_pts + activity_pts + prospective_pts
        if profile.verification_status == VerificationStatus.UNVERIFIED.value:
            total = min(total, 4)
        if uni_pts == 0:
            total = min(total, 3)

        final_score = max(1, min(10, total))
        reason = sanitize_text(str(ai_data.get("match_reason") or det.match_reason))[:320] or det.match_reason

        return RelevanceScoreResult(
            match_score=final_score,
            score_breakdown={
                "university_match": uni_pts,
                "program_match": prog_pts,
                "status_match": status_pts,
                "activity_match": activity_pts,
                "prospective_info_match": prospective_pts,
            },
            match_reason=reason,
        )

    def _build_reason(
        self,
        score: int,
        *,
        profile: VerifiedProfile,
        target_university: str,
        uni_pts: int,
        prog_pts: int,
        status_pts: int,
    ) -> str:
        tier = (
            "Excellent match"
            if score >= 9
            else "Strong match"
            if score >= 7
            else "Moderate match"
            if score >= 5
            else "Weak match"
            if score >= 3
            else "Poor match"
        )
        parts: list[str] = []
        if profile.student_status == StudentStatus.OFFICIAL_AMBASSADOR.value:
            parts.append(f"Official student ambassador associated with {target_university}.")
        elif status_pts >= 2:
            parts.append(f"{profile.student_status} at {profile.university}.")
        elif uni_pts > 0:
            parts.append(f"Public mention of {profile.university} without fully confirmed student status.")
        else:
            parts.append("Target university affiliation could not be confirmed from retrieved evidence.")

        if prog_pts >= 2:
            parts.append(f"Relevant to {profile.program_degree}.")
        if profile.verification_details.get("provides_prospective_info"):
            parts.append("Contains useful prospective-student context.")

        return f"{tier} ({score}/10): " + " ".join(parts)
