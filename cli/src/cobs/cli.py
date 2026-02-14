"""COBS CLI – the main entry point.

Commands:
    cobs init     – Interactive wizard to configure .cobs.toml
    cobs launch   – Launch a Claude agent for a task file
    cobs server   – Start the MCP server (run inside tmux)
"""

from __future__ import annotations

import json
import os
import subprocess
import uuid
from pathlib import Path

import click
from rich.console import Console
from rich.prompt import Confirm, Prompt

from cobs.config import CobsConfig, find_config, load_config, save_config
from cobs.context import build_system_prompt
from cobs.model import (
    LaunchMode,
    TaskMeta,
    TaskStatus,
    parse_task_file,
    write_task_file,
)

console = Console()


# ── cobs init ────────────────────────────────────────────────────────


@click.group()
def main():
    """COBS – Claude Obsidian Bridge."""


@main.command()
@click.option("--repo", type=click.Path(exists=True), default=".")
def init(repo: str):
    """Interactive wizard to set up COBS in this repo."""
    repo_path = Path(repo).resolve()
    console.print("[bold]COBS Init[/bold]")
    console.print()

    vault_path = Prompt.ask(
        "Path to your Obsidian vault",
        default=str(Path.home() / "obsidian-vault"),
    )
    vault = Path(vault_path).expanduser().resolve()
    if not vault.exists():
        console.print(f"[yellow]Vault path {vault} does not exist yet.[/yellow]")
        if not Confirm.ask("Create it?"):
            raise click.Abort()
        vault.mkdir(parents=True)

    tasks_dir = Prompt.ask(
        "Directory inside the vault for task files (relative to vault root)",
        default="claude-tasks",
    )
    tasks_path = vault / tasks_dir
    tasks_path.mkdir(parents=True, exist_ok=True)

    cfg = CobsConfig(
        vault_path=str(vault),
        tasks_dir=tasks_dir,
        repo_path=str(repo_path),
    )
    cfg_file = repo_path / ".cobs.toml"
    save_config(cfg, cfg_file)
    console.print(f"[green]Wrote {cfg_file}[/green]")

    # Write MCP server config into .claude/settings.json so Claude Code picks it up
    _install_mcp_config(repo_path, cfg)

    console.print()
    console.print("[bold green]COBS initialized![/bold green]")
    console.print(f"  Vault:      {vault}")
    console.print(f"  Tasks dir:  {tasks_path}")
    console.print(f"  Config:     {cfg_file}")
    console.print()
    console.print("Next steps:")
    console.print("  1. Start the MCP server:  [cyan]cobs server[/cyan]")
    console.print("  2. Launch a task:         [cyan]cobs launch <task-file>[/cyan]")


def _install_mcp_config(repo_path: Path, cfg: CobsConfig):
    """Write MCP server reference into .claude/settings.json."""
    claude_dir = repo_path / ".claude"
    claude_dir.mkdir(exist_ok=True)
    settings_path = claude_dir / "settings.json"

    settings: dict = {}
    if settings_path.exists():
        settings = json.loads(settings_path.read_text())

    mcp_servers = settings.setdefault("mcpServers", {})
    mcp_servers["cobs"] = {
        "type": "stdio",
        "command": "cobs",
        "args": ["server", "--config", str(repo_path / ".cobs.toml")],
    }

    settings_path.write_text(json.dumps(settings, indent=2) + "\n")
    console.print(f"[green]Configured MCP server in {settings_path}[/green]")


# ── cobs launch ──────────────────────────────────────────────────────


@main.command()
@click.argument("task_file", type=click.Path(exists=True))
@click.option(
    "--mode",
    type=click.Choice(["cli", "web"]),
    default="cli",
    help="Launch mode: cli (local tmux) or web (Claude web)",
)
@click.option("--branch", help="Git branch name (auto-generated if omitted)")
@click.option("--worktree/--no-worktree", default=True, help="Create a git worktree")
def launch(task_file: str, mode: str, branch: str | None, worktree: bool):
    """Launch a Claude agent for a task file."""
    cfg = load_config()
    task_path = Path(task_file).resolve()
    meta, body = parse_task_file(task_path)

    # Generate branch name
    if not branch:
        short_id = meta.task_id[:20].replace(" ", "-").lower()
        branch = f"cobs/{short_id}-{uuid.uuid4().hex[:6]}"
    meta.branch = branch
    meta.launch_mode = LaunchMode(mode)

    # Set up git worktree
    worktree_path = None
    if worktree:
        worktree_path = _create_worktree(cfg, branch)
        meta.worktree = str(worktree_path)

    meta.status = TaskStatus.PENDING
    write_task_file(task_path, meta, body)

    work_dir = worktree_path or cfg.repo

    # Build the system prompt that gives the agent context about COBS
    system_prompt = build_system_prompt(meta, body, cfg)

    if mode == "cli":
        _launch_cli(meta, system_prompt, work_dir, task_path)
    else:
        _launch_web(meta, system_prompt, work_dir, task_path)


