"""Personalized Outreach Generation Engine (strictly draft-only, never auto-sends)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ai.llm_client import LLMClient
from app.ai.prompt_loader import load_prompt
from app.db.models import StudentStatus, VerificationStatus
from app.pipeline.verifier import VerifiedProfile
from app.privacy.sanitizer import sanitize_text

LINKEDIN_MAX_CHARS = 280


@dataclass
class OutreachDraftResult:
    message: str
    referenced_detail: str
    needs_human_review: bool


def enforce_linkedin_limit(text: str, max_chars: int = LINKEDIN_MAX_CHARS) -> str:
    """Strictly enforce LinkedIn's 280-character connection note limit cleanly at word/sentence boundaries."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    # Try cutting at last sentence end before max_chars
    window = cleaned[:max_chars]
    for sep in (". ", "! ", "? "):
        idx = window.rfind(sep)
        if idx >= 120:
            return window[: idx + 1].strip()
    # Otherwise trim cleanly at last space and end with ellipsis
    cut = window[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}…"


def _extract_verifiable_topic(snippet: str) -> str:
    low = snippet.lower()
    topic_map = [
        ("werkstudent", "working as a Werkstudent"),
        ("working student", "working as a working student"),
        ("research assistant", "your research assistant work"),
        ("hiwi", "your HiWi research experience"),
        ("coursework", "your insights on coursework"),
        ("accommodation", "your accommodation tips"),
        ("housing", "your student housing tips"),
        ("admission", "your admission experience"),
        ("ambassador", "your student ambassador role"),
        ("buddy", "your buddy program role"),
        ("mentor", "your student mentoring role"),
    ]
    for kw, phrase in topic_map:
        if kw in low:
            return phrase
    return ""


