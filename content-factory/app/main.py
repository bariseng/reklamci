"""FastAPI application — routes, SSE streaming, HTMX support."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

import markdown
from fastapi import BackgroundTasks, FastAPI, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sse_starlette.sse import EventSourceResponse

from app.config import get_settings
from app.database import execute_insert, execute_query, execute_update, init_db
from app.services.pipeline import ContentPipeline

settings = get_settings()
pipeline = ContentPipeline()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title=settings.app_title, version=settings.app_version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:*", "http://127.0.0.1:*"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


# ── Helpers ──────────────────────────────────────────────────────


def _tpl(request: Request, name: str, ctx: dict | None = None) -> HTMLResponse:
    context = {"request": request, "settings": settings, **(ctx or {})}
    return templates.TemplateResponse(name, context)


async def _get_project(pid: int) -> dict | None:
    rows = await execute_query("SELECT * FROM projects WHERE id = ?", (pid,))
    return rows[0] if rows else None


async def _get_content(cid: int) -> dict | None:
    rows = await execute_query("SELECT * FROM contents WHERE id = ?", (cid,))
    return rows[0] if rows else None


# ── Error Handlers ───────────────────────────────────────────────


@app.exception_handler(404)
async def not_found(request: Request, exc):
    return _tpl(request, "base.html", {"error_code": 404, "error_msg": "Sayfa bulunamadi"})


@app.exception_handler(500)
async def server_error(request: Request, exc):
    return _tpl(request, "base.html", {"error_code": 500, "error_msg": "Sunucu hatasi"})


# ══════════════════════════════════════════════════════════════════
#  PAGE ROUTES (HTML)
# ══════════════════════════════════════════════════════════════════


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    projects = await execute_query("SELECT * FROM projects ORDER BY updated_at DESC")
    return _tpl(request, "index.html", {"projects": projects})


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    rows = await execute_query("SELECT * FROM settings")
    saved = {r["key"]: r["value"] for r in rows}
    skills = pipeline.runner.check_skills_installed()
    claude_ok = pipeline.runner.check_claude_installed()
    return _tpl(request, "settings.html", {
        "saved_settings": saved, "skills": skills, "claude_installed": claude_ok,
    })


@app.get("/project/new", response_class=HTMLResponse)
async def project_new(request: Request):
    return _tpl(request, "project/setup.html")


@app.get("/project/{pid}", response_class=HTMLResponse)
async def project_dashboard(request: Request, pid: int):
    project = await _get_project(pid)
    if not project:
        return RedirectResponse("/", status_code=302)
    contents = await execute_query(
        "SELECT * FROM contents WHERE project_id = ? ORDER BY scheduled_date", (pid,)
    )
    progress = await pipeline.get_progress(pid)
    return _tpl(request, "project/dashboard.html", {
        "project": project, "contents": contents, "progress": progress,
    })


@app.get("/project/{pid}/analysis", response_class=HTMLResponse)
async def project_analysis(request: Request, pid: int):
    project = await _get_project(pid)
    return _tpl(request, "project/analysis.html", {"project": project})


@app.get("/project/{pid}/strategy", response_class=HTMLResponse)
async def project_strategy(request: Request, pid: int):
    project = await _get_project(pid)
    return _tpl(request, "project/strategy.html", {"project": project})


@app.get("/project/{pid}/calendar", response_class=HTMLResponse)
async def project_calendar(request: Request, pid: int):
    project = await _get_project(pid)
    contents = await execute_query(
        "SELECT * FROM contents WHERE project_id = ? ORDER BY scheduled_date", (pid,)
    )
    return _tpl(request, "project/calendar.html", {"project": project, "contents": contents})


@app.get("/project/{pid}/trends", response_class=HTMLResponse)
async def project_trends(request: Request, pid: int):
    project = await _get_project(pid)
    return _tpl(request, "project/trends.html", {"project": project})


@app.get("/project/{pid}/content/{cid}", response_class=HTMLResponse)
async def content_detail(request: Request, pid: int, cid: int):
    project = await _get_project(pid)
    content = await _get_content(cid)
    logs = await execute_query(
        "SELECT * FROM task_logs WHERE content_id = ? ORDER BY id DESC LIMIT 50", (cid,)
    )
    return _tpl(request, "content/pipeline.html", {
        "project": project, "content": content, "logs": logs,
        "steps": pipeline.CONTENT_STEPS,
    })


@app.get("/project/{pid}/content/{cid}/social", response_class=HTMLResponse)
async def content_social(request: Request, pid: int, cid: int):
    project = await _get_project(pid)
    content = await _get_content(cid)
    return _tpl(request, "content/social.html", {"project": project, "content": content})


@app.get("/project/{pid}/content/{cid}/images", response_class=HTMLResponse)
async def content_images(request: Request, pid: int, cid: int):
    project = await _get_project(pid)
    content = await _get_content(cid)
    return _tpl(request, "content/images.html", {"project": project, "content": content})


# ══════════════════════════════════════════════════════════════════
#  API ROUTES
# ══════════════════════════════════════════════════════════════════


@app.post("/api/settings")
async def api_save_settings(
    request: Request,
    gemini_api_key: str = Form(""),
    openai_api_key: str = Form(""),
    xai_api_key: str = Form(""),
    scrapecreators_api_key: str = Form(""),
):
    keys = {
        "gemini_api_key": gemini_api_key, "openai_api_key": openai_api_key,
        "xai_api_key": xai_api_key, "scrapecreators_api_key": scrapecreators_api_key,
    }
    for key, value in keys.items():
        existing = await execute_query("SELECT key FROM settings WHERE key = ?", (key,))
        if existing:
            await execute_update(
                "UPDATE settings SET value = ?, updated_at = CURRENT_TIMESTAMP WHERE key = ?", (value, key)
            )
        else:
            await execute_insert("INSERT INTO settings (key, value) VALUES (?, ?)", (key, value))
    return RedirectResponse("/settings", status_code=303)


@app.post("/api/project")
async def api_create_project(bg: BackgroundTasks, path: str = Form(...)):
    result = await pipeline.setup_project(path)
    if result["success"]:
        return RedirectResponse(f"/project/{result['project_id']}", status_code=303)
    return JSONResponse({"success": False, "error": result.get("error", "Setup failed")}, status_code=400)


@app.post("/api/project/{pid}/analyze")
async def api_analyze(pid: int, bg: BackgroundTasks):
    project = await _get_project(pid)
    if not project:
        return JSONResponse({"success": False, "error": "Not found"}, status_code=404)

    async def _run():
        await pipeline.analyzer.deep_analyze(project["path"], {})

    bg.add_task(_run)
    return {"success": True, "message": "Analysis started"}


@app.post("/api/project/{pid}/setup")
async def api_setup_project(pid: int, bg: BackgroundTasks):
    project = await _get_project(pid)
    if not project:
        return JSONResponse({"success": False, "error": "Not found"}, status_code=404)

    async def _run():
        await pipeline.setup_project(project["path"])

    bg.add_task(_run)
    return {"success": True, "message": "Setup started"}


@app.post("/api/project/{pid}/produce-all")
async def api_produce_all(pid: int, bg: BackgroundTasks):
    async def _run():
        await pipeline.produce_all_pending(pid)

    bg.add_task(_run)
    return {"success": True, "message": "Production started"}


@app.post("/api/content/{cid}/produce")
async def api_produce_content(cid: int, bg: BackgroundTasks):
    async def _run():
        await pipeline.produce_content(cid)

    bg.add_task(_run)
    return {"success": True, "message": "Content production started"}


@app.post("/api/content/{cid}/resume")
async def api_resume_content(cid: int, bg: BackgroundTasks):
    async def _run():
        await pipeline.produce_content(cid)

    bg.add_task(_run)
    return {"success": True, "message": "Content resumed"}


@app.post("/api/content/{cid}/step/{step}")
async def api_run_step(cid: int, step: str, bg: BackgroundTasks):
    content = await _get_content(cid)
    if not content:
        return JSONResponse({"success": False, "error": "Not found"}, status_code=404)
    project = await _get_project(content["project_id"])

    async def _run():
        await pipeline._run_step(step, content, project or {})

    bg.add_task(_run)
    return {"success": True, "message": f"Step {step} started"}


@app.delete("/api/project/{pid}")
async def api_delete_project(pid: int):
    await execute_update("DELETE FROM projects WHERE id = ?", (pid,))
    return {"success": True}


@app.delete("/api/content/{cid}")
async def api_delete_content(cid: int):
    await execute_update("DELETE FROM contents WHERE id = ?", (cid,))
    return {"success": True}


# ── Real-time ────────────────────────────────────────────────────


@app.get("/api/stream/{task_id}")
async def sse_stream(request: Request, task_id: int):
    async def event_generator():
        last_id = 0
        while True:
            if await request.is_disconnected():
                break
            logs = await execute_query(
                "SELECT * FROM task_logs WHERE id > ? AND (project_id = ? OR content_id = ?) ORDER BY id LIMIT 10",
                (last_id, task_id, task_id),
            )
            for log in logs:
                last_id = log["id"]
                yield {"event": "message", "data": json.dumps({
                    "task": log["task_name"], "status": log["status"],
                    "output": (log.get("output") or "")[:500],
                }, ensure_ascii=False)}
            await asyncio.sleep(1)

    return EventSourceResponse(event_generator())


@app.get("/api/project/{pid}/progress")
async def api_progress(pid: int):
    progress = await pipeline.get_progress(pid)
    return progress.model_dump()


# ── Preview ──────────────────────────────────────────────────────


@app.get("/api/content/{cid}/preview")
async def api_preview(cid: int):
    content = await _get_content(cid)
    if not content or not content.get("blog_content"):
        return HTMLResponse("<p class='text-slate-400'>Henuz icerik yok.</p>")
    html = markdown.markdown(content["blog_content"], extensions=["tables", "fenced_code"])
    return HTMLResponse(html)


@app.get("/api/content/{cid}/file/{file_type}")
async def api_content_file(cid: int, file_type: str):
    content = await _get_content(cid)
    if not content:
        return JSONResponse({"error": "Not found"}, status_code=404)
    field_map = {
        "brief": "brief_md", "outline": "outline_md", "research": "research_md",
        "blog": "blog_content", "linkedin": "linkedin_md", "twitter": "twitter_md",
        "instagram": "instagram_md", "youtube": "youtube_md", "email": "email_md",
    }
    field = field_map.get(file_type)
    if not field:
        return JSONResponse({"error": "Invalid type"}, status_code=400)
    text = content.get(field) or ""
    html = markdown.markdown(text, extensions=["tables", "fenced_code"]) if text else ""
    return HTMLResponse(html)


# ── System ───────────────────────────────────────────────────────


@app.get("/api/system/check")
async def system_check():
    return {
        "claude_installed": pipeline.runner.check_claude_installed(),
        "skills": pipeline.runner.check_skills_installed(),
    }
