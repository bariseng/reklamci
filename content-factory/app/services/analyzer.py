"""Project analyzer — quick filesystem scan + deep Claude Code analysis."""

from __future__ import annotations

import json
import re
from itertools import islice
from pathlib import Path
from typing import Any

from app.services.claude_runner import ClaudeRunner

# ── Detection Maps ───────────────────────────────────────────────

FRAMEWORK_MARKERS: list[tuple[str, str, str]] = [
    ("next.config.*", "next", "typescript"),
    ("nuxt.config.*", "nuxt", "typescript"),
    ("astro.config.*", "astro", "typescript"),
    ("hugo.toml", "hugo", "go"),
    ("hugo.yaml", "hugo", "go"),
    ("hugo.json", "hugo", "go"),
    ("wp-config.php", "wp", "php"),
    ("Cargo.toml", "unknown", "rust"),
    ("go.mod", "unknown", "go"),
]

DJANGO_FILES = ("manage.py", "settings.py")
FLASK_FILES = ("app.py", "wsgi.py")

CONTENT_DIRS = (
    "content", "posts", "blog", "src/content",
    "pages", "articles", "_posts",
)

IMAGE_DIRS = (
    "public/images", "static/images", "assets/images",
    "public/img", "static/img", "images",
)

FORMAT_PRIORITY = {".mdx": "mdx", ".md": "md", ".html": "html", ".rst": "rst"}

MAX_SCAN_FILES = 500
MAX_FILE_READ = 1_048_576  # 1 MB


