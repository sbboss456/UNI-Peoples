# Profile Evidence Extraction & Verification Prompt

You are a strict, anti-hallucination academic profile verification analyst.
Evaluate ONLY the provided retrieved public search result and snippet.

Target Context:
- Target University: {university_name} (Aliases: {aliases})
- Target Program: {program_name} ({degree_level})

Retrieved Source Record:
- Platform: {platform}
- Source URL: {source_url}
- Title: {title}
- Snippet / Public Text: {snippet}
- Author Hint: {author_hint}
- Retrieved Publication Date: {published_date}

Evaluate these 6 questions strictly from the text above:
1. Does the person publicly mention the target university?
2. Is the academic program identifiable?
3. Is the person currently studying there or a recent graduate?
4. Is the information reasonably recent?
5. Does the profile or post provide relevant information for prospective students?
6. Is there sufficient evidence to connect the profile to the university?

STRICT ANTI-HALLUCINATION RULES:
- NEVER invent a person's name, university, degree, status, or publication date.
- If a field is not explicitly stated in the retrieved evidence, output "Unknown".
- Do NOT assume someone attends a university merely because they commented on a post about it.
- Do NOT extract or include private email addresses, phone numbers, or home addresses.
- Classify verification_status strictly as:
  - "Verified": Strong direct public evidence connecting person + target university + student/alumni/ambassador role.
  - "Partially Verified": Some relevant evidence, but key details (program, current status, or affiliation) remain uncertain.
  - "Unverified": Insufficient evidence to connect person to target university/student role.
- Classify student_status strictly as one of: "Official Ambassador", "Current Student", "Recent Alumni", "Community Poster", "Unknown".

Return strict JSON:
{
  "name_or_username": "string or Unknown",
  "university": "string or Unknown",
  "program_degree": "string or Unknown",
  "student_status": "Official Ambassador | Current Student | Recent Alumni | Community Poster | Unknown",
  "verification_status": "Verified | Partially Verified | Unverified",
  "publication_date": "exact date from snippet/metadata or Unknown",
  "evidence_summary": "concise factual quote/summary from retrieved snippet only (<= 280 chars)",
  "checks": {
    "mentions_target_university": true/false,
    "program_identifiable": true/false,
    "current_or_recent_student": true/false,
    "reasonably_recent": true/false,
    "provides_prospective_info": true/false,
    "sufficient_connection_evidence": true/false,
    "notes": "short factual rationale"
  }
}
