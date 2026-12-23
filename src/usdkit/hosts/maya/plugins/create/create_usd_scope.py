"""Tag Maya groups to export as USD Scope prims."""

from __future__ import annotations

import maya.cmds as cmds

from .....core.constants import SCOPE_PRIM_TYPE
from .....core.log import get_logger
from ...api.hierarchy import has_identity_transform, lock_transform, set_usd_type
from ...api.lib import undo_chunk, warn

log = get_logger(__name__)


def tag_as_scope(groups: list[str]) -> tuple[list[str], list[str]]:
    """Tag groups as USD Scope and lock their transform channels, as one undo step.

    Groups that have a transform are skipped, so a Scope never silently loses one.

    Returns:
        (tagged, skipped)
    """
    tagged, skipped = [], []
    with undo_chunk("usdkitTagScope"):
        for node in groups:
            if not has_identity_transform(node):
                skipped.append(node)
                continue
            set_usd_type(node, SCOPE_PRIM_TYPE)
            lock_transform(node)
            tagged.append(node)
    return tagged, skipped


def run() -> None:
    """Shelf entry: tag the selected groups (transforms without shapes) as USD Scope."""
    groups = [
        node
        for node in cmds.ls(selection=True, long=True, type="transform") or []
        if not cmds.listRelatives(node, shapes=True, fullPath=True)
    ]
    if not groups:
        warn("Select one or more groups (transforms without shapes) to mark as USD Scope.")
        return

    tagged, skipped = tag_as_scope(groups)
    for node in skipped:
        log.info("Skipped %s: it has a transform, reset or freeze it first", node)
    if tagged:
        log.info("Marked as %s: %s", SCOPE_PRIM_TYPE, ", ".join(tagged))
        cmds.inViewMessage(
            assistMessage=f"USD {SCOPE_PRIM_TYPE}: {len(tagged)} group(s)", position="topCenter", fade=True
        )
    if skipped:
        warn(f"Skipped {len(skipped)} group(s) with transforms, see Script Editor.")