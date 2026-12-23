"""Sequence / Shot Bootstrap window: create an entry layer plus department sublayers."""

from __future__ import annotations

import os

import maya.cmds as cmds

from ....core import checks
from ....core.asset import relative_asset_path
from ....core.constants import SHOT_DEPARTMENTS
from ....core.shot import default_base_layer
from ....core.log import get_logger
from ..api.lib import OptionVars, ensure_usd_plugin, meters_per_unit, up_axis, warn

log = get_logger(__name__)

WINDOW = "usdkitShotBootstrapWin"
LABEL_WIDTH = 110
KIND_SEQUENCE = "Sequence"
KIND_SHOT = "Shot"


class ShotBootstrap:
    """cmds window around create_shot; settings persist in usdkit_shotBootstrap_* option vars."""

    def __init__(self) -> None:
        self.settings = OptionVars("usdkit_shotBootstrap")
        self.controls: dict[str, str] = {}
        self.department_checks: dict[str, str] = {}

    def show(self) -> None:
        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        if cmds.windowPref(WINDOW, exists=True):
            cmds.windowPref(WINDOW, remove=True)

        s = self.settings
        kind = s.get("kind", KIND_SHOT)
        c = self.controls

        cmds.window(WINDOW, title="USD Sequence / Shot Bootstrap", widthHeight=(520, 380), resizeToFitChildren=True)
        cmds.columnLayout(adjustableColumn=True, rowSpacing=6, columnOffset=("both", 8))
        cmds.separator(style="none", height=4)

        c["kind"] = cmds.radioButtonGrp(
            label="Kind",
            numberOfRadioButtons=2,
            labelArray2=(KIND_SEQUENCE, KIND_SHOT),
            select=1 if kind == KIND_SEQUENCE else 2,
            columnWidth3=(LABEL_WIDTH, 100, 100),
            annotation="A sequence folder is sequences/<name>. A shot folder is sequences/<sequence>/<shot>. The name is the folder name",
        )
        c["path"] = cmds.textFieldButtonGrp(
            label="Folder",
            text=s.get("shotDir", ""),
            buttonLabel="Browse...",
            adjustableColumn=2,
            columnWidth3=(LABEL_WIDTH, 300, 70),
            buttonCommand=lambda *_: self._browse_folder(),
            annotation="The folder name is the sequence or shot name",
        )

        cmds.separator(height=10, style="in")
        cmds.text(label="Departments (strongest → weakest)", align="left")
        saved_departments = {
            part.strip() for part in s.get("departments", ",".join(SHOT_DEPARTMENTS)).split(",") if part.strip()
        }
        for department in SHOT_DEPARTMENTS:
            self.department_checks[department] = cmds.checkBoxGrp(
                label="",
                label1=department,
                value1=department in saved_departments if saved_departments else True,
                columnWidth2=(LABEL_WIDTH, 200),
            )
        c["extraDepartments"] = cmds.textFieldGrp(
            label="Extra depts",
            text=s.get("extraDepartments", ""),
            adjustableColumn=2,
            columnWidth2=(LABEL_WIDTH, 300),
            placeholderText="comma-separated, strongest first; prepended to the checked list",
            annotation="Optional departments inserted ahead of the checked defaults, strongest first",
        )

        cmds.separator(height=10, style="in")
        c["baseLayer"] = cmds.textFieldButtonGrp(
            label="Base layer",
            text=s.get("baseLayer", ""),
            buttonLabel="Browse...",
            adjustableColumn=2,
            columnWidth3=(LABEL_WIDTH, 300, 70),
            buttonCommand=lambda *_: self._browse_base(),
            annotation="Optional layer appended under the department stack. Empty uses show.usda for a sequence and the sequence entry for a shot",
        )
        cmds.text(
            label="upAxis and metersPerUnit are taken from the current Maya session.",
            align="left",
            wordWrap=True,
        )

        cmds.button(label="Bootstrap", height=30, command=lambda *_: self._run())
        cmds.showWindow(WINDOW)

    def _browse_folder(self) -> None:
        current = cmds.textFieldButtonGrp(self.controls["path"], query=True, text=True)
        start_dir = current if current and os.path.isdir(current) else cmds.workspace(query=True, rootDirectory=True)
        result = cmds.fileDialog2(fileMode=3, caption="Sequence / Shot Folder", startingDirectory=start_dir)
        if result:
            cmds.textFieldButtonGrp(self.controls["path"], edit=True, text=result[0])

    def _browse_base(self) -> None:
        current = cmds.textFieldButtonGrp(self.controls["baseLayer"], query=True, text=True)
        start = current if current and os.path.isfile(current) else cmds.textFieldButtonGrp(
            self.controls["path"], query=True, text=True
        )
        start_dir = (
            os.path.dirname(start)
            if start and not os.path.isdir(start)
            else (start or cmds.workspace(query=True, rootDirectory=True))
        )
        result = cmds.fileDialog2(
            fileMode=1,
            caption="Base Layer (sequence)",
            startingDirectory=start_dir,
            fileFilter="USD (*.usd *.usda *.usdc);;All Files (*.*)",
        )
        if result:
            cmds.textFieldButtonGrp(self.controls["baseLayer"], edit=True, text=result[0])

    def _selected_departments(self) -> tuple[str, ...]:
        extras = [
            part.strip()
            for part in cmds.textFieldGrp(self.controls["extraDepartments"], query=True, text=True).split(",")
            if part.strip()
        ]
        checked = [
            name
            for name, control in self.department_checks.items()
            if cmds.checkBoxGrp(control, query=True, value1=True)
        ]
        return tuple(extras + checked)

    def _values(self) -> dict:
        c = self.controls
        kind = KIND_SEQUENCE if cmds.radioButtonGrp(c["kind"], query=True, select=True) == 1 else KIND_SHOT
        departments = self._selected_departments()
        return {
            "kind": kind,
            "shotDir": cmds.textFieldButtonGrp(c["path"], query=True, text=True).strip(),
            "departments": ",".join(departments),
            "extraDepartments": cmds.textFieldGrp(c["extraDepartments"], query=True, text=True).strip(),
            "baseLayer": cmds.textFieldButtonGrp(c["baseLayer"], query=True, text=True).strip(),
        }

    def _resolve_base_layer(self, layer_dir: str, base_layer: str, kind: str, chosen_dir: str) -> str | None:
        if not base_layer:
            return default_base_layer(chosen_dir, "sequence" if kind == KIND_SEQUENCE else "shot")
        if os.path.isfile(base_layer):
            return relative_asset_path(base_layer, layer_dir)
        return base_layer.replace("\\", "/")

    def _run(self) -> None:
        values = self._values()
        for key, value in values.items():
            self.settings.set(key, value)

        shot_dir = values["shotDir"]
        if problem := checks.folder_set(shot_dir, "folder"):
            warn(problem)
            return
        departments = self._selected_departments()
        if problem := checks.departments_selected(departments):
            warn(problem)
            return
        for department in departments:
            if problem := checks.identifier(department, "department name"):
                warn(problem)
                return

        is_sequence = values["kind"] == KIND_SEQUENCE
        name = os.path.basename(os.path.normpath(shot_dir))
        layer_dir = os.path.join(os.path.normpath(shot_dir), name) if is_sequence else shot_dir
        if problem := checks.identifier(name, "name"):
            warn(problem)
            return
        base_layer = self._resolve_base_layer(layer_dir, values["baseLayer"], values["kind"], shot_dir)
        if base_layer is None and not values["baseLayer"]:
            if is_sequence:
                warn("No show.usda found at the sequence folder or a parent. Bootstrap a project first.")
            else:
                warn("No sequence entry found at ../<sequence>/<sequence>.usda. Bootstrap the sequence first.")
            return

        ensure_usd_plugin()
        from ....usd.shot import create_shot, project_time_metadata

        time = project_time_metadata(shot_dir)
        try:
            paths = create_shot(
                layer_dir,
                name,
                departments=departments,
                base_layer=base_layer,
                up_axis=up_axis(),
                meters_per_unit=meters_per_unit(),
                frames_per_second=time["framesPerSecond"],
                time_codes_per_second=time["timeCodesPerSecond"],
                start_time_code=time["startTimeCode"],
                end_time_code=time["endTimeCode"],
            )
        except Exception as e:
            log.exception("Sequence / shot bootstrap failed")
            warn(f"Bootstrap failed: {e}")
            return

        if cmds.window(WINDOW, exists=True):
            cmds.deleteUI(WINDOW)
        cmds.inViewMessage(
            assistMessage=f"Bootstrapped {values['kind'].lower()}: {os.path.basename(paths['shot'])}",
            position="topCenter",
            fade=True,
        )
        log.info("Bootstrapped %s %s", values["kind"].lower(), paths["shot"])


def show() -> ShotBootstrap:
    """Open the Sequence / Shot Bootstrap window."""
    window = ShotBootstrap()
    window.show()
    return window
