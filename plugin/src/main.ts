import {
  App,
  Modal,
  Notice,
  Plugin,
  PluginSettingTab,
  Setting,
  TFile,
  TextAreaComponent,
} from "obsidian";
import { parseFrontmatter, replaceFrontmatter, serializeFrontmatter } from "./parse";
import { CobsTaskView, VIEW_TYPE_COBS } from "./taskView";
import { CobsSettings, DEFAULT_SETTINGS, TaskMeta } from "./types";

export default class CobsPlugin extends Plugin {
  settings: CobsSettings = DEFAULT_SETTINGS;

  async onload() {
    await this.loadSettings();

    // Register the task dashboard view
    this.registerView(VIEW_TYPE_COBS, (leaf) => new CobsTaskView(leaf, this));

    // Add ribbon icon to open dashboard
    this.addRibbonIcon("bot", "COBS Tasks", () => {
      this.activateView();
    });

    // Command: Open COBS dashboard
    this.addCommand({
      id: "open-cobs-dashboard",
      name: "Open COBS task dashboard",
      callback: () => this.activateView(),
    });

    // Command: Launch current file as a task
    this.addCommand({
      id: "launch-task",
      name: "Launch current file as a Claude task",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!file) return false;
        if (checking) return true;
        this.launchTask(file);
      },
    });

    // Command: Fork current task
    this.addCommand({
      id: "fork-task",
      name: "Fork current task with new prompt",
      checkCallback: (checking) => {
        const file = this.app.workspace.getActiveFile();
        if (!file) return false;
        if (checking) return true;
        this.forkFromCurrentFile(file);
      },
    });

    // Command: Create a new task (blank template)
    this.addCommand({
      id: "new-task",
      name: "Create new Claude task",
      callback: () => this.createNewTask(),
    });

    this.addSettingTab(new CobsSettingTab(this.app, this));
  }

  async activateView() {
    const { workspace } = this.app;
    let leaf = workspace.getLeavesOfType(VIEW_TYPE_COBS)[0];
    if (!leaf) {
      const rightLeaf = workspace.getRightLeaf(false);
      if (!rightLeaf) return;
      leaf = rightLeaf;
      await leaf.setViewState({ type: VIEW_TYPE_COBS, active: true });
    }
    workspace.revealLeaf(leaf);
  }

  notice(msg: string) {
    new Notice(msg);
  }

  async loadSettings() {
    this.settings = Object.assign({}, DEFAULT_SETTINGS, await this.loadData());
  }

  async saveSettings() {
    await this.saveData(this.settings);
  }

  /**
   * Launch a task file — outputs the `cobs launch` command.
   */
  async launchTask(file: TFile) {
    const content = await this.app.vault.read(file);
    const parsed = parseFrontmatter(content);

    if (!parsed) {
      // Not a task file yet — wrap it
      const taskId = file.basename;
      const meta: TaskMeta = {
        task_id: taskId,
        status: "draft",
      };
      const newContent = `---\n${serializeFrontmatter(meta)}\n---\n${content}`;
      await this.app.vault.modify(file, newContent);
    }

    new LaunchModal(this.app, this, file).open();
  }

  /**
   * Fork a task: create a new task with the current task as parent.
   */
  async forkTask(file: TFile, meta: TaskMeta) {
    new ForkModal(this.app, this, file, meta).open();
  }

  private async forkFromCurrentFile(file: TFile) {
    const content = await this.app.vault.read(file);
    const parsed = parseFrontmatter(content);
    if (!parsed) {
      this.notice("Current file is not a COBS task");
      return;
    }
    this.forkTask(file, parsed.meta);
  }

  /**
   * Create a new blank task.
   */
  async createNewTask() {
    const taskId = `task-${Date.now().toString(36)}`;
    const meta: TaskMeta = {
      task_id: taskId,
      status: "draft",
    };
    const content = `---\n${serializeFrontmatter(meta)}\n---\n# ${taskId}\n\nDescribe your task here.\n`;

    const tasksDir = this.settings.tasksDir;
    const path = `${tasksDir}/${taskId}.md`;

    // Ensure directory exists
    const folder = this.app.vault.getAbstractFileByPath(tasksDir);
    if (!folder) {
      await this.app.vault.createFolder(tasksDir);
    }

    const file = await this.app.vault.create(path, content);
    await this.app.workspace.openLinkText(file.path, "", false);
    this.notice(`Created new task: ${taskId}`);
  }
}

/**
 * Modal that shows the cobs launch command to copy.
 */
class LaunchModal extends Modal {
  plugin: CobsPlugin;
  file: TFile;

  constructor(app: App, plugin: CobsPlugin, file: TFile) {
    super(app);
    this.plugin = plugin;
    this.file = file;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h2", { text: "Launch Claude Task" });

    const vaultPath = (this.app.vault.adapter as any).basePath || "";
    const fullPath = `${vaultPath}/${this.file.path}`;

    const cliPath = this.plugin.settings.cobsCliPath;
    const repoPath = this.plugin.settings.repoPath;

    // CLI mode command
    const cliCmd = `cd ${repoPath} && ${cliPath} launch "${fullPath}" --mode cli`;
    const webCmd = `cd ${repoPath} && ${cliPath} launch "${fullPath}" --mode web`;

    contentEl.createEl("h4", { text: "CLI mode (tmux)" });
    const cliCode = contentEl.createEl("pre", { cls: "cobs-launch-cmd" });
    cliCode.createEl("code", { text: cliCmd });
    const cliCopy = contentEl.createEl("button", {
      text: "Copy",
      cls: "cobs-btn cobs-btn-primary",
    });
    cliCopy.addEventListener("click", () => {
      navigator.clipboard.writeText(cliCmd);
      this.plugin.notice("Copied CLI launch command");
    });

    contentEl.createEl("h4", { text: "Web mode" });
    const webCode = contentEl.createEl("pre", { cls: "cobs-launch-cmd" });
    webCode.createEl("code", { text: webCmd });
    const webCopy = contentEl.createEl("button", {
      text: "Copy",
      cls: "cobs-btn",
    });
    webCopy.addEventListener("click", () => {
      navigator.clipboard.writeText(webCmd);
      this.plugin.notice("Copied web launch command");
    });
  }

