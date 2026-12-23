"""Asset hierarchy in the Maya scene: |{name}|geo|render|<meshes>.

The root is an untyped def: it carries no USD type, so a reference can make it an Xform or a Scope.
geo and render are tagged as Scope so they stay organizational and can't carry a transform.
"""

from __future__ import annotations

import maya.cmds as cmds

from ....core.constants import GEO_GROUP, RENDER_GROUP, ROOT_PRIM_TYPE, SCOPE_PRIM_TYPE, USD_TYPE_ATTR

_IDENTITY = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)


def asset_root(name: str) -> str:
    return f"|{name}"


def geo_group(name: str) -> str:
    return f"|{name}|{GEO_GROUP}"


def render_group(name: str) -> str:
    return f"|{name}|{GEO_GROUP}|{RENDER_GROUP}"


def get_export_targets(items: list[str]) -> list[str]:
    """Unique mesh transforms to export from meshes, groups, or components.

    Groups are expanded to every mesh underneath them. A component selection exports its whole mesh.
    """
    transforms: dict[str, None] = {}
    for item in items:
        if "." in item:
            shapes = cmds.ls(item, objectsOnly=True, long=True) or []
        else:
            shapes = (
                cmds.listRelatives(item, allDescendents=True, type="mesh", fullPath=True, noIntermediate=True) or []
            )
            if not shapes and cmds.nodeType(item) == "mesh":
                shapes = [item]

        for shape in shapes:
            parent = cmds.listRelatives(shape, parent=True, fullPath=True)
            if parent:
                transforms[parent[0]] = None

    return list(transforms)


def get_usd_type(node: str) -> str | None:
    """The USD prim type a node is tagged to export as, or None."""
    if not cmds.attributeQuery(USD_TYPE_ATTR, node=node, exists=True):
        return None
    return cmds.getAttr(f"{node}.{USD_TYPE_ATTR}")


def set_usd_type(node: str, type_name: str) -> None:
    """Tag a node to export as type_name (honoured by mayaUSDExport). An empty type leaves it untyped."""
    if not cmds.attributeQuery(USD_TYPE_ATTR, node=node, exists=True):
        cmds.addAttr(node, longName=USD_TYPE_ATTR, dataType="string")
    cmds.setAttr(f"{node}.{USD_TYPE_ATTR}", type_name, type="string")


def has_identity_transform(node: str) -> bool:
    matrix = cmds.xform(node, query=True, matrix=True, objectSpace=True)
    return all(abs(a - b) <= 1e-6 for a, b in zip(matrix, _IDENTITY, strict=True))


def lock_transform(node: str) -> None:
    """Lock and hide translate / rotate / scale, e.g. so Scope groups stay at the origin."""
    for attr in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz"):
        cmds.setAttr(f"{node}.{attr}", lock=True, keyable=False, channelBox=False)


def validate_asset_hierarchy(transforms: list[str], name: str) -> list[str]:
    """Check every mesh lives under |{name}|geo|render| and the groups have the right USD types.

    The root must be untyped; geo and render must be Scope. All three should sit at the origin so the
    asset exports cleanly. Placement belongs on the prim that references the asset.

    Returns:
        A list of problems, empty when the hierarchy is valid
    """
    prefix = render_group(name) + "|"
    problems = [f"{transform} is not under {prefix}" for transform in transforms if not transform.startswith(prefix)]
    if problems or not transforms:
        return problems

    expected = (
        (asset_root(name), ROOT_PRIM_TYPE),
        (geo_group(name), SCOPE_PRIM_TYPE),
        (render_group(name), SCOPE_PRIM_TYPE),
    )
    for group, type_name in expected:
        usd_type = get_usd_type(group)
        if (usd_type or "") != type_name:
            if type_name == ROOT_PRIM_TYPE:
                problems.append(
                    f"{group} is tagged as a USD {usd_type!r}; the asset root is untyped. Run Asset Hierarchy"
                )
            else:
                problems.append(
                    f"{group} is not tagged as a USD {type_name} ({USD_TYPE_ATTR} is {usd_type!r}); run USD Scope"
                )
        if not has_identity_transform(group):
            if type_name == SCOPE_PRIM_TYPE:
                problems.append(f"{group} has a transform; reset or freeze it, a Scope group can't be moved")
            else:
                problems.append(f"{group} has a transform; reset or freeze it so the asset exports at the origin")
    return problems
