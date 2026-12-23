"""Publish geo for a USD asset from the Maya scene.

The geo layer is re-written on every publish. The asset interface must already exist from Asset
Bootstrap; publish then adds new model variants and refreshes extentsHint.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass

import maya.cmds as cmds

from .....core.asset import AssetLayout
from .....core import checks
from .....core.constants import (
    DATA_FORMAT,
    GEO_VARIANT,
    GEO_VARIANT_SET,
)
from .....core.fs import temp_dir
from .....core.log import get_logger
from ...api.export import export_meshes
from ...api.hierarchy import asset_root, get_export_targets, render_group, validate_asset_hierarchy
from ...api.lib import ensure_usd_plugin, maintained_selection, selection, warn
from ..create.create_geo_variant import geo_variant_sets

log = get_logger(__name__)


@dataclass
class GeoExportOptions:
    """Options passed through to export_meshes."""

    export_display_color: bool = False
    export_arnold_subdiv: bool = True


def _export_geo_variants(
    layout: AssetLayout, variants: list[tuple[str, list[str]]], options: GeoExportOptions
) -> str | None:
    """Export each (variant name, members) separately and combine them under GEO_VARIANT_SET."""
    from .....usd.variants import assemble_variants

    with temp_dir("usdkit_variants_") as work_dir:
        variant_files = []
        for variant_name, members in variants:
            variant_path = os.path.join(work_dir, f"{variant_name}.{layout.file_format}")
            if not export_meshes(variant_path, members, kind="component", **asdict(options)):
                warn(f"Exporting variant {variant_name} failed, geo file not written.")
                return None
            variant_files.append((variant_name, variant_path))
        names = [variant_name for variant_name, _ in variants]
        default_variant = GEO_VARIANT if GEO_VARIANT in names else names[0]
        try:
            os.makedirs(os.path.dirname(layout.geo), exist_ok=True)
            assemble_variants(variant_files, GEO_VARIANT_SET, default_variant, layout.geo, layout.file_format)
        except Exception as e:
            warn(f"Combining geo variants failed: {e}")
            return None
    log.info("Wrote %d geo variant(s) %s, default %s, to %s", len(variants), names, default_variant, layout.geo)
    return layout.geo


def _collect_variants(name: str, items: list[str]) -> list[tuple[str, list[str]]]:
    """Variants to export. With no Maya sets, items become the GEO_VARIANT variant."""
    return geo_variant_sets(name) or [(GEO_VARIANT, items)]


def _validate(name: str, variants: list[tuple[str, list[str]]], items: list[str]) -> list[str]:
    problems = []
    for variant_name, members in variants or [(None, items)]:
        transforms = get_export_targets(members)
        if not transforms:
            problems.append(f"{'Variant ' + variant_name if variant_name else 'Selection'} has no meshes to export")
            continue
        label = f"[{variant_name}] " if variant_name else ""
        problems.extend(label + problem for problem in validate_asset_hierarchy(transforms, name))
    return problems


def publish_asset(
    asset_dir: str,
    name: str | None = None,
    file_format: str = DATA_FORMAT,
    options: GeoExportOptions | None = None,
    items: list[str] | None = None,
) -> dict[str, str] | None:
    """Publish geo for the asset |{name} from the scene into asset_dir.

    The exported meshes must live under |{name}|geo|render|. Each {GEO_VARIANT_SET}_<variant> Maya
    set with members under |{name} is exported as one variant of the geo layer's root prim (items
    are ignored); without such sets items become the GEO_VARIANT variant. A model variant already
    in geo.usd must have its Maya set, or publish is refused.

    Args:
        asset_dir: Asset folder; geo is written to its usd/geo/ folder
        name: Asset name, matching the Maya root group. Defaults to the folder name
        file_format: Encoding of geo.usd, "usdc" (binary) or "usda" (ASCII, for debugging)
        options: Geometry export options
        items: Meshes, groups or faces to export without variant sets; defaults to the selection

    Returns:
        AssetLayout path dict (geo always written; other keys may not exist yet), or None on failure
    """
    if problem := checks.folder_set(asset_dir):
        warn(problem)
        return None
    if problem := checks.file_format(file_format):
        warn(problem)
        return None
    layout = AssetLayout.from_folder(asset_dir, name, file_format)
    if problem := checks.identifier(layout.name, "asset name", capital=True):
        warn(problem)
        return None
    if problem := checks.asset_bootstrapped(layout.asset):
        warn(problem)
        return None
    if problem := checks.asset_root_in_scene(layout.name, bool(cmds.objExists(asset_root(layout.name)))):
        warn(problem)
        return None

    ensure_usd_plugin()
    options = options or GeoExportOptions()
    items = selection() if items is None else items
    maya_variants = geo_variant_sets(layout.name)
    variant_names = [variant_name for variant_name, _ in maya_variants]
    if problem := checks.model_variant_sets(layout.geo, layout.name, variant_names):
        warn(problem)
        return None

    variants = _collect_variants(layout.name, items)
    problems = _validate(layout.name, variants, items)
    if problems:
        for problem in problems:
            log.info(problem)
        more = f" (+{len(problems) - 1} more, see Script Editor)" if len(problems) > 1 else ""
        warn(
            f"Export doesn't match the asset hierarchy {render_group(layout.name)}|<meshes>: {problems[0]}{more}"
        )
        return None

    with maintained_selection():
        if variants:
            geo = _export_geo_variants(layout, variants, options)
        else:
            geo = export_meshes(
                layout.geo, items, kind="component", usd_format=layout.file_format, **asdict(options)
            )
    if not geo:
        return None

    if os.path.isfile(layout.asset):
        try:
            _update_asset(layout)
        except Exception as e:
            warn(f"Updating {layout.asset} failed: {e}")
            return None
    return layout.as_dict()


def _update_asset(layout: AssetLayout) -> None:
    """Bring an existing asset's interface in line with the geo layer just written. Only adds or updates."""
    from .....usd.interface import add_model_variants, set_extents_hint

    stale = add_model_variants(layout.asset, layout.geo, layout.name)
    if stale:
        warn(
            f"The asset still lists model variant(s) {stale} that geo no longer has; they were kept. "
            f"Remove them from {layout.asset} by hand if nothing uses them."
        )
    set_extents_hint(layout.asset, layout.geo, layout.name)
