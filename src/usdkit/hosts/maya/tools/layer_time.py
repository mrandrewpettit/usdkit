"""Write frame range and rate onto a USD layer that is open in the stage, or onto a file on disk."""

from __future__ import annotations

import os

import maya.cmds as cmds

from ....core.log import get_logger
from ....usd.layers import set_time_metadata
from ..api.lib import ensure_usd_plugin, frames_per_second, warn

log = get_logger(__name__)

WINDOW = "usdkitLayerTimeWin"
LABEL_WIDTH = 110


def _error(message: str) -> None:
    warn(message)
    cmds.confirmDialog(title="Set Layer Time", message=message, button=["OK"])


def show() -> None:
    """Shelf entry: pick an open layer and write its time metadata."""
    try:
        ensure_usd_plugin()
        _show()
    except Exception as e:
        log.exception("Set Layer Time failed")
        _error(f"Set Layer Time failed: {e}")


def stage_file_layers() -> list:
    """File-backed layers in the selected proxy's stack, otherwise every proxy in the scene.

    The edit target is first, then the root layer, then the rest of the layer stack. Referenced
    asset layers are left out; browse the file when the layer is not in that stack.
    """
    import mayaUsd.ufe

    shapes = _proxy_shapes()
    layers = []
    seen = set()
    for shape in shapes:
        stage = mayaUsd.ufe.getStage(shape)
        if not stage:
            continue
        ordered = [stage.GetEditTarget().GetLayer(), stage.GetRootLayer()]
        ordered.extend(stage.GetLayerStack(includeSessionLayers=False))
        for layer in ordered:
            if not layer or layer.anonymous or layer.identifier in seen:
                continue
            seen.add(layer.identifier)
            layers.append(layer)
        if layers:
            break
    return layers


def _proxy_shapes() -> list[str]:
    selected = {node.split(",")[0] for node in cmds.ls(selection=True, long=True) or []}
    shapes = []
    for node in selected:
        if not cmds.objExists(node):
            continue
        if cmds.nodeType(node) == "mayaUsdProxyShape":
            shapes.append(cmds.ls(node, long=True)[0])
        else:
            shapes.extend(cmds.listRelatives(node, shapes=True, type="mayaUsdProxyShape", fullPath=True) or [])
    if shapes:
        return shapes
    return cmds.ls(type="mayaUsdProxyShape", long=True) or []


def _layer_label(identifier: str, labels: set[str]) -> str:
    name = os.path.basename(identifier)
    if name not in labels:
        return name
    parent = os.path.basename(os.path.dirname(identifier))
    label = f"{parent}/{name}" if parent else identifier
    if label not in labels:
        return label
    return identifier


