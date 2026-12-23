"""Small Sdf-level layer helpers.

Layers are authored at the Sdf level so nothing is composed: a stage would try to resolve relative
references against an anonymous layer and warn that they can't be opened.
"""

from __future__ import annotations

from pxr import Sdf, UsdGeom

from ..core.constants import GEO_VARIANT

# Layer metadata that has to match across an asset's layers; consumers read it from the root layer
METRIC_KEYS = (UsdGeom.Tokens.upAxis, UsdGeom.Tokens.metersPerUnit)


def layer_metrics(file_path: str, up_axis: str = "y") -> dict:
    """upAxis and metersPerUnit authored on a layer on disk; up_axis fills in a missing upAxis."""
    layer = open_read_only(file_path)
    metrics = {key: layer.pseudoRoot.GetInfo(key) for key in METRIC_KEYS if layer.pseudoRoot.HasInfo(key)}
    metrics.setdefault(UsdGeom.Tokens.upAxis, UsdGeom.Tokens.z if up_axis.lower() == "z" else UsdGeom.Tokens.y)
    return metrics


def set_time_metadata(
    layer: Sdf.Layer,
    start_time_code: float,
    end_time_code: float,
    frames_per_second: float,
    time_codes_per_second: float | None = None,
) -> None:
    """Write frame range and rate onto layer.

    The stage uses these fields from whichever file is opened as the root. The same fields on a
    sublayer record that layer's range without changing the stage until that layer is the root.
    """
    if end_time_code < start_time_code:
        raise ValueError(f"endTimeCode {end_time_code} is before startTimeCode {start_time_code}")
    if frames_per_second <= 0:
        raise ValueError(f"framesPerSecond must be positive, got {frames_per_second}")
    rate = frames_per_second if time_codes_per_second is None else time_codes_per_second
    if rate <= 0:
        raise ValueError(f"timeCodesPerSecond must be positive, got {rate}")
    root = layer.pseudoRoot
    root.SetInfo("startTimeCode", start_time_code)
    root.SetInfo("endTimeCode", end_time_code)
    root.SetInfo("timeCodesPerSecond", rate)
    root.SetInfo("framesPerSecond", frames_per_second)


def anonymous_layer(metrics: dict | None = None) -> Sdf.Layer:
    """Anonymous layer with the given upAxis / metersPerUnit metadata and no prims."""
    layer = Sdf.Layer.CreateAnonymous()
    for key, value in (metrics or {}).items():
        layer.pseudoRoot.SetInfo(key, value)
    return layer


def untype_roots(file_path: str) -> None:
    """Clear the type and xform ops on every root prim.

    Maya exports a transform as Xform and writes its xform ops onto that prim. Those ops compose
    onto whatever Xform later references the asset, so a published asset root stays an untyped def
    with no transform of its own.
    """
    layer = Sdf.Layer.FindOrOpen(file_path)
    if not layer:
        raise RuntimeError(f"Could not open layer {file_path}")
    changed = False
    for root in layer.rootPrims:
        if root.HasInfo("typeName"):
            root.ClearInfo("typeName")
            changed = True
        for prop in list(root.properties):
            if prop.name == "xformOpOrder" or prop.name.startswith("xformOp:"):
                root.RemoveProperty(prop)
                changed = True
    if changed and not layer.Save():
        raise RuntimeError(f"Could not write {file_path}")


def new_layer(name: str, metrics: dict | None = None, root_type: str = "") -> tuple[Sdf.Layer, Sdf.PrimSpec]:
    """Anonymous layer with metrics and a def /{name} root prim set as defaultPrim.

    Args:
        name: Root prim name
        metrics: Layer metadata, see layer_metrics
        root_type: Type name of the root prim, untyped when empty
    """
    layer = anonymous_layer(metrics)
    root = Sdf.PrimSpec(layer, name, Sdf.SpecifierDef, root_type)
    layer.defaultPrim = name
    return layer, root


def export_layer(layer: Sdf.Layer, file_path: str, file_format: str | None = None) -> None:
    """Write layer to file_path; file_format ("usda" / "usdc") picks the encoding of a .usd file,
    which Export would otherwise always write as usdc."""
    args = {"format": file_format} if file_format and file_path.lower().endswith(".usd") else {}
    if not layer.Export(file_path, args=args):
        raise RuntimeError(f"Could not write {file_path}")


def open_read_only(file_path: str) -> Sdf.Layer:
    """Private copy of a layer on disk, so a version open in the session (with possible unsaved
    edits) isn't reloaded or touched."""
    layer = Sdf.Layer.OpenAsAnonymous(file_path)
    if not layer:
        raise RuntimeError(f"Could not open layer {file_path}")
    return layer


def root_type(file_path: str, name: str) -> str:
    """Type name of the /{name} prim in a layer on disk, or "" if it is missing or untyped."""
    # Specs don't keep their layer alive, so hold it while reading
    layer = open_read_only(file_path)
    spec = layer.GetPrimAtPath(f"/{name}")
    return spec.typeName if spec else ""


def has_prim(file_path: str, prim_path: str) -> bool:
    """Whether a layer on disk has a spec at prim_path."""
    layer = open_read_only(file_path)
    return bool(layer.GetPrimAtPath(prim_path))


def variant_names(file_path: str, prim_path: str, variant_set: str) -> tuple[list[str], str]:
    """Variant names (see ordered_variants) and selection of variant_set on prim_path in a layer on disk."""
    layer = open_read_only(file_path)
    spec = layer.GetPrimAtPath(prim_path)
    if not spec or variant_set not in spec.variantSets:
        return [], ""
    return ordered_variants(spec.variantSets[variant_set]), spec.variantSelections.get(variant_set, "")


def ordered_variants(variant_set: Sdf.VariantSetSpec) -> list[str]:
    """Variant names with the default (main) variant first, the rest sorted."""
    names = sorted(variant_set.variants.keys())
    return sorted(names, key=lambda name: name != GEO_VARIANT)
