"""
agents/analysis_agent.py
--------------------------
Takes raw scraped findings and turns them into structured insight via
the LLM: deduplication, conflict resolution, ranking, and -- critically
-- generating *insights* rather than restating facts. This is the
"Phase 4: Multi-Step Reasoning" step from the project spec.
"""

import json
from typing import List, Optional

from llm_client import LLMClient
from logger import get_logger

logger = get_logger(__name__)


class AnalysisAgent:
    """Synthesizes raw scraped text into structured, deduplicated insight."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def synthesize(
        self,
        company_name: str,
        raw_pages: List[dict],
        role: Optional[str] = None,
        reddit_threads: Optional[List[dict]] = None,
    ) -> dict:
        """
        Combine all raw findings into a single structured JSON object
        covering company overview, products, culture, news, etc.

        raw_pages: list of {"url", "title", "text"} from ScrapingAgent
        reddit_threads: list of {"title", "url", "selftext"}
        """
        combined_source_text = self._build_source_dump(raw_pages, reddit_threads)

        system_prompt = (
            "You are a meticulous research analyst preparing a company "
            "briefing. You are given raw, messy text scraped from multiple "
            "web sources about a company. Your job is to extract, "
            "deduplicate, and reconcile this into clean structured "
            "information. Where sources conflict, note the discrepancy "
            "rather than silently picking one. Where you generate "
            "'insights', go beyond restating facts -- explain what a fact "
            "implies (e.g. strategic priorities, hiring signals, market "
            "position) but do not fabricate specifics that aren't "
            "supported by the source text. Respond ONLY with valid JSON, "
            "no markdown fences, no preamble."
        )

        role_clause = f"\nTarget role for this briefing: {role}" if role else ""

        user_prompt = f"""
Company: {company_name}{role_clause}

Raw source text (each source separated by '---SOURCE---'):
{combined_source_text}

Return a JSON object with exactly these keys:
{{
  "overview": "2-4 sentence company overview",
  "mission_vision": "string or null if not found",
  "headquarters": "string or null",
  "founded": "string or null",
  "ceo": "string or null",
  "employee_count": "string or null",
  "industry": "string or null",
  "products_services": ["list of strings"],
  "leadership": ["list of names/titles found, empty list if none"],
  "recent_news": ["list of 3-8 recent news/event summaries, each 1 sentence, your own words"],
  "strategic_priorities": ["list of 3-6 insight statements about what the company appears focused on and why -- not just facts, but implications"],
  "competitors": ["list of competitor names"],
  "culture_insights": ["list of 3-6 statements about company culture, working style, values"],
  "ai_initiatives": ["list of AI/tech initiatives mentioned, empty list if none"],
  "sustainability_initiatives": ["list, empty if none"],
  "awards_recognition": ["list, empty if none"],
  "conflicting_information": ["list of strings describing any conflicts found between sources, empty list if none"],
  "confidence_notes": "1-2 sentences on how complete/reliable the gathered information seems"
}}

Only include information actually supported by the source text above. Use null or empty lists rather than inventing details.
"""

        logger.info(f"Sending synthesis request to LLM for '{company_name}'...")
        raw_response = self.llm.complete(system_prompt, user_prompt)
        return self._parse_json_response(raw_response, fallback_company=company_name)

    def synthesize_role_prep(
        self,
        company_name: str,
        role: str,
        reddit_threads: List[dict],
        company_summary: dict,
    ) -> dict:
        """
        Phase 3 follow-up: given role-specific Reddit/interview-experience
        text plus the already-synthesized company summary, generate
        role prep content (skills, gaps, likely questions).
        """
        reddit_dump = "\n---THREAD---\n".join(
            f"{t['title']}\n{t.get('selftext', '')}" for t in reddit_threads
        ) or "No relevant discussion threads found."

        system_prompt = (
            "You are an interview coach. Given a target role, a company "
            "summary, and (if available) public discussion threads about "
            "interviewing at this company, produce practical role-prep "
            "guidance. Be specific to the role and company where the "
            "source material supports it; otherwise give well-reasoned "
            "general guidance for that role/industry and say so. Respond "
            "ONLY with valid JSON, no markdown fences."
        )

        user_prompt = f"""
Company: {company_name}
Role: {role}

Company summary so far:
{json.dumps(company_summary, indent=2)}

Public discussion thread excerpts (may be sparse or empty):
{reddit_dump}

Return a JSON object with exactly these keys:
{{
  "skills_to_study": ["list of specific skills/technologies relevant to this role at this company"],
  "knowledge_gaps_to_address": ["list of things a candidate should make sure they can speak to"],
  "key_technologies": ["list of specific tools/technologies/frameworks likely relevant"],
  "technical_questions": ["list of 5-8 plausible technical interview questions for this role"],
  "behavioral_questions": ["list of 4-6 plausible behavioral questions"],
  "company_specific_questions": ["list of 3-5 questions likely tied to this specific company"],
  "source_quality_note": "1 sentence noting whether this is grounded in real discussion threads or general role knowledge"
}}
"""

        logger.info(f"Sending role-prep synthesis to LLM for '{role}' at '{company_name}'...")
        raw_response = self.llm.complete(system_prompt, user_prompt)
        return self._parse_json_response(raw_response, fallback_company=company_name)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _build_source_dump(
        raw_pages: List[dict], reddit_threads: Optional[List[dict]]
    ) -> str:
        parts = []
        for page in raw_pages:
            if not page:
                continue
            parts.append(
                f"URL: {page.get('url')}\nTITLE: {page.get('title')}\n"
                f"TEXT: {page.get('text', '')}"
            )
        if reddit_threads:
            for thread in reddit_threads:
                parts.append(
                    f"REDDIT THREAD: {thread.get('title')}\n"
                    f"TEXT: {thread.get('selftext', '')}"
                )
        return "\n---SOURCE---\n".join(parts)

    @staticmethod
    def _parse_json_response(raw_response: str, fallback_company: str) -> dict:
        """Parse LLM JSON output defensively, stripping markdown fences if present."""
        cleaned = raw_response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:].strip()

        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error(
                f"Failed to parse LLM JSON response for '{fallback_company}': {e}"
            )
            logger.debug(f"Raw response was: {raw_response[:1000]}")
            return {
                "error": "Failed to parse structured response from LLM",
                "raw_response": raw_response,
            }