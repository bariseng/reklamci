"""SQLite database connection management and migrations via aiosqlite."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

import aiosqlite

DB_PATH = Path("data/factory.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    path TEXT NOT NULL UNIQUE,
    framework TEXT,
    language TEXT,
    css_framework TEXT,
    site_language TEXT DEFAULT 'tr',
    sector TEXT,
    brand TEXT,
    location TEXT,
    content_dir TEXT,
    content_format TEXT DEFAULT 'mdx',
    image_dir TEXT,
    analysis_json TEXT,
    strategy_md TEXT,
    calendar_md TEXT,
    trend_report_md TEXT,
    status TEXT DEFAULT 'new' CHECK(status IN ('new','analyzed','strategy_ready','producing','paused')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS contents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    slug TEXT NOT NULL,
    keyword TEXT,
    template_type TEXT,
    pillar TEXT,
    scheduled_date TEXT,
    status TEXT DEFAULT 'planned' CHECK(status IN (
        'planned','researched','briefed','outlined','written',
        'images_done','seo_done','social_done','published','failed'
    )),
    quality_score INTEGER DEFAULT 0,
    seo_score INTEGER DEFAULT 0,
    geo_score INTEGER DEFAULT 0,
    brief_md TEXT,
    outline_md TEXT,
    research_md TEXT,
    blog_content TEXT,
    images_json TEXT,
    linkedin_md TEXT,
    twitter_md TEXT,
    instagram_md TEXT,
    youtube_md TEXT,
    email_md TEXT,
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS task_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    content_id INTEGER,
    task_name TEXT NOT NULL,
    status TEXT DEFAULT 'pending' CHECK(status IN ('pending','running','success','failed','cancelled')),
    output TEXT,
    error TEXT,
    duration_seconds REAL,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (content_id) REFERENCES contents(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


async def _configure_connection(db: aiosqlite.Connection) -> None:
    """Enable WAL mode and foreign keys on a fresh connection."""
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    db.row_factory = aiosqlite.Row


@asynccontextmanager
async def get_db() -> AsyncGenerator[aiosqlite.Connection, None]:
    """Context manager — opens/closes a connection per request."""
    db = await aiosqlite.connect(DB_PATH)
    try:
        await _configure_connection(db)
        yield db
    finally:
        await db.close()


async def init_db() -> None:
    """Create all tables on startup. Idempotent (IF NOT EXISTS)."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with get_db() as db:
        await db.executescript(SCHEMA_SQL)
        await db.commit()


async def execute_query(query: str, params: tuple = ()) -> list[dict]:
    """Run a SELECT and return rows as list of dicts."""
    async with get_db() as db:
        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in rows]


async def execute_insert(query: str, params: tuple = ()) -> int:
    """Run an INSERT and return lastrowid."""
    async with get_db() as db:
        cursor = await db.execute(query, params)
        await db.commit()
        return cursor.lastrowid


async def execute_update(query: str, params: tuple = ()) -> int:
    """Run an UPDATE/DELETE and return affected row count."""
    async with get_db() as db:
        cursor = await db.execute(query, params)
        await db.commit()
        return cursor.rowcount
