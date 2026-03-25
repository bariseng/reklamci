"""Claude Code CLI subprocess runner with timeout and streaming support."""

from __future__ import annotations

import asyncio
import platform
import shutil
import time
from pathlib import Path
from typing import AsyncGenerator, Callable

REQUIRED_SKILLS = ("blog", "geo", "seo", "last30days")
IS_WINDOWS = platform.system() == "Windows"


def _decode(data: bytes) -> str:
    """UTF-8 decode with latin-1 fallback."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


class ClaudeRunner:
    """Claude Code CLI'i subprocess olarak calistirir."""

    async def run(
        self,
        prompt: str,
        working_dir: str,
        timeout: int = 300,
    ) -> dict:
        """Run claude -p and return result dict."""
        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        start = time.monotonic()
        proc = await asyncio.create_subprocess_exec(
            "claude", "-p", prompt, "--output-format", "text",
            cwd=working_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            await self._kill_process(proc)
            duration = time.monotonic() - start
            return {
                "success": False,
                "output": "",
                "error": f"Timeout after {timeout}s",
                "duration": round(duration, 2),
            }

        duration = time.monotonic() - start
        return {
            "success": proc.returncode == 0,
            "output": _decode(stdout_bytes).strip(),
            "error": _decode(stderr_bytes).strip(),
            "duration": round(duration, 2),
        }

    async def run_with_streaming(
        self,
        prompt: str,
        working_dir: str,
        on_line: Callable[[str], None] | None = None,
    ) -> AsyncGenerator[str, None]:
        """Yield output line-by-line for SSE streaming."""
        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty")

        proc = await asyncio.create_subprocess_exec(
            "claude", "-p", prompt, "--output-format", "text",
            cwd=working_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        assert proc.stdout is not None
        async for raw_line in proc.stdout:
            line = _decode(raw_line).rstrip("\n\r")
            if on_line is not None:
                on_line(line)
            yield line

        await proc.wait()

    async def run_slash_command(
        self,
        command: str,
        args: str,
        working_dir: str,
        timeout: int = 600,
    ) -> dict:
        """Run a slash command like /blog write via claude -p."""
        full_prompt = f"/{command} {args}".strip()
        return await self.run(
            prompt=full_prompt,
            working_dir=working_dir,
            timeout=timeout,
        )

    def check_claude_installed(self) -> bool:
        """Check if claude CLI is available on PATH."""
        return shutil.which("claude") is not None

    def check_skills_installed(self) -> dict[str, bool]:
        """Scan ~/.claude/skills/ for required skill directories."""
        skills_dir = Path.home() / ".claude" / "skills"
        result: dict[str, bool] = {}
        for skill in REQUIRED_SKILLS:
            skill_path = skills_dir / skill
            result[skill] = skill_path.is_dir()
        return result

    @staticmethod
    async def _kill_process(proc: asyncio.subprocess.Process) -> None:
        """Graceful terminate → 5s wait → force kill."""
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), timeout=5)
        except (asyncio.TimeoutError, ProcessLookupError):
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
