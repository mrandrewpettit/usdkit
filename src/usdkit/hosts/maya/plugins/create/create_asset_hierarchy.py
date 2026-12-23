"""Create the |{name}|geo|render asset hierarchy: untyped root, Scope geo and render."""

from __future__ import annotations

import maya.cmds as cmds

from .....core import checks
from .....core.constants import GEO_GROUP, RENDER_GROUP, ROOT_PRIM_TYPE, SCOPE_PRIM_TYPE
from .....core.log import get_logger
from ...api.hierarchy import asset_root, lock_transform, render_group, set_usd_type
from ...api.lib import undo_chunk, warn

log = get_logger(__name__)


def _ensure_group(name: str, parent: str | None) -> str:
    # Built from the parent path: short names like "geo" are often shared by several assets
    path = f"{parent or ''}|{name}"
    if not cmds.objExists(path):
        kwargs = {"parent": parent} if parent else {}
        cmds.createNode("transform", name=name, skipSelect=True, **kwargs)
    return path


def create_asset_hierarchy(name: str, members: list[str] | None = None) -> str | None:
    """Create (or complete) |{name}|geo|render and parent members under render, as one undo step.

    The root is left untyped; geo and render are tagged as Scope. Transforms are locked at
    the origin so the asset exports cleanly (placement belongs on the prim that references it).

    Returns:
        The asset root, or None if name is invalid
    """
    if problem := checks.identifier(name, "asset name", capital=True):
        warn(problem)
        return None
    with undo_chunk("usdkitCreateAssetHierarchy"):
        root = _ensure_group(name, None)
        geo = _ensure_group(GEO_GROUP, root)
        render = _ensure_group(RENDER_GROUP, geo)
        set_usd_type(root, ROOT_PRIM_TYPE)
        for group in (geo, render):
            set_usd_type(group, SCOPE_PRIM_TYPE)
        for group in (root, geo, render):
            lock_transform(group)
        to_parent = [m for m in members or [] if not m.startswith(render_group(name) + "|")]
        if to_parent:
            cmds.parent(to_parent, render_group(name))
    log.info("Asset hierarchy ready: %s|%s|%s", asset_root(name), GEO_GROUP, RENDER_GROUP)
    return asset_root(name)


def run() -> None:
    """Shelf entry: ask for a name and build the hierarchy around the selected objects."""
    members = cmds.ls(selection=True, long=True, type="transform") or []
    result = cmds.promptDialog(
        title="Create Asset Hierarchy",
        message="Asset name:",
        button=["Create", "Cancel"],
        defaultButton="Create",
        cancelButton="Cancel",
        dismissString="Cancel",
    )
    if result != "Create":
        return
    root = create_asset_hierarchy(cmds.promptDialog(query=True, text=True).strip(), members)
    if root:
        cmds.select(root, replace=True)
        cmds.inViewMessage(assistMessage=f"Asset hierarchy: {root}", position="topCenter", fade=True)
