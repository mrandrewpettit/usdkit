"""Bootstrap layers of an asset: written once when missing, never rewritten afterwards.

    {name}.usda           asset interface: classes, kind, assetInfo, empty copies of the model and
                          look variant sets, and a payload to payload.usda
    payload.usda          look switch: each look variant references that look's mat file, then geo
    mat/{look}.mat.usd    that look's materials under /{name}/mtl, plus its bindings
    look/{look}.look.usda only when maya_look_layers: sublayers the mat file and references geo.
                          The payload variant then references this file instead of mat and geo.

Variant selections on the asset reach the real variant sets behind the payload (look in the
payload layer, model in geo), so the asset can list and select both without loading anything.
"""

from __future__ import annotations

import os

from pxr import Kind, Sdf, UsdGeom

from ..core.asset import AssetLayout, relative_asset_path
from ..core.constants import (
    CLASS_PREFIX,
    GEO_GROUP,
    GEO_VARIANT,
    GEO_VARIANT_SET,
    INTERFACE_FORMAT,
    MATERIALS_SCOPE,
    RENDER_GROUP,
    SHADING_VARIANT,
    SHADING_VARIANT_SET,
)
from ..core.log import get_logger
from .layers import anonymous_layer, export_layer, has_prim, layer_metrics, new_layer, root_type, variant_names

log = get_logger(__name__)


def _default_metrics(up_axis: str) -> dict:
    """upAxis used when there is no geo layer to copy metrics from."""
    return {UsdGeom.Tokens.upAxis: UsdGeom.Tokens.z if up_axis.lower() == "z" else UsdGeom.Tokens.y}


def create_empty_geo_layer(
    file_path: str, name: str, metrics: dict | None = None, file_format: str | None = None
) -> None:
    """Geo layer with no meshes: untyped /{name} and an empty {GEO_VARIANT_SET}={GEO_VARIANT} holding geo/render.

    Publish overwrites this file. The variant keeps the asset's model selection composed until then.
    """
    layer, root = new_layer(name, metrics)
    root.kind = Kind.Tokens.component
    author_model_variants(root, [GEO_VARIANT])
    root.variantSelections[GEO_VARIANT_SET] = GEO_VARIANT
    variant = root.variantSets[GEO_VARIANT_SET].variants[GEO_VARIANT].primSpec
    geo = Sdf.PrimSpec(variant, GEO_GROUP, Sdf.SpecifierDef, "Scope")
    Sdf.PrimSpec(geo, RENDER_GROUP, Sdf.SpecifierDef, "Scope")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    export_layer(layer, file_path, file_format)


def create_material_layer(
    file_path: str, name: str, metrics: dict | None = None, file_format: str | None = None
) -> None:
    """Material layer of one look: an untyped defaultPrim named after the asset with an empty mtl scope.

    file_format is the encoding ("usda" / "usdc") of a .usd file_path.
    """
    layer, root = new_layer(name, metrics)
    Sdf.PrimSpec(root, MATERIALS_SCOPE, Sdf.SpecifierDef, "Scope")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    export_layer(layer, file_path, file_format)


def create_look_layer(
    file_path: str, name: str, geo_path: str, mat_path: str, metrics: dict | None = None
) -> None:
    """Layer of one look: sublayers its mat layer and references geo onto /{name}.

    The sublayered materials and bindings are local opinions, so they win over the referenced geo
    and Maya edits them as plain prims when this layer is opened.
    """
    anchor = os.path.dirname(file_path)
    layer, root = new_layer(name, metrics)
    layer.subLayerPaths = [relative_asset_path(mat_path, anchor)]
    root.referenceList.prependedItems.append(Sdf.Reference(relative_asset_path(geo_path, anchor)))
    os.makedirs(anchor, exist_ok=True)
    layer.Export(file_path)


