"""COBS configuration.

Configuration lives in `.cobs.toml` at the repo root. It stores:
- vault_path: absolute path to the Obsidian vault
- tasks_dir: relative path within the vault where task files live
- repo_path: absolute path to the git repo being worked on
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import BaseModel

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

import tomli_w


class CobsConfig(BaseModel):
    vault_path: str  # Absolute path to Obsidian vault root
    tasks_dir: str = "claude-tasks"  # Relative to vault root
    repo_path: str = ""  # Absolute path to git repo

    @property
    def vault(self) -> Path:
        return Path(self.vault_path)

    @property
    def tasks_path(self) -> Path:
        return self.vault / self.tasks_dir

    @property
    def repo(self) -> Path:
        return Path(self.repo_path) if self.repo_path else Path.cwd()


def find_config(start: Optional[Path] = None) -> Optional[Path]:
    """Walk up from *start* looking for .cobs.toml."""
    p = (start or Path.cwd()).resolve()
    while True:
        candidate = p / ".cobs.toml"
        if candidate.exists():
            return candidate
        if p.parent == p:
            return None
        p = p.parent


def load_config(path: Optional[Path] = None) -> CobsConfig:
    cfg_path = path or find_config()
    if cfg_path is None:
        raise FileNotFoundError(
            "No .cobs.toml found. Run `cobs init` to set up."
        )
    data = tomllib.loads(cfg_path.read_text())
    return CobsConfig(**data.get("cobs", data))


def save_config(cfg: CobsConfig, path: Path) -> None:
    path.write_bytes(tomli_w.dumps({"cobs": cfg.model_dump()}))