  onClose() {
    this.contentEl.empty();
  }
}

/**
 * Modal for forking a task.
 */
class ForkModal extends Modal {
  plugin: CobsPlugin;
  parentFile: TFile;
  parentMeta: TaskMeta;

  constructor(
    app: App,
    plugin: CobsPlugin,
    parentFile: TFile,
    parentMeta: TaskMeta,
  ) {
    super(app);
    this.plugin = plugin;
    this.parentFile = parentFile;
    this.parentMeta = parentMeta;
  }

  onOpen() {
    const { contentEl } = this;
    contentEl.createEl("h2", { text: "Fork Task" });
    contentEl.createEl("p", {
      text: `Forking from: ${this.parentMeta.task_id}`,
    });

    let newPrompt = "";
    const promptSetting = new Setting(contentEl)
      .setName("New prompt")
      .setDesc("The task description for the forked agent");

    let textArea: TextAreaComponent;
    promptSetting.addTextArea((ta) => {
      textArea = ta;
      ta.setPlaceholder(
        "Building on the previous experiment, I want to...",
      );
      ta.onChange((val) => {
        newPrompt = val;
      });
      // Make the textarea larger
      ta.inputEl.rows = 8;
      ta.inputEl.style.width = "100%";
    });

    const createBtn = contentEl.createEl("button", {
      text: "Create forked task",
      cls: "cobs-btn cobs-btn-primary",
    });
    createBtn.style.marginTop = "12px";

    createBtn.addEventListener("click", async () => {
      if (!newPrompt.trim()) {
        this.plugin.notice("Please enter a prompt for the forked task");
        return;
      }

      const taskId = `${this.parentMeta.task_id}-fork-${Date.now().toString(36)}`;
      const meta: TaskMeta = {
        task_id: taskId,
        status: "draft",
        parent_task: this.parentMeta.task_id,
        tags: [...(this.parentMeta.tags || [])],
      };

      const body = [
        `# ${taskId}`,
        "",
        `> Forked from [[${this.parentFile.basename}]]`,
        "",
        newPrompt,
      ].join("\n");

      const content = `---\n${serializeFrontmatter(meta)}\n---\n${body}\n`;
      const tasksDir = this.plugin.settings.tasksDir;
      const path = `${tasksDir}/${taskId}.md`;

      const folder = this.app.vault.getAbstractFileByPath(tasksDir);
      if (!folder) {
        await this.app.vault.createFolder(tasksDir);
      }

      const file = await this.app.vault.create(path, content);
      await this.app.workspace.openLinkText(file.path, "", false);
      this.plugin.notice(`Created forked task: ${taskId}`);
      this.close();
    });
  }

  onClose() {
    this.contentEl.empty();
  }
}

/**
 * Settings tab.
 */
class CobsSettingTab extends PluginSettingTab {
  plugin: CobsPlugin;

  constructor(app: App, plugin: CobsPlugin) {
    super(app, plugin);
    this.plugin = plugin;
  }

  display() {
    const { containerEl } = this;
    containerEl.empty();
    containerEl.createEl("h2", { text: "COBS Settings" });

    new Setting(containerEl)
      .setName("Repository path")
      .setDesc("Absolute path to the git repo being worked on")
      .addText((text) =>
        text
          .setPlaceholder("/home/user/my-project")
          .setValue(this.plugin.settings.repoPath)
          .onChange(async (value) => {
            this.plugin.settings.repoPath = value;
            await this.plugin.saveSettings();
          }),
      );

    new Setting(containerEl)
      .setName("Tasks directory")
      .setDesc("Folder in this vault where task files are stored")
      .addText((text) =>
        text
          .setPlaceholder("claude-tasks")
          .setValue(this.plugin.settings.tasksDir)
          .onChange(async (value) => {
            this.plugin.settings.tasksDir = value;
            await this.plugin.saveSettings();
          }),
      );

    new Setting(containerEl)
      .setName("Poll interval (ms)")
      .setDesc("How often to refresh task status in the dashboard")
      .addText((text) =>
        text
          .setPlaceholder("5000")
          .setValue(String(this.plugin.settings.pollIntervalMs))
          .onChange(async (value) => {
            const n = parseInt(value, 10);
            if (!isNaN(n) && n >= 1000) {
              this.plugin.settings.pollIntervalMs = n;
              await this.plugin.saveSettings();
            }
          }),
      );

    new Setting(containerEl)
      .setName("cobs CLI path")
      .setDesc("Path to the cobs CLI binary")
      .addText((text) =>
        text
          .setPlaceholder("cobs")
          .setValue(this.plugin.settings.cobsCliPath)
          .onChange(async (value) => {
            this.plugin.settings.cobsCliPath = value;
            await this.plugin.saveSettings();
          }),
      );
  }
}
