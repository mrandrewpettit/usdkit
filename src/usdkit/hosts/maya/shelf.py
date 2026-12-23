"""The USDKit shelf, rebuilt from SHELF_BUTTONS on every launch so it never drifts from a saved copy."""

from __future__ import annotations

from dataclasses import dataclass

import maya.cmds as cmds
import maya.mel as mel

from ...core.log import get_logger

log = get_logger(__name__)

SHELF_NAME = "USDKit"
DEFAULT_ICON = "pythonFamily.png"


@dataclass(frozen=True)
class ShelfButton:
    label: str
    overlay: str  # short text drawn over the icon
    annotation: str
    command: str  # Python source run when clicked
    icon: str = DEFAULT_ICON


@dataclass(frozen=True)
class ShelfSeparator:
    """Vertical break between groups of shelf buttons."""


SHELF_BUTTONS = (
    ShelfButton(
        "Project Bootstrap",
        "Project",
        "Create chars, props, libraries, sets, sequences, and show.usda. "
        "Sets the project frame range and rate (default 1001-1001 at 24). sequences/ is left empty",
        "from usdkit.hosts.maya.tools import project_bootstrap; project_bootstrap.show()",
    ),
    ShelfButton(
        "Asset Bootstrap",
        "Asset",
        "Create a prop or character interface before geo is published, or a set assembly",
        "from usdkit.hosts.maya.tools import asset_bootstrap; asset_bootstrap.show()",
    ),
    ShelfButton(
        "Sequence / Shot Bootstrap",
        "Shot",
        "Create a sequence or shot entry file with department sublayers and an optional base layer",
        "from usdkit.hosts.maya.tools import shot_bootstrap; shot_bootstrap.show()",
    ),
    ShelfButton(
        "Set Layer Time",
        "Time",
        "Write start/end time codes and frame rate onto a layer open in the stage, "
        "or onto any USD file. The stage range comes from the root layer that is opened",
        "from usdkit.hosts.maya.tools import layer_time; layer_time.show()",
    ),
    ShelfSeparator(),
    ShelfButton(
        "Asset Hierarchy",
        "Hier",
        "Create |<name>|geo|render around the selection: untyped root, Scope geo and render",
        "from usdkit.hosts.maya.plugins.create import create_asset_hierarchy; create_asset_hierarchy.run()",
    ),
    ShelfButton(
        "USD Scope",
        "Scope",
        "Tag the selected groups to export as USD Scope prims",
        "from usdkit.hosts.maya.plugins.create import create_usd_scope; create_usd_scope.run()",
    ),
    ShelfSeparator(),
    ShelfButton(
        "Model Variant",
        "Model",
        "Put the selection in a Model_<name> set",
        "from usdkit.hosts.maya.plugins.create import create_geo_variant; create_geo_variant.run()",
    ),
    ShelfButton(
        "Look Variant",
        "Look",
        "Add a look to the loaded asset (or a picked asset folder): new mat and look files and a look variant",
        "from usdkit.hosts.maya.plugins.create import create_look_variant; create_look_variant.run()",
    ),
    ShelfButton(
        "Geo Publisher",
        "Geo",
        "Publish the asset's geo as USD. The asset interface must already exist from Asset Bootstrap",
        "from usdkit.hosts.maya.tools import geo_publisher; geo_publisher.show()",
    ),
    ShelfSeparator(),
    ShelfButton(
        "Look Loader",
        "Load",
        "Load an asset's main look for editing: its mat file is the edit target, the look file is locked",
        "from usdkit.hosts.maya.plugins.load import load_look; load_look.run()",
    ),
    ShelfSeparator(),
    ShelfButton(
        "Edit Look",
        "Edit",
        "Switch which look (from the asset's look variants) the loaded look is editing",
        "from usdkit.hosts.maya.tools import look_edit_target; look_edit_target.show()",
    ),
)


def build_shelf(name: str = SHELF_NAME, buttons=SHELF_BUTTONS) -> str | None:
    """(Re)create the shelf tab with buttons. Returns the shelf layout, or None without a shelf UI."""
    top_level = mel.eval("$_usdkitShelfTop = $gShelfTopLevel")
    if not top_level or not cmds.shelfTabLayout(top_level, exists=True):
        log.warning("No shelf UI available, skipping the %s shelf", name)
        return None
    if cmds.shelfLayout(name, exists=True):
        cmds.deleteUI(name, layout=True)
    shelf = cmds.shelfLayout(name, parent=top_level)
    for item in buttons:
        if isinstance(item, ShelfSeparator):
            cmds.separator(parent=shelf, style="shelf", horizontal=False)
            continue
        cmds.shelfButton(
            parent=shelf,
            label=item.label,
            annotation=item.annotation,
            image=item.icon,
            imageOverlayLabel=item.overlay,
            sourceType="python",
            command=item.command,
        )
    log.info("Built the %s shelf", name)
    return shelf
