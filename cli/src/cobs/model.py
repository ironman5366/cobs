"""Core data model for COBS tasks.

A task is represented as a markdown file in the Obsidian vault with YAML
frontmatter. The frontmatter holds structured state; the body holds the
prompt, status updates, and reports written back by the agent.
"""

from __future__ import annotations

import enum
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class TaskStatus(str, enum.Enum):
    DRAFT = "draft"  # Written in Obsidian, not yet launched
    PENDING = "pending"  # Launch requested, agent not yet running
    RUNNING = "running"  # Agent actively working
    NEEDS_INPUT = "needs-input"  # Agent blocked, waiting for human
    COMPLETED = "completed"  # Agent finished successfully
    FAILED = "failed"  # Agent errored out
    CANCELLED = "cancelled"


class LaunchMode(str, enum.Enum):
    WEB = "web"  # Claude web session
    CLI = "cli"  # Local claude CLI (tmux)


class TaskMeta(BaseModel):
    """YAML frontmatter for a task file."""

    task_id: str
    status: TaskStatus = TaskStatus.DRAFT
    launch_mode: Optional[LaunchMode] = None
    session_id: Optional[str] = None
    session_url: Optional[str] = None
    tmux_session: Optional[str] = None
    branch: Optional[str] = None
    worktree: Optional[str] = None
    parent_task: Optional[str] = None
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    tags: list[str] = Field(default_factory=list)
    input_request: Optional[str] = None  # Set when status=needs-input


# ── Frontmatter parsing / serialization ──────────────────────────────

_FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n?(.*)", re.DOTALL)


def _yaml_loads(text: str) -> dict:
    """Minimal YAML frontmatter parser (flat key: value)."""
    data: dict = {}
    for line in text.strip().splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        # Handle YAML lists
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            data[key] = [v.strip().strip('"').strip("'") for v in inner.split(",") if v.strip()] if inner else []
        elif value in ("null", "~", ""):
            data[key] = None
        elif value in ("true", "True"):
            data[key] = True
        elif value in ("false", "False"):
            data[key] = False
        else:
            # Strip quotes
            if (value.startswith('"') and value.endswith('"')) or (
                value.startswith("'") and value.endswith("'")
            ):
                value = value[1:-1]
            data[key] = value
    return data


def _yaml_dumps(data: dict) -> str:
    """Minimal YAML serializer for flat frontmatter."""
    lines = []
    for key, value in data.items():
        if value is None:
            lines.append(f"{key}:")
        elif isinstance(value, bool):
            lines.append(f"{key}: {'true' if value else 'false'}")
        elif isinstance(value, list):
            formatted = ", ".join(f'"{v}"' for v in value)
            lines.append(f"{key}: [{formatted}]")
        elif isinstance(value, datetime):
            lines.append(f"{key}: {value.isoformat()}")
        else:
            lines.append(f"{key}: {value}")
    return "\n".join(lines)


def parse_task_file(path: Path) -> tuple[TaskMeta, str]:
    """Parse a task markdown file into (meta, body)."""
    text = path.read_text()
    m = _FRONTMATTER_RE.match(text)
    if not m:
        raise ValueError(f"No frontmatter found in {path}")
    raw = _yaml_loads(m.group(1))
    body = m.group(2)

    # Normalize keys: frontmatter uses underscores to match TaskMeta fields
    meta = TaskMeta(
        task_id=raw.get("task_id", path.stem),
        status=raw.get("status", "draft"),
        launch_mode=raw.get("launch_mode"),
        session_id=raw.get("session_id"),
        session_url=raw.get("session_url"),
        tmux_session=raw.get("tmux_session"),
        branch=raw.get("branch"),
        worktree=raw.get("worktree"),
        parent_task=raw.get("parent_task"),
        created=raw.get("created", datetime.now(timezone.utc)),
        updated=raw.get("updated", datetime.now(timezone.utc)),
        tags=raw.get("tags", []),
        input_request=raw.get("input_request"),
    )
    return meta, body


def write_task_file(path: Path, meta: TaskMeta, body: str) -> None:
    """Write a task markdown file with frontmatter + body."""
    meta.updated = datetime.now(timezone.utc)
    fm = _yaml_dumps(meta.model_dump(mode="json"))
    path.write_text(f"---\n{fm}\n---\n{body}")