class ProjectAnalyzer:
    """Two-phase project analyzer: quick scan + deep Claude analysis."""

    def __init__(self, runner: ClaudeRunner) -> None:
        self.runner = runner

    # ── Quick Scan (pure filesystem) ─────────────────────────────

    async def quick_scan(self, project_path: str) -> dict:
        """Fast local scan — no external calls."""
        root = Path(project_path)
        if not root.is_dir():
            return self._empty_result(project_path)

        name = self._detect_name(root)
        framework, language = self._detect_framework(root)
        if framework == "unknown":
            framework, language = self._detect_python_framework(root, framework, language)
        css_framework = self._detect_css(root)
        content_dir = self._find_content_dir(root)
        image_dir = self._find_image_dir(root)
        content_format = self.detect_content_format(content_dir) if content_dir else "md"
        content_count = self._count_content(content_dir, content_format) if content_dir else 0
        frontmatter = self.detect_frontmatter_schema(content_dir) if content_dir else {}

        return {
            "name": name,
            "framework": framework,
            "language": language,
            "css_framework": css_framework,
            "content_dir": str(content_dir) if content_dir else "",
            "content_format": content_format,
            "content_count": content_count,
            "image_dir": str(image_dir) if image_dir else "",
            "has_sitemap": (root / "public" / "sitemap.xml").exists()
                or (root / "sitemap.xml").exists(),
            "has_robots": (root / "public" / "robots.txt").exists()
                or (root / "robots.txt").exists(),
            "frontmatter_sample": frontmatter,
        }

    # ── Deep Analyze (via Claude Code) ───────────────────────────

    async def deep_analyze(self, project_path: str, quick_data: dict) -> dict:
        """Run Claude Code for in-depth project analysis."""
        context = json.dumps(quick_data, ensure_ascii=False, indent=2)
        prompt = (
            f"Asagidaki proje bilgilerini incele ve JSON olarak dondur:\n"
            f"{context}\n\n"
            f"Analiz et:\n"
            f"1. Sektor/nis tespiti\n"
            f"2. Mevcut icerik konularinin dagilimi\n"
            f"3. SEO durum degerlendirmesi\n"
            f"4. Rakip analizi onerileri\n"
            f"5. Eksikler ve iyilestirme onerileri\n\n"
            f"Sonucu PROJE-ANALIZ.md olarak kaydet."
        )
        result = await self.runner.run(
            prompt=prompt,
            working_dir=project_path,
            timeout=120,
        )
        analysis_path = Path(project_path) / "PROJE-ANALIZ.md"
        return {
            "success": result["success"],
            "analysis": result["output"],
            "file_path": str(analysis_path) if analysis_path.exists() else "",
        }

    # ── Content Format Detection ─────────────────────────────────

    def detect_content_format(self, content_dir: str) -> str:
        """Check first 5 files to determine dominant format."""
        cdir = Path(content_dir)
        if not cdir.is_dir():
            return "md"
        counts: dict[str, int] = {}
        files = islice(cdir.rglob("*"), MAX_SCAN_FILES)
        for f in files:
            if f.is_symlink() or not f.is_file():
                continue
            ext = f.suffix.lower()
            if ext in FORMAT_PRIORITY:
                counts[ext] = counts.get(ext, 0) + 1
        if not counts:
            return "md"
        winner = max(counts, key=lambda k: counts[k])
        return FORMAT_PRIORITY[winner]

    # ── Frontmatter Detection ────────────────────────────────────

    def detect_frontmatter_schema(self, content_dir: str) -> dict:
        """Parse YAML frontmatter from first content file."""
        cdir = Path(content_dir)
        if not cdir.is_dir():
            return {}
        for f in cdir.rglob("*"):
            if f.is_symlink() or not f.is_file():
                continue
            if f.suffix.lower() not in (".md", ".mdx"):
                continue
            if f.stat().st_size > MAX_FILE_READ:
                continue
            text = self._safe_read(f)
            if not text.startswith("---"):
                continue
            end = text.find("---", 3)
            if end == -1:
                continue
            block = text[3:end].strip()
            return self._parse_simple_yaml(block)
        return {}

    # ── Private Helpers ──────────────────────────────────────────

    def _detect_name(self, root: Path) -> str:
        pkg = root / "package.json"
        if pkg.exists() and pkg.stat().st_size < MAX_FILE_READ:
            try:
                data = json.loads(self._safe_read(pkg))
                return data.get("name", root.name)
            except (json.JSONDecodeError, OSError):
                pass
        return root.name

    def _detect_framework(self, root: Path) -> tuple[str, str]:
        for pattern, fw, lang in FRAMEWORK_MARKERS:
            if any(root.glob(pattern)):
                return fw, lang
        return "unknown", "unknown"

    def _detect_python_framework(
        self, root: Path, fw: str, lang: str
    ) -> tuple[str, str]:
        has_manage = (root / "manage.py").exists()
        has_settings = any(root.rglob("settings.py"))
        if has_manage and has_settings:
            return "django", "python"
        for name in FLASK_FILES:
            if (root / name).exists():
                return "flask", "python"
        if (root / "requirements.txt").exists() or (root / "pyproject.toml").exists():
            return fw, "python"
        return fw, lang

    def _detect_css(self, root: Path) -> str:
        for cfg in ("tailwind.config.js", "tailwind.config.ts", "tailwind.config.mjs"):
            if (root / cfg).exists():
                return "tailwind"
        pkg = root / "package.json"
        if pkg.exists() and pkg.stat().st_size < MAX_FILE_READ:
            text = self._safe_read(pkg)
            if "bootstrap" in text:
                return "bootstrap"
        return "none"

    def _find_content_dir(self, root: Path) -> str | None:
        for name in CONTENT_DIRS:
            candidate = root / name
            if candidate.is_dir() and not candidate.is_symlink():
                return str(candidate)
        return None

    def _find_image_dir(self, root: Path) -> str | None:
        for name in IMAGE_DIRS:
            candidate = root / name
            if candidate.is_dir() and not candidate.is_symlink():
                return str(candidate)
        return None

    def _count_content(self, content_dir: str, fmt: str) -> int:
        ext = f".{fmt}"
        count = 0
        for f in islice(Path(content_dir).rglob(f"*{ext}"), MAX_SCAN_FILES):
            if f.is_file() and not f.is_symlink():
                count += 1
        return count

    def _empty_result(self, path: str) -> dict:
        return {
            "name": Path(path).name,
            "framework": "unknown",
            "language": "unknown",
            "css_framework": "none",
            "content_dir": "",
            "content_format": "md",
            "content_count": 0,
            "image_dir": "",
            "has_sitemap": False,
            "has_robots": False,
            "frontmatter_sample": {},
        }

    @staticmethod
    def _safe_read(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    @staticmethod
    def _parse_simple_yaml(block: str) -> dict:
        """Minimal key: value parser for frontmatter (no pyyaml dependency)."""
        result: dict[str, Any] = {}
        for line in block.splitlines():
            match = re.match(r"^(\w[\w-]*)\s*:\s*(.*)$", line)
            if match:
                key, val = match.group(1), match.group(2).strip().strip("\"'")
                result[key] = val
        return result
