"""Profile Verification Engine with strict anti-hallucination guardrails."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from app.ai.llm_client import LLMClient
from app.ai.prompt_loader import load_prompt
from app.db.models import StudentStatus, VerificationStatus
from app.privacy.sanitizer import sanitize_text
from app.search.base import RawSearchResult

FIRST_PERSON_STUDENT_RE = re.compile(
    r"\b(?:i am studying|i'm studying|i study at|i'm a master|i am a master|my master|pursuing my|enrolled at|studying at|i graduated from|graduated in|mein studium|ich studiere|student ambassador|buddy program|peer mentor)\b",
    re.IGNORECASE,
)

CURRENT_STUDENT_HINTS_RE = re.compile(
    r"\b(?:current student|master's student|masters student|master student|m\.sc\. student|student at|studying|pursuing|werkstudent|working student|research assistant|hiwi|masterstudent|studierende|enrolled)\b",
    re.IGNORECASE,
)

ALUMNI_HINTS_RE = re.compile(
    r"\b(?:alumni|alumnus|alumna|recent graduate|graduated|former student|absolvent|class of 202[2-6])\b",
    re.IGNORECASE,
)

AMBASSADOR_HINTS_RE = re.compile(
    r"\b(?:student ambassador|international ambassador|ambassador|buddy program|buddy programme|peer mentor|studentenbotschafter|chat with a student)\b",
    re.IGNORECASE,
)

PROSPECTIVE_INFO_HINTS_RE = re.compile(
    r"\b(?:coursework|curriculum|admission|admit|application|werkstudent|accommodation|housing|dorm|tuition|visa|experience|modules|exams|campus|advice|tips|semester|thesis)\b",
    re.IGNORECASE,
)

RECENT_YEAR_RE = re.compile(r"\b(202[3-7])\b")


@dataclass
class VerifiedProfile:
    name_or_username: str
    university: str
    program_degree: str
    student_status: str
    verification_status: str
    publication_date: str
    evidence_summary: str
    verification_details: dict[str, Any]


def _extract_name_conservatively(raw: RawSearchResult) -> str:
    if raw.author_hint and raw.author_hint.strip() and raw.author_hint.lower() != "unknown":
        return raw.author_hint.strip()[:100]

    if raw.platform == "LinkedIn":
        # Typical search result title: "Max Mustermann - M.Sc. Informatics - TUM | LinkedIn"
        title_clean = re.sub(r"\s*[\|\-–]\s*LinkedIn.*$", "", raw.title, flags=re.IGNORECASE).strip()
        parts = re.split(r"\s+[\-–\|]\s+", title_clean)
        if parts and 2 <= len(parts[0].split()) <= 5 and len(parts[0]) <= 60:
            candidate = parts[0].strip()
            if not any(w in candidate.lower() for w in ("linkedin", "profiles", "jobs", "search")):
                return candidate
        # Fallback to slug if /in/<slug>
        path = urlparse(raw.source_url).path.strip("/")
        if path.startswith("in/"):
            slug = path.split("/")[1]
            slug_clean = re.sub(r"-[0-9a-f]{6,}$", "", slug)
            return slug_clean.replace("-", " ").title()[:80]

    if raw.platform == "Reddit":
        m = re.search(r"\bu/([A-Za-z0-9_-]{3,30})", raw.snippet + " " + raw.author_hint)
        if m:
            return f"u/{m.group(1)}"

    if raw.platform == "GitHub":
        login = (raw.extra_metadata or {}).get("login")
        if login:
            return f"@{login}"

    if raw.platform == "University Website" and raw.title:
        head = re.split(r"\s+[\-–\|]\s+", raw.title)[0].strip()
        if 2 <= len(head.split()) <= 4 and len(head) <= 50:
            return head

    return "Unknown"


class ProfileVerifier:
    """Evaluates raw public search results strictly against retrieved evidence."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def verify(
        self,
        raw: RawSearchResult,
        *,
        target_university: dict[str, Any],
        target_program: dict[str, Any],
        degree_level: str,
        use_llm: bool = True,
    ) -> VerifiedProfile:
        deterministic = self._deterministic_verify(
            raw,
            target_university=target_university,
            target_program=target_program,
            degree_level=degree_level,
        )

        if not (use_llm and self.llm.is_configured()):
            return deterministic

        try:
            prompt = load_prompt(
                "evidence_verification",
                university_name=target_university["name"],
                aliases=", ".join(target_university.get("aliases") or []),
                program_name=target_program["name"],
                degree_level=degree_level,
                platform=raw.platform,
                source_url=raw.source_url,
                title=raw.title,
                snippet=raw.snippet,
                author_hint=raw.author_hint or "Unknown",
                published_date=raw.published_date or "Unknown",
            )
            ai_data = await self.llm.generate_json(prompt, temperature=0.1, timeout=30.0)
            if not isinstance(ai_data, dict):
                return deterministic
            return self._merge_with_guardrails(ai_data, deterministic, raw, target_university)
        except Exception:
            return deterministic

    def _deterministic_verify(
        self,
        raw: RawSearchResult,
        *,
        target_university: dict[str, Any],
        target_program: dict[str, Any],
        degree_level: str,
    ) -> VerifiedProfile:
        combined = f"{raw.title} {raw.snippet} {raw.source_url}".lower()
        aliases = [a.lower() for a in (target_university.get("aliases") or []) if a.strip()]
        aliases.append(target_university["name"].lower())
        domain = (target_university.get("official_domain") or "").lower().strip()

        mentions_uni = any(
            re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", combined)
            for alias in aliases
            if len(alias) >= 2
        ) or (bool(domain) and domain in urlparse(raw.source_url).netloc.lower())

        prog_name = target_program["name"]
        dept_keywords = [k.lower() for k in (target_program.get("department_keywords") or []) if k.strip()]
        prog_core = re.sub(r"^(?:m\.?sc\.?|b\.?sc\.?|ph\.?d\.?)\s+", "", prog_name, flags=re.IGNORECASE).lower()
        if prog_core and prog_core not in dept_keywords:
            dept_keywords.insert(0, prog_core)

        program_identifiable = any(kw in combined for kw in dept_keywords)

        is_ambassador = (
            raw.platform == "University Website"
            and (
                bool((raw.extra_metadata or {}).get("official_ambassador_page"))
                or bool(AMBASSADOR_HINTS_RE.search(combined))
            )
        ) or bool(AMBASSADOR_HINTS_RE.search(combined) and domain and domain in raw.source_url.lower())

        has_current_hint = bool(CURRENT_STUDENT_HINTS_RE.search(combined))
        has_alumni_hint = bool(ALUMNI_HINTS_RE.search(combined))
        has_first_person = bool(FIRST_PERSON_STUDENT_RE.search(combined))

        # Reddit anti-assumption rule: commenting on r/tum does NOT prove attendance without explicit student claim!
        if raw.platform == "Reddit":
            current_or_recent = has_first_person and mentions_uni
        else:
            current_or_recent = is_ambassador or has_current_hint or has_alumni_hint

        if is_ambassador:
            student_status = StudentStatus.OFFICIAL_AMBASSADOR.value
        elif has_current_hint and (raw.platform != "Reddit" or has_first_person):
            student_status = StudentStatus.CURRENT_STUDENT.value
        elif has_alumni_hint and (raw.platform != "Reddit" or has_first_person):
            student_status = StudentStatus.RECENT_ALUMNI.value
        elif raw.platform in {"Reddit", "YouTube", "Instagram"} and mentions_uni:
            student_status = StudentStatus.COMMUNITY_POSTER.value
        else:
            student_status = StudentStatus.UNKNOWN.value

        pub_date = raw.published_date if raw.published_date and raw.published_date != "Unknown" else "Unknown"
        if pub_date == "Unknown":
            yr_match = RECENT_YEAR_RE.search(raw.title + " " + raw.snippet)
            reasonably_recent = bool(yr_match)
        else:
            reasonably_recent = bool(RECENT_YEAR_RE.search(pub_date)) or ("2022" in pub_date)

        provides_prospective_info = bool(PROSPECTIVE_INFO_HINTS_RE.search(combined)) or is_ambassador

        extracted_name = _extract_name_conservatively(raw)
        sufficient_connection = mentions_uni and (
            is_ambassador
            or (raw.platform == "LinkedIn" and (has_current_hint or has_alumni_hint))
            or (raw.platform == "GitHub" and (has_current_hint or has_alumni_hint or program_identifiable))
            or (raw.platform == "Reddit" and has_first_person)
            or (raw.platform in {"YouTube", "Instagram", "Personal Website"} and (has_current_hint or has_first_person))
        )

        if sufficient_connection and (program_identifiable or is_ambassador) and extracted_name != "Unknown":
            verification_status = VerificationStatus.VERIFIED.value
        elif mentions_uni and (program_identifiable or current_or_recent or provides_prospective_info):
            verification_status = VerificationStatus.PARTIALLY_VERIFIED.value
        else:
            verification_status = VerificationStatus.UNVERIFIED.value

        # Anti-hallucination: never invent university or program if not grounded in evidence
        verified_uni = target_university["name"] if mentions_uni else "Unknown"
        verified_prog = prog_name if program_identifiable else (
            f"{degree_level} (Program Unknown)" if (has_current_hint or is_ambassador) and "master" in combined else "Unknown"
        )

        evidence_summary = sanitize_text((raw.snippet or raw.title)[:280]) or "Retrieved public search snippet."

        notes_parts = []
        notes_parts.append("Mentions target university" if mentions_uni else "No explicit target university mention")
        notes_parts.append("Program keywords matched" if program_identifiable else "Specific program not confirmed")
        if raw.platform == "Reddit" and not has_first_person:
            notes_parts.append("Community post lacks explicit self-reported affiliation")

        return VerifiedProfile(
            name_or_username=extracted_name,
            university=verified_uni,
            program_degree=verified_prog,
            student_status=student_status,
            verification_status=verification_status,
            publication_date=pub_date,
            evidence_summary=evidence_summary,
            verification_details={
                "mentions_target_university": mentions_uni,
                "program_identifiable": program_identifiable,
                "current_or_recent_student": current_or_recent,
                "reasonably_recent": reasonably_recent,
                "provides_prospective_info": provides_prospective_info,
                "sufficient_connection_evidence": sufficient_connection,
                "notes": "; ".join(notes_parts),
            },
        )

    def _merge_with_guardrails(
        self,
        ai_data: dict[str, Any],
        det: VerifiedProfile,
        raw: RawSearchResult,
        target_university: dict[str, Any],
    ) -> VerifiedProfile:
        """Apply strict anti-hallucination bounds on top of LLM extraction."""
        checks_raw = ai_data.get("checks") if isinstance(ai_data.get("checks"), dict) else {}

        # Enforce deterministic evidence reality for university presence & publication date
        mentions_uni = det.verification_details["mentions_target_university"]
        program_ok = bool(checks_raw.get("program_identifiable", det.verification_details["program_identifiable"]))
        if not det.verification_details["program_identifiable"] and raw.snippet == "":
            program_ok = False

        name = sanitize_text(str(ai_data.get("name_or_username") or "")).strip() or det.name_or_username
        if not name or name.lower() in {"none", "n/a", "null"}:
            name = "Unknown"

        uni = target_university["name"] if mentions_uni else "Unknown"
        prog = sanitize_text(str(ai_data.get("program_degree") or "")).strip() or det.program_degree
        if not program_ok and det.program_degree == "Unknown":
            prog = "Unknown"

        allowed_statuses = {s.value for s in StudentStatus}
        ai_status = str(ai_data.get("student_status") or "").strip()
        student_status = ai_status if ai_status in allowed_statuses else det.student_status

        # Reddit safeguard: never let AI upgrade a casual commenter to Current Student without deterministic/checks proof
        if raw.platform == "Reddit" and not det.verification_details["current_or_recent_student"]:
            if student_status in {StudentStatus.CURRENT_STUDENT.value, StudentStatus.RECENT_ALUMNI.value}:
                student_status = StudentStatus.COMMUNITY_POSTER.value

        allowed_verif = {v.value for v in VerificationStatus}
        ai_verif = str(ai_data.get("verification_status") or "").strip()
        verif_status = ai_verif if ai_verif in allowed_verif else det.verification_status
        if not mentions_uni:
            verif_status = VerificationStatus.UNVERIFIED.value
        elif raw.platform == "Reddit" and not det.verification_details["current_or_recent_student"]:
            if verif_status == VerificationStatus.VERIFIED.value:
                verif_status = VerificationStatus.PARTIALLY_VERIFIED.value

        # Anti-hallucination: never trust an invented publication date if metadata had Unknown and snippet doesn't contain it
        ai_pub = str(ai_data.get("publication_date") or "Unknown").strip()
        if raw.published_date != "Unknown":
            pub_date = raw.published_date
        elif ai_pub != "Unknown" and ai_pub in (raw.title + " " + raw.snippet):
            pub_date = ai_pub[:32]
        else:
            pub_date = "Unknown"

        evidence_summary = sanitize_text(str(ai_data.get("evidence_summary") or det.evidence_summary))[:280]

        merged_checks = {
            "mentions_target_university": mentions_uni,
            "program_identifiable": program_ok,
            "current_or_recent_student": bool(
                checks_raw.get("current_or_recent_student", det.verification_details["current_or_recent_student"])
            ),
            "reasonably_recent": bool(
                checks_raw.get("reasonably_recent", det.verification_details["reasonably_recent"])
            ),
            "provides_prospective_info": bool(
                checks_raw.get("provides_prospective_info", det.verification_details["provides_prospective_info"])
            ),
            "sufficient_connection_evidence": mentions_uni
            and bool(
                checks_raw.get("sufficient_connection_evidence", det.verification_details["sufficient_connection_evidence"])
            ),
            "notes": sanitize_text(str(checks_raw.get("notes") or det.verification_details["notes"]))[:240],
        }

        return VerifiedProfile(
            name_or_username=name,
            university=uni,
            program_degree=prog,
            student_status=student_status,
            verification_status=verif_status,
            publication_date=pub_date,
            evidence_summary=evidence_summary,
            verification_details=merged_checks,
        )