def author_look_variant(
    root: Sdf.PrimSpec,
    look: str,
    anchor_dir: str = "",
    reference: str | None = None,
    mat_path: str | None = None,
    geo_path: str | None = None,
) -> bool:
    """Add a look variant on root. Empty unless reference or mat_path and geo_path are set.

    reference is one file (a Maya look layer). Otherwise the variant references mat_path and then
    geo_path. A variant cannot own a sublayer, so the mat reference is first and therefore stronger.

    Returns:
        True when the variant was added, False when it was already there
    """
    variant_set = root.variantSets.get(SHADING_VARIANT_SET) or Sdf.VariantSetSpec(root, SHADING_VARIANT_SET)
    if SHADING_VARIANT_SET not in root.variantSetNameList.prependedItems:
        root.variantSetNameList.prependedItems.append(SHADING_VARIANT_SET)
    if look in variant_set.variants:
        return False
    variant = Sdf.VariantSpec(variant_set, look)
    if reference:
        paths = [reference]
    elif mat_path and geo_path:
        paths = [mat_path, geo_path]
    else:
        paths = []
    for path in paths:
        variant.primSpec.referenceList.prependedItems.append(Sdf.Reference(relative_asset_path(path, anchor_dir)))
    return True


def author_model_variants(root: Sdf.PrimSpec, names: list[str]) -> list[str]:
    """Add empty model variants to root, which select the real ones inside geo. Returns the added names."""
    if not names:
        return []
    variant_set = root.variantSets.get(GEO_VARIANT_SET) or Sdf.VariantSetSpec(root, GEO_VARIANT_SET)
    if GEO_VARIANT_SET not in root.variantSetNameList.prependedItems:
        root.variantSetNameList.prependedItems.insert(0, GEO_VARIANT_SET)
    added = [name for name in names if name not in variant_set.variants]
    for name in added:
        Sdf.VariantSpec(variant_set, name)
    return added


def create_payload_layer(
    file_path: str,
    name: str,
    metrics: dict | None = None,
    look_path: str | None = None,
    mat_path: str | None = None,
    geo_path: str | None = None,
) -> None:
    """Look switch layer: a look variant set whose {SHADING_VARIANT} variant references look_path,
    or mat_path and geo_path when there is no look file."""
    layer, root = new_layer(name, metrics)
    author_look_variant(
        root, SHADING_VARIANT, os.path.dirname(file_path), reference=look_path, mat_path=mat_path, geo_path=geo_path
    )
    root.variantSelections[SHADING_VARIANT_SET] = SHADING_VARIANT
    layer.Export(file_path)


def create_asset_layer(
    file_path: str,
    name: str,
    asset_type: str,
    payload_path: str,
    model_variants: list[str],
    model_selection: str,
    metrics: dict | None = None,
) -> None:
    """Asset interface layer: a _class_ hierarchy of {asset_type} and {name} classes, then an untyped
    component that inherits both, payloads payload_path, and carries empty copies of the model
    and look variant sets.

    The class prim is authored before the asset prim so it leads the file.
    """
    layer = anonymous_layer(metrics)
    classes = Sdf.PrimSpec(layer, CLASS_PREFIX, Sdf.SpecifierClass)
    type_class = Sdf.PrimSpec(classes, asset_type, Sdf.SpecifierClass)
    asset_class = Sdf.PrimSpec(classes, name, Sdf.SpecifierClass)
    root = Sdf.PrimSpec(layer, name, Sdf.SpecifierDef)
    layer.defaultPrim = name
    root.kind = Kind.Tokens.component
    root.assetInfo = {"name": name, "identifier": Sdf.AssetPath(f"./{os.path.basename(file_path)}")}
    # Earlier inherits are stronger, so asset-specific opinions win over the asset type's
    for class_spec in (asset_class, type_class):
        root.inheritPathList.prependedItems.append(class_spec.path)
    root.payloadList.prependedItems.append(Sdf.Payload(relative_asset_path(payload_path, os.path.dirname(file_path))))
    if author_model_variants(root, model_variants):
        root.variantSelections[GEO_VARIANT_SET] = model_selection or model_variants[0]
    author_look_variant(root, SHADING_VARIANT)
    root.variantSelections[SHADING_VARIANT_SET] = SHADING_VARIANT
    layer.Export(file_path)


