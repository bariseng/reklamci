"""Blog writing pipeline — strategy, calendar, brief, outline, write, quality."""

from __future__ import annotations

import json
import re
from typing import Any

from app.services.claude_runner import ClaudeRunner

MAX_QUALITY_ITERATIONS = 3
MIN_QUALITY_SCORE = 80


class BlogWriter:
    """Orchestrates blog content creation via Claude Code CLI."""

    def __init__(self, runner: ClaudeRunner) -> None:
        self.runner = runner

    async def create_strategy(
        self, project_analysis: str, trend_report: str, working_dir: str
    ) -> str:
        """Generate content strategy from analysis + trends."""
        prompt = (
            "Asagidaki proje analizini ve trend raporunu kullanarak "
            "icerik stratejisi olustur. /blog strategy formatinda yaz.\n"
            f"<proje_analizi>\n{project_analysis}\n</proje_analizi>\n"
            f"<trend_raporu>\n{trend_report}\n</trend_raporu>\n"
            "Ciktiyi STRATEJI.md olarak kaydet."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=300
        )
        return result["output"]

    async def create_calendar(
        self, strategy: str, trend_report: str, working_dir: str
    ) -> list[dict]:
        """Generate content calendar and return structured entries."""
        prompt = (
            "Asagidaki strateji ve trend raporuna gore 30 gunluk icerik takvimi olustur.\n"
            "Her icerik icin JSON formatinda dondur:\n"
            '[{"title": "...", "slug": "...", "keyword": "...", "date": "YYYY-MM-DD", "pillar": "..."}]\n'
            f"<strateji>\n{strategy}\n</strateji>\n"
            f"<trend_raporu>\n{trend_report}\n</trend_raporu>\n"
            "SADECE JSON array dondur, baska bir sey yazma."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=300
        )
        return self._parse_calendar(result["output"])

    async def create_brief(
        self,
        content_title: str,
        keyword: str,
        strategy: str,
        working_dir: str,
    ) -> str:
        """Create a content brief for a single post."""
        prompt = (
            f"Asagidaki bilgilerle blog icerigi icin brief olustur:\n"
            f"<baslik>{content_title}</baslik>\n"
            f"<anahtar_kelime>{keyword}</anahtar_kelime>\n"
            f"<strateji>\n{strategy}\n</strateji>\n"
            "Brief icerigi:\n"
            "- Hedef kitle\n- Ana mesaj\n- Alt konular\n"
            "- CTA\n- Ton ve uslup\n- Referans kaynaklar"
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=180
        )
        return result["output"]

    async def create_outline(
        self, brief: str, research: str, working_dir: str
    ) -> str:
        """Create post outline from brief + research data."""
        prompt = (
            "Asagidaki brief ve arastirma verisinden detayli blog outline olustur:\n"
            f"<brief>\n{brief}\n</brief>\n"
            f"<arastirma>\n{research}\n</arastirma>\n"
            "Outline icerigi:\n"
            "- H2/H3 baslik hiyerarsisi\n"
            "- Her bolum icin 2-3 cumle ozet\n"
            "- Keyword yerlesimleri\n"
            "- CTA konumlari"
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=180
        )
        return result["output"]

    async def write_post(
        self,
        outline: str,
        brief: str,
        research: str,
        content_format: str,
        frontmatter_schema: dict,
        site_language: str,
        working_dir: str,
    ) -> str:
        """Write full blog post matching project format and language."""
        schema_str = json.dumps(frontmatter_schema, ensure_ascii=False, indent=2)
        prompt = (
            "Asagidaki bilgilerle blog yazisi yaz:\n"
            f"<format>{content_format}</format>\n"
            f"<dil>{site_language}</dil>\n"
            f"<frontmatter_yapisi>\n{schema_str}\n</frontmatter_yapisi>\n"
            f"<outline>\n{outline}\n</outline>\n"
            f"<brief>\n{brief}\n</brief>\n"
            f"<arastirma>\n{research}\n</arastirma>\n"
            "Kurallar:\n"
            f"- {content_format} formatinda yaz\n"
            "- Frontmatter'i AYNEN kullan\n"
            f"- {site_language} dilinde yaz\n"
            "- SEO icin keyword'u dogal sekilde yerlestir\n"
            "- 2000-3000 kelime arasi"
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=600
        )
        return result["output"]

    async def analyze_quality(self, content: str, working_dir: str) -> dict:
        """Score content quality; auto-fix up to 3 times if below 80."""
        current_content = content

        for iteration in range(MAX_QUALITY_ITERATIONS + 1):
            score_result = await self._get_quality_score(current_content, working_dir)

            if score_result["score"] >= MIN_QUALITY_SCORE or iteration == MAX_QUALITY_ITERATIONS:
                return score_result

            fix_prompt = (
                "Asagidaki blog icerigini kalite sorunlarina gore duzelt:\n"
                f"<icerik>\n{current_content}\n</icerik>\n"
                f"<sorunlar>\n{json.dumps(score_result['issues'], ensure_ascii=False)}\n</sorunlar>\n"
                "Duzeltilmis icerigin TAMAMINI dondur."
            )
            fix_result = await self.runner.run(
                prompt=fix_prompt, working_dir=working_dir, timeout=600
            )
            if fix_result["success"] and fix_result["output"]:
                current_content = fix_result["output"]

        return score_result

    # ── Private Helpers ──────────────────────────────────────────

    async def _get_quality_score(self, content: str, working_dir: str) -> dict:
        """Ask Claude to score content and list issues."""
        prompt = (
            "Asagidaki blog iceriginin kalitesini degerlendir.\n"
            "JSON olarak dondur:\n"
            '{"score": 0-100, "issues": ["..."], "suggestions": ["..."]}\n'
            f"<icerik>\n{content[:8000]}\n</icerik>\n"
            "SADECE JSON dondur."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=180
        )
        return self._parse_quality(result["output"])

    @staticmethod
    def _parse_calendar(output: str) -> list[dict]:
        """Extract JSON array from Claude output."""
        match = re.search(r"\[.*\]", output, re.DOTALL)
        if not match:
            return []
        try:
            items = json.loads(match.group())
            return [
                {
                    "title": item.get("title", ""),
                    "slug": item.get("slug", ""),
                    "keyword": item.get("keyword", ""),
                    "date": item.get("date", ""),
                    "pillar": item.get("pillar", ""),
                }
                for item in items
                if isinstance(item, dict)
            ]
        except (json.JSONDecodeError, TypeError):
            return []

    @staticmethod
    def _parse_quality(output: str) -> dict:
        """Extract quality score JSON from Claude output."""
        default: dict[str, Any] = {"score": 0, "issues": [], "suggestions": []}
        match = re.search(r"\{.*\}", output, re.DOTALL)
        if not match:
            return default
        try:
            data = json.loads(match.group())
            return {
                "score": int(data.get("score", 0)),
                "issues": list(data.get("issues", [])),
                "suggestions": list(data.get("suggestions", [])),
            }
        except (json.JSONDecodeError, TypeError, ValueError):
            return default
