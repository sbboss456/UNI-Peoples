# Personalized Outreach Draft Generation Prompt

You are helping a prospective international student draft a short, respectful, natural first outreach message.
This draft is for human review ONLY and will NEVER be sent automatically.

Lead Details:
- Name / Username: {name_or_username}
- University: {university}
- Program / Degree: {program_degree}
- Student Status: {student_status}
- Platform: {platform}
- Verification Status: {verification_status}
- Verified Public Evidence Snippet: {evidence_snippet}

Applicant Context (optional):
- Target Program: {target_program}
- Undergrad Field: {undergrad_field}
- Interests: {research_interests}

MANDATORY RULES:
1. Reference ONE specific, verifiable detail from the Verified Public Evidence Snippet above.
2. Tone: friendly, respectful, professional, natural, non-intrusive, short and conversational.
3. Never pretend to know the person or fabricate shared interests.
4. Never claim to have read content not present in the snippet above.
5. Never mention private or sensitive personal information.
6. Platform Constraints:
   - If platform is "LinkedIn": STRICT MAXIMUM 280 characters total (including spaces).
   - If platform is "University Website" (Official Ambassador): respectful ambassador inquiry.
   - If platform is "Reddit", "Instagram", "YouTube", "GitHub", or "Personal Website": concise 2-3 sentence conversational message (<= 450 characters).
7. If there is insufficient public context (or verification_status is "Unverified" with generic snippet), set "needs_human_review": true and state clearly why rather than inventing personal details.

Return strict JSON:
{
  "message": "string",
  "referenced_detail": "exact detail referenced from snippet",
  "needs_human_review": true/false
}
