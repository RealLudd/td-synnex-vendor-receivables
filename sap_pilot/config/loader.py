"""
Config Loader — Load SAP system configuration from YAML files.

Configuration file format (config/systems.yaml):

    systems:
      PRD:
        connection: "PRD [Production]"
        client: "100"
        language: "EN"
        max_sessions: 3
        credentials:
          source: "env"  # or "keyring", "prompt"
          user_var: "SAP_USER"
          password_var: "SAP_PASSWORD"

      DEV:
        connection: "DEV [Development]"
        client: "200"
        language: "EN"

    defaults:
      on_error: "skip_and_log"
      screenshot_dir: "screenshots"
      log_dir: "logs"
      checkpoint_dir: "checkpoints"
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class SystemConfig:
    """Configuration for a single SAP system."""

    name: str
    connection: str
    client: str = "100"
    language: str = "EN"
    max_sessions: int = 3
    credentials_source: str = "prompt"
    credentials_user_var: str = ""
    credentials_password_var: str = ""

    def __repr__(self) -> str:
        return f"SystemConfig(name={self.name!r}, connection={self.connection!r}, client={self.client!r})"


@dataclass
class SAPConfig:
    """Full SAP pilot configuration."""

    systems: dict[str, SystemConfig] = field(default_factory=dict)
    on_error: str = "skip_and_log"
    screenshot_dir: str = "screenshots"
    log_dir: str = "logs"
    checkpoint_dir: str = "checkpoints"

    def get_system(self, name: str) -> SystemConfig:
        """Get configuration for a specific SAP system."""
        if name not in self.systems:
            available = list(self.systems.keys())
            raise KeyError(
                f"System '{name}' not found in config. Available: {available}"
            )
        return self.systems[name]

    @property
    def system_names(self) -> list[str]:
        return list(self.systems.keys())


def load_config(filepath: str = "config/systems.yaml") -> SAPConfig:
    """
    Load configuration from a YAML file.

    Args:
        filepath: Path to the YAML config file.

    Returns:
        SAPConfig with all system configurations.
    """
    path = Path(filepath)

    if not path.exists():
        logger.warning("Config file not found: %s — using defaults", filepath)
        return SAPConfig()

    import yaml

    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if not raw:
        return SAPConfig()

    config = SAPConfig()

    # Load defaults
    defaults = raw.get("defaults", {})
    config.on_error = defaults.get("on_error", "skip_and_log")
    config.screenshot_dir = defaults.get("screenshot_dir", "screenshots")
    config.log_dir = defaults.get("log_dir", "logs")
    config.checkpoint_dir = defaults.get("checkpoint_dir", "checkpoints")

    # Load systems
    for name, sys_data in raw.get("systems", {}).items():
        creds = sys_data.get("credentials", {})
        system = SystemConfig(
            name=name,
            connection=sys_data.get("connection", name),
            client=str(sys_data.get("client", "100")),
            language=sys_data.get("language", "EN"),
            max_sessions=int(sys_data.get("max_sessions", 3)),
            credentials_source=creds.get("source", "prompt"),
            credentials_user_var=creds.get("user_var", ""),
            credentials_password_var=creds.get("password_var", ""),
        )
        config.systems[name] = system

    logger.info("Config loaded: %d systems from %s", len(config.systems), filepath)
    return config


def create_default_config(filepath: str = "config/systems.yaml"):
    """Create a default configuration file as a starting point."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    content = """# SAP Pilot Configuration
# Copy this file and adjust for your SAP systems.

systems:
  PRD:
    connection: "PRD [Production]"  # Must match SAP Logon name exactly
    client: "100"
    language: "EN"
    max_sessions: 3  # SAP 6.8 typically supports up to 3
    credentials:
      source: "env"  # Options: "env", "keyring", "prompt"
      user_var: "SAP_USER_PRD"
      password_var: "SAP_PASSWORD_PRD"

  DEV:
    connection: "DEV [Development]"
    client: "200"
    language: "EN"
    max_sessions: 6
    credentials:
      source: "prompt"  # Will ask at runtime

defaults:
  on_error: "skip_and_log"  # Options: "skip_and_log", "abort", "pause"
  screenshot_dir: "screenshots"
  log_dir: "logs"
  checkpoint_dir: "checkpoints"
"""

    path.write_text(content, encoding="utf-8")
    logger.info("Default config created: %s", filepath)
