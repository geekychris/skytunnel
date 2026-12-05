"""Host key verification settings for outgoing SSH connections."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import asyncssh

logger = logging.getLogger(__name__)

INSECURE_ENV_VAR = "TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK"


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def known_hosts_option(
    known_hosts: str = "~/.ssh/known_hosts", *, insecure: bool = False
) -> str | asyncssh.SSHKnownHosts | None:
    """Return the ``known_hosts`` argument for ``asyncssh.connect``.

    Host keys are always verified unless the operator explicitly opts out via
    ``insecure`` (config) or the TUNNELCTL_INSECURE_SKIP_HOST_KEY_CHECK=1
    environment variable. A missing known_hosts file means *no* key is trusted
    (every host is refused) rather than falling back to accepting anything.
    """
    if insecure or _env_truthy(INSECURE_ENV_VAR):
        logger.warning("SSH host key verification is DISABLED (explicit opt-in)")
        return None
    path = Path(known_hosts).expanduser()
    if path.is_file():
        return str(path)
    logger.warning("known_hosts file %s not found; no host keys are trusted", path)
    return asyncssh.import_known_hosts("")
