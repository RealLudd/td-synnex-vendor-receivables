"""
Credential management — Secure handling of SAP usernames and passwords.

Supports multiple credential sources:
- Environment variables
- Windows Credential Manager (keyring)
- Interactive prompt
- Direct (for testing only — never in production)

NEVER store passwords in code or config files.
"""

from __future__ import annotations

import getpass
import logging
import os
from dataclasses import dataclass
from typing import Optional

from sap_pilot.config.loader import SystemConfig

logger = logging.getLogger(__name__)


@dataclass
class Credentials:
    """SAP login credentials."""

    user: str
    password: str
    client: str = "100"
    language: str = "EN"


def get_credentials(
    system_config: Optional[SystemConfig] = None,
    source: str = "prompt",
    user_var: str = "",
    password_var: str = "",
    user: Optional[str] = None,
    password: Optional[str] = None,
) -> Credentials:
    """
    Get SAP credentials from the configured source.

    Args:
        system_config: SystemConfig with credential settings (preferred)
        source: Credential source ("env", "keyring", "prompt", "direct")
        user_var: Environment variable name for username
        password_var: Environment variable name for password
        user: Direct username (for source="direct" only)
        password: Direct password (for source="direct" only)

    Returns:
        Credentials object.
    """
    # Use system config if provided
    if system_config:
        source = system_config.credentials_source
        user_var = system_config.credentials_user_var
        password_var = system_config.credentials_password_var

    if source == "env":
        return _from_env(user_var, password_var, system_config)
    elif source == "keyring":
        return _from_keyring(system_config)
    elif source == "prompt":
        return _from_prompt(system_config)
    elif source == "direct":
        if not user or not password:
            raise ValueError("source='direct' requires user and password")
        return Credentials(
            user=user,
            password=password,
            client=system_config.client if system_config else "100",
            language=system_config.language if system_config else "EN",
        )
    else:
        raise ValueError(f"Unknown credential source: {source!r}")


def _from_env(
    user_var: str,
    password_var: str,
    system_config: Optional[SystemConfig],
) -> Credentials:
    """Read credentials from environment variables."""
    if not user_var:
        user_var = "SAP_USER"
    if not password_var:
        password_var = "SAP_PASSWORD"

    user = os.environ.get(user_var)
    password = os.environ.get(password_var)

    if not user:
        raise EnvironmentError(
            f"Environment variable '{user_var}' not set. "
            f"Set it with: set {user_var}=YOUR_USERNAME"
        )
    if not password:
        raise EnvironmentError(
            f"Environment variable '{password_var}' not set. "
            f"Set it with: set {password_var}=YOUR_PASSWORD"
        )

    return Credentials(
        user=user,
        password=password,
        client=system_config.client if system_config else "100",
        language=system_config.language if system_config else "EN",
    )


def _from_keyring(system_config: Optional[SystemConfig]) -> Credentials:
    """Read credentials from Windows Credential Manager."""
    try:
        import keyring
    except ImportError:
        raise ImportError(
            "keyring package required for credential source 'keyring'. "
            "Install with: pip install keyring"
        )

    service_name = "sap_pilot"
    system_name = system_config.name if system_config else "default"

    user = keyring.get_password(service_name, f"{system_name}_user")
    password = keyring.get_password(service_name, f"{system_name}_password")

    if not user or not password:
        raise ValueError(
            f"Credentials not found in keyring for system '{system_name}'. "
            f"Store them with:\n"
            f"  python -c \"import keyring; keyring.set_password('sap_pilot', '{system_name}_user', 'YOUR_USER')\"\n"
            f"  python -c \"import keyring; keyring.set_password('sap_pilot', '{system_name}_password', 'YOUR_PASS')\""
        )

    return Credentials(
        user=user,
        password=password,
        client=system_config.client if system_config else "100",
        language=system_config.language if system_config else "EN",
    )


def _from_prompt(system_config: Optional[SystemConfig]) -> Credentials:
    """Prompt user for credentials interactively."""
    system_name = system_config.name if system_config else "SAP"

    print(f"\nSAP Login — {system_name}")
    user = input("  Username: ").strip()
    password = getpass.getpass("  Password: ")

    if not user:
        raise ValueError("Username cannot be empty")

    return Credentials(
        user=user,
        password=password,
        client=system_config.client if system_config else "100",
        language=system_config.language if system_config else "EN",
    )
