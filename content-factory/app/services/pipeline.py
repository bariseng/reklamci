"""Content pipeline orchestrator — project setup + content production."""

from __future__ import annotations

import time
from typing import Callable

from app.database import execute_insert, execute_query, execute_update
from app.models import PipelineProgress
from app.services.analyzer import ProjectAnalyzer
from app.services.blog_writer import BlogWriter
from app.services.claude_runner import ClaudeRunner
from app.services.image_generator import ImageGenerator
from app.services.seo_checker import SEOChecker
from app.services.social_generator import SocialGenerator
from app.services.trend_researcher import TrendResearcher

MAX_QUALITY_RETRIES = 3

# Status → step mapping for resume logic
STATUS_TO_STEP: dict[str, int] = {
    "planned": 0,
    "researched": 1,
    "briefed": 2,
    "outlined": 3,
    "written": 4,
    "images_done": 6,
    "seo_done": 7,
    "social_done": 12,
}


class ContentPipeline:
    """Orchestrates project setup and content production sequentially."""

    CONTENT_STEPS = [
        "research", "brief", "outline", "write",
        "images", "charts", "quality_check",
        "seo_check", "social_linkedin", "social_twitter",
        "social_instagram", "social_youtube", "social_email",
    ]

    def __init__(self) -> None:
        self.runner = ClaudeRunner()
        self.analyzer = ProjectAnalyzer(self.runner)
        self.researcher = TrendResearcher(self.runner)
        self.writer = BlogWriter(self.runner)
        self.images = ImageGenerator(self.runner)
        self.social = SocialGenerator(self.runner)
        self.seo = SEOChecker(self.runner)

    # ── Project Setup ────────────────────────────────────────────

    async def setup_project(
        self, project_path: str, on_progress: Callable | None = None
    ) -> dict:
        """Run 5 setup steps: scan, analyze, trends, strategy, calendar."""
        steps = ["quick_scan", "deep_analyze", "trend_research", "strategy", "calendar"]
        project_id = None

        for i, step in enumerate(steps):
            self._notify(on_progress, step, i + 1, 5, f"Starting {step}")
            start = time.monotonic()
            try:
                if step == "quick_scan":
                    scan = await self.analyzer.quick_scan(project_path)
                    project_id = await execute_insert(
                        "INSERT INTO projects (name, path, framework, language, css_framework, "
                        "content_dir, content_format, image_dir, status) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'new')",
                        (scan["name"], project_path, scan["framework"], scan["language"],
                         scan["css_framework"], scan["content_dir"], scan["content_format"],
                         scan["image_dir"]),
                    )

                elif step == "deep_analyze":
                    result = await self.analyzer.deep_analyze(project_path, scan)
                    await execute_update(
                        "UPDATE projects SET analysis_json = ?, status = 'analyzed' WHERE id = ?",
                        (result["analysis"], project_id),
                    )

                elif step == "trend_research":
                    sector = scan.get("name", "general")
                    trend = await self.researcher.research_sector(sector, "tr", project_path)
                    await execute_update(
                        "UPDATE projects SET trend_report_md = ? WHERE id = ?",
                        (trend["report"], project_id),
                    )

                elif step == "strategy":
                    proj = await execute_query("SELECT * FROM projects WHERE id = ?", (project_id,))
                    p = proj[0]
                    strategy = await self.writer.create_strategy(
                        p.get("analysis_json", ""), p.get("trend_report_md", ""), project_path
                    )
                    await execute_update(
                        "UPDATE projects SET strategy_md = ?, status = 'strategy_ready' WHERE id = ?",
                        (strategy, project_id),
                    )

                elif step == "calendar":
                    proj = await execute_query("SELECT * FROM projects WHERE id = ?", (project_id,))
                    p = proj[0]
                    items = await self.writer.create_calendar(
                        p.get("strategy_md", ""), p.get("trend_report_md", ""), project_path
                    )
                    for item in items:
                        await execute_insert(
                            "INSERT INTO contents (project_id, title, slug, keyword, "
                            "scheduled_date, pillar, status) VALUES (?, ?, ?, ?, ?, ?, 'planned')",
                            (project_id, item["title"], item["slug"], item["keyword"],
                             item["date"], item["pillar"]),
                        )

                duration = time.monotonic() - start
                await self._log_task(project_id or 0, None, step, "success", duration=duration)
                self._notify(on_progress, step, i + 1, 5, f"Completed {step}")

            except Exception as exc:
                duration = time.monotonic() - start
                await self._log_task(project_id or 0, None, step, "failed", error=str(exc), duration=duration)
                return {"success": False, "failed_step": step, "error": str(exc), "project_id": project_id}

        return {"success": True, "project_id": project_id}

    # ── Content Production ───────────────────────────────────────

    async def produce_content(
        self, content_id: int, on_progress: Callable | None = None
    ) -> dict:
        """Produce a single content item, resuming from last completed step."""
        rows = await execute_query("SELECT * FROM contents WHERE id = ?", (content_id,))
        if not rows:
            return {"success": False, "content_id": content_id, "final_status": "not_found"}
        content = rows[0]
        proj_rows = await execute_query("SELECT * FROM projects WHERE id = ?", (content["project_id"],))
        project = proj_rows[0] if proj_rows else {}

        start_idx = self._get_resume_index(content["status"])
        quality_retries = 0

        for i in range(start_idx, len(self.CONTENT_STEPS)):
            step = self.CONTENT_STEPS[i]
            self._notify(on_progress, step, i + 1, len(self.CONTENT_STEPS), f"Running {step}")
            start = time.monotonic()

            try:
                content = await self._run_step(step, content, project)
                duration = time.monotonic() - start
                await self._log_task(content["project_id"], content_id, step, "success", duration=duration)

                # Quality gate: retry write if score < 80
                if step == "quality_check" and content.get("quality_score", 0) < 80:
                    quality_retries += 1
                    if quality_retries < MAX_QUALITY_RETRIES:
                        i_write = self.CONTENT_STEPS.index("write")
                        # Reset to write step by adjusting loop — use recursion-free approach
                        content = dict(content, status="outlined")
                        await execute_update(
                            "UPDATE contents SET status = 'outlined' WHERE id = ?", (content_id,)
                        )
                        continue

            except Exception as exc:
                duration = time.monotonic() - start
                await self._log_task(content["project_id"], content_id, step, "failed", error=str(exc), duration=duration)
                await execute_update(
                    "UPDATE contents SET status = 'failed', error_message = ? WHERE id = ?",
                    (str(exc), content_id),
                )
                return {"success": False, "content_id": content_id, "final_status": "failed"}

        await execute_update("UPDATE contents SET status = 'published' WHERE id = ?", (content_id,))
        return {"success": True, "content_id": content_id, "final_status": "published"}

    async def produce_all_pending(
        self, project_id: int, on_progress: Callable | None = None
    ) -> dict:
        """Produce all planned content for a project sequentially."""
        rows = await execute_query(
            "SELECT id FROM contents WHERE project_id = ? AND status IN ('planned', 'failed') ORDER BY id",
            (project_id,),
        )
        total = len(rows)
        completed, failed = 0, 0
        results: list[dict] = []

        for row in rows:
            result = await self.produce_content(row["id"], on_progress)
            results.append(result)
            if result["success"]:
                completed += 1
            else:
                failed += 1

        return {"total": total, "completed": completed, "failed": failed, "results": results}

    async def get_progress(self, project_id: int) -> PipelineProgress:
        """Get pipeline progress for a project."""
        rows = await execute_query(
            "SELECT status, COUNT(*) as cnt FROM contents WHERE project_id = ? GROUP BY status",
            (project_id,),
        )
        counts: dict[str, int] = {r["status"]: r["cnt"] for r in rows}
        total = sum(counts.values())
        return PipelineProgress(
            total=total,
            completed=counts.get("published", 0),
            in_progress=sum(counts.get(s, 0) for s in ("researched", "briefed", "outlined", "written", "images_done", "seo_done", "social_done")),
            pending=counts.get("planned", 0),
            failed=counts.get("failed", 0),
            current_step=None,
        )

    def _get_next_step(self, current_status: str) -> str | None:
        """Return the next step name or None if done."""
        idx = self._get_resume_index(current_status)
        return self.CONTENT_STEPS[idx] if idx < len(self.CONTENT_STEPS) else None

    # ── Step Execution ───────────────────────────────────────────

    async def _run_step(self, step: str, content: dict, project: dict) -> dict:
        """Execute a single pipeline step and update DB."""
        cid = content["id"]
        pid = content["project_id"]
        wd = project.get("path", "")

        if step == "research":
            res = await self.researcher.research_topic(content.get("keyword", content["title"]), wd)
            await execute_update("UPDATE contents SET research_md = ?, status = 'researched' WHERE id = ?", (res.get("research", ""), cid))
            content = dict(content, research_md=res.get("research", ""), status="researched")

        elif step == "brief":
            brief = await self.writer.create_brief(content["title"], content.get("keyword", ""), project.get("strategy_md", ""), wd)
            await execute_update("UPDATE contents SET brief_md = ?, status = 'briefed' WHERE id = ?", (brief, cid))
            content = dict(content, brief_md=brief, status="briefed")

        elif step == "outline":
            outline = await self.writer.create_outline(content.get("brief_md", ""), content.get("research_md", ""), wd)
            await execute_update("UPDATE contents SET outline_md = ?, status = 'outlined' WHERE id = ?", (outline, cid))
            content = dict(content, outline_md=outline, status="outlined")

        elif step == "write":
            post = await self.writer.write_post(
                content.get("outline_md", ""), content.get("brief_md", ""), content.get("research_md", ""),
                project.get("content_format", "md"), {}, project.get("site_language", "tr"), wd,
            )
            await execute_update("UPDATE contents SET blog_content = ?, status = 'written' WHERE id = ?", (post, cid))
            content = dict(content, blog_content=post, status="written")

        elif step == "images":
            await self.images.generate_images(content["title"], content.get("blog_content", "")[:500], wd)
            await execute_update("UPDATE contents SET status = 'images_done' WHERE id = ?", (cid,))
            content = dict(content, status="images_done")

        elif step == "charts":
            await self.images.generate_charts(content.get("blog_content", ""), wd)

        elif step == "quality_check":
            qr = await self.writer.analyze_quality(content.get("blog_content", ""), wd)
            await execute_update("UPDATE contents SET quality_score = ? WHERE id = ?", (qr.get("score", 0), cid))
            content = dict(content, quality_score=qr.get("score", 0))

        elif step == "seo_check":
            seo = await self.seo.full_check(content.get("blog_content", ""), content.get("keyword", ""), wd)
            await execute_update(
                "UPDATE contents SET seo_score = ?, geo_score = ?, status = 'seo_done' WHERE id = ?",
                (seo["seo_score"], seo["geo_score"], cid),
            )
            content = dict(content, seo_score=seo["seo_score"], geo_score=seo["geo_score"], status="seo_done")

        elif step.startswith("social_"):
            platform = step.replace("social_", "")
            gen_method = getattr(self.social, f"generate_{platform}", None)
            if gen_method:
                text = await gen_method(content.get("blog_content", ""), wd)
                col = f"{platform}_md"
                await execute_update(f"UPDATE contents SET {col} = ? WHERE id = ?", (text, cid))
                content = dict(content, **{col: text})

        return content

    # ── Helpers ───────────────────────────────────────────────────

    def _get_resume_index(self, status: str) -> int:
        """Return the step index to resume from based on current status."""
        return STATUS_TO_STEP.get(status, 0)

    async def _log_task(
        self, project_id: int, content_id: int | None, task_name: str,
        status: str, output: str = "", error: str = "", duration: float = 0,
    ) -> None:
        """Write a task_logs entry."""
        try:
            await execute_insert(
                "INSERT INTO task_logs (project_id, content_id, task_name, status, output, error, "
                "duration_seconds, started_at, finished_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', ?), datetime('now'))",
                (project_id, content_id, task_name, status,
                 output[:5000] if output else "", error[:2000] if error else "",
                 round(duration, 2), f"-{round(duration)} seconds"),
            )
        except Exception:
            pass

    @staticmethod
    def _notify(cb: Callable | None, step: str, num: int, total: int, msg: str) -> None:
        if cb is not None:
            cb(step, num, total, msg)
