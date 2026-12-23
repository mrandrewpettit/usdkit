"""Project Bootstrap window: create the show root folders and show.usda."""

from __future__ import annotations

import os

import maya.cmds as cmds

from ....core.constants import SHOW_END_TIME, SHOW_FPS, SHOW_START_TIME
from ....core.log import get_logger
from ..api.lib import OptionVars, ensure_usd_plugin, meters_per_unit, up_axis, warn

log = get_logger(__name__)

WINDOW = "usdkitProjectBootstrapWin"
LABEL_WIDTH = 90


class ProjectBootstrap:
    """cmds window around create_project; the folder persists in usdkit_projectBootstrap_projectDir."""

    def __init__(self) -> None:
        self.settings = OptionVars("usdkit_projectBootstrap")
        self.controls: dict[str, str] = {}

    def show(self) -> None:
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        if cmds.windowPref(WINDOW, exists=True):
            cmds.windowPref(WINDOW, remove=True)

        c = self.controls
        cmds.window(WINDOW, title="USD Project Bootstrap", widthHeight=(480, 260), resizeToFitChildren=True)
        cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnOffset=("both", 8))
        cmds.separator(style="none", height=4)
        c["startTime"] = cmds.floatFieldGrp(
            label="Start frame",
            numberOfFields=1,
            value1=self.settings.get("startTime", SHOW_START_TIME),
            columnWidth2=(LABEL_WIDTH, 80),
            annotation="startTimeCode written on show.usda. Sequence and shot bootstrap copy it.",
        )
        c["endTime"] = cmds.floatFieldGrp(
            label="End frame",
            numberOfFields=1,
            value1=self.settings.get("endTime", SHOW_END_TIME),
            columnWidth2=(LABEL_WIDTH, 80),
            annotation="endTimeCode written on show.usda. Sequence and shot bootstrap copy it.",
        )
        c["fps"] = cmds.floatFieldGrp(
            label="Frame rate",
            numberOfFields=1,
            value1=self.settings.get("fps", SHOW_FPS),
            columnWidth2=(LABEL_WIDTH, 80),
            annotation="framesPerSecond and timeCodesPerSecond written on show.usda",
        )
        c["mayaLookLayers"] = cmds.checkBoxGrp(
            label="",
            label1="Maya look layers",
            value1=self.settings.get("mayaLookLayers", False),
            columnWidth2=(LABEL_WIDTH, 220),
            annotation="Write a look file per material variant so Maya can edit each look as local prims",
        )
        c["path"] = cmds.textFieldButtonGrp(
            label="Project",
            text=self.settings.get("projectDir", ""),
            buttonLabel="Browse...",
            adjustableColumn=2,
            columnWidth3=(LABEL_WIDTH, 300, 70),
            buttonCommand=lambda *_: self._browse(),
            annotation="Show root. Creates chars, props, libraries, sets, sequences, and show.usda",
        )
        cmds.text(
            label="Creates the root folders and show.usda. Up axis and units come from this Maya session. "
            "Frame range and rate are the fields above. sequences/ is left empty. Existing files are left untouched.",
            align="left",
            wordWrap=True,
        )
        cmds.button(label="Bootstrap Project", height=30, command=lambda *_: self._run())
        cmds.showWindow(WINDOW)

    def _browse(self) -> None:
        current = cmds.textFieldButtonGrp(self.controls["path"], query=True, text=True)
        start_dir = current if current and os.path.isdir(current) else cmds.workspace(query=True, rootDirectory=True)
        result = cmds.fileDialog2(fileMode=3, caption="Project Folder", startingDirectory=start_dir)
        if result:
            cmds.textFieldButtonGrp(self.controls["path"], edit=True, text=result[0])

    def _run(self) -> None:
        project_dir = cmds.textFieldButtonGrp(self.controls["path"], query=True, text=True).strip()
        maya_look_layers = bool(cmds.checkBoxGrp(self.controls["mayaLookLayers"], query=True, value1=True))
        start_time = cmds.floatFieldGrp(self.controls["startTime"], query=True, value1=True)
        end_time = cmds.floatFieldGrp(self.controls["endTime"], query=True, value1=True)
        fps = cmds.floatFieldGrp(self.controls["fps"], query=True, value1=True)
        self.settings.set("projectDir", project_dir)
        self.settings.set("mayaLookLayers", maya_look_layers)
        self.settings.set("startTime", start_time)
        self.settings.set("endTime", end_time)
        self.settings.set("fps", fps)
        if not project_dir:
            warn("No project folder set.")
            return
        if fps <= 0:
            warn("Frame rate must be greater than zero.")
            return

        ensure_usd_plugin()
        from ....usd.shot import create_project

        try:
            paths = create_project(
                project_dir,
                up_axis=up_axis(),
                meters_per_unit=meters_per_unit(),
                frames_per_second=fps,
                start_time_code=start_time,
                end_time_code=end_time,
                maya_look_layers=maya_look_layers,
            )
        except Exception as e:
            log.exception("Project bootstrap failed")
            warn(f"Bootstrap failed: {e}")
            return

        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        cmds.inViewMessage(
            assistMessage=f"Bootstrapped project: {os.path.basename(os.path.normpath(project_dir))}",
            position="topCenter",
            fade=True,
        )
        log.info("Bootstrapped project %s", paths["show"])


def show() -> ProjectBootstrap:
    """Open the Project Bootstrap window."""
    window = ProjectBootstrap()
    window.show()
    return window
