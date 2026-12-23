"""Maya startup for usdkit, called from the module's userSetup.py."""

from __future__ import annotations

import maya.cmds as cmds

from ...core import log


def _build_shelf() -> None:
    from .shelf import build_shelf

    build_shelf()


def install() -> None:
    """Set up logging and, in an interactive session, build the USDKit shelf once the UI exists."""
    log.configure()
    if cmds.about(batch=True):
        return
    cmds.evalDeferred(_build_shelf, lowestPriority=True)
