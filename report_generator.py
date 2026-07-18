"""
agents/report_generator.py
----------------------------
Turns the AnalysisAgent's structured JSON output into the final
human-readable Markdown briefing (Phase 5 of the workflow), plus a
condensed one-page "cheat sheet" version.

A second LLM pass is used here specifically for the sections that
benefit from generative reasoning over the structured data --
SWOT, interview questions to ask, talking points, risk areas --
since these aren't just reformatting, they require judgment.
"""

import io
import json
import os
from datetime import datetime
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

import config
from llm_client import LLMClient
from logger import get_logger

logger = get_logger(__name__)


class ReportGenerator:
    """Builds the final Markdown report and cheat sheet from synthesized data."""

    def __init__(self, llm_client: Optional[LLMClient] = None):
        self.llm = llm_client or LLMClient()

    def generate_extras(
        self, company_name: str, company_data: dict, role: Optional[str], role_data: Optional[dict]
    ) -> dict:
        """
        LLM pass for the sections that require judgment rather than
        reformatting: SWOT, smart questions to ask, talking points,
        risk areas, confidence score.
        """
        system_prompt = (
            "You are helping someone prepare for a meeting or interview. "
            "Given structured research about a company (and optionally a "
            "target role), generate the analytical sections requested. "
            "Be honest and calibrated -- if information is thin, say so "
            "rather than inventing specifics. Respond ONLY with valid "
            "JSON, no markdown fences."
        )

        user_prompt = f"""
Company: {company_name}
Role: {role or "Not specified -- general meeting prep"}

Company research:
{json.dumps(company_data, indent=2)}

Role research:
{json.dumps(role_data, indent=2) if role_data else "N/A"}

Return JSON with exactly these keys:
{{
  "swot": {{
    "strengths": ["list"],
    "weaknesses": ["list"],
    "opportunities": ["list"],
    "threats": ["list"]
  }},
  "smart_questions_to_ask": ["list of 5-8 thoughtful questions that demonstrate research"],
  "key_talking_points": ["list of 4-6 things the user could naturally mention to show preparation"],
  "risk_areas": ["list of 2-5 topics to be careful or diplomatic about, with brief reasoning"],
  "confidence_score": "integer 1-10 reflecting how complete/reliable the underlying research was",
  "confidence_reasoning": "1-2 sentences explaining the confidence score"
}}
"""

        logger.info(f"Generating analytical sections for '{company_name}'...")
        raw_response = self.llm.complete(system_prompt, user_prompt)
        return self._parse_json(raw_response)

    def build_markdown_report(
        self,
        company_name: str,
        company_data: dict,
        extras: dict,
        role: Optional[str] = None,
        role_data: Optional[dict] = None,
    ) -> str:
        """Assemble all sections into the final Markdown document."""
        lines = []
        today = datetime.now().strftime("%Y-%m-%d")

        lines.append(f"# Meeting Preparation Briefing: {company_name}")
        lines.append(f"*Generated {today}{f' | Role: {role}' if role else ''}*\n")

        # Executive Summary
        lines.append("## Executive Summary\n")
        lines.append(company_data.get("overview", "Not available.") + "\n")

        # Company Snapshot
        lines.append("## Company Snapshot\n")
        lines.append(f"- **Industry:** {company_data.get('industry') or 'Unknown'}")
        lines.append(f"- **Headquarters:** {company_data.get('headquarters') or 'Unknown'}")
        lines.append(f"- **Founded:** {company_data.get('founded') or 'Unknown'}")
        lines.append(f"- **CEO:** {company_data.get('ceo') or 'Unknown'}")
        lines.append(f"- **Employees:** {company_data.get('employee_count') or 'Unknown'}\n")

        # Products and Services
        lines.append("## Products and Services\n")
        products = company_data.get("products_services") or []
        if products:
            lines.extend(f"- {p}" for p in products)
        else:
            lines.append("No specific products/services data found.")
        lines.append("")

        # Recent News
        lines.append("## Recent News\n")
        news = company_data.get("recent_news") or []
        if news:
            lines.extend(f"- {n}" for n in news)
        else:
            lines.append("No recent news found in available sources.")
        lines.append("")

        # Strategic Priorities
        lines.append("## Strategic Priorities\n")
        priorities = company_data.get("strategic_priorities") or []
        if priorities:
            lines.extend(f"- {p}" for p in priorities)
        else:
            lines.append("Not enough information to infer strategic priorities.")
        lines.append("")

        # Competitors
        lines.append("## Competitors\n")
        competitors = company_data.get("competitors") or []
        lines.append(", ".join(competitors) if competitors else "Not found.")
        lines.append("")

        # Company Culture
        lines.append("## Company Culture\n")
        culture = company_data.get("culture_insights") or []
        if culture:
            lines.extend(f"- {c}" for c in culture)
        else:
            lines.append("No culture-specific information found.")
        lines.append("")

        # AI / Sustainability / Awards (only if present)
        if company_data.get("ai_initiatives"):
            lines.append("## AI & Technology Initiatives\n")
            lines.extend(f"- {a}" for a in company_data["ai_initiatives"])
            lines.append("")

        if company_data.get("sustainability_initiatives"):
            lines.append("## Sustainability Initiatives\n")
            lines.extend(f"- {s}" for s in company_data["sustainability_initiatives"])
            lines.append("")

        if company_data.get("awards_recognition"):
            lines.append("## Awards & Recognition\n")
            lines.extend(f"- {a}" for a in company_data["awards_recognition"])
            lines.append("")

        # SWOT
        swot = extras.get("swot", {})
        lines.append("## SWOT Analysis\n")
        for label, key in [
            ("Strengths", "strengths"),
            ("Weaknesses", "weaknesses"),
            ("Opportunities", "opportunities"),
            ("Threats", "threats"),
        ]:
            lines.append(f"**{label}:**")
            items = swot.get(key) or []
            if items:
                lines.extend(f"- {i}" for i in items)
            else:
                lines.append("- Not enough information available.")
            lines.append("")

        # Role Preparation
        if role and role_data:
            lines.append(f"## Role Preparation: {role}\n")

            lines.append("**Skills to Study:**")
            lines.extend(f"- {s}" for s in (role_data.get("skills_to_study") or ["None identified."]))
            lines.append("")

            lines.append("**Knowledge Gaps to Address:**")
            lines.extend(f"- {g}" for g in (role_data.get("knowledge_gaps_to_address") or ["None identified."]))
            lines.append("")

            lines.append("**Key Technologies:**")
            lines.extend(f"- {t}" for t in (role_data.get("key_technologies") or ["None identified."]))
            lines.append("")

            lines.append("## Potential Interview Questions\n")
            lines.append("**Technical:**")
            lines.extend(f"- {q}" for q in (role_data.get("technical_questions") or []))
            lines.append("\n**Behavioral:**")
            lines.extend(f"- {q}" for q in (role_data.get("behavioral_questions") or []))
            lines.append("\n**Company-Specific:**")
            lines.extend(f"- {q}" for q in (role_data.get("company_specific_questions") or []))
            lines.append("")

            if role_data.get("source_quality_note"):
                lines.append(f"*Note: {role_data['source_quality_note']}*\n")

        # Smart Questions to Ask
        lines.append("## Intelligent Questions to Ask Them\n")
        questions = extras.get("smart_questions_to_ask") or []
        lines.extend(f"- {q}" for q in questions)
        lines.append("")

        # Key Talking Points
        lines.append("## Key Talking Points\n")
        talking_points = extras.get("key_talking_points") or []
        lines.extend(f"- {t}" for t in talking_points)
        lines.append("")

        # Risk Areas
        lines.append("## Risk Areas\n")
        risks = extras.get("risk_areas") or []
        if risks:
            lines.extend(f"- {r}" for r in risks)
        else:
            lines.append("No specific risk areas identified.")
        lines.append("")

        # Conflicting info, if any
        if company_data.get("conflicting_information"):
            lines.append("## Conflicting Information Found\n")
            lines.extend(f"- {c}" for c in company_data["conflicting_information"])
            lines.append("")

        # Confidence Score
        lines.append("## Confidence Score\n")
        score = extras.get("confidence_score", "N/A")
        reasoning = extras.get("confidence_reasoning", "")
        lines.append(f"**{score}/10** — {reasoning}\n")

        return "\n".join(lines)

    def build_cheat_sheet(self, company_name: str, company_data: dict, extras: dict) -> str:
        """A condensed, one-page version for quick pre-meeting review."""
        lines = [f"# Cheat Sheet: {company_name}\n"]
        lines.append(company_data.get("overview", ""))
        lines.append("")
        lines.append("**Top talking points:**")
        lines.extend(f"- {t}" for t in (extras.get("key_talking_points") or [])[:4])
        lines.append("\n**Smart questions to ask:**")
        lines.extend(f"- {q}" for q in (extras.get("smart_questions_to_ask") or [])[:4])
        lines.append("\n**Be careful about:**")
        lines.extend(f"- {r}" for r in (extras.get("risk_areas") or [])[:3])
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # PDF generation
    # ------------------------------------------------------------------
    @staticmethod
    def _pdf_styles() -> dict:
        base = getSampleStyleSheet()
        styles = {
            "title": ParagraphStyle(
                "BriefTitle", parent=base["Title"], fontSize=20, spaceAfter=4,
            ),
            "subtitle": ParagraphStyle(
                "BriefSubtitle", parent=base["Normal"], fontSize=10,
                textColor=colors.grey, spaceAfter=16,
            ),
            "h2": ParagraphStyle(
                "BriefH2", parent=base["Heading2"], fontSize=14,
                spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#1a1a2e"),
            ),
            "h3": ParagraphStyle(
                "BriefH3", parent=base["Heading3"], fontSize=11.5,
                spaceBefore=8, spaceAfter=4,
            ),
            "body": ParagraphStyle(
                "BriefBody", parent=base["Normal"], fontSize=10, leading=14,
                alignment=TA_LEFT, spaceAfter=4,
            ),
            "bullet": ParagraphStyle(
                "BriefBullet", parent=base["Normal"], fontSize=10, leading=14,
            ),
            "note": ParagraphStyle(
                "BriefNote", parent=base["Normal"], fontSize=9, leading=12,
                textColor=colors.grey, spaceAfter=4,
            ),
        }
        return styles

    @classmethod
    def _bullet_list(cls, items, styles) -> ListFlowable:
        items = items or ["Not enough information available."]
        return ListFlowable(
            [ListItem(Paragraph(str(i), styles["bullet"]), bulletColor=colors.HexColor("#1a1a2e"))
             for i in items],
            bulletType="bullet",
            leftIndent=14,
        )

    def _add_section(self, story, styles, heading, items):
        story.append(Paragraph(heading, styles["h2"]))
        story.append(self._bullet_list(items, styles))
        story.append(Spacer(1, 4))

    def build_pdf_report(
        self,
        company_name: str,
        company_data: dict,
        extras: dict,
        role: Optional[str] = None,
        role_data: Optional[dict] = None,
    ) -> bytes:
        """Render the full briefing as a PDF and return it as bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=LETTER,
            topMargin=0.75 * inch, bottomMargin=0.75 * inch,
            leftMargin=0.75 * inch, rightMargin=0.75 * inch,
        )
        styles = self._pdf_styles()
        story = []
        today = datetime.now().strftime("%Y-%m-%d")

        story.append(Paragraph(f"Meeting Preparation Briefing: {company_name}", styles["title"]))
        subtitle = f"Generated {today}" + (f" | Role: {role}" if role else "")
        story.append(Paragraph(subtitle, styles["subtitle"]))

        story.append(Paragraph("Executive Summary", styles["h2"]))
        story.append(Paragraph(company_data.get("overview") or "Not available.", styles["body"]))
        story.append(Spacer(1, 6))

        story.append(Paragraph("Company Snapshot", styles["h2"]))
        snapshot_rows = [
            ["Industry", company_data.get("industry") or "Unknown"],
            ["Headquarters", company_data.get("headquarters") or "Unknown"],
            ["Founded", company_data.get("founded") or "Unknown"],
            ["CEO", company_data.get("ceo") or "Unknown"],
            ["Employees", company_data.get("employee_count") or "Unknown"],
        ]
        table = Table(snapshot_rows, colWidths=[1.6 * inch, 4.4 * inch])
        table.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#dddddd")),
        ]))
        story.append(table)
        story.append(Spacer(1, 4))

        self._add_section(story, styles, "Products and Services", company_data.get("products_services"))
        self._add_section(story, styles, "Recent News", company_data.get("recent_news"))
        self._add_section(story, styles, "Strategic Priorities", company_data.get("strategic_priorities"))

        story.append(Paragraph("Competitors", styles["h2"]))
        competitors = company_data.get("competitors") or []
        story.append(Paragraph(", ".join(competitors) if competitors else "Not found.", styles["body"]))
        story.append(Spacer(1, 4))

        self._add_section(story, styles, "Company Culture", company_data.get("culture_insights"))

        if company_data.get("ai_initiatives"):
            self._add_section(story, styles, "AI & Technology Initiatives", company_data["ai_initiatives"])
        if company_data.get("sustainability_initiatives"):
            self._add_section(story, styles, "Sustainability Initiatives", company_data["sustainability_initiatives"])
        if company_data.get("awards_recognition"):
            self._add_section(story, styles, "Awards & Recognition", company_data["awards_recognition"])

        swot = extras.get("swot", {})
        story.append(Paragraph("SWOT Analysis", styles["h2"]))
        for label, key in [
            ("Strengths", "strengths"), ("Weaknesses", "weaknesses"),
            ("Opportunities", "opportunities"), ("Threats", "threats"),
        ]:
            story.append(Paragraph(label, styles["h3"]))
            story.append(self._bullet_list(swot.get(key), styles))
        story.append(Spacer(1, 4))

        if role and role_data:
            story.append(Paragraph(f"Role Preparation: {role}", styles["h2"]))
            story.append(Paragraph("Skills to Study", styles["h3"]))
            story.append(self._bullet_list(role_data.get("skills_to_study"), styles))
            story.append(Paragraph("Knowledge Gaps to Address", styles["h3"]))
            story.append(self._bullet_list(role_data.get("knowledge_gaps_to_address"), styles))
            story.append(Paragraph("Key Technologies", styles["h3"]))
            story.append(self._bullet_list(role_data.get("key_technologies"), styles))

            story.append(Paragraph("Potential Interview Questions", styles["h2"]))
            story.append(Paragraph("Technical", styles["h3"]))
            story.append(self._bullet_list(role_data.get("technical_questions"), styles))
            story.append(Paragraph("Behavioral", styles["h3"]))
            story.append(self._bullet_list(role_data.get("behavioral_questions"), styles))
            story.append(Paragraph("Company-Specific", styles["h3"]))
            story.append(self._bullet_list(role_data.get("company_specific_questions"), styles))

            if role_data.get("source_quality_note"):
                story.append(Paragraph(f"Note: {role_data['source_quality_note']}", styles["note"]))
            story.append(Spacer(1, 4))

        self._add_section(story, styles, "Intelligent Questions to Ask Them", extras.get("smart_questions_to_ask"))
        self._add_section(story, styles, "Key Talking Points", extras.get("key_talking_points"))
        self._add_section(story, styles, "Risk Areas", extras.get("risk_areas"))

        if company_data.get("conflicting_information"):
            self._add_section(story, styles, "Conflicting Information Found", company_data["conflicting_information"])

        story.append(Paragraph("Confidence Score", styles["h2"]))
        score = extras.get("confidence_score", "N/A")
        reasoning = extras.get("confidence_reasoning", "")
        story.append(Paragraph(f"<b>{score}/10</b> &mdash; {reasoning}", styles["body"]))

        doc.build(story)
        return buffer.getvalue()

    def build_pdf_cheat_sheet(self, company_name: str, company_data: dict, extras: dict) -> bytes:
        """Render the condensed one-page cheat sheet as a PDF and return bytes."""
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=LETTER,
            topMargin=0.75 * inch, bottomMargin=0.75 * inch,
            leftMargin=0.75 * inch, rightMargin=0.75 * inch,
        )
        styles = self._pdf_styles()
        story = [Paragraph(f"Cheat Sheet: {company_name}", styles["title"])]
        story.append(Paragraph(company_data.get("overview") or "", styles["body"]))
        story.append(Spacer(1, 6))

        self._add_section(story, styles, "Top Talking Points", (extras.get("key_talking_points") or [])[:4])
        self._add_section(story, styles, "Smart Questions to Ask", (extras.get("smart_questions_to_ask") or [])[:4])
        self._add_section(story, styles, "Be Careful About", (extras.get("risk_areas") or [])[:3])

        doc.build(story)
        return buffer.getvalue()

    def save_outputs(
        self,
        company_name: str,
        raw_data: dict,
        cleaned_data: dict,
        final_report_pdf: bytes,
        cheat_sheet_pdf: bytes,
    ) -> dict:
        """
        Write raw_data.json and cleaned_data.json (intermediate research
        data -- still JSON, since that's just internal working data) plus
        final_report.pdf and cheat_sheet.pdf (the actual deliverables the
        user reads, now PDFs instead of JSON/Markdown files).
        """
        safe_name = "".join(c if c.isalnum() else "_" for c in company_name.lower())
        out_dir = os.path.join(config.OUTPUT_DIR, safe_name)
        os.makedirs(out_dir, exist_ok=True)

        paths = {
            "raw_data": os.path.join(out_dir, "raw_data.json"),
            "cleaned_data": os.path.join(out_dir, "cleaned_data.json"),
            "final_report": os.path.join(out_dir, "final_report.pdf"),
            "cheat_sheet": os.path.join(out_dir, "cheat_sheet.pdf"),
        }

        with open(paths["raw_data"], "w", encoding="utf-8") as f:
            json.dump(raw_data, f, ensure_ascii=False, indent=2)

        with open(paths["cleaned_data"], "w", encoding="utf-8") as f:
            json.dump(cleaned_data, f, ensure_ascii=False, indent=2)

        with open(paths["final_report"], "wb") as f:
            f.write(final_report_pdf)

        with open(paths["cheat_sheet"], "wb") as f:
            f.write(cheat_sheet_pdf)

        logger.info(f"Saved all outputs to {out_dir}")
        return paths

    @staticmethod
    def _parse_json(raw_response: str) -> dict:
        cleaned = raw_response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:].strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse extras JSON: {e}")
            return {}