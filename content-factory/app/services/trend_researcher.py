"""Trend research service using /last30days skill via Claude Code CLI."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.database import execute_insert
from app.services.claude_runner import ClaudeRunner

DELAY_BETWEEN_QUERIES = 2


class TrendResearcher:
    """Runs sequential /last30days queries and merges results."""

    def __init__(self, runner: ClaudeRunner) -> None:
        self.runner = runner

    async def research_sector(
        self, sector: str, language: str, working_dir: str
    ) -> dict:
        """Run 3 sequential queries, merge into TREND-RAPORU.md."""
        if not self.runner.check_skills_installed().get("last30days"):
            return {
                "success": False,
                "report": "",
                "file_path": "",
                "error": "last30days skill is not installed in ~/.claude/skills/",
            }

        queries = [
            f"{sector} trending topics {language} 2026",
            f"{sector} content marketing best practices {language}",
            f"{sector} frequently asked questions",
        ]
        labels = ["trending_topics", "content_marketing", "faq"]
        sections: list[str] = []

        for query, label in zip(queries, labels):
            result = await self.runner.run_slash_command(
                command="last30days",
                args=f"{query} --agent",
                working_dir=working_dir,
                timeout=600,
            )
            await self._log_task(working_dir, label, result)
            if result["success"] and result["output"]:
                sections.append(f"## {label.replace('_', ' ').title()}\n\n{result['output']}")
            await asyncio.sleep(DELAY_BETWEEN_QUERIES)

        report = "\n\n---\n\n".join(sections) if sections else ""
        report_path = Path(working_dir) / "TREND-RAPORU.md"
        if report:
            report_path.write_text(
                f"# Trend Raporu — {sector}\n\n{report}",
                encoding="utf-8",
            )

        return {
            "success": len(sections) > 0,
            "report": report,
            "file_path": str(report_path) if report else "",
        }

    async def research_topic(self, topic: str, working_dir: str) -> dict:
        """Single topic research via /last30days."""
        result = await self.runner.run_slash_command(
            command="last30days",
            args=f"{topic} latest developments best practices --agent",
            working_dir=working_dir,
            timeout=600,
        )
        return {
            "success": result["success"],
            "research": result["output"],
        }

    async def research_social_trends(self, sector: str, working_dir: str) -> dict:
        """Social media trend research via /last30days."""
        result = await self.runner.run_slash_command(
            command="last30days",
            args=f"{sector} viral social media content formats hooks --agent",
            working_dir=working_dir,
            timeout=600,
        )
        return {
            "success": result["success"],
            "trends": result["output"],
        }

    @staticmethod
    async def _log_task(working_dir: str, task_name: str, result: dict) -> None:
        """Record each query result in task_logs table."""
        try:
            await execute_insert(
                "INSERT INTO task_logs (project_id, task_name, status, output, error, duration_seconds) "
                "SELECT id, ?, ?, ?, ?, ? FROM projects WHERE path = ? LIMIT 1",
                (
                    f"trend_{task_name}",
                    "success" if result["success"] else "failed",
                    result.get("output", "")[:5000],
                    result.get("error", ""),
                    result.get("duration", 0),
                    working_dir,
                ),
            )
        except Exception:
            pass
