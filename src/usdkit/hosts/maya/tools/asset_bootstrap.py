"""Asset Bootstrap window: create a prop or character interface, or a set assembly, before anything is published."""

from __future__ import annotations

import os

import maya.cmds as cmds

from ....core import checks
from ....core.asset import AssetLayout, asset_folder, file_encoding
from ....core.constants import ASSET_TYPES, DATA_FORMAT
from ....core.shot import find_show_template
from ....core.log import get_logger
from ..api.lib import OptionVars, ensure_usd_plugin, up_axis, warn

log = get_logger(__name__)

WINDOW = "usdkitAssetBootstrapWin"
LABEL_WIDTH = 90


class AssetBootstrap:
    """cmds window around bootstrap_asset_layers; settings persist in usdkit_assetBootstrap_* option vars."""

    def __init__(self) -> None:
        self.settings = OptionVars("usdkit_assetBootstrap")
        self.controls: dict[str, str] = {}

    def show(self) -> None:
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        if cmds.windowPref(WINDOW, exists=True):
            cmds.windowPref(WINDOW, remove=True)

        s = self.settings
        asset_type = s.get("assetType", ASSET_TYPES[0])
        c = self.controls

        cmds.window(WINDOW, title="USD Asset Bootstrap", widthHeight=(420, 180), resizeToFitChildren=True)
        cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnOffset=("both", 8))
        cmds.separator(style="none", height=4)
        c["assetType"] = cmds.optionMenuGrp(label="Asset type", columnWidth2=(LABEL_WIDTH, 120))
        for item in ASSET_TYPES:
            cmds.menuItem(label=item)
        cmds.optionMenuGrp(c["assetType"], edit=True, value=asset_type if asset_type in ASSET_TYPES else ASSET_TYPES[0])
        c["name"] = cmds.textFieldGrp(
            label="Asset name",
            text=s.get("assetName", ""),
            adjustableColumn=2,
            columnWidth2=(LABEL_WIDTH, 260),
            annotation="Goes in chars/, props/, or sets/ under the show, in a folder of this name",
        )
        cmds.text(
            label="The show folder comes from the Maya project. A prop or character gets the interface, "
            "payload, Main look and mat, and an empty geo file. A set gets an empty assembly; groups are added by hand.",
            align="left",
            wordWrap=True,
        )
        cmds.button(label="Bootstrap Asset", height=30, command=lambda *_: self._run())
        cmds.showWindow(WINDOW)

    def _values(self) -> dict:
        c = self.controls
        return {
            "assetName": cmds.textFieldGrp(c["name"], query=True, text=True).strip(),
            "assetType": cmds.optionMenuGrp(c["assetType"], query=True, value=True),
        }

    def _run(self) -> None:
        values = self._values()
        for key, value in values.items():
            self.settings.set(key, value)

        name = values["assetName"]
        asset_type = values["assetType"]
        if problem := checks.asset_type(asset_type):
            warn(problem)
            return
        if problem := checks.identifier(name, "asset name", capital=True):
            warn(problem)
            return
        show = find_show_template(cmds.workspace(query=True, rootDirectory=True))
        if not show:
            warn("No show.usda at the Maya project or a parent. Bootstrap a project and point the workspace there.")
            return
        asset_dir = asset_folder(os.path.dirname(show), asset_type, name)

        layout = AssetLayout.from_folder(asset_dir, name)

        ensure_usd_plugin()
        from ....usd.bootstrap import bootstrap_asset_layers, bootstrap_set_layer
        from ....usd.shot import project_maya_look_layers

        try:
            if asset_type == "set":
                written = bootstrap_set_layer(asset_dir, layout.name, up_axis())
            else:
                encoding = file_encoding(layout.geo) if os.path.isfile(layout.geo) else DATA_FORMAT
                layout = AssetLayout.from_folder(asset_dir, layout.name, encoding)
                for message in bootstrap_asset_layers(
                    layout, asset_type, up_axis(), maya_look_layers=project_maya_look_layers(asset_dir)
                ):
                    warn(message)
                written = layout.asset
        except Exception as e:
            log.exception("Asset bootstrap failed")
            warn(f"Asset bootstrap failed: {e}")
            return

        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        cmds.inViewMessage(
            assistMessage=f"Bootstrapped asset: {os.path.basename(written)}",
            position="topCenter",
            fade=True,
        )
        log.info("Bootstrapped %s", written)


def show() -> AssetBootstrap:
    """Open the Asset Bootstrap window."""
    window = AssetBootstrap()
    window.show()
    return window
