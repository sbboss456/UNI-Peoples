"""Dynamic, bilingual, anti-duplicate search query generator for university student discovery."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.ai.llm_client import LLMClient
from app.ai.prompt_loader import load_prompt


@dataclass
class GeneratedQuery:
    university_id: str
    university_name: str
    official_domain: str
    subreddits: list[str]
    ambassador_urls: list[str]
    program_name: str
    platform_category: str  # linkedin | ambassador | reddit | youtube_instagram | github_portfolio
    platform_label: str     # Human-readable target label
    query_text: str
    intent_label: str
    priority: int           # Higher = executed earlier (ambassadors prioritized!)


def _strip_degree_prefix(program_name: str) -> str:
    cleaned = re.sub(r"^(?:M\.?Sc\.?|B\.?Sc\.?|M\.?A\.?|B\.?A\.?|Ph\.?D\.?)\s+", "", program_name.strip(), flags=re.IGNORECASE)
    return cleaned.strip() or program_name.strip()


def _normalize_query_tokens(q: str) -> set[str]:
    return set(re.findall(r"[a-z0-9äöüß]+", q.lower()))


def _is_near_duplicate(q1: str, existing: list[GeneratedQuery]) -> bool:
    t1 = _normalize_query_tokens(q1)
    if not t1:
        return True
    q1_low = re.sub(r"\s+", " ", q1.strip().lower())
    for item in existing:
        q2_low = re.sub(r"\s+", " ", item.query_text.strip().lower())
        if q1_low == q2_low:
            return True
        t2 = _normalize_query_tokens(q2_low)
        union = len(t1 | t2)
        if union > 0 and (len(t1 & t2) / union) >= 0.88 and item.platform_category == item.platform_category:
            # Only consider near-duplicate if exact same tokens and exact string structure
            if len(t1 ^ t2) <= 1 and item.query_text.split(" ")[0].lower() == q1.split(" ")[0].lower():
                return True
    return False


class QueryGenerator:
    """Generates non-redundant, multi-platform, bilingual (EN/DE) queries per (university, program)."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def generate_for_job(
        self,
        *,
        universities: list[dict[str, Any]],
        programs: list[dict[str, Any]],
        degree_level: str,
        enabled_platforms: list[str],
        undergrad_field: str = "",
        home_country: str = "",
        research_interests: str = "",
        application_year: str = "",
        use_llm: bool = True,
    ) -> list[GeneratedQuery]:
        all_queries: list[GeneratedQuery] = []
        platforms = set(enabled_platforms or ["linkedin", "ambassador", "reddit", "youtube_instagram", "github_portfolio"])

        for uni in universities:
            for prog in programs:
                batch = self._deterministic_queries(
                    uni=uni,
                    prog=prog,
                    degree_level=degree_level,
                    platforms=platforms,
                    research_interests=research_interests,
                    application_year=application_year,
                )

                if use_llm and self.llm.is_configured():
                    ai_batch = await self._ai_augment_queries(
                        uni=uni,
                        prog=prog,
                        degree_level=degree_level,
                        platforms=platforms,
                        undergrad_field=undergrad_field,
                        home_country=home_country,
                        research_interests=research_interests,
                        application_year=application_year,
                    )
                    batch.extend(ai_batch)

                # Deduplicate within the same (university, program, platform)
                for q in batch:
                    same_scope = [
                        x
                        for x in all_queries
                        if x.university_id == q.university_id
                        and x.platform_category == q.platform_category
                    ]
                    if not _is_near_duplicate(q.query_text, same_scope):
                        all_queries.append(q)

        # Sort by highest priority first (official ambassadors priority 10 first!)
        all_queries.sort(key=lambda item: (-item.priority, item.university_name, item.program_name))
        return all_queries

    def _deterministic_queries(
        self,
        *,
        uni: dict[str, Any],
        prog: dict[str, Any],
        degree_level: str,
        platforms: set[str],
        research_interests: str,
        application_year: str,
    ) -> list[GeneratedQuery]:
        uni_id = uni["id"]
        uni_name = uni["name"]
        aliases: list[str] = uni.get("aliases") or [uni_name]
        # Clean canonical display name without parenthetical abbreviation for quoted exact matches
        base_name = re.sub(r"\s*\([^)]*\)", "", uni_name).strip()
        short_alias = next((a for a in aliases if len(a) <= 18 and a != uni_name), base_name)
        domain = (uni.get("official_domain") or "").strip()
        subreddits = uni.get("subreddits") or ["masters_germany", "studying_in_germany", "germany"]
        ambassador_urls = uni.get("ambassador_urls") or []

        prog_name = prog["name"]
        prog_core = _strip_degree_prefix(prog_name)
        dept_keywords: list[str] = prog.get("department_keywords") or [prog_core]
        alt_kw = next((k for k in dept_keywords if k.lower() != prog_core.lower()), prog_core)

        deg_term = "M.Sc." if "master" in degree_level.lower() else ("PhD" if "phd" in degree_level.lower() else "Bachelor")
        deg_en = "Master's student" if "master" in degree_level.lower() else ("PhD student" if "phd" in degree_level.lower() else "Bachelor student")
        deg_de = "Masterstudent" if "master" in degree_level.lower() else ("Doktorand" if "phd" in degree_level.lower() else "Bachelorstudent")
        year_hint = f' "{application_year.strip()}"' if application_year.strip() else ""
        interest_hint = f' "{research_interests.split(",")[0].strip()}"' if research_interests.strip() else ""

        out: list[GeneratedQuery] = []

        def add(cat: str, label: str, query: str, intent: str, priority: int) -> None:
            out.append(
                GeneratedQuery(
                    university_id=uni_id,
                    university_name=uni_name,
                    official_domain=domain,
                    subreddits=subreddits,
                    ambassador_urls=ambassador_urls,
                    program_name=prog_name,
                    platform_category=cat,
                    platform_label=label,
                    query_text=query.strip(),
                    intent_label=intent,
                    priority=priority,
                )
            )

        # B. Official University Ambassadors (Highest Priority = 10)
        if "ambassador" in platforms:
            if domain:
                add(
                    "ambassador",
                    "University Website",
                    f'site:{domain} ("student ambassador" OR "international student ambassador" OR "Studentenbotschafter")',
                    f"Official {short_alias} student ambassadors",
                    10,
                )
                add(
                    "ambassador",
                    "University Website",
                    f'site:{domain} ("buddy program" OR "buddy programme" OR "peer mentor" OR "chat with a student") "{prog_core}"',
                    f"Official {short_alias} buddy/mentoring program for {prog_core}",
                    10,
                )
                add(
                    "ambassador",
                    "University Website",
                    f'site:{domain} ("international office" OR "mentoring") ("mentor" OR "ambassador" OR "Erfahrungsbericht")',
                    f"Official {short_alias} international office mentors",
                    9,
                )
            else:
                add(
                    "ambassador",
                    "University Website",
                    f'"{base_name}" ("student ambassador" OR "buddy programme" OR "international mentor")',
                    f"Official {short_alias} student ambassadors",
                    10,
                )

        # A. LinkedIn Public X-Ray Search Discovery
        if "linkedin" in platforms:
            add(
                "linkedin",
                "LinkedIn",
                f'site:linkedin.com/in/ "{base_name}" "{prog_core}" ("{deg_term}" OR "{deg_en}" OR "{deg_de}")',
                f"Current {short_alias} {prog_core} students on LinkedIn",
                8,
            )
            add(
                "linkedin",
                "LinkedIn",
                f'site:linkedin.com/in/ "{short_alias}" "{alt_kw}" ("alumni" OR "graduate" OR "Absolvent"){year_hint}',
                f"Recent {short_alias} {alt_kw} graduates on LinkedIn",
                7,
            )
            add(
                "linkedin",
                "LinkedIn",
                f'site:linkedin.com/in/ "{short_alias}" "{prog_core}" ("Werkstudent" OR "Working Student" OR "Research Assistant" OR "HiWi"){interest_hint}',
                f"{short_alias} {prog_core} Werkstudent & research assistants",
                7,
            )
            add(
                "linkedin",
                "LinkedIn",
                f'site:linkedin.com/in/ "{short_alias}" "{deg_term}" "international student" OR "Germany"',
                f"{short_alias} international students on LinkedIn",
                6,
            )

        # C. Reddit & Student Community Discovery
        if "reddit" in platforms:
            add(
                "reddit",
                "Reddit",
                f'site:reddit.com (r/masters_germany OR r/studying_in_germany OR r/germany) "{short_alias}" "{prog_core}"',
                f"Reddit {short_alias} {prog_core} admission & coursework discussions",
                7,
            )
            add(
                "reddit",
                "Reddit",
                f'site:reddit.com "{short_alias}" ("Werkstudent" OR "accommodation" OR "student life" OR "{alt_kw}")',
                f"Reddit {short_alias} student life, Werkstudent & housing",
                6,
            )

        # D. YouTube & Instagram Public Discovery
        if "youtube_instagram" in platforms:
            add(
                "youtube_instagram",
                "YouTube",
                f'site:youtube.com "{short_alias}" ("{prog_core}" OR "studying in Germany" OR "{deg_en}")',
                f"YouTube creators studying at {short_alias}",
                5,
            )
            add(
                "youtube_instagram",
                "Instagram",
                f'site:instagram.com "{short_alias}" ("student" OR "master" OR "Germany" OR "campus")',
                f"Public Instagram student creators at {short_alias}",
                4,
            )

        # E. GitHub, Portfolio & Personal Websites
        if "github_portfolio" in platforms:
            add(
                "github_portfolio",
                "GitHub",
                f'{short_alias} {prog_core}',
                f"GitHub student & researcher profiles at {short_alias}",
                6,
            )
            add(
                "github_portfolio",
                "Personal Website",
                f'site:github.io "{short_alias}" ("{prog_core}" OR "{alt_kw}" OR "{deg_term}"){interest_hint}',
                f"Personal student portfolios at {short_alias}",
                5,
            )

        return out

    async def _ai_augment_queries(
        self,
        *,
        uni: dict[str, Any],
        prog: dict[str, Any],
        degree_level: str,
        platforms: set[str],
        undergrad_field: str,
        home_country: str,
        research_interests: str,
        application_year: str,
    ) -> list[GeneratedQuery]:
        try:
            prompt = load_prompt(
                "query_generation",
                university_name=uni["name"],
                aliases=", ".join(uni.get("aliases") or []),
                official_domain=uni.get("official_domain") or "",
                program_name=prog["name"],
                degree_level=degree_level,
                department_keywords=", ".join(prog.get("department_keywords") or []),
                undergrad_field=undergrad_field or "Not specified",
                home_country=home_country or "Not specified",
                research_interests=research_interests or "Not specified",
                application_year=application_year or "Recent",
            )
            data = await self.llm.generate_json(prompt, temperature=0.25, timeout=25.0)
            if not isinstance(data, list):
                return []

            cat_map = {
                "linkedin": ("linkedin", "LinkedIn"),
                "ambassador": ("ambassador", "University Website"),
                "university": ("ambassador", "University Website"),
                "reddit": ("reddit", "Reddit"),
                "youtube": ("youtube_instagram", "YouTube"),
                "instagram": ("youtube_instagram", "Instagram"),
                "github": ("github_portfolio", "GitHub"),
                "portfolio": ("github_portfolio", "Personal Website"),
            }

            augmented: list[GeneratedQuery] = []
            for entry in data[:6]:
                if not isinstance(entry, dict):
                    continue
                q_text = str(entry.get("query") or "").strip()
                if not q_text or len(q_text) < 8:
                    continue
                raw_plat = str(entry.get("platform") or "").lower()
                matched_cat, matched_label = ("linkedin", "LinkedIn")
                for k, v in cat_map.items():
                    if k in raw_plat:
                        matched_cat, matched_label = v
                        break
                if matched_cat not in platforms:
                    continue
                prio = int(entry.get("priority") or 6)
                prio = max(1, min(9, prio))
                augmented.append(
                    GeneratedQuery(
                        university_id=uni["id"],
                        university_name=uni["name"],
                        official_domain=uni.get("official_domain") or "",
                        subreddits=uni.get("subreddits") or [],
                        ambassador_urls=uni.get("ambassador_urls") or [],
                        program_name=prog["name"],
                        platform_category=matched_cat,
                        platform_label=matched_label,
                        query_text=q_text,
                        intent_label=str(entry.get("intent") or "AI-expanded query")[:140],
                        priority=prio,
                    )
                )
            return augmented
        except Exception:
            # Never fail job planning if optional LLM augmentation times out
            return []
