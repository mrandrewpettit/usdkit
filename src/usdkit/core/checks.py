"""Checks run before bootstrap and geo publish. Each returns a message when it fails, or "" when it passes.

- folder_set: a folder was given
- file_format: geo encoding is usda or usdc
- asset_type: prop, character, or set
- identifier: a USD name (asset, variant, look, shot, department). Assets and variants must start with a capital letter
- asset_bootstrapped: the asset interface exists before geo is published
- asset_root_in_scene: the Maya group |{name} exists
- model_variant_sets: every Model variant already in geo.usd has a Model_<name> Maya set
- departments_selected: a sequence or shot lists at least one department
"""

from __future__ import annotations

import os

from .asset import is_valid_identifier
from .constants import ASSET_TYPES, FORMATS, GEO_VARIANT_SET, GEO_VARIANT_SET_PREFIX


def folder_set(path: str, label: str = "asset folder") -> str:
    """Whether a folder path was given."""
    if path:
        return ""
    return f"No {label} set."


def file_format(fmt: str) -> str:
    """Whether fmt is a geo encoding this package writes."""
    if fmt in FORMATS:
        return ""
    return f"Unknown format '{fmt}', expected one of {FORMATS}."


def asset_type(asset_type: str) -> str:
    """Whether asset_type is prop, character, or set."""
    if asset_type in ASSET_TYPES:
        return ""
    return f"Unknown asset type '{asset_type}', expected one of {ASSET_TYPES}."


def identifier(name: str, kind: str = "name", capital: bool = False) -> str:
    """Whether name can be a USD prim or variant name.

    capital requires the first letter to be uppercase. Assets, model variants, and looks use that.
    """
    if not is_valid_identifier(name):
        return f"'{name}' is not a valid {kind} (letters, digits and _ only, not starting with a digit)."
    if capital and not name[0].isupper():
        return f"'{name}' must start with a capital letter."
    return ""


def asset_bootstrapped(asset_path: str) -> str:
    """Whether Asset Bootstrap has written the asset interface."""
    if os.path.isfile(asset_path):
        return ""
    return f"No asset layer at {asset_path}. Run Asset Bootstrap before publishing geo."


def asset_root_in_scene(name: str, exists: bool) -> str:
    """Whether the Maya scene has the asset root group. exists is the scene query."""
    if exists:
        return ""
    return (
        f"No |{name} group in the scene. The asset name must match the root group's name exactly; rename one of them."
    )


def model_variant_sets(geo_path: str, asset_name: str, maya_variant_names: list[str]) -> str:
    """Whether every model variant on geo_path has a Maya set of the same name.

    Publish rewrites geo, so a variant without a set would be dropped.
    """
    from ..usd.layers import variant_names

    if not os.path.isfile(geo_path):
        return ""
    published, _ = variant_names(geo_path, f"/{asset_name}", GEO_VARIANT_SET)
    present = set(maya_variant_names)
    missing = [variant_name for variant_name in published if variant_name not in present]
    if not missing:
        return ""
    sets = ", ".join(f"{GEO_VARIANT_SET_PREFIX}{variant_name}" for variant_name in missing)
    return (
        f"Geo already has model variant(s) {missing} but the scene has no {sets} set. "
        "Create those sets from the meshes for each variant before publishing, so this publish does not drop them."
    )


def departments_selected(departments: list[str]) -> str:
    """Whether a sequence or shot bootstrap listed at least one department."""
    if departments:
        return ""
    return "Select at least one department."
