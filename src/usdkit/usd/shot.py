"""Bootstrap a shot or sequence: an entry layer that sublayers empty department layers.

The entry file only stacks departments (strongest → weakest) and stage metrics, optionally
appending base layers (e.g. a sequence under a shot). New entries set defaultPrim to World
and have no prims of their own. Department layers start empty; content and hierarchy are
authored later by the owning departments.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from pxr import Gf, Kind, Sdf, UsdGeom

from ..core import checks
from ..core.constants import (
    INTERFACE_FORMAT,
    MAYA_LOOK_LAYERS,
    PROJECT_DIRS,
    SHOT_DEPARTMENTS,
    SHOW_END_TIME,
    SHOW_FILE,
    SHOW_FPS,
    SHOW_RESOLUTION,
    SHOW_START_TIME,
)
from ..core.log import get_logger
from ..core.shot import ShotLayout
from .layers import anonymous_layer, export_layer

log = get_logger(__name__)

# Empty groups under /World. The camera prim lives under cameras.
_WORLD_GROUPS = ("sets", "props", "characters", "cameras")
# Departments insert_department may add. layout is created with the entry, not inserted later.
INSERT_DEPARTMENTS = ("light", "fx", "cfx", "anim")


def create_project(
    project_dir: str,
    up_axis: str = "y",
    meters_per_unit: float = 0.01,
    frames_per_second: float = SHOW_FPS,
    start_time_code: float = SHOW_START_TIME,
    end_time_code: float = SHOW_END_TIME,
    maya_look_layers: bool = False,
) -> dict[str, str]:
    """Create the project root folders and show.usda when missing.

    sequences/ is left empty. An existing show.usda is not rewritten.

    Returns:
        Paths of show.usda and the root folders
    """
    project_dir = os.path.normpath(project_dir)
    os.makedirs(project_dir, exist_ok=True)
    paths = {name: os.path.join(project_dir, name) for name in PROJECT_DIRS}
    for path in paths.values():
        os.makedirs(path, exist_ok=True)
    show = os.path.join(project_dir, SHOW_FILE)
    paths["show"] = show
    if os.path.exists(show):
        log.info("Show template already exists, leaving it untouched: %s", show)
    else:
        _write_show_template(
            show, up_axis, meters_per_unit, frames_per_second, start_time_code, end_time_code, maya_look_layers
        )
        log.info("Created show template %s", show)
    return paths


def project_time_metadata(start_dir: str) -> dict[str, float]:
    """Frame range and rate from show.usda above start_dir.

    Missing file or missing field falls back to the project constants.
    """
    defaults = {
        "startTimeCode": SHOW_START_TIME,
        "endTimeCode": SHOW_END_TIME,
        "timeCodesPerSecond": SHOW_FPS,
        "framesPerSecond": SHOW_FPS,
    }
    from ..core.shot import find_show_template

    show = find_show_template(start_dir)
    if not show:
        return defaults
    layer = Sdf.Layer.FindOrOpen(show)
    if not layer:
        return defaults
    for key in defaults:
        if layer.pseudoRoot.HasInfo(key):
            defaults[key] = layer.pseudoRoot.GetInfo(key)
    return defaults


def project_maya_look_layers(start_dir: str) -> bool:
    """Whether show.usda above start_dir asks asset bootstrap to write Maya look files."""
    from ..core.shot import find_show_template

    show = find_show_template(start_dir)
    if not show:
        return False
    layer = Sdf.Layer.FindOrOpen(show)
    if not layer:
        return False
    return bool(dict(layer.customLayerData).get(MAYA_LOOK_LAYERS))


def _write_show_template(
    file_path: str,
    up_axis: str,
    meters_per_unit: float,
    frames_per_second: float,
    start_time_code: float,
    end_time_code: float,
    maya_look_layers: bool,
) -> None:
    """Show template: /World skeleton, a camera prim, and /Render/Settings. No department opinions."""
    layer = anonymous_layer(
        {
            UsdGeom.Tokens.upAxis: UsdGeom.Tokens.z if up_axis.lower() == "z" else UsdGeom.Tokens.y,
            UsdGeom.Tokens.metersPerUnit: meters_per_unit,
            "startTimeCode": start_time_code,
            "endTimeCode": end_time_code,
            "timeCodesPerSecond": frames_per_second,
            "framesPerSecond": frames_per_second,
        }
    )
    world = Sdf.PrimSpec(layer, "World", Sdf.SpecifierDef, "Scope")
    layer.defaultPrim = "World"
    world.kind = Kind.Tokens.assembly
    groups = {}
    for name in _WORLD_GROUPS:
        group = Sdf.PrimSpec(world, name, Sdf.SpecifierDef, "Scope")
        group.kind = Kind.Tokens.group
        groups[name] = group
    Sdf.PrimSpec(groups["cameras"], "cam", Sdf.SpecifierDef, "Camera")

    render = Sdf.PrimSpec(layer, "Render", Sdf.SpecifierDef, "Scope")
    settings = Sdf.PrimSpec(render, "Settings", Sdf.SpecifierDef, "RenderSettings")
    resolution = Sdf.AttributeSpec(settings, "resolution", Sdf.ValueTypeNames.Int2, Sdf.VariabilityUniform)
    resolution.default = Gf.Vec2i(*SHOW_RESOLUTION)
    aspect = Sdf.AttributeSpec(settings, "pixelAspectRatio", Sdf.ValueTypeNames.Float)
    aspect.default = 1.0
    purposes = Sdf.AttributeSpec(
        settings, "includedPurposes", Sdf.ValueTypeNames.TokenArray, Sdf.VariabilityUniform
    )
    purposes.default = ["render"]
    layer.customLayerData = {MAYA_LOOK_LAYERS: bool(maya_look_layers)}
    export_layer(layer, file_path)


def create_shot(
    shot_dir: str,
    name: str | None = None,
    departments: tuple[str, ...] = SHOT_DEPARTMENTS,
    base_layer: str | None = None,
    up_axis: str = "y",
    meters_per_unit: float = 0.01,
    frames_per_second: float = SHOW_FPS,
    time_codes_per_second: float | None = None,
    start_time_code: float = SHOW_START_TIME,
    end_time_code: float = SHOW_END_TIME,
    base_layers: Sequence[str] | None = None,
) -> dict[str, str]:
    """Create a shot or sequence folder with an entry layer and empty department layers when missing.

    Existing files are left untouched. The entry layer's subLayerPaths are only authored when the
    entry layer itself is created. Sequences and shots use the same layout; pass base_layer or
    base_layers on a shot to sublayer under the department stack.

    Args:
        shot_dir: Folder to create the shot in (created if needed)
        name: Shot name; defaults to the folder name
        departments: Department layer suffixes, strongest first. Empty is allowed when a base layer is given
        base_layer: Optional path appended after the departments (verbatim, e.g. '../s00/s00.usda')
        up_axis: Stage up axis written on the entry layer
        meters_per_unit: Stage metersPerUnit written on the entry layer
        frames_per_second: Stage framesPerSecond written on the entry layer
        time_codes_per_second: Stage timeCodesPerSecond; defaults to frames_per_second
        start_time_code: Stage startTimeCode written on the entry layer
        end_time_code: Stage endTimeCode written on the entry layer
        base_layers: Optional ordered paths appended after the departments. Pass this or base_layer, not both

    Returns:
        Paths of the shot and its department layers
    """
    layout = ShotLayout.from_folder(shot_dir, name)
    if problem := checks.identifier(layout.name, "shot name"):
        raise ValueError(problem)
    bases = _base_layers(base_layer, base_layers)
    if not departments and not bases:
        raise ValueError("At least one department or base layer is required")
    for department in departments:
        if problem := checks.identifier(department, "department name"):
            raise ValueError(problem)

    os.makedirs(layout.shot_dir, exist_ok=True)
    metrics = {
        UsdGeom.Tokens.upAxis: UsdGeom.Tokens.z if up_axis.lower() == "z" else UsdGeom.Tokens.y,
        UsdGeom.Tokens.metersPerUnit: meters_per_unit,
        "startTimeCode": start_time_code,
        "endTimeCode": end_time_code,
        "timeCodesPerSecond": frames_per_second if time_codes_per_second is None else time_codes_per_second,
        "framesPerSecond": frames_per_second,
    }

    for department in departments:
        path = layout.department(department)
        if os.path.exists(path):
            log.info("Department layer already exists, leaving it untouched: %s", path)
            continue
        export_layer(anonymous_layer(), path)
        log.info("Created %s", path)

    if os.path.exists(layout.shot):
        log.info("Shot layer already exists, leaving it untouched: %s", layout.shot)
    else:
        create_shot_layer(
            layout.shot,
            metrics,
            [f"./{layout.name}_{department}.{INTERFACE_FORMAT}" for department in departments],
            bases,
        )
        log.info("Created shot layer %s", layout.shot)

    return layout.as_dict(departments)


def _base_layers(base_layer: str | None, base_layers: Sequence[str] | None) -> list[str]:
    """Resolve the one-item base_layer alias or the ordered base_layers list."""
    if base_layer is not None and base_layers is not None:
        raise ValueError("Pass base_layer or base_layers, not both")
    if base_layers is not None:
        return list(base_layers)
    if base_layer:
        return [base_layer]
    return []


def create_shot_layer(
    file_path: str, metrics: dict, sub_layers: list[str], base_layers: Sequence[str] | None = None
) -> None:
    """Shot entry layer: stage metrics and a sublayer stack, no prims of its own."""
    layer = anonymous_layer(metrics)
    layer.defaultPrim = "World"
    paths = list(sub_layers)
    if base_layers:
        paths.extend(base_layers)
    layer.subLayerPaths = paths
    export_layer(layer, file_path)


def insert_department(entry_path: str, department: str) -> str:
    """Insert one department layer into a sequence or shot entry.

    Creates ``<name>_<department>.usda`` beside the entry when missing. An existing file is
    left untouched. Sublayers stay strongest first: light, fx, cfx, anim, then layout, with
    base layers after departments. Refuses a department already on the stack, a missing
    entry, out-of-order departments, or an unknown extra sublayer.

    Returns:
        Path of the department layer
    """
    if department not in INSERT_DEPARTMENTS:
        raise ValueError(
            f"Department '{department}' cannot be inserted; expected one of {INSERT_DEPARTMENTS}"
        )
    entry_path = os.path.normpath(entry_path)
    if not os.path.isfile(entry_path):
        raise ValueError(f"No entry layer at {entry_path}")
    name = os.path.splitext(os.path.basename(entry_path))[0]
    shot_dir = os.path.dirname(entry_path)
    layer = Sdf.Layer.FindOrOpen(entry_path)
    if not layer:
        raise ValueError(f"Could not open entry layer {entry_path}")
    paths = list(layer.subLayerPaths)
    departments_on_stack = _departments_on_stack(paths, name)
    if department in departments_on_stack:
        raise ValueError(f"Department '{department}' is already on the stack")

    layer_path = os.path.join(shot_dir, f"{name}_{department}.{INTERFACE_FORMAT}")
    if not os.path.exists(layer_path):
        export_layer(anonymous_layer(), layer_path)

    sublayer = f"./{name}_{department}.{INTERFACE_FORMAT}"
    insert_at = len(paths)
    new_rank = SHOT_DEPARTMENTS.index(department)
    for index, path in enumerate(paths):
        existing = _department_from_sublayer(path, name)
        if existing is None or SHOT_DEPARTMENTS.index(existing) > new_rank:
            insert_at = index
            break
    paths.insert(insert_at, sublayer)
    layer.subLayerPaths = paths
    layer.Save()
    return layer_path


def _departments_on_stack(paths: list[str], name: str) -> list[str]:
    """Department suffixes already on the entry, strongest first.

    Department layers must form a prefix in usdkit order. Later sublayers are base
    layers. Raises ValueError for out-of-order departments or an unknown extra sublayer.
    """
    departments = []
    last_rank = -1
    seen_base = False
    for path in paths:
        department = _department_from_sublayer(path, name)
        if department is None:
            seen_base = True
            continue
        if seen_base:
            raise ValueError(f"Unknown extra sublayer '{path}'")
        rank = SHOT_DEPARTMENTS.index(department)
        if rank <= last_rank:
            raise ValueError("Department sublayers are out of usdkit order")
        last_rank = rank
        departments.append(department)
    return departments


def _department_from_sublayer(path: str, name: str) -> str | None:
    """Department suffix when path is this entry's known ``<name>_<department>.usda`` beside the entry."""
    if not _sublayer_is_beside_entry(path):
        return None
    department = _department_filename_suffix(path, name)
    if department in SHOT_DEPARTMENTS:
        return department
    return None


def _sublayer_is_beside_entry(path: str) -> bool:
    """True when the sublayer path names a file in the entry's folder."""
    directory, filename = os.path.split(path.replace("\\", "/"))
    return bool(filename) and directory in ("", ".")


def _department_filename_suffix(path: str, name: str) -> str | None:
    """Suffix of ``<name>_<suffix>.usda``, or None."""
    filename = os.path.basename(path.replace("\\", "/"))
    prefix = f"{name}_"
    suffix = f".{INTERFACE_FORMAT}"
    if not (filename.startswith(prefix) and filename.endswith(suffix)):
        return None
    department = filename[len(prefix) : -len(suffix)]
    return department or None
