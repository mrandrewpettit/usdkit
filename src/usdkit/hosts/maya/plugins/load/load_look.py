"""Open one look of an asset in the USD Layer Editor for editing.

With mayaLookLayers, the proxy loads look/{look}.look.usda, which sublayers the mat file and
references geo. Otherwise it loads payload.usda with that look selected. Either way the mat layer
is the edit target and the file the proxy opened is locked, so materials under /{name}/mtl can be
edited in the Outliner, Attribute Editor and LookdevX. No intermediate files are written.
"""

from __future__ import annotations

import os

import maya.cmds as cmds
import maya.mel as mel

from .....core.asset import AssetLayout, file_encoding
from .....core.constants import SHADING_VARIANT, SHADING_VARIANT_SET
from .....core.log import get_logger
from ...api.lib import ensure_usd_plugin, warn

log = get_logger(__name__)

ASSET_DIR_ATTR = "usdkitAssetDir"
LOOK_ATTR = "usdkitLook"
LAYER_EDITOR = "mayaUsdLayerEditor"


def existing_layout(asset_dir: str) -> AssetLayout | None:
    """Layout of a bootstrapped asset (asset and geo layers exist); new looks use the geo layer's encoding."""
    layout = AssetLayout.from_folder(asset_dir)
    if not (os.path.isfile(layout.geo) and os.path.isfile(layout.asset)):
        return None
    return AssetLayout(layout.asset_dir, layout.name, file_encoding(layout.geo))


def pick_asset_folder() -> str | None:
    start = cmds.workspace(query=True, rootDirectory=True)
    picked = cmds.fileDialog2(
        fileMode=3, caption="Select Asset Folder", okCaption="Select", startingDirectory=start
    )
    return picked[0] if picked else None


def _usd_path(file_path: str) -> str:
    return file_path.replace("\\", "/")


def _dag(shape: str) -> str:
    return cmds.ls(shape, long=True)[0]


def show_layer_editor(shape: str) -> None:
    """Open the USD Layer Editor on shape, rebuilding it if open: it misses filePath changes."""
    if cmds.about(batch=True):
        return
    try:
        mel.eval(f"mayaUsdLayerEditorWindow -reload {LAYER_EDITOR}")
    except RuntimeError:
        log.debug("USD Layer Editor not open yet")
    cmds.mayaUsdLayerEditorWindow(LAYER_EDITOR, proxyShape=_dag(shape))


def _reload_if_clean(file_path: str) -> None:
    """Pick up changes made on disk to a layer Maya already has in memory, unless it has edits."""
    from pxr import Sdf

    layer = Sdf.Layer.Find(_usd_path(file_path))
    if layer and not layer.dirty:
        layer.Reload(force=True)


def _check_stage_has(shape: str, file_path: str) -> None:
    import mayaUsd.ufe
    from pxr import Sdf

    stage = mayaUsd.ufe.getStage(_dag(shape))
    layer = Sdf.Layer.Find(_usd_path(file_path))
    used = {used.identifier for used in stage.GetUsedLayers()} if stage else set()
    if not stage or not layer or (layer not in stage.GetLayerStack() and layer.identifier not in used):
        root = stage.GetRootLayer().identifier if stage else None
        raise RuntimeError(f"The stage didn't pick up {file_path} (root layer: {root})")


def _select_look(shape: str, prim_name: str, look_name: str) -> None:
    """Select look_name on the session layer so the payload variant is composed before editing."""
    import mayaUsd.ufe

    stage = mayaUsd.ufe.getStage(_dag(shape))
    stage.SetEditTarget(stage.GetSessionLayer())
    prim = stage.GetPrimAtPath(f"/{prim_name}")
    if not prim:
        raise RuntimeError(f"Payload has no /{prim_name} prim")
    variant_set = prim.GetVariantSet(SHADING_VARIANT_SET)
    if not variant_set.IsValid():
        raise RuntimeError(f"/{prim_name} has no {SHADING_VARIANT_SET} variant set")
    variant_set.SetVariantSelection(look_name)


def _lock_layer(shape: str, file_path: str) -> None:
    """Same lock as the USD Layer Editor padlock. It can still be turned off there."""
    mel.eval(
        "mayaUsdLayerEditor -edit -skipSystemLocked -lockLayer 1 0 "
        f'"{_dag(shape)}" "{_usd_path(file_path)}"'
    )


