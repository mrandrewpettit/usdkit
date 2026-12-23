"""Add a look to an asset: its mat and look layers, and a look variant in the payload and asset layers."""

from __future__ import annotations

import maya.cmds as cmds

from .....core import checks
from .....core.asset import AssetLayout
from .....core.log import get_logger
from ...api.lib import ensure_usd_plugin, warn
from ..load.load_look import existing_layout, look_proxy, pick_asset_folder, proxy_layout

log = get_logger(__name__)


def add_look(layout: AssetLayout, look: str) -> bool | None:
    """Add look to the asset. None when the name is invalid or adding failed."""
    if problem := checks.identifier(look, "look name", capital=True):
        warn(problem)
        return None
    ensure_usd_plugin()
    from .....usd.interface import add_look as add

    try:
        added = add(layout, look)
    except Exception as e:
        warn(f"Adding look failed: {e}")
        return None
    if added:
        log.info("Added look %s to %s: %s", look, layout.name, layout.mat(look))
    else:
        warn(f"Look '{look}' already exists on {layout.asset}; left it as it is.")
    return added


def _asset_layout() -> AssetLayout | None:
    """Layout of the loaded look's asset, otherwise of an asset folder the user picks."""
    shape = look_proxy()
    if shape:
        layout = proxy_layout(shape)
        if layout:
            return layout
    asset_dir = pick_asset_folder()
    if not asset_dir:
        return None
    layout = existing_layout(asset_dir)
    if not layout:
        warn(f"No asset and geo layers found in {asset_dir}; publish geo, then run Asset Bootstrap.")
    return layout


def run() -> None:
    """Shelf entry: add a look to the loaded asset, or to an asset folder the user picks."""
    layout = _asset_layout()
    if not layout:
        return
    result = cmds.promptDialog(
        title="New Look Variant",
        message=f"Look name for {layout.name}:",
        button=["Create", "Cancel"],
        defaultButton="Create",
        cancelButton="Cancel",
        dismissString="Cancel",
    )
    if result != "Create":
        return
    look = cmds.promptDialog(query=True, text=True).strip()
    if add_look(layout, look):
        cmds.inViewMessage(assistMessage=f"Look variant: {look}", position="topCenter", fade=True)
