"""COBS MCP Server.

Exposes tools that let a Claude agent interact with the Obsidian vault:
- update_status: change task status (running, needs-input, completed, etc.)
- write_report: append a report/update to the task file
- read_note: read a note from the vault (scoped)
- list_notes: list notes in a vault directory
- propose_task: create a new draft task for the operator to review
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP

from cobs.config import CobsConfig, load_config
from cobs.model import (
    TaskMeta,
    TaskStatus,
    parse_task_file,
    write_task_file,
)

_cfg: Optional[CobsConfig] = None


def _get_config() -> CobsConfig:
    global _cfg
    if _cfg is None:
        _cfg = load_config()
    return _cfg


def _resolve_task_path(task_id: str) -> Path:
    """Find the task file by task_id."""
    cfg = _get_config()
    # Direct match
    direct = cfg.tasks_path / f"{task_id}.md"
    if direct.exists():
        return direct
    # Search by frontmatter task_id
    for f in cfg.tasks_path.glob("*.md"):
        try:
            meta, _ = parse_task_file(f)
            if meta.task_id == task_id:
                return f
        except (ValueError, KeyError):
            continue
    raise FileNotFoundError(f"Task '{task_id}' not found in {cfg.tasks_path}")


def _is_path_in_vault(path: Path) -> bool:
    """Check that a resolved path is within the vault."""
    cfg = _get_config()
    try:
        path.resolve().relative_to(cfg.vault.resolve())
        return True
    except ValueError:
        return False


# ── MCP Server Definition ───────────────────────────────────────────

mcp = FastMCP(
    "cobs",
    instructions=(
        "COBS (Claude Obsidian Bridge) MCP server. "
        "Use these tools to update your task status, write reports, "
        "read referenced notes, and propose follow-up tasks."
    ),
)


@mcp.tool()
def update_status(
    task_id: str,
    status: str,
    input_request: str = "",
) -> str:
    """Update the status of your task.

    Args:
        task_id: Your task ID (provided in your system prompt).
        status: New status. One of: running, needs-input, completed, failed, cancelled.
        input_request: When status is 'needs-input', describe what you need from the operator.
    """
    try:
        status_enum = TaskStatus(status)
    except ValueError:
        valid = ", ".join(s.value for s in TaskStatus)
        return f"Invalid status '{status}'. Valid statuses: {valid}"

    path = _resolve_task_path(task_id)
    meta, body = parse_task_file(path)
    meta.status = status_enum

    if status_enum == TaskStatus.NEEDS_INPUT and input_request:
        meta.input_request = input_request
    elif status_enum != TaskStatus.NEEDS_INPUT:
        meta.input_request = None

    write_task_file(path, meta, body)
    return f"Status updated to '{status}' for task '{task_id}'."


@mcp.tool()
def write_report(
    task_id: str,
    content: str,
    section_title: str = "",
) -> str:
    """Append a progress update or report to your task file.

    Args:
        task_id: Your task ID.
        content: The report content (markdown).
        section_title: Optional heading for this update.
    """
    path = _resolve_task_path(task_id)
    meta, body = parse_task_file(path)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    heading = f"## {section_title}" if section_title else f"## Update {timestamp}"

    report_block = f"\n\n{heading}\n*{timestamp}*\n\n{content}"
    body = body.rstrip() + report_block

    write_task_file(path, meta, body)
    return f"Report appended to task '{task_id}'."


@mcp.tool()
def read_note(path: str) -> str:
    """Read a note from the Obsidian vault.

    Args:
        path: Path relative to the vault root (e.g. 'research/experiment-1.md').
    """
    cfg = _get_config()
    note_path = (cfg.vault / path).resolve()

    if not _is_path_in_vault(note_path):
        return f"Access denied: '{path}' is outside the vault."

    if not note_path.exists():
        return f"Note not found: '{path}'"

    return note_path.read_text()


@mcp.tool()
def list_notes(directory: str = "") -> str:
    """List notes in a vault directory.

    Args:
        directory: Directory relative to vault root. Empty string for vault root.
    """
    cfg = _get_config()
    dir_path = (cfg.vault / directory).resolve() if directory else cfg.vault.resolve()

    if not _is_path_in_vault(dir_path):
        return f"Access denied: '{directory}' is outside the vault."

    if not dir_path.exists():
        return f"Directory not found: '{directory}'"

    entries = []
    for item in sorted(dir_path.iterdir()):
        if item.name.startswith("."):
            continue
        if item.is_dir():
            entries.append(f"📁 {item.name}/")
        elif item.suffix == ".md":
            entries.append(f"📄 {item.name}")
    return "\n".join(entries) if entries else "(empty directory)"


@mcp.tool()
def propose_task(
    title: str,
    prompt: str,
    parent_task_id: str = "",
    tags: str = "",
) -> str:
    """Propose a new task for the operator to review and optionally launch.

    Args:
        title: Short title for the proposed task.
        prompt: The full prompt / description for the new task.
        parent_task_id: If this is a follow-up, the parent task ID.
        tags: Comma-separated tags for the task.
    """
    cfg = _get_config()
    task_id = title.lower().replace(" ", "-")[:40] + "-" + uuid.uuid4().hex[:6]
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    meta = TaskMeta(
        task_id=task_id,
        status=TaskStatus.DRAFT,
        parent_task=parent_task_id or None,
        tags=tag_list,
    )

    body = f"# {title}\n\n{prompt}"
    path = cfg.tasks_path / f"{task_id}.md"
    write_task_file(path, meta, body)

    return (
        f"Proposed task '{task_id}' written to {path.relative_to(cfg.vault)}. "
        "The operator can review and launch it from Obsidian."
    )


# ── Server runner ────────────────────────────────────────────────────


def run_server(config_path: Path | None = None):
    """Start the MCP server with stdio transport."""
    global _cfg
    if config_path:
        _cfg = load_config(config_path)
    else:
        _cfg = load_config()

    mcp.run(transport="stdio")
