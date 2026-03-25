"""Image generation service — hero, content, social card, charts via Claude Code."""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.services.claude_runner import ClaudeRunner

IMAGE_TYPES = [
    ("hero", "1200x630 hero banner image"),
    ("content-1", "in-article illustration, informative style"),
    ("content-2", "in-article illustration, data visualization style"),
    ("social-card", "1200x630 Open Graph social sharing card"),
    ("twitter-header", "1500x500 Twitter/X header image"),
]


class ImageGenerator:
    """Generates images and SVG charts via Claude Code CLI."""

    def __init__(self, runner: ClaudeRunner) -> None:
        self.runner = runner

    async def generate_images(
        self,
        content_title: str,
        content_summary: str,
        working_dir: str,
    ) -> list[str]:
        """Generate 5 image types for a blog post."""
        image_specs = "\n".join(
            f"- {name}: {desc}" for name, desc in IMAGE_TYPES
        )
        prompt = (
            "Asagidaki blog icerigi icin 5 gorsel uret.\n"
            f"<baslik>{content_title}</baslik>\n"
            f"<ozet>{content_summary}</ozet>\n"
            f"<gorsel_tipleri>\n{image_specs}\n</gorsel_tipleri>\n"
            "Her gorsel icin:\n"
            "1. Once AI gorsel prompt'u olustur\n"
            "2. Gorseli uret ve kaydet\n"
            "Dosyalari images/ dizinine kaydet.\n"
            "Olusturulan dosya yollarini JSON array olarak dondur:\n"
            '["/images/hero.png", ...]'
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=600
        )
        if not result["success"]:
            return []
        return self._parse_paths(result["output"])

    async def generate_charts(
        self, content_text: str, working_dir: str
    ) -> list[str]:
        """Generate SVG charts from numerical data in content."""
        prompt = (
            "Asagidaki icerik icindeki sayisal verileri analiz et.\n"
            "Uygun olan veriler icin SVG grafik olustur.\n"
            f"<icerik>\n{content_text[:5000]}\n</icerik>\n"
            "Her grafigi images/charts/ dizinine SVG olarak kaydet.\n"
            "Olusturulan dosya yollarini JSON array olarak dondur."
        )
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=300
        )
        if not result["success"]:
            return []
        return self._parse_paths(result["output"])

    @staticmethod
    def _parse_paths(output: str) -> list[str]:
        """Extract file path list from Claude output."""
        match = re.search(r"\[.*\]", output, re.DOTALL)
        if not match:
            return []
        try:
            paths = json.loads(match.group())
            return [p for p in paths if isinstance(p, str)]
        except (json.JSONDecodeError, TypeError):
            return []