def create_look_layers(
    layout: AssetLayout, look: str, metrics: dict | None = None, maya_look_layers: bool = False
) -> list[str]:
    """Create the mat layer of a look when missing, and the look file when maya_look_layers. Returns created paths."""
    created = []
    mat_path = layout.mat(look)
    if not os.path.exists(mat_path):
        create_material_layer(mat_path, layout.name, metrics, layout.file_format)
        created.append(mat_path)
    if maya_look_layers:
        look_path = layout.look(look)
        if not os.path.exists(look_path):
            create_look_layer(look_path, layout.name, layout.geo, mat_path, metrics)
            created.append(look_path)
    return created


def bootstrap_asset_layers(
    layout: AssetLayout, asset_type: str, up_axis: str = "y", maya_look_layers: bool = False
) -> list[str]:
    """Create the geo, main look's mat, payload and asset layers when missing.

    maya_look_layers also creates the look file and points the payload variant at it.

    A missing geo file is created empty (untyped root plus an empty GEO_VARIANT model variant) so the
    payload and look references resolve. Publish overwrites that file. When geo already exists,
    units are copied from it and up_axis only fills in a missing upAxis. The asset root is always
    an untyped def; a type on an existing layer is reported and left untouched.
    Existing layers are only read, to report mismatches.

    Returns:
        Warnings about existing layers that don't match the asset root or asset type
    """
    name = layout.name
    warnings = []
    if not os.path.isfile(layout.geo):
        create_empty_geo_layer(layout.geo, name, _default_metrics(up_axis), layout.file_format)
        log.info("Created %s", layout.geo)
    elif root_type(layout.geo, name):
        warnings.append(
            f"Geo root /{name} has a type; asset roots are untyped. Republish geo or delete the file to recreate it."
        )
    metrics = layer_metrics(layout.geo, up_axis)

    mat_path = layout.mat(SHADING_VARIANT)
    if os.path.exists(mat_path) and root_type(mat_path, name):
        warnings.append(
            f"Material layer root /{name} has a type; asset roots are untyped. "
            "Fix it by hand or delete the file to recreate it."
        )
    created = create_look_layers(layout, SHADING_VARIANT, metrics, maya_look_layers)

    if not os.path.exists(layout.payload):
        create_payload_layer(
            layout.payload,
            name,
            metrics,
            look_path=layout.look(SHADING_VARIANT) if maya_look_layers else None,
            mat_path=None if maya_look_layers else layout.mat(SHADING_VARIANT),
            geo_path=None if maya_look_layers else layout.geo,
        )
        created.append(layout.payload)

    if os.path.exists(layout.asset):
        log.info("Asset layer already exists, leaving it untouched: %s", layout.asset)
        type_class = f"/{CLASS_PREFIX}/{asset_type}"
        if not has_prim(layout.asset, type_class):
            warnings.append(
                f"Asset layer has no {type_class} class; the chosen asset type doesn't match the existing file. "
                "Fix it by hand or delete the file to recreate it."
            )
    else:
        models, model_selection = variant_names(layout.geo, f"/{name}", GEO_VARIANT_SET)
        create_asset_layer(layout.asset, name, asset_type, layout.payload, models, model_selection, metrics)
        created.append(layout.asset)

    for path in created:
        log.info("Created %s", path)
    return warnings


def bootstrap_set_layer(folder: str, name: str, up_axis: str = "y") -> str:
    """Write folder/{name}.usda as an empty assembly, when that file is missing.

    A set has no payload and no geo. Group prims are added by hand. Returns the assembly path.
    """
    file_path = os.path.join(os.path.normpath(folder), f"{name}.{INTERFACE_FORMAT}")
    if os.path.exists(file_path):
        log.info("Set layer already exists, leaving it untouched: %s", file_path)
        return file_path
    layer = anonymous_layer(_default_metrics(up_axis))
    root = Sdf.PrimSpec(layer, name, Sdf.SpecifierDef)
    layer.defaultPrim = name
    root.kind = Kind.Tokens.assembly
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    layer.Export(file_path)
    log.info("Created %s", file_path)
    return file_path
