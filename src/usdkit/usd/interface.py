"""Edits to an existing asset's interface: its model and look variants and bounds.

Every edit only adds or updates; existing variants, selections and other opinions are kept. A
layer that already has unsaved edits (e.g. open in Maya) is left unsaved, with the edit included.
"""

from __future__ import annotations

import os

from pxr import Sdf, Usd, UsdGeom

from ..core.asset import AssetLayout
from ..core.constants import GEO_VARIANT_SET, SHADING_VARIANT_SET
from .bootstrap import author_look_variant, author_model_variants, create_look_layers
from .layers import layer_metrics, ordered_variants, variant_names


def look_names(file_path: str) -> list[str]:
    """Look variant names authored on a layer's default prim (asset or payload layer), main first."""
    layer = _open(file_path)
    variant_set = _root(layer).variantSets.get(SHADING_VARIANT_SET)
    return ordered_variants(variant_set) if variant_set else []


def add_model_variants(asset_path: str, geo_path: str, name: str) -> list[str]:
    """Add the geo's model variants that the asset's empty model copy is missing.

    Returns:
        Asset model variants that geo no longer has; they are kept, as other files may select them
    """
    models, selection = variant_names(geo_path, f"/{name}", GEO_VARIANT_SET)
    layer = _open(asset_path)
    root = _root(layer)
    variant_set = root.variantSets.get(GEO_VARIANT_SET)
    existing = ordered_variants(variant_set) if variant_set else []
    with _saved_unless_dirty(layer):
        if author_model_variants(root, models) and GEO_VARIANT_SET not in root.variantSelections:
            root.variantSelections[GEO_VARIANT_SET] = selection or models[0]
    return [model for model in existing if model not in models]


def add_look(layout: AssetLayout, look: str, maya_look_layers: bool | None = None) -> bool:
    """Add a look: its mat layer (and look file when maya_look_layers), a payload variant, and an
    empty look variant on the asset.

    maya_look_layers defaults to the show template above the asset folder.

    Returns:
        True when a variant was added, False when both layers already had it
    """
    if maya_look_layers is None:
        from .shot import project_maya_look_layers

        maya_look_layers = project_maya_look_layers(layout.asset_dir)
    metrics = layer_metrics(layout.geo)
    create_look_layers(layout, look, metrics, maya_look_layers)
    added = False
    targets = [(layout.payload, True), (layout.asset, False)]
    for file_path, composed in targets:
        layer = _open(file_path)
        with _saved_unless_dirty(layer):
            added |= author_look_variant(
                _root(layer),
                look,
                os.path.dirname(file_path),
                reference=layout.look(look) if composed and maya_look_layers else None,
                mat_path=layout.mat(look) if composed and not maya_look_layers else None,
                geo_path=layout.geo if composed and not maya_look_layers else None,
            )
    return added


def set_extents_hint(asset_path: str, geo_path: str, name: str) -> bool:
    """Author the geo's bounds (default model variant) as extentsHint on the asset root.

    Returns:
        Whether a value was written; False when geo has no bounds or the value is unchanged
    """
    # Read from disk: Maya may still hold the geo layer from before this publish
    stage = Usd.Stage.Open(Sdf.Layer.OpenAsAnonymous(geo_path))
    prim = stage.GetPrimAtPath(f"/{name}")
    if not prim:
        return False
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
    box = cache.ComputeUntransformedBound(prim).ComputeAlignedRange()
    if box.IsEmpty():
        return False
    extent = [tuple(box.GetMin()), tuple(box.GetMax())]
    layer = _open(asset_path)
    root = _root(layer)
    attr = root.attributes.get(UsdGeom.Tokens.extentsHint)
    if attr and [tuple(v) for v in (attr.default or [])] == extent:
        return False
    with _saved_unless_dirty(layer):
        if not attr:
            attr = Sdf.AttributeSpec(root, UsdGeom.Tokens.extentsHint, Sdf.ValueTypeNames.Float3Array)
        attr.default = extent
    return True


def _open(file_path: str) -> Sdf.Layer:
    layer = Sdf.Layer.FindOrOpen(file_path)
    if not layer:
        raise RuntimeError(f"Could not open layer {file_path}")
    return layer


def _root(layer: Sdf.Layer) -> Sdf.PrimSpec:
    root = layer.GetPrimAtPath(f"/{layer.defaultPrim}") if layer.defaultPrim else None
    if not root:
        raise RuntimeError(f"{layer.identifier} has no default prim")
    return root


class _saved_unless_dirty:
    """Save the layer after the edits inside the block, unless it already had unsaved edits."""

    def __init__(self, layer: Sdf.Layer) -> None:
        self.layer = layer
        self.was_dirty = layer.dirty

    def __enter__(self) -> Sdf.Layer:
        return self.layer

    def __exit__(self, exc_type, *_) -> None:
        if exc_type is None and not self.was_dirty and self.layer.dirty:
            self.layer.Save()