class OutreachGenerator:
    """Drafts short, respectful, human-reviewed outreach messages grounded in public context."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def generate(
        self,
        profile: VerifiedProfile,
        *,
        platform: str,
        target_program: str,
        undergrad_field: str = "",
        research_interests: str = "",
        use_llm: bool = True,
    ) -> OutreachDraftResult:
        # Insufficient public context -> require human review instead of inventing details
        if (
            profile.verification_status == VerificationStatus.UNVERIFIED.value
            or profile.university == "Unknown"
            or len(profile.evidence_summary.strip()) < 25
        ):
            return OutreachDraftResult(
                message=(
                    "[Needs Human Review — Insufficient verified public context to personalize safely. "
                    "Please inspect the source URL manually before drafting.]"
                ),
                referenced_detail="",
                needs_human_review=True,
            )

        if use_llm and self.llm.is_configured():
            try:
                prompt = load_prompt(
                    "outreach_generation",
                    name_or_username=profile.name_or_username,
                    university=profile.university,
                    program_degree=profile.program_degree,
                    student_status=profile.student_status,
                    platform=platform,
                    verification_status=profile.verification_status,
                    evidence_snippet=profile.evidence_summary,
                    target_program=target_program,
                    undergrad_field=undergrad_field or "Not specified",
                    research_interests=research_interests or "Not specified",
                )
                ai_data = await self.llm.generate_json(prompt, temperature=0.35, timeout=25.0)
                if isinstance(ai_data, dict):
                    needs_rev = bool(ai_data.get("needs_human_review", False))
                    msg = sanitize_text(str(ai_data.get("message") or "")).strip()
                    ref = sanitize_text(str(ai_data.get("referenced_detail") or "")).strip()
                    if msg:
                        if platform == "LinkedIn":
                            msg = enforce_linkedin_limit(msg)
                        return OutreachDraftResult(
                            message=msg,
                            referenced_detail=ref,
                            needs_human_review=needs_rev,
                        )
            except Exception:
                pass

        return self._deterministic_draft(profile, platform=platform, target_program=target_program)

    def _deterministic_draft(
        self,
        profile: VerifiedProfile,
        *,
        platform: str,
        target_program: str,
    ) -> OutreachDraftResult:
        uni_short = re.sub(r"\s*\([^)]*\)", "", profile.university).strip()
        first_name = ""
        if (
            profile.name_or_username != "Unknown"
            and not profile.name_or_username.startswith(("u/", "@"))
        ):
            first_name = profile.name_or_username.split()[0]

        greeting = f"Hi {first_name}!" if first_name else "Hi!"
        prog_mention = (
            profile.program_degree
            if profile.program_degree != "Unknown" and "Unknown" not in profile.program_degree
            else target_program
        )
        topic = _extract_verifiable_topic(profile.evidence_summary)

        # Official Ambassador template
        if profile.student_status == StudentStatus.OFFICIAL_AMBASSADOR.value or platform == "University Website":
            detail = f"student ambassador program at {uni_short}"
            msg = (
                f"Hello{f' {first_name}' if first_name else ''}! I found your profile through {uni_short}'s "
                f"student ambassador program. I'm considering applying to {target_program} and would appreciate "
                f"any brief advice you might be comfortable sharing."
            )
            return OutreachDraftResult(message=sanitize_text(msg), referenced_detail=detail, needs_human_review=False)

        # LinkedIn connection note (strictly <= 280 chars)
        if platform == "LinkedIn":
            if topic:
                detail = f"{prog_mention} at {uni_short} and {topic}"
                msg = (
                    f"{greeting} I noticed you're in {prog_mention} at {uni_short} and saw {topic}. "
                    f"I'm exploring similar programs in Germany and would love to hear about your experience if you're open to connecting."
                )
            elif profile.student_status == StudentStatus.RECENT_ALUMNI.value:
                detail = f"alumni of {prog_mention} at {uni_short}"
                msg = (
                    f"{greeting} I saw you graduated from {prog_mention} at {uni_short}. "
                    f"I'm planning to apply in Germany and would appreciate connecting to learn briefly from your experience."
                )
            else:
                detail = f"{prog_mention} at {uni_short}"
                msg = (
                    f"{greeting} I noticed you're studying {prog_mention} at {uni_short}. "
                    f"I'm exploring master's programs in Germany and would love to hear about your experience if you're open to connecting."
                )
            return OutreachDraftResult(
                message=enforce_linkedin_limit(sanitize_text(msg)),
                referenced_detail=detail,
                needs_human_review=False,
            )

        # Reddit / Instagram / YouTube / GitHub / Personal Website
        if platform == "Reddit":
            detail = f"post mentioning {uni_short}"
            topic_clause = f" and found your notes on {topic}" if topic else ""
            msg = (
                f"Hey! I came across your Reddit post about {uni_short}{topic_clause}. "
                f"I'm researching {target_program} in Germany and found your perspective really helpful. "
                f"Would you mind sharing a little about the coursework or student life?"
            )
            needs_rev = profile.verification_status == VerificationStatus.PARTIALLY_VERIFIED.value and not topic
            return OutreachDraftResult(
                message=sanitize_text(msg),
                referenced_detail=detail,
                needs_human_review=needs_rev,
            )

        if platform == "GitHub":
            detail = f"GitHub profile mentioning {uni_short}"
            msg = (
                f"{greeting} I came across your public GitHub profile mentioning {uni_short}"
                f"{f' ({prog_mention})' if prog_mention != target_program else ''}. "
                f"I'm preparing to apply for {target_program} in Germany and would appreciate any brief thoughts on the program."
            )
            return OutreachDraftResult(message=sanitize_text(msg), referenced_detail=detail, needs_human_review=False)

        detail = f"public {platform} post about {uni_short}"
        msg = (
            f"Hey! I saw your public {platform} post about {uni_short}. "
            f"I'm researching {target_program} in Germany and found it helpful—would you be open to sharing any quick tips on the student experience?"
        )
        return OutreachDraftResult(message=sanitize_text(msg), referenced_detail=detail, needs_human_review=False)