def _set_edit_target(shape: str, file_path: str) -> None:
    """Make file_path the layer new opinions are written to."""
    mel.eval(f'mayaUsdEditTarget -edit -editTarget "{_usd_path(file_path)}" "{_dag(shape)}"')


def _set_string_attr(node: str, attr: str, value: str) -> None:
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType="string")
    cmds.setAttr(f"{node}.{attr}", value, type="string")


def look_proxy() -> str | None:
    """The look proxy to edit: the selected one, otherwise the one in the scene."""
    # A selected USD prim is listed as "|proxy|shape,/prim/path"
    selected = {node.split(",")[0] for node in cmds.ls(selection=True, long=True) or []}
    shapes = []
    for node in selected:
        if not cmds.objExists(node):
            continue
        if cmds.nodeType(node) == "mayaUsdProxyShape":
            shapes.append(node)
        else:
            shapes.extend(cmds.listRelatives(node, shapes=True, type="mayaUsdProxyShape", fullPath=True) or [])
    shapes = [shape for shape in shapes if cmds.attributeQuery(ASSET_DIR_ATTR, node=shape, exists=True)]
    if not shapes:
        shapes = [
            shape
            for shape in cmds.ls(type="mayaUsdProxyShape", long=True) or []
            if cmds.attributeQuery(ASSET_DIR_ATTR, node=shape, exists=True)
        ]
    return shapes[0] if shapes else None


def proxy_layout(shape: str) -> AssetLayout | None:
    """Asset layout of a look proxy."""
    if not cmds.attributeQuery(ASSET_DIR_ATTR, node=shape, exists=True):
        return None
    return existing_layout(cmds.getAttr(f"{shape}.{ASSET_DIR_ATTR}") or "")


def current_look(shape: str) -> str | None:
    if not cmds.attributeQuery(LOOK_ATTR, node=shape, exists=True):
        return None
    return cmds.getAttr(f"{shape}.{LOOK_ATTR}")


def show_look(shape: str, layout: AssetLayout, look_name: str) -> None:
    """Edit look_name. Maya look files open that file; otherwise the payload with the look selected."""
    from .....usd.shot import project_maya_look_layers

    mat = layout.mat(look_name)
    root = layout.look(look_name) if project_maya_look_layers(layout.asset_dir) else layout.payload
    for file_path in (root, mat):
        if not os.path.isfile(file_path):
            raise RuntimeError(f"Look '{look_name}' is missing {file_path}; add the look again to recreate it.")
        _reload_if_clean(file_path)
    cmds.setAttr(f"{shape}.filePath", _usd_path(root), type="string")
    if root == layout.payload:
        _select_look(shape, layout.name, look_name)
    _check_stage_has(shape, mat)
    # Target first: locking the current target makes Maya retarget to the session layer
    _set_edit_target(shape, mat)
    _lock_layer(shape, root)
    _set_string_attr(shape, LOOK_ATTR, look_name)
    log.info("Editing look %s of %s: %s", look_name, layout.name, mat)


def load_look(asset_dir: str, look_name: str = SHADING_VARIANT) -> str | None:
    """Create a look proxy for asset_dir and open look_name for editing.

    Returns:
        The proxy shape, or None on failure
    """
    if not asset_dir or not os.path.isdir(asset_dir):
        warn("Choose an existing asset folder.")
        return None
    layout = existing_layout(asset_dir)
    if not layout:
        warn(f"No asset and geo layers found in {asset_dir}; publish geo, then run Asset Bootstrap.")
        return None

    ensure_usd_plugin()
    parent = cmds.createNode("transform", name=f"{layout.name}_look", skipSelect=True)
    shape = cmds.createNode("mayaUsdProxyShape", name=f"{layout.name}_lookShape", parent=parent, skipSelect=True)
    cmds.connectAttr("time1.outTime", f"{shape}.time")
    _set_string_attr(shape, ASSET_DIR_ATTR, _usd_path(layout.asset_dir))
    try:
        show_look(shape, layout, look_name)
    except Exception as e:
        warn(f"Loading look '{look_name}' failed: {e}")
        return None
    show_layer_editor(shape)
    cmds.select(parent, replace=True)
    return shape


def run() -> None:
    """Shelf entry: ask for an asset folder and open its main look."""
    asset_dir = pick_asset_folder()
    if not asset_dir:
        return
    shape = load_look(asset_dir)
    if shape:
        cmds.inViewMessage(assistMessage=f"Editing look: {SHADING_VARIANT}", position="topCenter", fade=True)
