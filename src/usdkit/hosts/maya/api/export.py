"""USD export of Maya meshes: mayaUSDExport and Arnold data."""

from __future__ import annotations

import os

import maya.cmds as cmds

from ....core.fs import copy_with_retry, temp_dir
from ....core.log import get_logger
from ....usd.layers import untype_roots
from .hierarchy import get_export_targets
from .lib import ensure_usd_plugin, select, selection, warn

log = get_logger(__name__)

# (Maya shape attr, Arnold param, read enum as its name)
ARNOLD_SUBDIV_ATTRS = (
    ("aiSubdivIterations", "subdiv_iterations", False),
    # Enums go out by name (e.g. "edge_length"), which is what Arnold expects
    ("aiSubdivAdaptiveMetric", "subdiv_adaptive_metric", True),
    ("aiSubdivPixelError", "subdiv_adaptive_error", False),
)


def gather_arnold_subdiv(transforms: list[str]) -> dict[str, dict[str, object]]:
    """{transform: {arnold param: value}} from each mesh shape's aiSubdiv* attributes."""
    values_by_transform = {}
    for transform in transforms:
        shapes = cmds.listRelatives(transform, shapes=True, type="mesh", fullPath=True, noIntermediate=True) or []
        if not shapes:
            continue
        shape = shapes[0]
        if not cmds.attributeQuery("aiSubdivIterations", node=shape, exists=True):
            warn(f"{shape} has no Arnold attributes, skipping its Arnold data")
            continue
        values = {}
        for maya_attr, param, as_string in ARNOLD_SUBDIV_ATTRS:
            if cmds.attributeQuery(maya_attr, node=shape, exists=True):
                values[param] = cmds.getAttr(f"{shape}.{maya_attr}", asString=as_string)
        values_by_transform[transform] = values
    return values_by_transform


def _write_arnold_subdiv(file_path: str, transforms: list[str]) -> None:
    from ....usd.arnold import write_subdiv_primvars

    values = gather_arnold_subdiv(transforms)
    if not values:
        warn("No Arnold attributes found - is MtoA loaded?")
        return
    for transform in write_subdiv_primvars(file_path, values):
        warn(f"No exported mesh found for {transform}, skipping its Arnold data")
    log.info("Wrote Arnold data for %d mesh(es)", len(values))


def export_meshes(
    file_path: str,
    items: list[str] | None = None,
    export_display_color: bool = False,
    export_arnold_subdiv: bool = True,
    kind: str = "group",
    usd_format: str | None = None,
) -> str | None:
    """Export meshes to USD.

    Args:
        file_path: Destination .usda / .usdc / .usd file
        usd_format: Encoding ("usda" / "usdc") of a .usd file; defaults to usda
        items: Meshes, groups or components to export; defaults to the selection
        export_display_color: Export displayColor and color set primvars
        export_arnold_subdiv: Write each shape's Arnold subdivision iterations, adaptive metric and
            adaptive error as primvars:arnold:subdiv_*
        kind: Model kind authored on the exported root prims

    Returns:
        The exported file path, or None on failure
    """
    items = selection() if items is None else items
    transforms = get_export_targets(items)
    if not transforms:
        warn("Select one or more meshes to export.")
        return None
    if not file_path:
        warn("No export path set.")
        return None

    ensure_usd_plugin()
    extension = os.path.splitext(file_path)[1].lower()
    usd_format = (usd_format or "usda") if extension == ".usd" else ("usdc" if extension == ".usdc" else "usda")
    previous_selection = selection()
    try:
        # The Arnold data needs a second write; doing that next to the export collides with sync
        # clients (Synology, Dropbox, ...) that lock the freshly written file, so build it in a
        # temp folder and copy the finished file over once
        with temp_dir("usdkit_export_") as work_dir:
            work_path = os.path.join(work_dir, os.path.basename(file_path)) if export_arnold_subdiv else file_path
            if os.path.dirname(work_path):
                os.makedirs(os.path.dirname(work_path), exist_ok=True)
            select(transforms)
            cmds.mayaUSDExport(
                file=work_path,
                selection=True,
                exportDisplayColor=export_display_color,
                exportColorSets=export_display_color,
                exportMaterials=False,
                defaultUSDFormat=usd_format,
                kind=kind,
            )
            # mayaUSDExport writes the asset root as Xform. The referencing prim supplies the type.
            untype_roots(work_path)
            if export_arnold_subdiv:
                try:
                    _write_arnold_subdiv(work_path, transforms)
                except Exception as e:
                    warn(f"Writing Arnold data failed, exporting without it: {e}")
                copy_with_retry(work_path, file_path)
        log.info("Exported %d mesh(es) to %s", len(transforms), file_path)
        return file_path
    except Exception as e:
        warn(f"Export failed: {e}")
        return None
    finally:
        select(previous_selection)