def _create_worktree(cfg: CobsConfig, branch: str) -> Path:
    """Create a git worktree for the task branch."""
    worktrees_dir = cfg.repo / ".cobs-worktrees"
    worktrees_dir.mkdir(exist_ok=True)
    wt_path = worktrees_dir / branch.replace("/", "_")

    # Create branch if it doesn't exist
    subprocess.run(
        ["git", "branch", branch],
        cwd=cfg.repo,
        capture_output=True,
    )
    subprocess.run(
        ["git", "worktree", "add", str(wt_path), branch],
        cwd=cfg.repo,
        check=True,
    )
    console.print(f"[green]Created worktree at {wt_path}[/green]")
    return wt_path


def _launch_cli(meta: TaskMeta, system_prompt: str, work_dir: Path, task_path: Path):
    """Launch via local Claude CLI in a tmux session."""
    tmux_name = f"cobs-{meta.task_id[:20]}"
    meta.tmux_session = tmux_name

    # Write prompt to a temp file so we can pass it cleanly
    prompt_file = work_dir / ".cobs-prompt.md"
    prompt_file.write_text(system_prompt)

    # Build the claude command
    claude_cmd = f'claude --prompt-file "{prompt_file}"'

    console.print()
    console.print("[bold]Launch command:[/bold]")
    console.print()
    cmd = f'tmux new-session -d -s {tmux_name} -c "{work_dir}" \'{claude_cmd}\''
    console.print(f"  [cyan]{cmd}[/cyan]")
    console.print()
    console.print(f"  Attach with: [cyan]tmux attach -t {tmux_name}[/cyan]")

    # Update task file with tmux info
    write_task_file(task_path, meta, parse_task_file(task_path)[1])


def _launch_web(meta: TaskMeta, system_prompt: str, work_dir: Path, task_path: Path):
    """Output instructions for launching via Claude web."""
    console.print()
    console.print("[bold]Web launch:[/bold]")
    console.print()
    console.print("Copy the following prompt into a new Claude web session:")
    console.print()
    console.print("─" * 60)
    console.print(system_prompt)
    console.print("─" * 60)
    console.print()
    console.print(
        "After starting, update the task file with the session URL using:"
    )
    console.print(
        f'  [cyan]cobs update {meta.task_id} --session-url <url>[/cyan]'
    )


# ── cobs server ──────────────────────────────────────────────────────


@main.command()
@click.option("--config", "config_path", type=click.Path(), default=None)
def server(config_path: str | None):
    """Start the COBS MCP server (stdio transport)."""
    from cobs.mcp_server import run_server

    cfg_path = Path(config_path) if config_path else None
    run_server(cfg_path)


# ── cobs status ──────────────────────────────────────────────────────


@main.command()
@click.argument("task_file", type=click.Path(exists=True), required=False)
def status(task_file: str | None):
    """Show status of tasks."""
    cfg = load_config()
    if task_file:
        meta, body = parse_task_file(Path(task_file))
        _print_task(meta)
    else:
        # List all tasks
        for f in sorted(cfg.tasks_path.glob("*.md")):
            try:
                meta, _ = parse_task_file(f)
                _print_task(meta)
            except (ValueError, KeyError):
                continue


def _print_task(meta: TaskMeta):
    status_colors = {
        TaskStatus.DRAFT: "dim",
        TaskStatus.PENDING: "yellow",
        TaskStatus.RUNNING: "blue",
        TaskStatus.NEEDS_INPUT: "red bold",
        TaskStatus.COMPLETED: "green",
        TaskStatus.FAILED: "red",
        TaskStatus.CANCELLED: "dim",
    }
    color = status_colors.get(meta.status, "white")
    console.print(
        f"  [{color}]{meta.status.value:12s}[/{color}]  {meta.task_id}"
    )
    if meta.input_request:
        console.print(f"               [red]Input needed: {meta.input_request}[/red]")
