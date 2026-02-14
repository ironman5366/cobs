/**
 * Parse YAML frontmatter from task markdown files.
 */

import { TaskMeta, TaskStatus } from "./types";

const FRONTMATTER_RE = /^---\n([\s\S]*?)\n---\n?([\s\S]*)/;

export function parseFrontmatter(content: string): {
  meta: TaskMeta;
  body: string;
} | null {
  const match = content.match(FRONTMATTER_RE);
  if (!match) return null;

  const rawYaml = match[1];
  const body = match[2];
  const data: Record<string, string | string[] | null> = {};

  for (const line of rawYaml.split("\n")) {
    const colonIdx = line.indexOf(":");
    if (colonIdx === -1) continue;
    const key = line.slice(0, colonIdx).trim();
    let value = line.slice(colonIdx + 1).trim();

    if (value.startsWith("[") && value.endsWith("]")) {
      const inner = value.slice(1, -1).trim();
      data[key] = inner
        ? inner.split(",").map((v) => v.trim().replace(/^["']|["']$/g, ""))
        : [];
    } else if (value === "" || value === "null" || value === "~") {
      data[key] = null;
    } else {
      if (
        (value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'"))
      ) {
        value = value.slice(1, -1);
      }
      data[key] = value;
    }
  }

  const meta: TaskMeta = {
    task_id: (data.task_id as string) || "unknown",
    status: (data.status as TaskStatus) || "draft",
    launch_mode: data.launch_mode as TaskMeta["launch_mode"],
    session_id: data.session_id as string | undefined,
    session_url: data.session_url as string | undefined,
    tmux_session: data.tmux_session as string | undefined,
    branch: data.branch as string | undefined,
    worktree: data.worktree as string | undefined,
    parent_task: data.parent_task as string | undefined,
    created: data.created as string | undefined,
    updated: data.updated as string | undefined,
    tags: data.tags as string[] | undefined,
    input_request: data.input_request as string | undefined,
  };

  return { meta, body };
}

/** Serialize a TaskMeta back into frontmatter YAML. */
export function serializeFrontmatter(meta: TaskMeta): string {
  const lines: string[] = [];
  for (const [key, value] of Object.entries(meta)) {
    if (value === undefined || value === null) {
      lines.push(`${key}:`);
    } else if (Array.isArray(value)) {
      const formatted = value.map((v) => `"${v}"`).join(", ");
      lines.push(`${key}: [${formatted}]`);
    } else {
      lines.push(`${key}: ${value}`);
    }
  }
  return lines.join("\n");
}

/** Replace frontmatter in a full document. */
export function replaceFrontmatter(
  content: string,
  meta: TaskMeta,
): string {
  const match = content.match(FRONTMATTER_RE);
  const body = match ? match[2] : content;
  return `---\n${serializeFrontmatter(meta)}\n---\n${body}`;
}
