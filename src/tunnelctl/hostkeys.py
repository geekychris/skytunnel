"""SSH host-key verification settings shared by the agent and the CLI."""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

INSECURE_ENV_VAR = "TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK"
_TRUTHY = {"1", "true", "yes", "on"}


def known_hosts_option(known_hosts_file: str, *, insecure: bool = False) -> str | None:
    """Return the value to pass as asyncssh's ``known_hosts`` argument.

    Host keys are verified against ``known_hosts_file`` unless the explicit
    opt-in (``insecure`` or the TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK env var)
    is set, in which case verification is disabled (``None``).
    """
    if insecure or os.environ.get(INSECURE_ENV_VAR, "").strip().lower() in _TRUTHY:
        logger.warning("SSH host key verification is DISABLED (insecure opt-in)")
        return None
    return str(Path(known_hosts_file).expanduser())
