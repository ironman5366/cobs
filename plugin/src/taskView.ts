/**
 * COBS Task Dashboard - a sidebar view that shows all tasks and their status.
 */

import { ItemView, TFile, WorkspaceLeaf } from "obsidian";
import type CobsPlugin from "./main";
import { parseFrontmatter } from "./parse";
import { TaskMeta, STATUS_DISPLAY, TaskStatus } from "./types";

export const VIEW_TYPE_COBS = "cobs-task-view";

interface TaskEntry {
  file: TFile;
  meta: TaskMeta;
}

export class CobsTaskView extends ItemView {
  plugin: CobsPlugin;
  private pollInterval: number | null = null;

  constructor(leaf: WorkspaceLeaf, plugin: CobsPlugin) {
    super(leaf);
    this.plugin = plugin;
  }

  getViewType() {
    return VIEW_TYPE_COBS;
  }

  getDisplayText() {
    return "COBS Tasks";
  }

  getIcon() {
    return "bot";
  }

  async onOpen() {
    await this.refresh();
    // Poll for changes
    this.pollInterval = window.setInterval(
      () => this.refresh(),
      this.plugin.settings.pollIntervalMs,
    );
  }

  async onClose() {
    if (this.pollInterval !== null) {
      window.clearInterval(this.pollInterval);
    }
  }

  async refresh() {
    const container = this.containerEl.children[1];
    container.empty();

    const tasks = await this.loadTasks();

    // Header
    const header = container.createEl("div", { cls: "cobs-header" });
    header.createEl("h4", { text: "COBS Tasks" });

    if (tasks.length === 0) {
      container.createEl("p", {
        text: "No tasks found. Create a task file with YAML frontmatter in your tasks directory.",
        cls: "cobs-empty",
      });
      return;
    }

    // Group by status
    const groups: Partial<Record<TaskStatus, TaskEntry[]>> = {};
    for (const task of tasks) {
      const s = task.meta.status;
      if (!groups[s]) groups[s] = [];
      groups[s]!.push(task);
    }

    // Display order: needs-input first (most urgent), then running, pending, draft, completed, failed, cancelled
    const order: TaskStatus[] = [
      "needs-input",
      "running",
      "pending",
      "draft",
      "completed",
      "failed",
      "cancelled",
    ];

    for (const status of order) {
      const group = groups[status];
      if (!group || group.length === 0) continue;
      const display = STATUS_DISPLAY[status];

      const section = container.createEl("div", { cls: "cobs-section" });
      section.createEl("h5", {
        text: `${display.icon} ${display.label} (${group.length})`,
        cls: "cobs-section-header",
      });

      for (const task of group) {
        const card = section.createEl("div", { cls: "cobs-task-card" });
        card.style.borderLeftColor = display.color;

        const titleRow = card.createEl("div", { cls: "cobs-task-title" });
        const link = titleRow.createEl("a", {
          text: task.meta.task_id,
          cls: "cobs-task-link",
        });
        link.addEventListener("click", () => {
          this.app.workspace.openLinkText(task.file.path, "", false);
        });

        if (task.meta.branch) {
          card.createEl("div", {
            text: `Branch: ${task.meta.branch}`,
            cls: "cobs-task-detail",
          });
        }

        if (task.meta.input_request) {
          const alert = card.createEl("div", { cls: "cobs-input-alert" });
          alert.createEl("strong", { text: "Input needed: " });
          alert.createEl("span", { text: task.meta.input_request });
        }

        // Action buttons
        const actions = card.createEl("div", { cls: "cobs-task-actions" });

        if (task.meta.tmux_session) {
          const tmuxBtn = actions.createEl("button", {
            text: "Attach tmux",
            cls: "cobs-btn",
          });
          tmuxBtn.addEventListener("click", () => {
            navigator.clipboard.writeText(
              `tmux attach -t ${task.meta.tmux_session}`,
            );
            this.plugin.notice("Copied tmux attach command");
          });
        }

        if (task.meta.session_url) {
          const webBtn = actions.createEl("button", {
            text: "Open session",
            cls: "cobs-btn",
          });
          webBtn.addEventListener("click", () => {
            window.open(task.meta.session_url, "_blank");
          });
        }

        if (status === "draft") {
          const launchBtn = actions.createEl("button", {
            text: "Launch",
            cls: "cobs-btn cobs-btn-primary",
          });
          launchBtn.addEventListener("click", () => {
            this.plugin.launchTask(task.file);
          });
        }

        // Fork button for any non-draft task
        if (status !== "draft") {
          const forkBtn = actions.createEl("button", {
            text: "Fork",
            cls: "cobs-btn",
          });
          forkBtn.addEventListener("click", () => {
            this.plugin.forkTask(task.file, task.meta);
          });
        }
      }
    }
  }

  private async loadTasks(): Promise<TaskEntry[]> {
    const tasksDir = this.plugin.settings.tasksDir;
    const tasks: TaskEntry[] = [];

    const files = this.app.vault.getMarkdownFiles();
    for (const file of files) {
      if (!file.path.startsWith(tasksDir + "/") && file.path.split("/")[0] !== tasksDir) {
        continue;
      }
      try {
        const content = await this.app.vault.read(file);
        const parsed = parseFrontmatter(content);
        if (parsed && parsed.meta.task_id) {
          tasks.push({ file, meta: parsed.meta });
        }
      } catch {
        // Skip unparseable files
      }
    }

    return tasks;
  }
}
