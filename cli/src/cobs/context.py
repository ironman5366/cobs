"""Build the system prompt / context that gets injected into a launched agent.

This is the key piece that teaches the agent how to use the COBS MCP tools,
update its status, request input, and write reports back to Obsidian.
"""

from __future__ import annotations

from cobs.config import CobsConfig
from cobs.model import TaskMeta


def build_system_prompt(meta: TaskMeta, task_body: str, cfg: CobsConfig) -> str:
    """Build a complete prompt for the Claude agent.

    Includes:
    - The user's task prompt (the body of the task markdown)
    - COBS integration instructions so the agent knows how to use MCP tools
    - Context about parent tasks if this is a fork
    """
    parts = []

    # The actual task
    parts.append("# Task\n")
    parts.append(task_body.strip())
    parts.append("")

    # COBS context
    parts.append("# COBS Integration\n")
    parts.append(
        "You are running as a COBS-managed agent. You have access to the "
        "`cobs` MCP server which connects you to an Obsidian vault where your "
        "operator tracks research and experiments.\n"
    )
    parts.append(f"Your task ID is: `{meta.task_id}`\n")

    if meta.parent_task:
        parts.append(
            f"This task was forked from: `{meta.parent_task}`. "
            "You can read the parent task for context using the `read_note` tool.\n"
        )

    if meta.branch:
        parts.append(f"You are working on git branch: `{meta.branch}`\n")

    parts.append("## Available MCP Tools\n")
    parts.append("You have the following COBS MCP tools available:\n")
    parts.append(
        "- **`update_status`** – Update your task status. Call this when you "
        "start work (`running`), finish (`completed`), fail (`failed`), or "
        "need human input (`needs-input`).\n"
        "  - When setting `needs-input`, include a clear description of what "
        "you need in the `input_request` field.\n"
    )
    parts.append(
        "- **`write_report`** – Append a progress update or final report to "
        "your task file in Obsidian. Use this to:\n"
        "  - Log significant progress milestones\n"
        "  - Write your final summary/report when done\n"
        "  - Document decisions, findings, or issues\n"
    )
    parts.append(
        "- **`read_note`** – Read a note from the Obsidian vault. Use this to "
        "read referenced documents, parent tasks, or related research notes. "
        "You can read files within the vault that are relevant to your task.\n"
    )
    parts.append(
        "- **`list_notes`** – List notes in a vault directory. Useful for "
        "discovering related research or tasks.\n"
    )
    parts.append(
        "- **`propose_task`** – Propose a new task for the operator to review "
        "and optionally launch. Use this when your work reveals follow-up "
        "experiments, research directions, or tasks that should be done. The "
        "operator will see this in Obsidian and can choose to launch it.\n"
    )

    parts.append("## Workflow Instructions\n")
    parts.append(
        "1. **Start**: Call `update_status` with status `running` when you "
        "begin work.\n"
        "2. **Progress**: Call `write_report` periodically with meaningful "
        "updates as you make progress.\n"
        "3. **Blocked**: If you need human input, call `update_status` with "
        "status `needs-input` and a clear `input_request` description. Then "
        "wait — the operator will see this in Obsidian.\n"
        "4. **Propose follow-ups**: If you discover work that should be done "
        "as a separate task, use `propose_task`.\n"
        "5. **Finish**: Call `write_report` with your final summary, then "
        "call `update_status` with status `completed` (or `failed` if "
        "things went wrong).\n"
    )

    return "\n".join(parts)
