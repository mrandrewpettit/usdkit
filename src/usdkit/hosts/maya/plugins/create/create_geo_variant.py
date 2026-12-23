"""Geo variants as Maya object sets named {GEO_VARIANT_SET}_<variant>."""

from __future__ import annotations

import maya.cmds as cmds

from .....core import checks
from .....core.constants import GEO_VARIANT, GEO_VARIANT_SET_PREFIX
from .....core.log import get_logger
from ...api.hierarchy import asset_root
from ...api.lib import selection, warn

log = get_logger(__name__)


def geo_variant_sets(name: str) -> list[tuple[str, list[str]]]:
    """[(variant name, members)] for every {GEO_VARIANT_SET}_<variant> set with members under |{name}.

    Sets that only hold other assets' objects are ignored, so several assets can share a scene.
    """
    root = asset_root(name)
    variants = []
    for object_set in sorted(cmds.ls(f"{GEO_VARIANT_SET_PREFIX}*", type="objectSet") or []):
        members = cmds.ls(cmds.sets(object_set, query=True) or [], long=True) or []
        if any(member == root or member.startswith(root + "|") for member in members):
            variants.append((object_set[len(GEO_VARIANT_SET_PREFIX) :], members))
    return variants


def create_geo_variant_set(variant_name: str, members: list[str] | None = None) -> str | None:
    """Create (or add to) the {GEO_VARIANT_SET}_<variant_name> set from members or the selection."""
    if problem := checks.identifier(variant_name, "variant name", capital=True):
        warn(problem)
        return None
    members = selection() if members is None else members
    if not members:
        warn(f"Select the meshes, groups or faces for the {variant_name} variant.")
        return None
    set_name = f"{GEO_VARIANT_SET_PREFIX}{variant_name}"
    if cmds.objExists(set_name):
        cmds.sets(members, add=set_name)
    else:
        cmds.sets(members, name=set_name)
    log.info("%s now holds %d member(s)", set_name, len(cmds.sets(set_name, query=True) or []))
    return set_name


def run() -> None:
    """Shelf entry: ask for a variant name and put the selection in its set."""
    if not selection():
        warn("Select the meshes, groups or faces for the new variant first.")
        return
    result = cmds.promptDialog(
        title="New Model Variant",
        message=f"Variant name ({GEO_VARIANT_SET_PREFIX}<name>):",
        text=GEO_VARIANT,
        button=["Create", "Cancel"],
        defaultButton="Create",
        cancelButton="Cancel",
        dismissString="Cancel",
    )
    if result != "Create":
        return
    set_name = create_geo_variant_set(cmds.promptDialog(query=True, text=True).strip())
    if set_name:
        cmds.inViewMessage(assistMessage=f"Model variant set: {set_name}", position="topCenter", fade=True)
