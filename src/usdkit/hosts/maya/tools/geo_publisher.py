"""Geo Publisher window: publish the scene's asset as USD."""

from __future__ import annotations

import os

import maya.cmds as cmds

from ....core import checks
from ....core.asset import component_folders
from ....core.constants import DATA_FORMAT, FORMATS
from ....core.shot import find_show_template
from ..api.lib import OptionVars, warn
from ..plugins.publish.publish_usd_asset import GeoExportOptions, publish_asset

WINDOW = "usdkitGeoPublisherWin"
LABEL_WIDTH = 80


class GeoPublisher:
    """cmds window around publish_asset; settings persist in usdkit_geoPublisher_* option vars."""

    def __init__(self) -> None:
        self.settings = OptionVars("usdkit_geoPublisher")
        self.controls: dict[str, str] = {}

    # ------------------------------------------------------------------ build

    def show(self) -> None:
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        # Maya restores the saved size over widthHeight, which would clip newly added controls
        if cmds.windowPref(WINDOW, exists=True):
            cmds.windowPref(WINDOW, remove=True)

        s = self.settings
        file_format = s.get("dataFormat", DATA_FORMAT)
        c = self.controls

        cmds.window(WINDOW, title="USD Geo Publisher", widthHeight=(420, 220), resizeToFitChildren=True)
        cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnOffset=("both", 8))
        cmds.separator(style="none", height=4)
        c["name"] = cmds.textFieldGrp(
            label="Asset name",
            text=s.get("assetName", "") or _selected_asset_name(),
            adjustableColumn=2,
            columnWidth2=(LABEL_WIDTH, 260),
            placeholderText="defaults to the selected asset root",
            annotation="Looks up chars/<name> or props/<name> under the show",
        )
        c["dataFormat"] = cmds.radioButtonGrp(
            label="Geo format",
            numberOfRadioButtons=2,
            labelArray2=("USDA (ASCII)", "USDC (binary)"),
            select=FORMATS.index(file_format if file_format in FORMATS else DATA_FORMAT) + 1,
            columnWidth3=(LABEL_WIDTH, 110, 110),
            annotation="Encoding of geo.usd; USDA only for debugging. Asset Bootstrap must already have written the interface",
        )
        cmds.separator(height=12, style="in")
        for key, label, default in (
            ("exportDisplayColor", "Export display color", False),
            ("exportArnoldSubdiv", "Export Arnold attributes", True),
        ):
            c[key] = cmds.checkBoxGrp(
                label="", label1=label, value1=s.get(key, default), columnWidth2=(LABEL_WIDTH, 200)
            )
        cmds.button(label="Publish Geo", height=30, command=lambda *_: self._publish())
        cmds.showWindow(WINDOW)

    # ------------------------------------------------------------------ callbacks

    def _values(self) -> dict:
        c = self.controls
        return {
            "assetName": cmds.textFieldGrp(c["name"], query=True, text=True).strip() or _selected_asset_name(),
            "dataFormat": FORMATS[cmds.radioButtonGrp(c["dataFormat"], query=True, select=True) - 1],
            **{
                key: bool(cmds.checkBoxGrp(c[key], query=True, value1=True))
                for key in ("exportDisplayColor", "exportArnoldSubdiv")
            },
        }

    def _publish(self) -> None:
        values = self._values()
        for key, value in values.items():
            self.settings.set(key, value)

        name = values["assetName"]
        if problem := checks.identifier(name, "asset name", capital=True):
            warn(problem)
            return
        show = find_show_template(cmds.workspace(query=True, rootDirectory=True))
        if not show:
            warn("No show.usda at the Maya project or a parent. Bootstrap a project and point the workspace there.")
            return
        folders = component_folders(os.path.dirname(show), name)
        if not folders:
            warn(f"No bootstrapped prop or character named {name} under the show.")
            return
        if len(folders) > 1:
            warn(f"{name} exists in both chars and props. Keep it in one of those folders.")
            return

        paths = publish_asset(
            folders[0],
            name,
            file_format=values["dataFormat"],
            options=GeoExportOptions(
                export_display_color=values["exportDisplayColor"],
                export_arnold_subdiv=values["exportArnoldSubdiv"],
            ),
        )
        if paths:
            if cmds.window(WINDOW, exists=True):
                cmds.deleteUI(WINDOW)
            cmds.inViewMessage(
                assistMessage=f"Published geo: {os.path.basename(paths['geo'])}", position="topCenter", fade=True
            )


def _selected_asset_name() -> str:
    """Root group of the selection when every selected object is under the same |{name}."""
    roots = []
    for item in cmds.ls(selection=True, long=True) or []:
        parts = item.split("|")
        if len(parts) > 1 and parts[1]:
            roots.append(parts[1])
    unique = list(dict.fromkeys(roots))
    return unique[0] if len(unique) == 1 else ""


def show() -> GeoPublisher:
    """Open the Geo Publisher window."""
    window = GeoPublisher()
    window.show()
    return window
