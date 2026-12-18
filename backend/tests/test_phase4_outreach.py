"""Phase 4 tests: personalized outreach generation, 280-char LinkedIn cap, and insufficient-context handling."""

from __future__ import annotations

import pytest

from app.pipeline.outreach import LINKEDIN_MAX_CHARS, OutreachGenerator, enforce_linkedin_limit
from app.pipeline.verifier import VerifiedProfile


@pytest.mark.asyncio
async def test_linkedin_draft_enforces_280_char_limit_and_uses_real_detail(isolated_env):
    gen = OutreachGenerator()
    profile = VerifiedProfile(
        name_or_username="Maximilian Alexander Von-Berger-Superlonglastname",
        university="Technical University of Munich (TUM)",
        program_degree="M.Sc. Computer Science",
        student_status="Current Student",
        verification_status="Verified",
        publication_date="2026-01-15",
        evidence_summary="Current M.Sc. Computer Science student at TUM working as a Werkstudent in Robotics and sharing coursework insights.",
        verification_details={"mentions_target_university": True, "program_identifiable": True},
    )
    res = await gen.generate(
        profile,
        platform="LinkedIn",
        target_program="M.Sc. Computer Science",
        use_llm=False,
    )
    assert res.needs_human_review is False
    assert len(res.message) <= LINKEDIN_MAX_CHARS
    assert "TUM" in res.message or "Munich" in res.message
    assert "Werkstudent" in res.message


def test_enforce_linkedin_limit_truncates_cleanly():
    long_msg = (
        "Hi there! I noticed your incredible public research profile at Technical University of Munich "
        "in M.Sc. Computer Science and wanted to reach out respectfully because I am exploring similar "
        "programs in Germany for the upcoming winter semester and would genuinely appreciate hearing about "
        "your coursework, research projects, and student life in Munich if you have a spare moment."
    )
    capped = enforce_linkedin_limit(long_msg)
    assert len(capped) <= LINKEDIN_MAX_CHARS
    assert not capped.endswith("  ")


@pytest.mark.asyncio
async def test_ambassador_and_insufficient_context_handling(isolated_env):
    gen = OutreachGenerator()

    amb = VerifiedProfile(
        name_or_username="Elena Rossi",
        university="RWTH Aachen University",
        program_degree="M.Sc. Media Informatics",
        student_status="Official Ambassador",
        verification_status="Verified",
        publication_date="Unknown",
        evidence_summary="Official international student ambassador for RWTH Aachen helping prospective students.",
        verification_details={"mentions_target_university": True},
    )
    res_amb = await gen.generate(amb, platform="University Website", target_program="M.Sc. Media Informatics", use_llm=False)
    assert res_amb.needs_human_review is False
    assert "ambassador" in res_amb.message.lower()

    unverified = VerifiedProfile(
        name_or_username="Unknown",
        university="Unknown",
        program_degree="Unknown",
        student_status="Unknown",
        verification_status="Unverified",
        publication_date="Unknown",
        evidence_summary="Short text",
        verification_details={"mentions_target_university": False},
    )
    res_unv = await gen.generate(unverified, platform="LinkedIn", target_program="M.Sc. Computer Science", use_llm=False)
    assert res_unv.needs_human_review is True
    assert "Needs Human Review" in res_unv.message