class LayerTime:
    def __init__(self) -> None:
        self.layers: dict[str, str] = {}
        self.menu = ""
        self.start = ""
        self.end = ""
        self.fps = ""

    def show(self) -> None:
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        if cmds.windowPref(WINDOW, exists=True):
            cmds.windowPref(WINDOW, remove=True)

        layers = stage_file_layers()
        labels: set[str] = set()
        items = []
        for layer in layers:
            label = _layer_label(layer.identifier, labels)
            labels.add(label)
            items.append((label, layer))

        start, end = _playback_range()
        cmds.window(WINDOW, title="Set Layer Time", widthHeight=(460, 180), resizeToFitChildren=True)
        cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnOffset=("both", 8))
        cmds.separator(style="none", height=4)
        self.menu = cmds.optionMenuGrp(
            label="Layer",
            adjustableColumn=2,
            columnWidth2=(LABEL_WIDTH, 320),
            annotation="File layers in the open stage. The edit target is listed first",
            changeCommand=lambda *_: self._load_layer_time(),
        )
        for label, layer in items:
            self.layers[label] = layer.identifier
            cmds.menuItem(label=label)
        cmds.button(label="Browse...", height=24, command=lambda *_: self._browse())
        self.start = cmds.floatFieldGrp(
            label="Start",
            value1=start,
            precision=3,
            columnWidth2=(LABEL_WIDTH, 80),
            annotation="startTimeCode",
        )
        self.end = cmds.floatFieldGrp(
            label="End",
            value1=end,
            precision=3,
            columnWidth2=(LABEL_WIDTH, 80),
            annotation="endTimeCode",
        )
        self.fps = cmds.floatFieldGrp(
            label="FPS",
            value1=frames_per_second(),
            precision=3,
            columnWidth2=(LABEL_WIDTH, 80),
            annotation="framesPerSecond and timeCodesPerSecond",
        )
        cmds.button(label="Use Maya Range", height=24, command=lambda *_: self._use_maya_range())
        cmds.button(label="Write Time", height=28, command=lambda *_: self._apply())
        cmds.showWindow(WINDOW)
        if items:
            self._load_layer_time()

    def _selected_identifier(self) -> str:
        label = cmds.optionMenuGrp(self.menu, query=True, value=True)
        return self.layers.get(label, "")

    def _load_layer_time(self) -> None:
        from pxr import Sdf

        identifier = self._selected_identifier()
        layer = Sdf.Layer.Find(identifier) if identifier else None
        if not layer:
            return
        root = layer.pseudoRoot
        if root.HasInfo("startTimeCode"):
            cmds.floatFieldGrp(self.start, edit=True, value1=root.GetInfo("startTimeCode"))
        if root.HasInfo("endTimeCode"):
            cmds.floatFieldGrp(self.end, edit=True, value1=root.GetInfo("endTimeCode"))
        if root.HasInfo("framesPerSecond"):
            cmds.floatFieldGrp(self.fps, edit=True, value1=root.GetInfo("framesPerSecond"))

    def _use_maya_range(self) -> None:
        start, end = _playback_range()
        cmds.floatFieldGrp(self.start, edit=True, value1=start)
        cmds.floatFieldGrp(self.end, edit=True, value1=end)
        cmds.floatFieldGrp(self.fps, edit=True, value1=frames_per_second())

    def _browse(self) -> None:
        start = cmds.workspace(query=True, rootDirectory=True)
        picked = cmds.fileDialog2(
            fileMode=1,
            caption="USD Layer",
            okCaption="Select",
            startingDirectory=start,
            fileFilter="USD (*.usd *.usda *.usdc)",
        )
        if not picked:
            return
        path = picked[0].replace("\\", "/")
        from pxr import Sdf

        layer = Sdf.Layer.FindOrOpen(path)
        if not layer:
            _error(f"Could not open {path}")
            return
        label = _layer_label(layer.identifier, set(self.layers))
        self.layers[label] = layer.identifier
        menu = cmds.optionMenuGrp(self.menu, query=True, fullPathName=True) + "|OptionMenu"
        cmds.menuItem(label=label, parent=menu)
        cmds.optionMenuGrp(self.menu, edit=True, value=label)
        self._load_layer_time()

    def _apply(self) -> None:
        from pxr import Sdf

        identifier = self._selected_identifier()
        if not identifier:
            _error("Choose a layer, or browse to a USD file.")
            return
        layer = Sdf.Layer.Find(identifier) or Sdf.Layer.FindOrOpen(identifier)
        if not layer:
            _error(f"Could not open {identifier}")
            return
        start = cmds.floatFieldGrp(self.start, query=True, value1=True)
        end = cmds.floatFieldGrp(self.end, query=True, value1=True)
        fps = cmds.floatFieldGrp(self.fps, query=True, value1=True)
        try:
            set_time_metadata(layer, start, end, fps)
            if not layer.Save():
                raise RuntimeError(f"Could not save {identifier}")
        except Exception as e:
            log.exception("Writing layer time failed")
            _error(str(e))
            return
        log.info("Wrote time %s-%s @ %s fps on %s", start, end, fps, identifier)
        cmds.inViewMessage(
            assistMessage=f"Time {start:g}-{end:g} @ {fps:g} on {os.path.basename(identifier)}",
            position="topCenter",
            fade=True,
        )
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)


def _playback_range() -> tuple[float, float]:
    start = cmds.playbackOptions(query=True, minTime=True)
    end = cmds.playbackOptions(query=True, maxTime=True)
    return float(start), float(end)


def _show() -> None:
    LayerTime().show()
