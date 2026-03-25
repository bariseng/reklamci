"""SEO and GEO checker service — scores, issues, schema suggestions."""

from __future__ import annotations

import json
import re
from typing import Any

from app.services.claude_runner import ClaudeRunner


class SEOChecker:
    """Runs 3 sequential SEO/GEO checks via Claude Code CLI."""

    def __init__(self, runner: ClaudeRunner) -> None:
        self.runner = runner

    async def full_check(
        self, blog_content: str, keyword: str, working_dir: str
    ) -> dict:
        """Run SEO score, GEO score, and schema check sequentially."""
        seo = await self._check_seo(blog_content, keyword, working_dir)
        geo = await self._check_geo(blog_content, keyword, working_dir)
        schema = await self._check_schema(blog_content, keyword, working_dir)

        all_issues = seo.get("issues", []) + geo.get("issues", [])

        return {
            "seo_score": seo.get("score", 0),
            "geo_score": geo.get("score", 0),
            "issues": all_issues,
            "schema_suggestion": schema,
        }

    async def _check_seo(
        self, content: str, keyword: str, working_dir: str
    ) -> dict:
        """Check keyword density, title, meta, headings."""
        prompt = (
            "Asagidaki blog iceriginin SEO analizini yap.\n"
            f"<anahtar_kelime>{keyword}</anahtar_kelime>\n"
            f"<icerik>\n{content[:6000]}\n</icerik>\n"
            "Kontrol et:\n"
            "- Keyword yogunlugu (ideal %1-2)\n"
            "- Baslik ve H2'lerde keyword kullanimi\n"
            "- Meta description uygunlugu\n"
            "- Internal/external link onerileri\n"
            "- Alt text onerileri\n"
            "JSON olarak dondur:\n"
            '{"score": 0-100, "issues": ["..."]}\n'
            "SADECE JSON dondur."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=180
        )
        return self._parse_score(result["output"])

    async def _check_geo(
        self, content: str, keyword: str, working_dir: str
    ) -> dict:
        """Check local SEO / GEO optimization."""
        prompt = (
            "Asagidaki blog iceriginin GEO (yerel arama) analizini yap.\n"
            f"<anahtar_kelime>{keyword}</anahtar_kelime>\n"
            f"<icerik>\n{content[:6000]}\n</icerik>\n"
            "Kontrol et:\n"
            "- Lokasyon bazli keyword kullanimi\n"
            "- Yerel referanslar ve otoriteler\n"
            "- Google Business Profile uyumu\n"
            "- Yerel schema markup ihtiyaci\n"
            "JSON olarak dondur:\n"
            '{"score": 0-100, "issues": ["..."]}\n'
            "SADECE JSON dondur."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=180
        )
        return self._parse_score(result["output"])

    async def _check_schema(
        self, content: str, keyword: str, working_dir: str
    ) -> str:
        """Suggest JSON-LD schema markup."""
        prompt = (
            "Asagidaki blog icerigi icin uygun Schema.org JSON-LD markup olustur.\n"
            f"<anahtar_kelime>{keyword}</anahtar_kelime>\n"
            f"<icerik>\n{content[:4000]}\n</icerik>\n"
            "Article, BreadcrumbList ve FAQ schema tiplerini degerlendir.\n"
            "Uygun olan JSON-LD kodunu dondur."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=180
        )
        return result["output"] if result["success"] else ""

    @staticmethod
    def _parse_score(output: str) -> dict:
        """Extract score and issues from Claude JSON output."""
        default: dict[str, Any] = {"score": 0, "issues": []}
        match = re.search(r"\{.*\}", output, re.DOTALL)
        if not match:
            return default
        try:
            data = json.loads(match.group())
            return {
                "score": int(data.get("score", 0)),
                "issues": list(data.get("issues", [])),
            }
        except (json.JSONDecodeError, TypeError, ValueError):
            return default
