"""Switch which look the look proxy is editing."""

from __future__ import annotations

import maya.cmds as cmds

from ....core.constants import SHADING_VARIANT_SET
from ....core.log import get_logger
from ..api.lib import warn
from ..plugins.load.load_look import current_look, look_proxy, proxy_layout, show_layer_editor, show_look

log = get_logger(__name__)

WINDOW = "usdkitLookEditTargetWin"


def _error(message: str) -> None:
    warn(message)
    cmds.confirmDialog(title="Edit Look", message=message, button=["OK"])


def show() -> None:
    """Shelf entry: list the asset's looks and open the chosen one for editing."""
    try:
        _show()
    except Exception as e:
        log.exception("Edit Look failed")
        _error(f"Edit Look failed: {e}")


def _show() -> None:
    shape = look_proxy()
    if not shape:
        _error("Load a look first with the Look Loader.")
        return
    layout = proxy_layout(shape)
    if not layout:
        _error("The look proxy's asset folder is missing its asset or geo layer.")
        return
    from ....usd.interface import look_names

    names = look_names(layout.asset)
    if not names:
        _error(f"{layout.asset} has no {SHADING_VARIANT_SET} variants.")
        return

    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    cmds.window(WINDOW, title="Edit Look", widthHeight=(320, 90), resizeToFitChildren=True)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8, columnOffset=("both", 8))
    cmds.separator(style="none", height=4)
    menu = cmds.optionMenuGrp(label="Look", columnWidth2=(50, 220))
    for name in names:
        cmds.menuItem(label=name)
    current = current_look(shape)
    if current in names:
        cmds.optionMenuGrp(menu, edit=True, value=current)
    cmds.button(
        label="Edit Look",
        height=28,
        command=lambda *_: _apply(shape, layout, cmds.optionMenuGrp(menu, query=True, value=True)),
    )
    cmds.showWindow(WINDOW)


def _resolve_unsaved(layout, look_name: str) -> bool:
    """Ask what to do with unsaved edits on the look being left. False to cancel the switch."""
    from pxr import Sdf

    layer = Sdf.Layer.Find(layout.mat(look_name).replace("\\", "/")) if look_name else None
    if not layer or not layer.dirty:
        return True
    choice = cmds.confirmDialog(
        title="Unsaved Look",
        message=f"The '{look_name}' look has unsaved edits.",
        button=["Save", "Discard", "Cancel"],
        defaultButton="Save",
        cancelButton="Cancel",
        dismissString="Cancel",
    )
    if choice == "Save":
        layer.Save()
    elif choice == "Discard":
        layer.Reload(force=True)
    return choice != "Cancel"


def _apply(shape: str, layout, look_name: str) -> None:
    current = current_look(shape)
    if look_name != current:
        if not _resolve_unsaved(layout, current):
            return
        try:
            show_look(shape, layout, look_name)
        except Exception as e:
            log.exception("Switching look failed")
            _error(f"Switching to '{look_name}' failed: {e}")
            return
        show_layer_editor(shape)
        log.info("Switched to look %s", look_name)
    cmds.inViewMessage(assistMessage=f"Editing look: {look_name}", position="topCenter", fade=True)
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
