"""Social media content generator — LinkedIn, Twitter, Instagram, YouTube, Email."""

from __future__ import annotations

from app.services.claude_runner import ClaudeRunner

PLATFORM_PROMPTS: dict[str, str] = {
    "linkedin": (
        "Asagidaki blog iceriginden LinkedIn postu olustur.\n"
        "Kurallar:\n"
        "- Profesyonel ton, hook ile basla\n"
        "- 1300 karakter civarinda\n"
        "- 3-5 hashtag ekle\n"
        "- CTA ile bitir"
    ),
    "twitter": (
        "Asagidaki blog iceriginden Twitter/X thread'i olustur.\n"
        "Kurallar:\n"
        "- 5-8 tweet, her biri max 280 karakter\n"
        "- Ilk tweet hook olmali\n"
        "- Son tweet CTA\n"
        "- Her tweet 1/ 2/ seklinde numarali"
    ),
    "instagram": (
        "Asagidaki blog iceriginden Instagram carousel icerigi olustur.\n"
        "Kurallar:\n"
        "- 8-10 slide metni\n"
        "- Her slide 1-2 cumle\n"
        "- Caption 2200 karakter max\n"
        "- 20-30 hashtag"
    ),
    "youtube": (
        "Asagidaki blog iceriginden YouTube video scripti olustur.\n"
        "Kurallar:\n"
        "- Hook (ilk 5 saniye)\n"
        "- Ana icerik (5-10 dk)\n"
        "- CTA + kapani\n"
        "- Video baslik ve aciklama\n"
        "- 10 etiket"
    ),
    "email": (
        "Asagidaki blog iceriginden email newsletter olustur.\n"
        "Kurallar:\n"
        "- Dikkat cekici konu satiri\n"
        "- Preview text\n"
        "- 300-500 kelime govde\n"
        "- CTA butonu metni\n"
        "- Plain text versiyonu"
    ),
}


class SocialGenerator:
    """Generates platform-specific content from blog posts via Claude Code."""

    def __init__(self, runner: ClaudeRunner) -> None:
        self.runner = runner

    async def generate_all(
        self, blog_content: str, trend_data: str, working_dir: str
    ) -> dict:
        """Generate content for all 5 platforms sequentially."""
        context = (
            f"<blog>\n{blog_content}\n</blog>\n"
            f"<trendler>\n{trend_data}\n</trendler>"
        )
        results: dict[str, str] = {}
        for platform in PLATFORM_PROMPTS:
            results[platform] = await self._generate_platform(
                platform, context, working_dir
            )
        return results

    async def generate_linkedin(self, blog_content: str, working_dir: str) -> str:
        return await self._generate_platform("linkedin", self._wrap(blog_content), working_dir)

    async def generate_twitter(self, blog_content: str, working_dir: str) -> str:
        return await self._generate_platform("twitter", self._wrap(blog_content), working_dir)

    async def generate_instagram(self, blog_content: str, working_dir: str) -> str:
        return await self._generate_platform("instagram", self._wrap(blog_content), working_dir)

    async def generate_youtube(self, blog_content: str, working_dir: str) -> str:
        return await self._generate_platform("youtube", self._wrap(blog_content), working_dir)

    async def generate_email(self, blog_content: str, working_dir: str) -> str:
        return await self._generate_platform("email", self._wrap(blog_content), working_dir)

    async def _generate_platform(
        self, platform: str, context: str, working_dir: str
    ) -> str:
        """Run Claude Code for a single platform."""
        base_prompt = PLATFORM_PROMPTS[platform]
        prompt = f"{base_prompt}\n{context}"
        result = await self.runner.run(
            prompt=prompt, working_dir=working_dir, timeout=300
        )
        return result["output"] if result["success"] else ""

    @staticmethod
    def _wrap(blog_content: str) -> str:
        return f"<blog>\n{blog_content}\n</blog>"
