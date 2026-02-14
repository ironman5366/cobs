/**
 * Core types for COBS plugin, mirroring the Python model.
 */

export type TaskStatus =
  | "draft"
  | "pending"
  | "running"
  | "needs-input"
  | "completed"
  | "failed"
  | "cancelled";

export type LaunchMode = "cli" | "web";

export interface TaskMeta {
  task_id: string;
  status: TaskStatus;
  launch_mode?: LaunchMode;
  session_id?: string;
  session_url?: string;
  tmux_session?: string;
  branch?: string;
  worktree?: string;
  parent_task?: string;
  created?: string;
  updated?: string;
  tags?: string[];
  input_request?: string;
}

export interface CobsSettings {
  repoPath: string;
  tasksDir: string;
  pollIntervalMs: number;
  cobsCliPath: string;
}

export const DEFAULT_SETTINGS: CobsSettings = {
  repoPath: "",
  tasksDir: "claude-tasks",
  pollIntervalMs: 5000,
  cobsCliPath: "cobs",
};

export const STATUS_DISPLAY: Record<
  TaskStatus,
  { icon: string; label: string; color: string }
> = {
  draft: { icon: "📝", label: "Draft", color: "var(--text-muted)" },
  pending: { icon: "⏳", label: "Pending", color: "var(--text-warning)" },
  running: { icon: "🔄", label: "Running", color: "var(--text-accent)" },
  "needs-input": {
    icon: "🔴",
    label: "Needs Input",
    color: "var(--text-error)",
  },
  completed: { icon: "✅", label: "Completed", color: "var(--text-success)" },
  failed: { icon: "❌", label: "Failed", color: "var(--text-error)" },
  cancelled: { icon: "⚪", label: "Cancelled", color: "var(--text-muted)" },
};
